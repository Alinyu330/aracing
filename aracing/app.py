"""主运行循环：抓屏 -> 感知 -> 决策 -> 输入。"""

from __future__ import annotations

import ctypes
import logging
import time

import cv2

from . import __version__
from .capture import ScreenCapture
from .config import Config
from .control.driver import Driver
from .game_memory import GameMemoryReader
from .hotkeys import Hotkeys
from .input import InputBackend, create_input
from .input.mock import MockInput
from .overlay import render_debug
from .perception.road import RoadDetector
from .perception.route import MinimapDetector, RouteDetector
from .session import SessionLogger
from .status_server import ControlQueue, StatusServer, StatusState
from .telemetry import ForzaListener
from .track import TrackMap, TrackPlanner

log = logging.getLogger("aracing")

_WINDOW = "ARacing Debug"
_TELEMETRY_HINT = (
    "未收到 Forza 遥测。请在游戏内开启：设置 -> HUD 与游戏玩法 -> 数据输出(Data Out) -> 开启，"
    "IP 填 127.0.0.1，端口与 config.yaml 的 telemetry.port 一致。"
)


def _foreground_title() -> str:
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


class RacingApp:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.debug = cfg.debug
        self._window_created = False

    def run(self) -> int:
        cfg = self.cfg
        capture = ScreenCapture(cfg.capture)
        capture.open()
        detector = RoadDetector(cfg.perception)
        route_detector = RouteDetector(cfg.route) if cfg.route.enabled else None
        minimap_detector = (
            MinimapDetector(cfg.route) if cfg.route.enabled and cfg.route.minimap_enabled else None
        )
        hotkeys = Hotkeys(
            cfg.safety.pause_key, cfg.safety.quit_key, cfg.safety.debug_key
        )

        listener: ForzaListener | None = None
        memory_reader: GameMemoryReader | None = None
        inp: InputBackend | None = None
        logger: SessionLogger | None = None
        status_server: StatusServer | None = None
        control = ControlQueue()
        status_state = StatusState(__version__)
        try:
            planner: TrackPlanner | None = None
            if cfg.track.enabled:
                track = TrackMap.load(cfg.track.map)
                planner = TrackPlanner(track, cfg.track)
                status_state.update(
                    track_length_m=track.length_m,
                    track_closed=track.closed,
                    track_source=track.source,
                )
                log.info(
                    "赛道地图: %s | %.0f m | %d 点 | %s",
                    cfg.track.map,
                    track.length_m,
                    track.count,
                    "闭合" if track.closed else "开放",
                )
            driver = Driver(cfg.control, planner, cfg.route)

            if cfg.dry_run:
                inp = MockInput()
            else:
                inp = create_input(cfg.input)
            inp.neutral()
            status_state.update(input_backend=inp.name, dry_run=cfg.dry_run)

            if cfg.telemetry.enabled:
                listener = ForzaListener(cfg.telemetry.port, cfg.telemetry.timeout_s)
                listener.start()
            if cfg.memory.enabled:
                memory_reader = GameMemoryReader(cfg.memory)
                memory_reader.start()
                log.info(
                    "内存读取（实验性）：已开启，目标进程 %s；在线模式风险自负",
                    ", ".join(cfg.memory.process_names),
                )
            logger = SessionLogger(cfg.telemetry)

            if cfg.companion.enabled:
                try:
                    status_server = StatusServer(
                        cfg.companion.bind,
                        cfg.companion.port,
                        status_state.snapshot,
                        control=control.push,
                    )
                    status_server.start()
                    log.info(
                        "伴侣状态服务: http://<本机IP>:%d/status （只读状态，本机控制）",
                        status_server.port,
                    )
                except OSError as exc:
                    log.warning("伴侣状态服务启动失败: %s", exc)
                    status_server = None

            if self.debug:
                self._ensure_window()

            region = capture.region
            log.info("抓屏区域 %dx%d @ (%d,%d)", region["width"], region["height"], region["left"], region["top"])
            log.info("输入后端: %s", "mock(dry-run)" if cfg.dry_run else inp.name)
            if cfg.telemetry.enabled:
                log.info("遥测监听: UDP %d", cfg.telemetry.port)
            else:
                log.info("遥测已禁用，纵向控制将使用开环策略")
            if cfg.safety.focus_window:
                log.info("窗口锁定: 前台窗口标题需包含 %r", cfg.safety.focus_window)
            else:
                log.warning("未设置窗口锁定，输入会发送到当前前台窗口，请谨慎")
            log.info(
                "热键: %s 暂停 / %s 退出 / %s 调试覆盖层",
                cfg.safety.pause_key, cfg.safety.quit_key, cfg.safety.debug_key,
            )
            log.info("等待比赛开始（遥测 is_race_on 为 1 时自动接管）")
            if cfg.route.enabled:
                log.info(
                    "蓝色导航线跟随: 开（地面 + %s），融合权重 %.2f",
                    "小地图兜底" if cfg.route.minimap_enabled else "无小地图",
                    cfg.route.blend,
                )
            else:
                log.info("蓝色导航线跟随: 关（仅跟随可见路面）")

            return self._loop(
                capture,
                detector,
                route_detector,
                minimap_detector,
                driver,
                hotkeys,
                listener,
                inp,
                logger,
                status_state,
                control,
                memory_reader,
            )
        finally:
            if status_server is not None:
                status_server.stop()
            if inp is not None:
                try:
                    inp.close()
                except Exception:  # pragma: no cover
                    log.exception("关闭输入后端失败")
            if listener is not None:
                listener.stop()
            if memory_reader is not None:
                memory_reader.stop()
            if logger is not None:
                logger.close()
            capture.close()
            if self._window_created:
                try:
                    cv2.destroyWindow(_WINDOW)
                except cv2.error:
                    pass
                self._window_created = False

    def _loop(
        self,
        capture: ScreenCapture,
        detector: RoadDetector,
        route_detector: RouteDetector | None,
        minimap_detector: MinimapDetector | None,
        driver: Driver,
        hotkeys: Hotkeys,
        listener: ForzaListener | None,
        inp: InputBackend,
        logger: SessionLogger | None,
        status_state: StatusState,
        control: ControlQueue,
        memory_reader: GameMemoryReader | None = None,
    ) -> int:
        cfg = self.cfg
        running = True
        paused = False
        inputs_idle = True
        race_off = False
        failures = 0
        frames = 0
        offroad_frames = 0
        fps = 0.0
        active_time = 0.0
        distance_km = 0.0
        start = time.perf_counter()
        prev = start
        last_status = start
        last_hint = 0.0
        last_focus_log = 0.0

        while running:
            now = time.perf_counter()
            dt = min(max(now - prev, 1e-4), 0.2)
            prev = now

            events = ["toggle_pause" if event == "pause" else event for event in hotkeys.poll()]
            events.extend(control.drain())
            for event in events:
                if event == "quit":
                    running = False
                    break
                if event in ("toggle_pause", "pause", "resume"):
                    if event == "pause":
                        paused = True
                    elif event == "resume":
                        paused = False
                    else:
                        paused = not paused
                    if paused:
                        inp.neutral()
                        inputs_idle = True
                        log.info("已暂停，按 %s 恢复", cfg.safety.pause_key)
                    else:
                        log.info("已恢复自动驾驶")
                    status_state.update(paused=paused, mode="paused" if paused else "running")
                if event == "recalibrate":
                    detector.reset()
                    if route_detector is not None:
                        route_detector.reset()
                    if minimap_detector is not None:
                        minimap_detector.reset()
                    log.info("已重新采样路面颜色（蓝色导航线检测同步刷新）")
                    status_state.update(mode="recalibrating")
                if event == "debug":
                    self.debug = not self.debug
                    log.info("调试覆盖层: %s", "开" if self.debug else "关")
                    if self.debug:
                        self._ensure_window()
                    elif self._window_created:
                        try:
                            cv2.destroyWindow(_WINDOW)
                        except cv2.error:
                            pass
                        self._window_created = False
            if not running:
                break

            if paused:
                if not inputs_idle:
                    inp.neutral()
                    inputs_idle = True
                status_state.update(paused=True, mode="paused", speed_kmh=0.0, target_speed_kmh=0.0)
                time.sleep(0.05)
                continue

            if cfg.safety.focus_window and not cfg.dry_run:
                title = _foreground_title()
                if cfg.safety.focus_window not in title:
                    if not inputs_idle:
                        inp.neutral()
                        inputs_idle = True
                    status_state.update(focused=False, mode="waiting_focus")
                    if now - last_focus_log > 5.0:
                        log.info("等待游戏窗口获得焦点（当前: %r）", title or "<无标题>")
                        last_focus_log = now
                    time.sleep(0.1)
                    continue

            loop_start = time.perf_counter()
            telemetry = listener.get() if listener is not None else None
            memory_state = None
            if memory_reader is not None:
                if telemetry is not None:
                    memory_reader.update_reference(telemetry.speed_mps)
                memory_state = memory_reader.get()
                if memory_state.valid and telemetry is not None:
                    # 内存速度延迟更低；偏差过大时以遥测为准，避免候选误锁
                    if abs(memory_state.speed_mps - telemetry.speed_mps) < 2.0:
                        telemetry.speed_mps = memory_state.speed_mps
            if telemetry is not None and not telemetry.is_race_on:
                if not race_off:
                    race_off = True
                    detector.reset()
                    if route_detector is not None:
                        route_detector.reset()
                    driver.reset()
                    if not inputs_idle:
                        inp.neutral()
                        inputs_idle = True
                    log.info("遥测显示比赛未开始（is_race_on=0），等待中")
                status_state.update(
                    race_on=False,
                    telemetry=telemetry is not None,
                    speed_kmh=0.0,
                    target_speed_kmh=0.0,
                    mode="waiting_race",
                    map_available=False,
                )
                time.sleep(0.05)
                continue
            if race_off:
                race_off = False
                detector.reset()
                if route_detector is not None:
                    route_detector.reset()
                status_state.update(race_on=True)
                log.info("检测到比赛开始，重新采样路面颜色")

            try:
                raw = capture.grab_raw()
                frame = capture.process(raw)
            except Exception as exc:
                failures += 1
                inp.neutral()
                inputs_idle = True
                log.warning("抓屏失败 (%d/%d): %s", failures, cfg.safety.capture_retries, exc)
                if failures >= cfg.safety.capture_retries:
                    raise RuntimeError(f"连续抓屏失败: {exc}") from exc
                time.sleep(0.2)
                continue
            failures = 0

            road = detector.update(frame)
            route = route_detector.update(frame) if route_detector is not None else None
            minimap = None
            if minimap_detector is not None:
                try:
                    minimap_img = capture.crop(raw, cfg.route.minimap_crop, (320, 320))
                    minimap = minimap_detector.update(minimap_img)
                except Exception as exc:
                    log.debug("小地图裁剪失败: %s", exc)
                    minimap = None
            route_ok = (
                cfg.route.enabled
                and route is not None
                and route.valid
                and route.confidence >= cfg.route.min_confidence
            )
            minimap_ok = (
                cfg.route.enabled
                and cfg.route.minimap_enabled
                and minimap is not None
                and minimap.valid
                and minimap.confidence >= cfg.route.min_confidence
            )
            if cfg.route.enabled and cfg.route.require_route and not (route_ok or minimap_ok):
                # 没有导航线（通常是没有在地图上设置目的地）：保持空挡，不抢占驾驶
                if not inputs_idle:
                    inp.neutral()
                    inputs_idle = True
                    log.info("未检测到导航线，暂不接管；请在地图上设置目的地")
                status_state.update(
                    frame=frames,
                    fps=round(frames / max(active_time, 1e-6), 1),
                    paused=False,
                    focused=True,
                    race_on=(telemetry.is_race_on if telemetry is not None else False),
                    telemetry=telemetry is not None,
                    speed_kmh=telemetry.speed_kmh if telemetry is not None else 0.0,
                    target_speed_kmh=0.0,
                    steer=0.0,
                    throttle=0.0,
                    brake=0.0,
                    road_valid=road.valid,
                    road_confidence=road.confidence,
                    route_valid=False,
                    route_confidence=(route.confidence if route is not None else 0.0),
                    route_offset=(route.offset if route is not None else 0.0),
                    minimap_valid=minimap_ok,
                    mode="waiting_route",
                    map_available=False,
                    memory_valid=(memory_state.valid if memory_state is not None else False),
                    memory_speed_kmh=(
                        memory_state.speed_mps * 3.6 if memory_state is not None else 0.0
                    ),
                    memory_message=(memory_state.message if memory_state is not None else "未启用"),
                    accel_mps2=(telemetry.accel_mps2 if telemetry is not None else 0.0),
                    lateral_g=(telemetry.lateral_g if telemetry is not None else 0.0),
                    slip_angle_deg=(telemetry.slip_angle_deg if telemetry is not None else 0.0),
                )
                time.sleep(0.03)
                continue
            command = driver.update(road, telemetry, dt, route, minimap)
            inp.apply(command.steer, command.throttle, command.brake)
            inputs_idle = False

            frames += 1
            active_time += dt
            if not road.valid:
                offroad_frames += 1
            if telemetry is not None:
                distance_km += telemetry.speed_mps * dt / 1000.0

            fps = frames / max(active_time, 1e-6)
            status_state.update(
                frame=frames,
                fps=round(fps, 1),
                paused=False,
                focused=True,
                race_on=(telemetry.is_race_on if telemetry is not None else False),
                telemetry=telemetry is not None,
                speed_kmh=telemetry.speed_kmh if telemetry is not None else 0.0,
                target_speed_kmh=command.target_speed_kmh,
                steer=command.steer,
                throttle=command.throttle,
                brake=command.brake,
                road_valid=road.valid,
                road_confidence=road.confidence,
                route_valid=command.route_valid,
                route_confidence=command.route_confidence,
                route_offset=command.route_offset,
                route_pixels=route.pixels if route is not None else 0,
                minimap_valid=command.minimap_valid,
                reference_chroma=road.reference_chroma,
                mode=command.reason,
                map_available=command.map_available,
                map_limit_kmh=command.map_limit_kmh,
                map_progress_m=command.map_progress_m,
                memory_valid=(memory_state.valid if memory_state is not None else False),
                memory_speed_kmh=(memory_state.speed_mps * 3.6 if memory_state is not None else 0.0),
                memory_message=(memory_state.message if memory_state is not None else "未启用"),
                memory_candidates=(memory_state.candidates if memory_state is not None else 0),
                accel_mps2=(telemetry.accel_mps2 if telemetry is not None else 0.0),
                lateral_g=(telemetry.lateral_g if telemetry is not None else 0.0),
                slip_angle_deg=(telemetry.slip_angle_deg if telemetry is not None else 0.0),
            )

            if logger is not None:
                logger.log(telemetry, road, command, now, route, minimap)

            if listener is not None:
                elapsed = now - start
                if cfg.telemetry.required and listener.packets_received == 0 and elapsed > 5.0:
                    raise RuntimeError(_TELEMETRY_HINT + "（telemetry.required=true）")
                if listener.packets_received == 0:
                    if elapsed > 5.0 and now - last_hint > 15.0:
                        log.info(_TELEMETRY_HINT)
                        last_hint = now
                elif telemetry is None:
                    if now - last_hint > 15.0:
                        log.warning("遥测中断超过 %.1fs，纵向控制切回开环", cfg.telemetry.timeout_s)
                        last_hint = now

            if now - last_status >= 2.0:
                speed_text = f"{telemetry.speed_kmh:5.1f}" if telemetry is not None else "  -- "
                log.info(
                    "fps=%4.1f v=%s target=%5.1f steer=%+.2f thr=%.2f brk=%.2f conf=%.2f road=%s "
                    "route=%s/%.2f mode=%s",
                    fps,
                    speed_text,
                    command.target_speed_kmh,
                    command.steer,
                    command.throttle,
                    command.brake,
                    road.confidence,
                    "ok" if road.valid else road.reason,
                    "ok" if command.route_valid else "--",
                    command.route_confidence,
                    command.reason,
                )
                last_status = now

            if self.debug:
                try:
                    canvas = render_debug(frame, road, command, telemetry, fps, route=route, minimap=minimap)
                    canvas = cv2.resize(
                        canvas,
                        (canvas.shape[1] * 2, canvas.shape[0] * 2),
                        interpolation=cv2.INTER_LINEAR,
                    )
                    cv2.imshow(_WINDOW, canvas)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (27, ord("q"), ord("Q")):
                        running = False
                except cv2.error as exc:
                    log.warning("调试窗口不可用，已关闭覆盖层: %s", exc)
                    self.debug = False

            if cfg.safety.max_runtime_s > 0 and now - start >= cfg.safety.max_runtime_s:
                log.info("达到 max_runtime_s，自动停止")
                running = False

            budget = 1.0 / cfg.capture.target_fps
            used = time.perf_counter() - loop_start
            if used < budget:
                time.sleep(budget - used)

        log.info(
            "运行结束：帧数 %d，平均 %.1f fps，里程 %.2f km，无效路面帧 %d",
            frames, frames / max(active_time, 1e-6), distance_km, offroad_frames,
        )
        status_state.update(paused=True, mode="stopped", speed_kmh=0.0, target_speed_kmh=0.0)
        if logger is not None and logger.path is not None:
            log.info("遥测/视觉数据已保存: %s", logger.path)
        return 0

    def _ensure_window(self) -> None:
        if self._window_created:
            return
        cv2.namedWindow(_WINDOW, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(_WINDOW, 960, 540)
        self._window_created = True
