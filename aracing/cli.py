"""命令行入口：run / calibrate / devices / telemetry / simulate。"""

from __future__ import annotations

import argparse
import logging
import sys
import time
import webbrowser
from pathlib import Path

import cv2

from . import __version__
from .app import RacingApp
from .capture import ScreenCapture
from .config import Config, ConfigError, InputConfig
from .devices import list_physical_devices
from . import history as history_mod
from .input import create_input
from .perception.road import REFERENCE_PATCHES
from .settings_store import (
    app_config_path,
    default_config_path,
    load_effective_config,
    prepare_config,
)
from .sim import run_simulation
from .telemetry import ForzaListener
from .track import BuildParams, TrackMap, build_track_from_csv, render_track_png
from .updater import UpdateError, check_for_update

log = logging.getLogger("aracing")

_TELEMETRY_HINT = (
    "未收到数据。请确认游戏内已开启：设置 -> HUD 与游戏玩法 -> 数据输出(Data Out)，"
    "IP=127.0.0.1，端口与配置一致（默认 5300），且已进入比赛/自由驾驶。"
)


def _resolve_config_path(path: str) -> Path:
    p = Path(path)
    if p.exists():
        return p
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        for candidate in (exe_dir / p, exe_dir / "_internal" / p):
            if candidate.exists():
                return candidate
    return p


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def _load_config(path: str) -> Config:
    app_dir = _app_dir()
    resolved = _resolve_config_path(path)
    try:
        prepare_config(app_dir)
        if resolved.resolve() == app_config_path(app_dir).resolve() or not resolved.exists():
            cfg, _, _ = load_effective_config(app_dir)
            return cfg
        # 自定义路径作为用户覆盖层，仍然叠加当前版本基线
        return Config.load_effective(default_config_path(app_dir), resolved)
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


def _cmd_run(args: argparse.Namespace) -> int:
    cfg = _load_config(args.config)
    if args.debug:
        cfg.debug = True
    if args.dry_run:
        cfg.dry_run = True
    if args.backend:
        cfg.input.backend = args.backend
    if args.port is not None:
        cfg.telemetry.port = args.port
    if args.no_telemetry:
        cfg.telemetry.enabled = False
    if args.no_log:
        cfg.telemetry.log_enabled = False
    if args.duration is not None:
        cfg.safety.max_runtime_s = args.duration

    try:
        return RacingApp(cfg).run()
    except RuntimeError as exc:
        log.error("%s", exc)
        return 1
    except KeyboardInterrupt:
        print("已手动中断")
        return 130


def _cmd_calibrate(args: argparse.Namespace) -> int:
    cfg = _load_config(args.config)
    capture = ScreenCapture(cfg.capture)
    capture.open()
    try:
        full = capture.grab_monitor()
        monitor = capture.monitor
        region = capture.region
        height, width = full.shape[:2]
        canvas = full.copy()

        for x in range(0, width, 100):
            cv2.line(canvas, (x, 0), (x, height - 1), (70, 70, 70), 1)
            if x % 200 == 0:
                cv2.putText(canvas, str(x), (x + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 255), 1)
        for y in range(0, height, 100):
            cv2.line(canvas, (0, y), (width - 1, y), (70, 70, 70), 1)
            if y % 200 == 0:
                cv2.putText(canvas, str(y), (2, y + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 255), 1)

        rx = region["left"] - monitor["left"]
        ry = region["top"] - monitor["top"]
        cv2.rectangle(
            canvas, (rx, ry), (rx + region["width"] - 1, ry + region["height"] - 1), (0, 0, 255), 2
        )
        for index, (xr, yr, wr, hr) in enumerate(REFERENCE_PATCHES, start=1):
            x0 = rx + int(xr * region["width"])
            y0 = ry + int(yr * region["height"])
            x1 = x0 + int(wr * region["width"])
            y1 = y0 + int(hr * region["height"])
            cv2.rectangle(canvas, (x0, y0), (x1, y1), (0, 255, 0), 2)
            cv2.putText(canvas, f"REF{index}", (x0 + 2, y0 + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1)

        output = Path(args.output)
        if output.parent and str(output.parent) not in ("", "."):
            output.parent.mkdir(parents=True, exist_ok=True)
        ok = cv2.imwrite(str(output), canvas)
        if not ok:
            print(f"保存标定图失败: {output}", file=sys.stderr)
            return 1

        frame = capture.grab()
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        print(f"显示器 {width}x{height} @ ({monitor['left']},{monitor['top']})")
        print(f"抓屏后端 {capture.backend}")
        print(
            f"抓屏区域 left={region['left']} top={region['top']} "
            f"width={region['width']} height={region['height']}"
        )
        print(f"处理分辨率 {cfg.capture.process_width}x{cfg.capture.process_height}")
        fh, fw = frame.shape[:2]
        for index, (xr, yr, wr, hr) in enumerate(REFERENCE_PATCHES, start=1):
            x0, x1 = int(xr * fw), int((xr + wr) * fw)
            y0, y1 = int(yr * fh), int((yr + hr) * fh)
            patch = lab[y0:y1, x0:x1].reshape(-1, 3)
            if patch.size == 0:
                continue
            median = patch.mean(axis=0)
            chroma = float(((median[1] - 128) ** 2 + (median[2] - 128) ** 2) ** 0.5)
            print(
                f"参考块{index} Lab=({median[0]:.0f}, {median[1]:.0f}, {median[2]:.0f}) 色度={chroma:.1f}"
            )
        print(f"标定图已保存: {output.resolve()}")
        print("提示：若路面识别不稳定，可把较合理的参考块 Lab 填入 perception.road_lab，或调整 color_tolerance。")
        return 0
    finally:
        capture.close()


def _cmd_devices(args: argparse.Namespace) -> int:
    cfg = _load_config(args.config)

    print("== 抓屏性能 ==")
    capture = ScreenCapture(cfg.capture)
    capture.open()
    try:
        region = capture.region
        frames = 40
        start = time.perf_counter()
        frame = None
        for _ in range(frames):
            frame = capture.grab()
        elapsed = max(time.perf_counter() - start, 1e-6)
        print(
            f"后端 {capture.backend}，区域 {region['width']}x{region['height']}，处理 "
            f"{cfg.capture.process_width}x{cfg.capture.process_height}，{frames / elapsed:.1f} fps"
        )
        if capture.backend == "bettercam":
            print("提示：静态桌面下 DXGI 会复用最后一帧，此帧率仅用于确认链路可用，实际以游戏中为准。")
        if frame is not None and float(frame.mean()) < 5.0:
            print("警告：抓到的画面接近全黑。若游戏是独占全屏，请改为无边框窗口模式。")
    finally:
        capture.close()

    print("== 虚拟手柄 ==")
    try:
        pad = create_input(
            InputConfig(
                backend="gamepad",
                gamepad_type=cfg.input.gamepad_type,
                fallback_to_keyboard=False,
            )
        )
        try:
            for step in range(8):
                value = -0.6 + 1.2 * step / 7.0
                pad.apply(value, 0.4, 0.0)
                time.sleep(0.08)
        finally:
            pad.neutral()
            pad.close()
        print(f"虚拟手柄可用（{cfg.input.gamepad_type}）：系统中应能看到对应控制器，摇杆/油门有动作。")
    except RuntimeError as exc:
        print(str(exc))

    print("== 物理手柄 / 方向盘 ==")
    physical, warning = list_physical_devices()
    if warning:
        print(warning)
    if physical:
        for device in physical:
            kind = "方向盘" if device.is_wheel else "手柄"
            print(
                f"  #{device.index} {device.name} [{kind}] "
                f"轴={device.axes} 键={device.buttons} 帽={device.hats}"
            )
    else:
        print("未检测到物理手柄/方向盘（SDL）。键盘仍可用，虚拟手柄输出不受影响。")

    print("== 键盘 ==")
    print(f"映射: {cfg.input.keys}（扫描码注入，只能输出开关量）")

    print("== 遥测 ==")
    listener = ForzaListener(cfg.telemetry.port, cfg.telemetry.timeout_s)
    try:
        listener.start()
    except RuntimeError as exc:
        print(str(exc))
        return 1
    try:
        time.sleep(3.0)
        count = listener.packets_received
        lengths = listener.packet_lengths
        print(f"3 秒内收到 {count} 包，格式长度: {lengths if lengths else '无'}")
        telemetry = listener.get()
        if telemetry is None:
            print(_TELEMETRY_HINT)
        else:
            print(
                f"最新: {telemetry.speed_kmh:.0f} km/h，位置 "
                f"({telemetry.position_x:.1f}, {telemetry.position_z:.1f})，"
                f"圈 {telemetry.lap_number}，档位 {telemetry.gear}"
            )
    finally:
        listener.stop()
    return 0


def _cmd_telemetry(args: argparse.Namespace) -> int:
    cfg = _load_config(args.config)
    listener = ForzaListener(cfg.telemetry.port, cfg.telemetry.timeout_s)
    try:
        listener.start()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"监听 UDP {cfg.telemetry.port}，持续 {args.seconds:.0f} 秒 ...")
    try:
        time.sleep(args.seconds)
        count = listener.packets_received
        print(f"收到 {count} 包，长度分布: {listener.packet_lengths}")
        packet = listener.get()
        if packet is None:
            print(_TELEMETRY_HINT)
            return 1
        print(
            f"速度 {packet.speed_kmh:.1f} km/h | 位置 ({packet.position_x:.1f}, "
            f"{packet.position_y:.1f}, {packet.position_z:.1f}) | yaw {packet.yaw:.3f} | "
            f"档位 {packet.gear} | 圈 {packet.lap_number} | 名次 {packet.race_position} | "
            f"格式 {packet.layout}/{packet.raw_length}B"
        )
        return 0
    finally:
        listener.stop()


def _cmd_simulate(args: argparse.Namespace) -> int:
    return 0 if run_simulation(verbose=True) else 1


def _cmd_gui(args: argparse.Namespace) -> int:
    from .gui import main as gui_main

    return gui_main(args.config, args.page)


def _cmd_update(args: argparse.Namespace) -> int:
    try:
        info = check_for_update(__version__, timeout=6.0)
    except UpdateError as exc:
        print(f"检查更新失败: {exc}")
        print("可手动打开 https://github.com/Alinyu330/aracing/releases")
        return 1
    if info is None:
        print(f"已是最新版本：v{__version__}")
        return 0
    print(f"发现新版本：v{info.version}")
    print(f"发布页：{info.release_url}")
    if info.mirror_url:
        print(f"国内镜像：{info.mirror_url}")
    if args.open:
        webbrowser.open(info.release_url)
    return 0


def _cmd_track_build(args: argparse.Namespace) -> int:
    params = BuildParams(
        spacing_m=args.spacing,
        smooth_m=args.smooth,
        max_lateral_g=args.max_lateral_g,
        accel_mps2=args.accel,
        brake_mps2=args.brake,
        max_speed_kmh=args.max_speed,
        min_speed_kmh=args.min_speed,
    )
    log_path = Path(args.log)
    try:
        track, stats = build_track_from_csv(log_path, params)
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"建图失败: {exc}", file=sys.stderr)
        return 1

    output = Path(args.output) if args.output else Path("tracks") / f"{log_path.stem}.json"
    try:
        track.save(output)
    except OSError as exc:
        print(f"保存地图失败: {exc}", file=sys.stderr)
        return 1

    print(f"地图已保存: {output.resolve()}")
    print(
        f"长度 {stats['length_m']:.0f} m | {'闭合' if stats['closed'] else '开放'} | "
        f"参考点 {stats['points']} | 间距 {stats['spacing_m']:.2f} m | "
        f"速度 {stats['min_speed_kmh']:.0f}-{stats['max_speed_kmh']:.0f} km/h"
    )
    print(
        f"使用遥测点 {stats['raw_rows']}，切分 {stats['segments']} 段，"
        f"选用最长段 {stats['segment_length_m']:.0f} m"
    )
    if not args.no_plot:
        plot = Path(args.plot) if args.plot else output.with_suffix(".png")
        try:
            render_track_png(track, plot)
            print(f"赛道图已保存: {plot.resolve()}")
        except (OSError, ValueError) as exc:
            print(f"赛道图保存失败: {exc}", file=sys.stderr)
    print("接入方式：config.yaml 中设置 track.enabled=true，track.map 指向该 JSON。")
    return 0


def _cmd_track_info(args: argparse.Namespace) -> int:
    try:
        track = TrackMap.load(args.map)
    except (OSError, ValueError) as exc:
        print(f"读取地图失败: {exc}", file=sys.stderr)
        return 1
    print(f"地图: {Path(args.map).resolve()}")
    print(
        f"长度 {track.length_m:.1f} m | {'闭合' if track.closed else '开放'} | "
        f"参考点 {track.count} | 间距 {track.spacing_m:.2f} m"
    )
    print(
        f"速度范围 {float(track.speed_kmh.min()):.0f}-{float(track.speed_kmh.max()):.0f} km/h | "
        f"曲率范围 {float(track.curvature.min()):+.3f}~{float(track.curvature.max()):+.3f} 1/m"
    )
    print(f"来源 {track.source or '未知'} | 生成时间 {track.created_at or '未知'}")
    return 0


def _cmd_history(args: argparse.Namespace) -> int:
    app_dir = _app_dir()
    try:
        versions = history_mod.load_versions(app_dir)
    except history_mod.HistoryError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    def find(text: str) -> history_mod.HistoryVersion:
        normalized = text.strip().lstrip("v")
        for item in versions:
            if item.version == normalized:
                return item
        raise SystemExit(f"未找到版本 v{normalized}，可用: {', '.join(v.version for v in versions)}")

    command = args.history_command
    if command == "list":
        print(f"{'版本':<8} {'日期':<12} {'状态':<8} 说明")
        for item in versions:
            installed = history_mod.installed_exe(item.version)
            status = "已安装" if installed else "--"
            print(f"v{item.version:<7} {item.published_at:<12} {status:<8} {item.summary}")
        print(f"\n历史版本目录: {history_mod.VERSIONS_DIR}")
        return 0

    if command == "download":
        targets = versions if args.all else [find(args.version)]
        for item in targets:
            print(f"下载 v{item.version} ...")
            try:
                path = history_mod.download_version(item, _history_progress)
            except history_mod.HistoryError as exc:
                print(f"\n下载失败: {exc}", file=sys.stderr)
                return 1
            print(f"\n已保存: {path}")
        return 0

    if command == "install":
        item = find(args.version)
        print(f"安装 v{item.version}（旁路）...")
        try:
            exe = history_mod.install_version(
                item, app_dir, overwrite=args.force, progress=_history_progress
            )
        except history_mod.HistoryError as exc:
            print(f"\n安装失败: {exc}", file=sys.stderr)
            return 1
        print(f"\n已安装: {exe}")
        if args.launch:
            history_mod.launch_version(exe, item)
            print("已启动。")
        return 0

    if command == "launch":
        item = find(args.version)
        exe = history_mod.installed_exe(item.version)
        if exe is None:
            print(f"v{item.version} 尚未安装，请先执行 history install {item.version}", file=sys.stderr)
            return 1
        history_mod.launch_version(exe, item)
        print(f"已启动 v{item.version}: {exe}")
        return 0

    if command == "remove":
        item = find(args.version)
        if history_mod.remove_version(item.version):
            print(f"已删除 v{item.version}")
            return 0
        print(f"v{item.version} 未安装", file=sys.stderr)
        return 1

    print("未知 history 子命令", file=sys.stderr)
    return 2


def _history_progress(phase: str, done: int, total: int) -> None:
    if total > 0:
        percent = min(100, int(done * 100 / total))
        print(f"\r{phase} {percent:3d}%", end="", flush=True)
    else:
        print(f"\r{phase}", end="", flush=True)


def _add_config_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", default="config.yaml", help="配置文件路径（默认 config.yaml）")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aracing",
        description="赛车游戏视觉自动驾驶：抓屏感知 -> 赛道状态 -> 车辆控制",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="运行自动驾驶")
    _add_config_arg(run)
    run.add_argument("--debug", action="store_true", help="显示调试覆盖层")
    run.add_argument("--dry-run", action="store_true", help="只计算，不发送真实输入")
    run.add_argument("--duration", type=float, default=None, help="最长运行秒数，0 表示不限")
    run.add_argument("--backend", choices=["gamepad", "keyboard", "mock"], default=None)
    run.add_argument("--port", type=int, default=None, help="覆盖遥测 UDP 端口")
    run.add_argument("--no-telemetry", action="store_true", help="禁用遥测，纵向控制改为开环")
    run.add_argument("--no-log", action="store_true", help="不写 CSV 日志")
    run.set_defaults(func=_cmd_run)

    calibrate = sub.add_parser("calibrate", help="保存带网格和抓屏区域的标定图")
    _add_config_arg(calibrate)
    calibrate.add_argument("--output", default="calibration.png")
    calibrate.set_defaults(func=_cmd_calibrate)

    devices = sub.add_parser("devices", help="检查抓屏、虚拟手柄、键盘与遥测")
    _add_config_arg(devices)
    devices.set_defaults(func=_cmd_devices)

    telemetry = sub.add_parser("telemetry", help="仅监听并打印遥测")
    _add_config_arg(telemetry)
    telemetry.add_argument("--seconds", type=float, default=5.0)
    telemetry.set_defaults(func=_cmd_telemetry)

    simulate = sub.add_parser("simulate", help="运行合成路况自检")
    simulate.set_defaults(func=_cmd_simulate)

    gui = sub.add_parser("gui", help="打开可视化控制台")
    _add_config_arg(gui)
    gui.add_argument("--page", choices=["dashboard", "devices", "settings", "update", "about"], default="dashboard")
    gui.set_defaults(func=_cmd_gui)

    update = sub.add_parser("update", help="检查 GitHub 新版本")
    update.add_argument("--open", action="store_true", help="发现新版本时打开下载页")
    update.set_defaults(func=_cmd_update)

    track = sub.add_parser("track", help="赛道地图构建与查看")
    track_sub = track.add_subparsers(dest="track_command", required=True)

    build = track_sub.add_parser("build", help="从遥测 CSV 构建赛道地图")
    build.add_argument("--log", required=True, help="logs/session_*.csv")
    build.add_argument("--output", default=None, help="输出 JSON 路径")
    build.add_argument("--plot", default=None, help="输出 PNG 路径")
    build.add_argument("--no-plot", action="store_true", help="不生成赛道图")
    build.add_argument("--spacing", type=float, default=2.0, help="重采样间距（米）")
    build.add_argument("--smooth", type=float, default=6.0, help="平滑窗口（米）")
    build.add_argument("--max-lateral-g", type=float, default=1.3, help="横向抓地力上限（g）")
    build.add_argument("--accel", type=float, default=7.0, help="纵向加速度（m/s^2）")
    build.add_argument("--brake", type=float, default=12.0, help="制动减速度（m/s^2）")
    build.add_argument("--max-speed", type=float, default=200.0, help="速度剖面上限（km/h）")
    build.add_argument("--min-speed", type=float, default=30.0, help="速度剖面下限（km/h）")
    build.set_defaults(func=_cmd_track_build)

    info = track_sub.add_parser("info", help="查看赛道地图信息")
    info.add_argument("--map", required=True)
    info.set_defaults(func=_cmd_track_info)

    history = sub.add_parser("history", help="历史版本列表、下载、旁路安装与启动")
    history_sub = history.add_subparsers(dest="history_command", required=True)

    history_list = history_sub.add_parser("list", help="列出历史版本")
    history_list.set_defaults(func=_cmd_history)

    history_download = history_sub.add_parser("download", help="下载历史安装包到用户目录")
    history_download.add_argument("version", nargs="?", default="", help="版本号，例如 0.3.0")
    history_download.add_argument("--all", action="store_true", help="下载全部历史版本")
    history_download.set_defaults(func=_cmd_history)

    history_install = history_sub.add_parser("install", help="旁路安装历史版本")
    history_install.add_argument("version", help="版本号，例如 0.3.0")
    history_install.add_argument("--force", action="store_true", help="覆盖已有安装")
    history_install.add_argument("--launch", action="store_true", help="安装后立即启动")
    history_install.set_defaults(func=_cmd_history)

    history_launch = history_sub.add_parser("launch", help="启动已安装的历史版本")
    history_launch.add_argument("version", help="版本号，例如 0.3.0")
    history_launch.set_defaults(func=_cmd_history)

    history_remove = history_sub.add_parser("remove", help="删除已安装的历史版本")
    history_remove.add_argument("version", help="版本号，例如 0.3.0")
    history_remove.set_defaults(func=_cmd_history)

    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
