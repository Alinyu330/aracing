"""桌面悬浮窗：鼠标靠近展开，离开 3 秒后吸附到最近屏幕边缘。"""

from __future__ import annotations

import time
import tkinter as tk
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .gui import RacingGui

BG = "#0f1722"
PANEL = "#16212e"
TEXT = "#eaf2fb"
MUTED = "#8da2b8"
ACCENT = "#2f9bff"
OK = "#37d67a"
WARN = "#f5a623"
DANGER = "#e5533d"
FONT = ("Microsoft YaHei UI", 9)
FONT_NUM = ("Consolas", 28, "bold")

COLLAPSED_LONG = 116
COLLAPSED_SHORT = 14
PANEL_W = 268
PANEL_H = 178
HOVER_RANGE = 60
HIDE_DELAY = 3.0
EDGE_GAP = 4


class FloatingWindow:
    """无边框置顶小窗，收起时是边缘小条，靠近展开为监控面板。"""

    def __init__(self, app: "RacingGui") -> None:
        self.app = app
        self.root = app.root
        self.win = tk.Toplevel(self.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.title("ARacing 悬浮窗")
        self.win.configure(bg="#33475d")

        sw, sh = self._screen()
        self.edge = "right"
        self.anchor_x = sw - PANEL_W // 2 - EDGE_GAP
        self.anchor_y = sh // 2
        self.expanded = False
        self._left_at = time.time()
        self._last_refresh = 0.0
        self._dragging = False
        self._drag_offset = (0, 0)
        self._accent = MUTED
        self._running = False
        self._paused = False
        self._destroyed = False

        self._build()
        self._collapse()
        self._refresh(force=True)
        self.root.after(120, self._tick)

    # ---------- 尺寸与位置 ----------

    def _screen(self) -> tuple[int, int]:
        return self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    @staticmethod
    def _clamp(value: int, low: int, high: int) -> int:
        return max(low, min(high, value))

    def _update_edge(self) -> None:
        sw, sh = self._screen()
        candidates = (
            (abs(self.anchor_x), "left"),
            (abs(sw - self.anchor_x), "right"),
            (abs(self.anchor_y), "top"),
            (abs(sh - self.anchor_y), "bottom"),
        )
        self.edge = min(candidates)[1]

    def _panel_pos(self) -> tuple[int, int]:
        sw, sh = self._screen()
        if self.edge == "right":
            x = sw - PANEL_W - EDGE_GAP
            y = self._clamp(self.anchor_y - PANEL_H // 2, 0, sh - PANEL_H)
        elif self.edge == "left":
            x = EDGE_GAP
            y = self._clamp(self.anchor_y - PANEL_H // 2, 0, sh - PANEL_H)
        elif self.edge == "top":
            x = self._clamp(self.anchor_x - PANEL_W // 2, 0, sw - PANEL_W)
            y = EDGE_GAP
        else:
            x = self._clamp(self.anchor_x - PANEL_W // 2, 0, sw - PANEL_W)
            y = sh - PANEL_H - EDGE_GAP
        self.anchor_x = x + PANEL_W // 2
        self.anchor_y = y + PANEL_H // 2
        return x, y

    def _collapsed_size(self) -> tuple[int, int]:
        if self.edge in ("left", "right"):
            return COLLAPSED_SHORT, COLLAPSED_LONG
        return COLLAPSED_LONG, COLLAPSED_SHORT

    def _collapsed_pos(self, w: int, h: int) -> tuple[int, int]:
        sw, sh = self._screen()
        if self.edge == "right":
            return sw - w - EDGE_GAP, self._clamp(self.anchor_y - h // 2, 0, sh - h)
        if self.edge == "left":
            return EDGE_GAP, self._clamp(self.anchor_y - h // 2, 0, sh - h)
        if self.edge == "top":
            return self._clamp(self.anchor_x - w // 2, 0, sw - w), EDGE_GAP
        return self._clamp(self.anchor_x - w // 2, 0, sw - w), sh - h - EDGE_GAP

    # ---------- 界面 ----------

    def _build(self) -> None:
        self.outer = tk.Frame(self.win, bg=BG)
        self.outer.pack(fill="both", expand=True, padx=1, pady=1)

        self.collapsed_view = tk.Frame(self.outer, bg=BG, cursor="hand2")
        self.expanded_view = tk.Frame(self.outer, bg=BG)

        self.strip = tk.Canvas(self.collapsed_view, bg=BG, highlightthickness=0, cursor="hand2")
        self.strip.pack(fill="both", expand=True)
        self.strip.bind("<Enter>", lambda _event: self._expand())
        self.strip.bind("<ButtonPress-1>", self._drag_start)
        self.strip.bind("<B1-Motion>", self._drag_move)
        self.strip.bind("<ButtonRelease-1>", self._drag_end)

        head = tk.Frame(self.expanded_view, bg=BG)
        head.pack(fill="x", padx=12, pady=(10, 0))
        title = tk.Label(head, text="ARACING", bg=BG, fg=TEXT,
                         font=("Microsoft YaHei UI", 10, "bold"))
        title.pack(side="left")
        for widget in (head, title):
            widget.bind("<ButtonPress-1>", self._drag_start)
            widget.bind("<B1-Motion>", self._drag_move)
            widget.bind("<ButtonRelease-1>", self._drag_end)

        self.dot = tk.Canvas(head, width=8, height=8, bg=BG, highlightthickness=0)
        self.dot.pack(side="left", padx=(8, 0))
        self.dot_item = self.dot.create_oval(1, 1, 7, 7, fill=MUTED, outline="")
        self.state_label = tk.Label(head, text="未运行", bg=BG, fg=MUTED, font=FONT)
        self.state_label.pack(side="left", padx=(5, 0))

        self.pause_btn = tk.Button(
            head, text="暂停", command=self._toggle_pause,
            bg="#223246", fg=TEXT, activebackground="#2c4058", activeforeground=TEXT,
            relief="flat", bd=0, font=FONT, padx=8, pady=2, cursor="hand2",
        )
        self.pause_btn.pack(side="right")

        speed_row = tk.Frame(self.expanded_view, bg=BG)
        speed_row.pack(fill="x", padx=12, pady=(6, 0))
        self.speed_var = tk.StringVar(value="0")
        self.speed_label = tk.Label(speed_row, textvariable=self.speed_var, bg=BG, fg=TEXT,
                                    font=FONT_NUM)
        self.speed_label.pack(side="left")
        tk.Label(speed_row, text="km/h", bg=BG, fg=MUTED, font=FONT).pack(
            side="left", padx=(5, 0), pady=(14, 0))
        self.target_var = tk.StringVar(value="目标 --")
        tk.Label(speed_row, textvariable=self.target_var, bg=BG, fg=MUTED, font=FONT).pack(
            side="right", pady=(14, 0))

        metrics = tk.Frame(self.expanded_view, bg=BG)
        metrics.pack(fill="x", padx=12, pady=(4, 8))
        for index in range(3):
            metrics.columnconfigure(index, weight=1)
        self.metric_vars: dict[str, tuple[tk.StringVar, tk.Label]] = {}
        for index, (key, text) in enumerate(
            (("fps", "-- FPS"), ("route", "导航线 --"), ("telem", "遥测 --"))
        ):
            box = tk.Frame(metrics, bg=PANEL, padx=8, pady=5)
            box.grid(row=0, column=index, sticky="ew", padx=(0 if index == 0 else 5, 0))
            var = tk.StringVar(value=text)
            label = tk.Label(box, textvariable=var, bg=PANEL, fg=MUTED, font=FONT)
            label.pack(anchor="w")
            self.metric_vars[key] = (var, label)

        self.action_btn = tk.Button(
            self.expanded_view, text="开始自动驾驶", command=self._toggle_autopilot,
            bg=ACCENT, fg="#ffffff", activebackground="#1f86e6", activeforeground="#ffffff",
            relief="flat", bd=0, font=("Microsoft YaHei UI", 10, "bold"), cursor="hand2",
        )
        self.action_btn.pack(fill="x", padx=12, pady=(0, 10), ipady=6)

    def _draw_strip(self) -> None:
        self.strip.delete("all")
        w, h = self._collapsed_size()
        color = self._accent
        if self.edge in ("left", "right"):
            cx = w // 2
            for delta in (-10, 0, 10):
                self.strip.create_oval(cx - 2, h // 2 + delta - 2, cx + 2, h // 2 + delta + 2,
                                       fill=color, outline="")
        else:
            cy = h // 2
            for delta in (-10, 0, 10):
                self.strip.create_oval(w // 2 + delta - 2, cy - 2, w // 2 + delta + 2, cy + 2,
                                       fill=color, outline="")

    # ---------- 展开 / 收起 ----------

    def _expand(self) -> None:
        if self.expanded or self._dragging:
            return
        self.expanded = True
        self._update_edge()
        self.collapsed_view.pack_forget()
        self.expanded_view.pack(fill="both", expand=True)
        x, y = self._panel_pos()
        self.win.geometry(f"{PANEL_W}x{PANEL_H}+{x}+{y}")
        self.win.lift()
        self.win.attributes("-topmost", True)
        self._left_at = time.time()
        self._refresh(force=True)

    def _collapse(self) -> None:
        self.expanded = False
        self._update_edge()
        self.expanded_view.pack_forget()
        self.collapsed_view.pack(fill="both", expand=True)
        w, h = self._collapsed_size()
        self.win.geometry(f"{w}x{h}+{self._collapsed_pos(w, h)[0]}+{self._collapsed_pos(w, h)[1]}")
        self.win.lift()
        self.win.attributes("-topmost", True)
        self._draw_strip()

    def _auto(self) -> None:
        if self._dragging:
            return
        px, py = self.root.winfo_pointerxy()
        x, y = self.win.winfo_x(), self.win.winfo_y()
        w, h = self.win.winfo_width(), self.win.winfo_height()
        inside = x - 8 <= px <= x + w + 8 and y - 8 <= py <= y + h + 8
        near = (x - HOVER_RANGE <= px <= x + w + HOVER_RANGE
                and y - HOVER_RANGE <= py <= y + h + HOVER_RANGE)
        if not self.expanded:
            if near:
                self._expand()
        elif inside:
            self._left_at = time.time()
        elif time.time() - self._left_at >= HIDE_DELAY:
            self._collapse()

    # ---------- 拖动与吸附 ----------

    def _drag_start(self, event: tk.Event) -> None:
        self._dragging = True
        self._drag_offset = (event.x_root - self.win.winfo_x(), event.y_root - self.win.winfo_y())

    def _drag_move(self, event: tk.Event) -> None:
        if not self._dragging:
            return
        x = event.x_root - self._drag_offset[0]
        y = event.y_root - self._drag_offset[1]
        self.win.geometry(f"+{x}+{y}")
        self.anchor_x = x + self.win.winfo_width() // 2
        self.anchor_y = y + self.win.winfo_height() // 2

    def _drag_end(self, _event: tk.Event) -> None:
        if not self._dragging:
            return
        self._dragging = False
        self._collapse()

    # ---------- 状态 ----------

    def _tick(self) -> None:
        if self._destroyed:
            return
        try:
            self._auto()
            now = time.time()
            if now - self._last_refresh >= 0.25:
                self._last_refresh = now
                self._refresh()
        finally:
            if not self._destroyed:
                self.root.after(120, self._tick)

    def _refresh(self, force: bool = False) -> None:
        data = getattr(self.app, "last_status", {}) or {}
        running = bool(getattr(self.app, "_running", False))
        paused = bool(data.get("paused")) if running else False
        speed = float(data.get("speed_kmh", 0) or 0)
        target = float(data.get("target_speed_kmh", 0) or 0)
        fps = float(data.get("fps", 0) or 0)
        route_ok = bool(data.get("route_valid"))
        telem = bool(data.get("telemetry"))
        race = bool(data.get("race_on"))

        if not running:
            state, color = "未运行", ACCENT
        elif paused:
            state, color = "已暂停", WARN
        elif telem and race:
            state, color = "运行中", OK
        elif telem:
            state, color = "等待比赛", ACCENT
        else:
            state, color = "等待遥测", WARN

        changed = (running, paused, color) != (self._running, self._paused, self._accent)
        self._running, self._paused, self._accent = running, paused, color
        if not self.expanded:
            if changed or force:
                self._draw_strip()
            return

        self.speed_var.set(f"{speed:.0f}")
        self.speed_label.configure(fg=color if running else TEXT)
        self.target_var.set(f"目标 {target:.0f} km/h" if running else "目标 --")
        self.dot.itemconfigure(self.dot_item, fill=color)
        self.state_label.configure(text=state, fg=color)
        self.pause_btn.configure(text="恢复" if paused else "暂停",
                                 state="normal" if running else "disabled")

        fps_var, fps_label = self.metric_vars["fps"]
        fps_var.set(f"{fps:.0f} FPS")
        fps_label.configure(fg=OK if fps >= 45 else (WARN if fps > 0 else MUTED))

        route_var, route_label = self.metric_vars["route"]
        route_var.set(("导航线 " + ("跟随" if route_ok else "未识别")) if running else "导航线 --")
        route_label.configure(fg=OK if route_ok else MUTED)

        telem_var, telem_label = self.metric_vars["telem"]
        telem_var.set(("遥测 正常" if telem else "遥测 无信号") if running else "遥测 --")
        telem_label.configure(fg=OK if telem else (WARN if running else MUTED))

        self.action_btn.configure(
            text="停止自动驾驶" if running else "开始自动驾驶",
            bg=DANGER if running else ACCENT,
            activebackground="#c7432f" if running else "#1f86e6",
        )

    # ---------- 操作 ----------

    def _toggle_autopilot(self) -> None:
        if self._running:
            self.app._stop()
        else:
            self.app._start()
        self._last_refresh = 0.0
        self._refresh(force=True)

    def _toggle_pause(self) -> None:
        self.app._toggle_pause()
        self._refresh(force=True)

    # ---------- 生命周期 ----------

    def show(self) -> None:
        self.win.deiconify()
        self.win.attributes("-topmost", True)
        self._collapse()
        self._refresh(force=True)

    def destroy(self) -> None:
        self._destroyed = True
        try:
            self.win.destroy()
        except tk.TclError:
            pass
