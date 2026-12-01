"""Decoupled 3-thread Canon EOS capture pipeline, async optical flow, and 60 FPS virtual webcam.

Threads:
1. EOS-Capture:  Polls Canon USB Live View (0x9153) at max USB 2.0 speed (~22-25 real FPS).
2. EOS-Flow:     Precomputes DIS Optical Flow asynchronously (~2ms CPU) on each new USB frame.
3. EOS-Output60: Dedicated 60.0 Hz pacer sending smooth 60 FPS frames to OBS Virtual Camera
                 (never stalled by USB I/O or optical flow computation).
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np
import pyvirtualcam

from .canon_eos import CameraPropsState, CanonEOSCamera
from .interpolator import FrameInterpolator, InterpMode
from .ptp_transport import PTPError, WinUSBDriverError

logger = logging.getLogger(__name__)


@dataclass
class PipelineSettings:
    """Live-editable pipeline settings."""

    width: int = 1280
    height: int = 720
    target_fps: int = 60
    mode: InterpMode = "optical_flow"
    mirror: bool = True
    crop_16_9: bool = True
    zoom: float = 1.0
    brightness: int = 0  # -40 .. +40
    contrast: float = 1.0  # 0.7 .. 1.4
    keep_lcd_on: bool = False
    auto_reconnect: bool = True
    demo_mode: bool = False


@dataclass
class TelemetrySnapshot:
    """Real-time metrics displayed in the UI."""

    connected: bool = False
    camera_model: str = "Not connected"
    usb_fps: float = 0.0
    output_fps: float = 0.0
    vcam_active: bool = False
    vcam_device: str = "Inactive"
    mode: InterpMode = "optical_flow"
    status_text: str = "Waiting for camera..."
    driver_hint: bool = False
    ai_status: str = ""
    camera_props: Optional[CameraPropsState] = None


class CapturePipeline:
    """Coordinates USB Live View capture, async optical flow, and 60 FPS virtual camera output."""

    def __init__(
        self,
        settings: Optional[PipelineSettings] = None,
        model_path: Optional[Path] = None,
        on_preview_frame: Optional[Callable[[np.ndarray], None]] = None,
        on_telemetry: Optional[Callable[[TelemetrySnapshot], None]] = None,
    ) -> None:
        self.settings = settings or PipelineSettings()
        self._camera = CanonEOSCamera()
        self._interpolator = FrameInterpolator(mode=self.settings.mode, model_path=model_path)
        self._on_preview_frame = on_preview_frame
        self._on_telemetry = on_telemetry

        self._running = threading.Event()
        self._vcam_desired = threading.Event()
        self._flow_wakeup = threading.Event()

        self._capture_thread: Optional[threading.Thread] = None
        self._flow_thread: Optional[threading.Thread] = None
        self._output_thread: Optional[threading.Thread] = None

        # Shared frame pair protected by a lightweight lock
        self._frame_lock = threading.Lock()
        self._prev_frame: Optional[np.ndarray] = None
        self._curr_frame: Optional[np.ndarray] = None
        self._prev_ts: float = 0.0
        self._curr_ts: float = 0.0
        self._pair_id: int = 0
        self._avg_usb_interval: float = 1.0 / 23.0

        # Telemetry state
        self._usb_times: deque[float] = deque(maxlen=60)
        self._out_times: deque[float] = deque(maxlen=120)
        self._status_text = "Ready"
        self._driver_hint = False
        self._vcam_device = "Inactive"
        self._vcam_active = False

    @property
    def camera(self) -> CanonEOSCamera:
        return self._camera

    @property
    def is_running(self) -> bool:
        return self._running.is_set()

    @property
    def is_vcam_enabled(self) -> bool:
        return self._vcam_desired.is_set()

    def set_mode(self, mode: InterpMode) -> None:
        self.settings.mode = mode
        self._interpolator.mode = mode
        self._flow_wakeup.set()

    def start(self) -> None:
        """Start capture, async flow worker, and 60 FPS output threads."""
        if self._running.is_set():
            return
        self._running.set()
        self._driver_hint = False
        self._status_text = "Connecting to camera..."

        self._capture_thread = threading.Thread(
            target=self._capture_loop, name="EOS-Capture", daemon=True
        )
        self._flow_thread = threading.Thread(
            target=self._flow_loop, name="EOS-Flow", daemon=True
        )
        self._output_thread = threading.Thread(
            target=self._output_loop, name="EOS-Output60", daemon=True
        )
        self._capture_thread.start()
        self._flow_thread.start()
        self._output_thread.start()

    def stop(self) -> None:
        """Stop all threads, close virtual camera, and disconnect the Canon EOS cleanly."""
        self._running.clear()
        self._vcam_desired.clear()
        self._flow_wakeup.set()

        for t in (self._capture_thread, self._flow_thread, self._output_thread):
            if t and t.is_alive():
                t.join(timeout=3.0)

        self._camera.disconnect()
        with self._frame_lock:
            self._prev_frame = None
            self._curr_frame = None
            self._usb_times.clear()
            self._out_times.clear()
        self._vcam_active = False
        self._vcam_device = "Inactive"
        self._status_text = "Disconnected"
        self._emit_telemetry()

    def set_virtual_camera(self, enabled: bool) -> None:
        """Toggle virtual webcam output (OBS Virtual Camera / UnityCapture)."""
        if enabled:
            self._vcam_desired.set()
        else:
            self._vcam_desired.clear()

    def _preprocess_frame(self, bgr: np.ndarray) -> np.ndarray:
        """Apply 16:9 crop, digital zoom, mirror, brightness/contrast, and resize."""
        s = self.settings
        h, w = bgr.shape[:2]

        if s.crop_16_9:
            target_aspect = s.width / float(s.height)
            cur_aspect = w / float(h)
            if cur_aspect < target_aspect - 0.01:
                new_h = int(round(w / target_aspect))
                y0 = max(0, (h - new_h) // 2)
                bgr = bgr[y0 : y0 + new_h, :]
            elif cur_aspect > target_aspect + 0.01:
                new_w = int(round(h * target_aspect))
                x0 = max(0, (w - new_w) // 2)
                bgr = bgr[:, x0 : x0 + new_w]

        if s.zoom > 1.01:
            zh, zw = bgr.shape[:2]
            cw = max(64, int(zw / s.zoom))
            ch = max(36, int(zh / s.zoom))
            x0 = (zw - cw) // 2
            y0 = (zh - ch) // 2
            bgr = bgr[y0 : y0 + ch, x0 : x0 + cw]

        if bgr.shape[1] != s.width or bgr.shape[0] != s.height:
            interp = cv2.INTER_LINEAR if bgr.shape[1] < s.width else cv2.INTER_AREA
            bgr = cv2.resize(bgr, (s.width, s.height), interpolation=interp)

        if s.mirror:
            bgr = cv2.flip(bgr, 1)

        if s.brightness != 0 or abs(s.contrast - 1.0) > 0.02:
            bgr = cv2.convertScaleAbs(bgr, alpha=s.contrast, beta=s.brightness)

        return bgr

    def _push_incoming_frame(self, bgr: np.ndarray) -> None:
        now = time.perf_counter()
        processed = self._preprocess_frame(bgr)
        with self._frame_lock:
            if self._curr_frame is not None and self._curr_ts > 0.0:
                dt = now - self._curr_ts
                if 0.008 < dt < 0.25:
                    self._avg_usb_interval = 0.8 * self._avg_usb_interval + 0.2 * dt
            self._prev_frame = self._curr_frame
            self._prev_ts = self._curr_ts
            self._curr_frame = processed
            self._curr_ts = now
            self._pair_id += 1
            self._usb_times.append(now)
        self._flow_wakeup.set()

    def _flow_loop(self) -> None:
        """Background worker that precomputes DIS Optical Flow per incoming USB frame."""
        last_computed_id = -1
        while self._running.is_set():
            self._flow_wakeup.wait(timeout=0.1)
            self._flow_wakeup.clear()

            if not self._running.is_set():
                break

            mode = self.settings.mode
            if mode not in ("optical_flow", "ai_directml"):
                continue
            if mode == "ai_directml" and self._interpolator.ai_available:
                continue

            with self._frame_lock:
                prev_f = self._prev_frame
                curr_f = self._curr_frame
                pair_id = self._pair_id

            if prev_f is None or curr_f is None or pair_id == last_computed_id:
                continue

            try:
                self._interpolator.precompute_flow(prev_f, curr_f, pair_id)
                last_computed_id = pair_id
            except Exception as exc:
                logger.debug("Optical flow precompute skipped: %s", exc)

    def _generate_demo_frame(self, t_now: float) -> np.ndarray:
        """Generate a 24 FPS simulated Canon 1100D feed to verify 60 FPS smoothing."""
        w, h = 1056, 704
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        frame[:, :] = (28, 26, 24)

        for x in range(0, w, 88):
            cv2.line(frame, (x, 0), (x, h), (42, 40, 38), 1)
        for y in range(0, h, 88):
            cv2.line(frame, (0, y), (w, y), (42, 40, 38), 1)

        cx = int(w * 0.5 + math.sin(t_now * 2.4) * (w * 0.34))
        cy = int(h * 0.5 + math.cos(t_now * 1.6) * (h * 0.22))
        cv2.circle(frame, (cx, cy), 68, (60, 150, 255), -1, cv2.LINE_AA)
        cv2.circle(frame, (cx, cy), 42, (240, 245, 255), -1, cv2.LINE_AA)

        bx = int(w * 0.5 + math.cos(t_now * 3.1) * (w * 0.38))
        by = int(h * 0.72)
        cv2.rectangle(frame, (bx - 48, by - 48), (bx + 48, by + 48), (110, 220, 130), -1)

        cv2.putText(
            frame,
            "EOS WEBCAM 60 — TEST SIGNAL (24 FPS -> 60 FPS)",
            (70, 96),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (235, 235, 240),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            "Connect your Canon EOS camera via USB and uncheck Test Signal",
            (70, 140),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.68,
            (170, 185, 200),
            1,
            cv2.LINE_AA,
        )
        return frame

    def _capture_loop(self) -> None:
        """Continuously capture Live View frames from the Canon EOS camera (or demo source)."""
        demo_interval = 1.0 / 24.0
        next_demo_tick = time.perf_counter()
        consecutive_errors = 0

        while self._running.is_set():
            if self.settings.demo_mode:
                if self._camera.is_connected:
                    self._camera.disconnect()
                self._driver_hint = False
                self._status_text = "Test Signal active (simulated 24 FPS -> 60 FPS)"
                now = time.perf_counter()
                if now < next_demo_tick:
                    time.sleep(min(0.01, next_demo_tick - now))
                    continue
                next_demo_tick = now + demo_interval
                self._push_incoming_frame(self._generate_demo_frame(now))
                continue

            if not self._camera.is_connected:
                try:
                    self._status_text = "Searching for Canon EOS camera over USB..."
                    info = self._camera.connect()
                    self._driver_hint = False
                    self._status_text = f"Starting Live View on {info.model}..."
                    self._camera.start_live_view(keep_lcd_on=self.settings.keep_lcd_on)
                    consecutive_errors = 0
                    self._status_text = f"Live View active — {info.model}"
                except WinUSBDriverError as exc:
                    self._driver_hint = True
                    self._status_text = str(exc)
                    self._camera.disconnect()
                    time.sleep(1.5)
                    continue
                except PTPError as exc:
                    self._driver_hint = False
                    self._status_text = str(exc)
                    self._camera.disconnect()
                    time.sleep(1.5)
                    continue
                except Exception as exc:
                    logger.exception("Unexpected error connecting to Canon EOS")
                    self._status_text = f"Unexpected error: {exc}"
                    self._camera.disconnect()
                    time.sleep(1.5)
                    continue

            try:
                jpeg = self._camera.grab_evf_jpeg()
                if jpeg is None:
                    time.sleep(0.002)
                    continue
                arr = np.frombuffer(jpeg, dtype=np.uint8)
                bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if bgr is not None:
                    consecutive_errors = 0
                    self._push_incoming_frame(bgr)
            except PTPError as exc:
                consecutive_errors += 1
                logger.warning("USB frame error (%d/3): %s", consecutive_errors, exc)
                if consecutive_errors < 3:
                    self._camera._transport.drain_bulk_in()
                    self._camera.drain_events()
                    time.sleep(0.15)
                    continue
                self._status_text = f"USB stream interrupted, reconnecting... ({exc})"
                self._camera.disconnect()
                consecutive_errors = 0
                time.sleep(1.0)
            except Exception as exc:
                logger.exception("Frame decode/capture error")
                self._status_text = f"Capture error: {exc}"
                time.sleep(0.2)

        self._camera.disconnect()

    def _make_standby_frame(self) -> np.ndarray:
        """Render a clean dark standby card when no camera frame is available yet."""
        w, h = self.settings.width, self.settings.height
        frame = np.full((h, w, 3), (22, 24, 30), dtype=np.uint8)
        cv2.putText(
            frame,
            "EOS WEBCAM 60",
            (w // 2 - 210, h // 2 - 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.4,
            (230, 235, 245),
            2,
            cv2.LINE_AA,
        )
        msg = self._status_text[:72]
        cv2.putText(
            frame,
            msg,
            (max(40, w // 2 - len(msg) * 6), h // 2 + 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (150, 170, 195),
            1,
            cv2.LINE_AA,
        )
        return frame

    def _output_loop(self) -> None:
        """Dedicated 60.0 Hz frame synthesizer, preview feeder (30 Hz), and virtual camera sender."""
        vcam: Optional[pyvirtualcam.Camera] = None
        vcam_dims: tuple[int, int] = (0, 0)
        last_telemetry = 0.0
        last_preview = 0.0
        next_frame_at = time.perf_counter()

        try:
            while self._running.is_set():
                target_fps = max(15, self.settings.target_fps)
                frame_period = 1.0 / float(target_fps)
                now = time.perf_counter()

                # Manage virtual camera lifecycle cleanly
                want_vcam = self._vcam_desired.is_set()
                cur_dims = (self.settings.width, self.settings.height)
                if want_vcam and (vcam is None or vcam_dims != cur_dims):
                    if vcam is not None:
                        try:
                            vcam.close()
                        except Exception:
                            pass
                        vcam = None
                    try:
                        vcam = pyvirtualcam.Camera(
                            width=cur_dims[0],
                            height=cur_dims[1],
                            fps=target_fps,
                            fmt=pyvirtualcam.PixelFormat.BGR,
                        )
                        vcam_dims = cur_dims
                        self._vcam_active = True
                        self._vcam_device = vcam.device
                        logger.info(
                            "Virtual camera started: %s (%dx%d @ %dfps)",
                            vcam.device,
                            *cur_dims,
                            target_fps,
                        )
                    except Exception as exc:
                        logger.error("Failed to open virtual camera: %s", exc)
                        self._vcam_active = False
                        self._vcam_device = f"Error: {exc}"
                        self._vcam_desired.clear()
                elif not want_vcam and vcam is not None:
                    try:
                        vcam.close()
                    except Exception:
                        pass
                    vcam = None
                    vcam_dims = (0, 0)
                    self._vcam_active = False
                    self._vcam_device = "Inactive"

                # Grab latest pair from capture thread
                with self._frame_lock:
                    prev_f = self._prev_frame
                    curr_f = self._curr_frame
                    curr_ts = self._curr_ts
                    pair_id = self._pair_id
                    avg_dt = self._avg_usb_interval

                if curr_f is None:
                    out_frame = self._make_standby_frame()
                else:
                    elapsed = max(0.0, now - curr_ts)
                    t = min(1.0, elapsed / max(0.012, avg_dt))
                    out_frame = self._interpolator.synthesize(prev_f, curr_f, t, pair_id)

                if out_frame.shape[1] != cur_dims[0] or out_frame.shape[0] != cur_dims[1]:
                    out_frame = cv2.resize(out_frame, cur_dims, interpolation=cv2.INTER_LINEAR)

                # Send at locked 60 FPS to OBS Virtual Camera / UnityCapture
                if vcam is not None:
                    try:
                        vcam.send(out_frame)
                    except Exception as exc:
                        logger.warning("Virtual camera send failed: %s", exc)

                self._out_times.append(now)

                # Feed Qt UI preview at a crisp 30 FPS to keep CPU overhead minimal while gaming
                if self._on_preview_frame is not None and (now - last_preview) >= (1.0 / 30.0):
                    last_preview = now
                    try:
                        self._on_preview_frame(out_frame)
                    except Exception:
                        pass

                if (now - last_telemetry) >= 0.25:
                    last_telemetry = now
                    self._emit_telemetry()

                # Hybrid sleep + short spin for accurate 60.0 FPS pacing
                next_frame_at += frame_period
                remaining = next_frame_at - time.perf_counter()
                if remaining < -0.05:
                    next_frame_at = time.perf_counter()
                elif remaining > 0.002:
                    time.sleep(remaining - 0.0015)
                while time.perf_counter() < next_frame_at:
                    pass
        finally:
            if vcam is not None:
                try:
                    vcam.close()
                except Exception:
                    pass
            self._vcam_active = False
            self._vcam_device = "Inactive"

    def _compute_fps(self, stamps: deque[float]) -> float:
        now = time.perf_counter()
        recent = [ts for ts in stamps if (now - ts) <= 1.2]
        if len(recent) < 2:
            return 0.0
        span = recent[-1] - recent[0]
        if span <= 0.001:
            return 0.0
        return (len(recent) - 1) / span

    def get_telemetry(self) -> TelemetrySnapshot:
        with self._frame_lock:
            usb_fps = self._compute_fps(self._usb_times)
        out_fps = self._compute_fps(self._out_times)
        connected = self._camera.is_connected or self.settings.demo_mode
        model = (
            "Test Signal (24 FPS)"
            if self.settings.demo_mode
            else (self._camera.model_name if self._camera.is_connected else "Not connected")
        )
        return TelemetrySnapshot(
            connected=connected,
            camera_model=model,
            usb_fps=usb_fps,
            output_fps=out_fps,
            vcam_active=self._vcam_active,
            vcam_device=self._vcam_device,
            mode=self.settings.mode,
            status_text=self._status_text,
            driver_hint=self._driver_hint,
            ai_status=self._interpolator.ai_status,
            camera_props=self._camera.get_props_snapshot() if self._camera.is_connected else None,
        )

    def _emit_telemetry(self) -> None:
        if self._on_telemetry is not None:
            try:
                self._on_telemetry(self.get_telemetry())
            except Exception:
                pass
