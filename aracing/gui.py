"""ARacing 可视化控制台（Tkinter）。

- 启动/暂停/停止自动驾驶子进程
- 实时仪表盘与日志
- 物理手柄/方向盘枚举与轴测试
- 自动检查更新，由用户决定是否打开下载页
"""

from __future__ import annotations

import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from . import __version__
from .config import Config, ConfigError, InputConfig
from .devices import PhysicalDevice, list_physical_devices, read_axes
from .input import create_input
from .updater import UpdateError, UpdateInfo, check_for_update

BG = "#eef2f7"
CARD = "#ffffff"
TEXT = "#1b2430"
MUTED = "#6b7684"
ACCENT = "#0b6cf0"
ACCENT_DARK = "#0757c4"
HEADER = "#0f2238"
OK = "#18a058"
WARN = "#d97706"
FONT = ("Microsoft YaHei UI", 10)
FONT_SMALL = ("Microsoft YaHei UI", 9)
FONT_MONO = ("Consolas", 9)

SETTINGS_PATH = Path.home() / ".aracing" / "gui_settings.json"


def _hide_console() -> None:
    if sys.platform != "win32":
        return
    try:
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
    except Exception:
        pass


def _default_config_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "config.yaml"
    return Path(__file__).resolve().parents[1] / "config.yaml"


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


class RacingGui:
    def __init__(self, root: tk.Tk, config_path: Path, cfg: Config, initial_page: str = "dashboard") -> None:
        self.root = root
        self.config_path = config_path
        self.cfg = cfg
        self.initial_page = initial_page
        self.app_dir = _app_dir()
        self.child: subprocess.Popen | None = None
        self.poller: threading.Thread | None = None
        self.poller_stop = threading.Event()
        self.status_queue: queue.Queue = queue.Queue()
        self.log_queue: queue.Queue = queue.Queue()
        self.result_queue: queue.Queue = queue.Queue()
        self.last_status: dict = {}
        self.devices: list[PhysicalDevice] = []
        self.device_warning: str | None = None
        self.update_info: UpdateInfo | None = None
        self.update_thread: threading.Thread | None = None
        self.settings = self._load_settings()
        self._running = False
        self._paused = False
        self._telem_warn_visible = False

        self.root.title(f"ARacing 控制台  v{__version__}")
        self.root.geometry("1140x760")
        self.root.minsize(980, 680)
        self.root.configure(bg=BG)
        self._build_style()
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind_all("<KeyPress>", self._on_key)
        self.root.after(150, self._drain_queues)
        self.root.after(300, self._poll_axes)
        self.root.after(700, self._refresh_devices)
        self.root.after(1500, lambda: self._check_updates(auto=True))
        self.root.after(1000, self._poll_child)

    # ---------- settings ----------

    def _load_settings(self) -> dict:
        try:
            if SETTINGS_PATH.exists():
                return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {"auto_update": True, "skipped_version": ""}

    def _save_settings(self) -> None:
        try:
            SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
            SETTINGS_PATH.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    # ---------- style / ui ----------

    def _build_style(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT, font=FONT)
        style.configure("TButton", font=FONT, padding=(14, 7))
        style.configure("Accent.TButton", font=(FONT[0], 10, "bold"), foreground="#ffffff",
                        background=ACCENT, borderwidth=0)
        style.map("Accent.TButton", background=[("active", ACCENT_DARK), ("disabled", "#9db7d9")])
        style.configure("Danger.TButton", font=(FONT[0], 10, "bold"), foreground="#ffffff",
                        background="#c0392b", borderwidth=0)
        style.map("Danger.TButton", background=[("active", "#962d22"), ("disabled", "#d7a19a")])
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", font=FONT, padding=(18, 8))
        style.configure("Treeview", font=FONT_SMALL, rowheight=24, background=CARD, fieldbackground=CARD)
        style.configure("Treeview.Heading", font=(FONT[0], 9, "bold"))

    def _build_ui(self) -> None:
        header = tk.Frame(self.root, bg=HEADER, height=72)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="ARacing", bg=HEADER, fg="#ffffff",
                 font=(FONT[0], 22, "bold")).pack(side="left", padx=(24, 10))
        tk.Label(header, text=f"v{__version__}  赛车视觉自动驾驶控制台", bg=HEADER, fg="#a9c1dc",
                 font=(FONT[0], 10)).pack(side="left")
        self.header_status = tk.Label(header, text="未运行", bg="#31465e", fg="#ffffff",
                                      font=(FONT[0], 9, "bold"), padx=14, pady=5)
        self.header_status.pack(side="right", padx=24)
        self.update_banner = tk.Frame(self.root, bg="#fff3cd")
        self.update_banner_label = tk.Label(self.update_banner, text="", bg="#fff3cd", fg="#7a4b00",
                                            font=(FONT[0], 9, "bold"))
        self.update_banner_label.pack(side="left", padx=16, pady=7)
        tk.Button(self.update_banner, text="查看更新", command=self._show_update_tab,
                  bg="#7a4b00", fg="#ffffff", relief="flat", padx=12, pady=3,
                  font=(FONT[0], 9, "bold")).pack(side="right", padx=10)
        self.update_banner.pack_forget()

        footer = tk.Frame(self.root, bg="#dfe6ef", height=30)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        self.footer_left = tk.Label(footer, text="输入：--   状态：未运行", bg="#dfe6ef", fg=MUTED, font=FONT_SMALL)
        self.footer_left.pack(side="left", padx=18)
        tk.Label(footer, text=f"v{__version__} · 单人/离线使用", bg="#dfe6ef", fg=MUTED,
                 font=FONT_SMALL).pack(side="right", padx=18)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=18, pady=14)
        self.dashboard = tk.Frame(self.notebook, bg=BG)
        self.device_page = tk.Frame(self.notebook, bg=BG)
        self.update_page = tk.Frame(self.notebook, bg=BG)
        self.about_page = tk.Frame(self.notebook, bg=BG)
        self.notebook.add(self.dashboard, text="仪表盘")
        self.notebook.add(self.device_page, text="设备与输入")
        self.notebook.add(self.update_page, text="更新")
        self.notebook.add(self.about_page, text="关于")
        self._build_dashboard()
        self._build_devices()
        self._build_update_page()
        self._build_about()
        pages = {"dashboard": 0, "devices": 1, "update": 2, "about": 3}
        self.notebook.select(pages.get(self.initial_page, 0))

    def _card(self, parent: tk.Widget, key: str, title: str) -> tk.Frame:
        card = tk.Frame(parent, bg=CARD, highlightthickness=0)
        tk.Label(card, text=title, bg=CARD, fg=MUTED, font=FONT_SMALL).pack(anchor="w", padx=16, pady=(12, 0))
        value = tk.Label(card, text="--", bg=CARD, fg=TEXT, font=(FONT[0], 24, "bold"))
        value.pack(anchor="w", padx=16, pady=(0, 12))
        setattr(self, f"card_{key}", value)
        return card

    def _build_dashboard(self) -> None:
        top = tk.Frame(self.dashboard, bg=BG)
        top.pack(fill="x", padx=6, pady=(6, 8))
        for col in range(4):
            top.columnconfigure(col, weight=1)
        cards = [
            ("speed", "当前速度"), ("target", "目标速度"), ("fps", "帧率"), ("telemetry", "遥测 / 比赛"),
            ("road", "路面识别"), ("route", "导航线"), ("minimap", "小地图"), ("map", "赛道地图"),
        ]
        for index, (key, title) in enumerate(cards):
            card = self._card(top, key, title)
            card.grid(row=index // 4, column=index % 4, sticky="nsew",
                      padx=7, pady=7, ipady=4)

        controls = tk.Frame(self.dashboard, bg=BG)
        controls.pack(fill="x", padx=13, pady=(4, 0))
        self.start_btn = ttk.Button(controls, text="开始自动驾驶", style="Accent.TButton",
                                    command=self._start)
        self.start_btn.pack(side="left", padx=(0, 8))
        self.pause_btn = ttk.Button(controls, text="暂停", command=self._toggle_pause, state="disabled")
        self.pause_btn.pack(side="left", padx=8)
        self.recal_btn = ttk.Button(controls, text="重新采样路面", command=self._recalibrate,
                                    state="disabled")
        self.recal_btn.pack(side="left", padx=8)
        self.stop_btn = ttk.Button(controls, text="停止", style="Danger.TButton",
                                   command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=8)
        self.update_btn = ttk.Button(controls, text="检查更新", command=lambda: self._check_updates(auto=False))
        self.update_btn.pack(side="right")

        options = tk.Frame(self.dashboard, bg=BG)
        options.pack(fill="x", padx=13, pady=(8, 0))
        self.debug_var = tk.BooleanVar(value=False)
        self.dry_var = tk.BooleanVar(value=False)
        tk.Checkbutton(options, text="显示视觉调试窗口", variable=self.debug_var, bg=BG, fg=TEXT,
                       activebackground=BG, font=FONT_SMALL).pack(side="left")
        tk.Checkbutton(options, text="仅记录（dry-run，不发输入）", variable=self.dry_var, bg=BG, fg=TEXT,
                       activebackground=BG, font=FONT_SMALL).pack(side="left", padx=16)
        tk.Label(options, text="修改 config.yaml 后需重新开始才会生效", bg=BG, fg=MUTED,
                 font=FONT_SMALL).pack(side="right")

        self.telem_warn = tk.Label(
            self.dashboard,
            text="注意：未收到遥测。请在 FH5 设置 → HUD 与游戏玩法 → 数据输出(Data Out) 开启，"
                 "IP 填 127.0.0.1，端口与 config.yaml 的 telemetry.port 一致。",
            bg="#fff3cd", fg="#7a4b00", font=FONT_SMALL, anchor="w", padx=12, pady=6,
        )
        self._telem_warn_visible = False

        log_frame = tk.Frame(self.dashboard, bg=BG)
        log_frame.pack(fill="both", expand=True, padx=13, pady=10)
        tk.Label(log_frame, text="运行日志", bg=BG, fg=TEXT, font=(FONT[0], 10, "bold")).pack(anchor="w")
        self.log_view = ScrolledText(log_frame, height=10, bg="#0f1722", fg="#d7e3f1",
                                     insertbackground="#ffffff", font=FONT_MONO, relief="flat")
        self.log_view.pack(fill="both", expand=True, pady=(4, 0))
        self.log_view.configure(state="disabled")

    def _build_devices(self) -> None:
        wrapper = tk.Frame(self.device_page, bg=BG)
        wrapper.pack(fill="both", expand=True, padx=8, pady=8)

        info = tk.Frame(wrapper, bg=CARD)
        info.pack(fill="x", pady=(0, 8))
        self.backend_label = tk.Label(info, text="当前输入后端：--", bg=CARD, fg=TEXT,
                                      font=(FONT[0], 11, "bold"))
        self.backend_label.pack(side="left", padx=16, pady=12)
        self.pad_type_label = tk.Label(info, text="", bg=CARD, fg=MUTED, font=FONT_SMALL)
        self.pad_type_label.pack(side="left", padx=12)
        ttk.Button(info, text="测试虚拟手柄", command=self._test_virtual_pad).pack(side="right", padx=8, pady=8)
        ttk.Button(info, text="打开配置", command=lambda: self._open_path(self.config_path)).pack(side="right")

        body = tk.Frame(wrapper, bg=BG)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=CARD)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(left, text="物理手柄 / 方向盘（SDL）", bg=CARD, fg=TEXT,
                 font=(FONT[0], 10, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        self.device_warning_label = tk.Label(left, text="", bg=CARD, fg=WARN, font=FONT_SMALL,
                                             justify="left", wraplength=560)
        self.device_warning_label.pack(anchor="w", padx=14)
        columns = ("index", "name", "type", "axes", "buttons", "hats")
        self.device_tree = ttk.Treeview(left, columns=columns, show="headings", height=8)
        headings = {"index": "#", "name": "设备名称", "type": "类型", "axes": "轴", "buttons": "按键", "hats": "帽"}
        widths = {"index": 36, "name": 300, "type": 70, "axes": 46, "buttons": 56, "hats": 46}
        for column in columns:
            self.device_tree.heading(column, text=headings[column])
            self.device_tree.column(column, width=widths[column], anchor="w")
        self.device_tree.pack(fill="both", expand=True, padx=14, pady=8)
        buttons = tk.Frame(left, bg=CARD)
        buttons.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(buttons, text="刷新设备", command=self._refresh_devices).pack(side="left")
        self.axes_label = tk.Label(buttons, text="轴数据：--", bg=CARD, fg=MUTED, font=FONT_MONO)
        self.axes_label.pack(side="left", padx=12)

        right = tk.Frame(body, bg=CARD)
        right.grid(row=0, column=1, sticky="nsew")
        tk.Label(right, text="键盘与映射", bg=CARD, fg=TEXT,
                 font=(FONT[0], 10, "bold")).pack(anchor="w", padx=14, pady=(12, 6))
        keys = "  ".join(f"{k}={v}" for k, v in self.cfg.input.keys.items())
        tk.Label(right, text=f"映射：{keys}", bg=CARD, fg=MUTED, font=FONT_SMALL,
                 wraplength=330, justify="left").pack(anchor="w", padx=14)
        tk.Label(right, text="按键测试（GUI 聚焦时）：", bg=CARD, fg=MUTED,
                 font=FONT_SMALL).pack(anchor="w", padx=14, pady=(12, 2))
        self.key_label = tk.Label(right, text="--", bg=CARD, fg=ACCENT,
                                  font=(FONT[0], 14, "bold"))
        self.key_label.pack(anchor="w", padx=14)
        tk.Label(right, text="说明：\n"
                             "· 虚拟手柄默认 Xbox 360，可在 config.yaml 改 gamepad_type。\n"
                             "· 物理手柄/方向盘只用于识别与测试，不参与注入。\n"
                             "· 没有 ViGEmBus 时会自动回退键盘（fallback_to_keyboard）。\n"
                             "· 方向盘在系统中通常显示为带多个轴的 Joystick。",
                 bg=CARD, fg=MUTED, font=FONT_SMALL, justify="left",
                 wraplength=330).pack(anchor="w", padx=14, pady=(14, 12))

    def _build_update_page(self) -> None:
        card = tk.Frame(self.update_page, bg=CARD)
        card.pack(fill="both", expand=True, padx=8, pady=8)
        tk.Label(card, text="软件更新", bg=CARD, fg=TEXT,
                 font=(FONT[0], 16, "bold")).pack(anchor="w", padx=22, pady=(20, 4))
        self.current_version_label = tk.Label(card, text=f"当前版本：v{__version__}", bg=CARD,
                                              fg=MUTED, font=FONT).pack(anchor="w", padx=22)
        self.update_status_label = tk.Label(card, text="启动后会自动检查更新。", bg=CARD,
                                            fg=TEXT, font=FONT)
        self.update_status_label.pack(anchor="w", padx=22, pady=(14, 8))
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=22)
        ttk.Button(row, text="立即检查", command=lambda: self._check_updates(auto=False)).pack(side="left")
        self.download_btn = ttk.Button(row, text="打开下载页", state="disabled",
                                       command=self._open_release)
        self.download_btn.pack(side="left", padx=8)
        self.mirror_btn = ttk.Button(row, text="国内镜像", state="disabled",
                                     command=self._open_mirror)
        self.mirror_btn.pack(side="left")
        tk.Label(card, text="发布说明", bg=CARD, fg=TEXT, font=(FONT[0], 10, "bold")).pack(anchor="w", padx=22, pady=(18, 4))
        self.release_notes = tk.Text(card, height=12, bg="#f7f9fc", fg=TEXT, font=FONT_SMALL,
                                     relief="flat", wrap="word")
        self.release_notes.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        self.release_notes.configure(state="disabled")
        tk.Label(card, text="更新不会自动安装：只有你点击下载页/镜像后才会离开软件。",
                 bg=CARD, fg=MUTED, font=FONT_SMALL).pack(anchor="w", padx=22, pady=(0, 16))

    def _build_about(self) -> None:
        card = tk.Frame(self.about_page, bg=CARD)
        card.pack(fill="both", expand=True, padx=8, pady=8)
        text = (
            "ARacing  ·  赛车游戏视觉自动驾驶\n\n"
            f"版本：v{__version__}\n"
            "目标游戏：Forza Horizon 5（FH4/FH6 遥测格式兼容，未全部实机验证）\n"
            "玩法：实时路面识别 + 蓝色导航线跟随 + 预瞄转向 + 弯前制动 + 虚拟手柄/键盘输出\n\n"
            "热键\n"
            "F8  暂停 / 恢复\n"
            "F9  退出自动驾驶\n"
            "F10 显示 / 隐藏视觉调试窗口\n\n"
            "数据目录\n"
            f"配置：{self.config_path}\n"
            f"日志：{self.app_dir / 'logs'}\n"
            f"赛道：{self.app_dir / 'tracks'}\n\n"
            "免责声明\n"
            "仅供学习、研究与单人/离线游戏使用。自动驾驶可能导致碰撞或比赛失败；\n"
            "在线模式使用自动化可能违反游戏规则或触发反作弊，风险由使用者自行承担。\n"
            "本项目不提供任何反作弊绕过手段。"
        )
        tk.Label(card, text=text, bg=CARD, fg=TEXT, font=FONT, justify="left",
                 anchor="nw").pack(fill="both", expand=True, padx=24, pady=24)

    # ---------- logging / queues ----------

    def _log(self, text: str) -> None:
        self.log_view.configure(state="normal")
        self.log_view.insert("end", f"{text}\n")
        self.log_view.see("end")
        self.log_view.configure(state="disabled")

    def _drain_queues(self) -> None:
        try:
            while True:
                line = self.log_queue.get_nowait()
                self._log(line)
        except queue.Empty:
            pass
        try:
            while True:
                status = self.status_queue.get_nowait()
                self.last_status = status or {}
                self._apply_status(self.last_status)
        except queue.Empty:
            pass
        try:
            while True:
                kind, payload, extra = self.result_queue.get_nowait()
                if kind == "update":
                    self._on_update_result(payload, extra)
                elif kind == "update_error":
                    self._on_update_error(str(payload), extra)
                elif kind == "device_test":
                    ok = bool(extra)
                    (messagebox.showinfo if ok else messagebox.showerror)("虚拟手柄测试", str(payload))
                elif kind == "refreshed":
                    pass
        except queue.Empty:
            pass
        self.root.after(150, self._drain_queues)

    # ---------- status ----------

    def _apply_status(self, data: dict) -> None:
        if not data:
            self._set_running(False)
            self._show_telem_warning(False)
            self.header_status.configure(text="未运行", bg="#31465e")
            self.footer_left.configure(text="输入：--   状态：未运行")
            return
        self._set_running(True)
        paused = bool(data.get("paused"))
        self._paused = paused
        self.pause_btn.configure(text="恢复" if paused else "暂停")
        speed = float(data.get("speed_kmh", 0))
        target = float(data.get("target_speed_kmh", 0))
        self.card_speed.configure(text=f"{speed:.0f}")
        self.card_target.configure(text=f"{target:.0f}")
        self.card_fps.configure(text=f"{float(data.get('fps', 0)):.0f}")
        telemetry = bool(data.get("telemetry"))
        race = bool(data.get("race_on"))
        self.card_telemetry.configure(
            text="正常 / 比赛中" if telemetry and race else ("遥测正常 / 等待" if telemetry else "无遥测"),
            fg=OK if telemetry else WARN,
        )
        road = bool(data.get("road_valid"))
        confidence = float(data.get("road_confidence", 0))
        self.card_road.configure(text=("正常" if road else "丢失") + f" {confidence:.2f}")
        route_ok = bool(data.get("route_valid"))
        route_conf = float(data.get("route_confidence", 0))
        self.card_route.configure(
            text=("跟随 " if route_ok else "未识别 ") + f"{route_conf:.2f}"
        )
        self.card_minimap.configure(text="可用" if data.get("minimap_valid") else "未识别")
        if data.get("map_available"):
            self.card_map.configure(
                text=f"{float(data.get('map_progress_m', 0)):.0f}/"
                     f"{float(data.get('track_length_m', 0)):.0f} m"
            )
        else:
            self.card_map.configure(text="未启用")
        self._show_telem_warning(self._running and not telemetry and not bool(data.get("dry_run")))
        if paused:
            self.header_status.configure(text="已暂停", bg="#8a5a00")
        elif telemetry and race:
            self.header_status.configure(text="运行中", bg="#126b3d")
        elif telemetry:
            self.header_status.configure(text="等待比赛", bg="#31465e")
        else:
            self.header_status.configure(text="等待遥测", bg="#31465e")
        backend = str(data.get("input_backend", "unknown"))
        self.backend_label.configure(text=f"当前输入后端：{backend}")
        self.footer_left.configure(
            text=f"输入：{backend}   状态：{data.get('mode', '--')}   FPS：{float(data.get('fps', 0)):.1f}"
        )

    def _show_telem_warning(self, visible: bool) -> None:
        if visible == self._telem_warn_visible:
            return
        self._telem_warn_visible = visible
        if visible:
            self.telem_warn.pack(fill="x", padx=13, pady=(8, 0), before=self.log_view.master)
        else:
            self.telem_warn.pack_forget()

    def _set_running(self, running: bool) -> None:
        self._running = running
        self.start_btn.configure(state="disabled" if running else "normal")
        self.pause_btn.configure(state="normal" if running else "disabled")
        self.recal_btn.configure(state="normal" if running else "disabled")
        self.stop_btn.configure(state="normal" if running else "disabled")

    # ---------- process control ----------

    def _probe_status(self) -> bool:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{self.cfg.companion.port}/status", timeout=1.2
            ) as response:
                return response.status == 200
        except Exception:
            return False

    def _focus_game(self) -> None:
        """把游戏窗口切到前台，避免程序的窗口锁定一直等待。"""
        keyword = self.cfg.safety.focus_window.strip().lower()
        if not keyword or sys.platform != "win32":
            return
        user32 = ctypes.windll.user32
        found: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def callback(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if keyword in buf.value.lower():
                found.append(int(hwnd))
            return True

        try:
            user32.EnumWindows(callback, 0)
        except Exception as exc:
            self._log(f"查找游戏窗口失败：{exc}")
            return
        if not found:
            self._log(f"未找到标题包含“{self.cfg.safety.focus_window}”的窗口，请手动切到游戏。")
            return
        hwnd = found[0]
        try:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            self._log(f"已尝试把游戏窗口切到前台：{self.cfg.safety.focus_window}")
        except Exception as exc:
            self._log(f"切换游戏窗口失败：{exc}")

    def _start(self) -> None:
        if self.child is not None and self.child.poll() is None:
            return
        if not self.cfg.companion.enabled:
            messagebox.showerror("无法启动", "companion.enabled 为 false，GUI 无法读取状态。请先在 config.yaml 开启。")
            return
        if self._probe_status():
            messagebox.showwarning("已有实例", "检测到已运行的 ARacing 实例，请先退出旧实例，或在旧窗口操作。")
            return
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "run"]
        else:
            cmd = [sys.executable, "-m", "aracing", "run"]
        if self.dry_var.get():
            cmd.append("--dry-run")
        if self.debug_var.get():
            cmd.append("--debug")
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        creationflags = 0x08000000 if sys.platform == "win32" else 0
        try:
            self.child = subprocess.Popen(
                cmd,
                cwd=str(self.app_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                creationflags=creationflags,
            )
        except Exception as exc:
            messagebox.showerror("启动失败", str(exc))
            self.child = None
            return
        self._log("$ " + " ".join(cmd))
        self._set_running(True)
        self.header_status.configure(text="启动中", bg="#31465e")
        self._start_log_reader()
        self._start_poller()
        if not self.dry_var.get():
            self.root.after(600, self._focus_game)

    def _start_log_reader(self) -> None:
        child = self.child
        if child is None or child.stdout is None:
            return

        def reader() -> None:
            try:
                for line in child.stdout:
                    self.log_queue.put(line.rstrip())
            except Exception:
                pass

        threading.Thread(target=reader, daemon=True, name="gui-log-reader").start()

    def _start_poller(self) -> None:
        self.poller_stop.clear()

        def poll() -> None:
            while not self.poller_stop.is_set():
                data = None
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{self.cfg.companion.port}/status", timeout=1.0
                    ) as response:
                        data = json.loads(response.read().decode("utf-8", errors="replace"))
                except Exception:
                    data = None
                self.status_queue.put(data)
                self.poller_stop.wait(0.5)

        self.poller = threading.Thread(target=poll, daemon=True, name="gui-status-poller")
        self.poller.start()

    def _stop_poller(self) -> None:
        self.poller_stop.set()
        if self.poller is not None:
            self.poller.join(timeout=1.5)
            self.poller = None

    def _control(self, action: str) -> bool:
        try:
            request = urllib.request.Request(
                f"http://127.0.0.1:{self.cfg.companion.port}/control?action={action}",
                data=b"",
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=2.0) as response:
                return response.status == 200
        except Exception as exc:
            self._log(f"控制请求失败（{action}）：{exc}")
            return False

    def _toggle_pause(self) -> None:
        if not self._running:
            return
        action = "resume" if self._paused else "pause"
        if self._control(action):
            self._paused = action == "pause"
            self.pause_btn.configure(text="恢复" if self._paused else "暂停")

    def _recalibrate(self) -> None:
        if not self._running:
            return
        if self._control("recalibrate"):
            self._log("已请求重新采样路面颜色/导航线")

    def _stop(self) -> None:
        if self._running:
            self._control("quit")
            self._log("已发送退出指令")
        child = self.child
        if child is not None:
            deadline = time.time() + 5
            while time.time() < deadline and child.poll() is None:
                time.sleep(0.1)
            if child.poll() is None:
                child.terminate()
        self._stop_poller()
        self.child = None
        self._set_running(False)
        self.header_status.configure(text="未运行", bg="#31465e")
        self.footer_left.configure(text="输入：--   状态：未运行")

    def _poll_child(self) -> None:
        child = self.child
        if child is not None:
            code = child.poll()
            if code is not None:
                self._log(f"自动驾驶进程已退出，退出码 {code}")
                self.child = None
                self._stop_poller()
                self._set_running(False)
                self.header_status.configure(text="未运行", bg="#31465e")
        self.root.after(1000, self._poll_child)

    # ---------- update ----------

    def _check_updates(self, auto: bool) -> None:
        if self.update_thread is not None and self.update_thread.is_alive():
            return
        self.update_status_label.configure(text="正在检查更新 ...", fg=TEXT)
        self.download_btn.configure(state="disabled")
        self.mirror_btn.configure(state="disabled")

        def worker() -> None:
            try:
                info = check_for_update(__version__, timeout=5.0)
            except UpdateError as exc:
                self.result_queue.put(("update_error", str(exc), auto))
            except Exception as exc:
                self.result_queue.put(("update_error", str(exc), auto))
            else:
                self.result_queue.put(("update", info, auto))

        self.update_thread = threading.Thread(target=worker, daemon=True, name="gui-update-check")
        self.update_thread.start()
        self.update_btn.configure(state="disabled")
        self.root.after(12000, lambda: self.update_btn.configure(state="normal"))

    def _on_update_result(self, info: UpdateInfo | None, auto: bool) -> None:
        self.update_btn.configure(state="normal")
        self.update_info = info
        if info is None:
            self.update_status_label.configure(text=f"已是最新版本（v{__version__}）。", fg=OK)
            self._hide_banner()
            if not auto:
                messagebox.showinfo("检查更新", f"已是最新版本：v{__version__}")
            return
        notes = info.notes.strip() or "（该版本没有附发布说明）"
        self.update_status_label.configure(text=f"发现新版本：v{info.version}", fg=WARN)
        self.release_notes.configure(state="normal")
        self.release_notes.delete("1.0", "end")
        self.release_notes.insert("1.0", notes)
        self.release_notes.configure(state="disabled")
        self.download_btn.configure(state="normal" if info.release_url else "disabled")
        self.mirror_btn.configure(state="normal" if (info.mirror_url or info.release_url) else "disabled")
        if auto:
            skipped = str(self.settings.get("skipped_version", ""))
            if skipped != info.version:
                self.update_banner_label.configure(
                    text=f"发现新版本 v{info.version}，由你决定是否更新。"
                )
                self.update_banner.pack(fill="x", after=self.root.winfo_children()[0])
                self._log(f"发现新版本 v{info.version}，可在“更新”页查看。")
        else:
            self.notebook.select(self.update_page)

    def _on_update_error(self, message: str, auto: bool) -> None:
        self.update_btn.configure(state="normal")
        self.update_status_label.configure(
            text="检查更新失败：网络受限或 GitHub 不可达。可手动打开 Releases。", fg=WARN
        )
        if not auto:
            messagebox.showwarning("检查更新失败", message + "\n\n可手动打开 GitHub Releases 下载。")

    def _show_update_tab(self) -> None:
        self.notebook.select(self.update_page)

    def _hide_banner(self) -> None:
        self.update_banner.pack_forget()

    def _open_release(self) -> None:
        info = self.update_info
        url = info.release_url if info and info.release_url else f"https://github.com/Alinyu330/aracing/releases"
        webbrowser.open(url)

    def _open_mirror(self) -> None:
        info = self.update_info
        if info and info.mirror_url:
            webbrowser.open(info.mirror_url)
        elif info and info.download_url:
            webbrowser.open("https://gh-proxy.com/" + info.download_url)
        else:
            webbrowser.open("https://gh-proxy.com/https://github.com/Alinyu330/aracing/releases")

    # ---------- devices ----------

    def _refresh_devices(self) -> None:
        self.devices, self.device_warning = list_physical_devices()
        for item in self.device_tree.get_children():
            self.device_tree.delete(item)
        for device in self.devices:
            self.device_tree.insert(
                "", "end", iid=str(device.index),
                values=(device.index, device.name, "方向盘" if device.is_wheel else "手柄",
                        device.axes, device.buttons, device.hats),
            )
        if self.device_warning:
            self.device_warning_label.configure(text=self.device_warning)
        elif not self.devices:
            self.device_warning_label.configure(
                text="未检测到物理手柄/方向盘。键盘仍可正常使用；虚拟手柄输出由 ViGEmBus 提供。"
            )
        else:
            self.device_warning_label.configure(text="")
        self.pad_type_label.configure(
            text=f"虚拟手柄类型：{self.cfg.input.gamepad_type}   "
                 f"回退键盘：{'开' if self.cfg.input.fallback_to_keyboard else '关'}"
        )

    def _poll_axes(self) -> None:
        try:
            if self.devices and self.notebook.index("current") == 1:
                lines = []
                for device in self.devices[:4]:
                    axes = read_axes(device.index)
                    if axes:
                        values = " ".join(f"{value:+.2f}" for value in axes[:8])
                        lines.append(f"{device.name[:22]}: {values}")
                self.axes_label.configure(text="轴数据：" + ("  |  ".join(lines) if lines else "--"))
        except Exception:
            pass
        self.root.after(260, self._poll_axes)

    def _test_virtual_pad(self) -> None:
        if self._running:
            messagebox.showinfo("测试虚拟手柄", "自动驾驶运行时不能测试，避免出现第二个虚拟手柄。")
            return

        def worker() -> None:
            backend = None
            try:
                backend = create_input(
                    InputConfig(
                        backend="gamepad",
                        gamepad_type=self.cfg.input.gamepad_type,
                        fallback_to_keyboard=False,
                    )
                )
                for step in range(10):
                    value = -0.6 + 1.2 * step / 9.0
                    backend.apply(value, 0.35, 0.0)
                    time.sleep(0.08)
                self.result_queue.put(("device_test", "虚拟手柄创建成功，摇杆/油门已完成一次扫动。", True))
            except Exception as exc:
                self.result_queue.put(("device_test", str(exc), False))
            finally:
                if backend is not None:
                    try:
                        backend.neutral()
                        backend.close()
                    except Exception:
                        pass

        threading.Thread(target=worker, daemon=True, name="gui-pad-test").start()

    def _on_key(self, event: tk.Event) -> None:
        self.key_label.configure(text=f"{event.keysym}  (keysym={event.keysym}, keycode={event.keycode})")

    # ---------- misc ----------

    def _open_path(self, path: Path) -> None:
        try:
            os.startfile(str(path))
        except Exception as exc:
            messagebox.showerror("打开失败", str(exc))

    def _on_close(self) -> None:
        if self.child is not None and self.child.poll() is None:
            if not messagebox.askyesno("退出 ARacing", "自动驾驶仍在运行，是否停止并退出？"):
                return
            self._stop()
        self._stop_poller()
        self.root.destroy()


def main(config_path: str | Path | None = None, page: str = "dashboard") -> int:
    _hide_console()
    path = Path(config_path) if config_path else _default_config_path()
    if not path.exists():
        path = _default_config_path()
    try:
        cfg = Config.load(path)
    except ConfigError as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("配置错误", str(exc))
        root.destroy()
        return 2
    root = tk.Tk()
    RacingGui(root, path, cfg, initial_page=page)
    root.mainloop()
    return 0
