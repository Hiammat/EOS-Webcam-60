"""Decoupled 3-thread Canon EOS capture pipeline, FSR 1.0 RCAS upscaler, async flow, and 60 FPS virtual cam.

Threads:
1. EOS-Capture:  Polls Canon USB Live View (0x9153) at max USB 2.0 speed (~30 real FPS),
                 applies crop/rotate/zoom/pan, FSR 1.0 RCAS upscaling, and color grading.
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

from .canon_eos import CameraPropsState, CanonEOSCamera
from .interpolator import FrameInterpolator, InterpMode
from .ptp_transport import PTPError, WinUSBDriverError
from .upscaler import (
    UpscalerMode,
    apply_color_grading,
    apply_preview_overlays,
    upscale_frame,
)
from .virtual_cam import VirtualCamera

logger = logging.getLogger(__name__)


@dataclass
class PipelineSettings:
    """Live-editable pipeline settings."""

    width: int = 1280
    height: int = 720
    target_fps: int = 60
    mode: InterpMode = "optical_flow"
    upscaler: UpscalerMode = "fsr"
    fsr_sharpness: float = 0.55  # 0.0 .. 1.0
    mirror: bool = True
    crop_16_9: bool = True
    rotation: int = 0  # 0, 90, 180, 270
    zoom: float = 1.0
    pan_x: float = 0.0  # -1.0 .. +1.0
    pan_y: float = 0.0  # -1.0 .. +1.0
    brightness: int = 0  # -40 .. +40
    contrast: float = 1.0  # 0.7 .. 1.4
    saturation: float = 1.0  # 0.4 .. 1.6
    warmth: int = 0  # -30 .. +30
    keep_lcd_on: bool = False
    auto_reconnect: bool = True
    demo_mode: bool = False
    privacy_paused: bool = False
    focus_peaking: bool = False  # local preview only
    rule_of_thirds: bool = False  # local preview only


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
    privacy_paused: bool = False
    camera_props: Optional[CameraPropsState] = None


class CapturePipeline:
    """Coordinates USB Live View capture, FSR upscaling, async optical flow, and 60 FPS virtual cam."""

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

        self._frame_lock = threading.Lock()
        self._prev_frame: Optional[np.ndarray] = None
        self._curr_frame: Optional[np.ndarray] = None
        self._prev_ts: float = 0.0
        self._curr_ts: float = 0.0
        self._pair_id: int = 0
        self._avg_usb_interval: float = 1.0 / 30.0

        self._usb_times: deque[float] = deque(maxlen=60)
        self._out_times: deque[float] = deque(maxlen=120)
        self._status_text = "Ready"
        self._driver_hint = False
        self._vcam_device = "Inactive"
        self._vcam_active = False
        self._privacy_cache_dims: tuple[int, int] = (0, 0)
        self._privacy_cache_frame: Optional[np.ndarray] = None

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
        """Toggle virtual webcam output (OBS Virtual Camera)."""
        if enabled:
            self._vcam_desired.set()
        else:
            self._vcam_desired.clear()

    def _preprocess_frame(self, bgr: np.ndarray) -> np.ndarray:
        """Apply rotation, 16:9 crop, digital zoom + pan/tilt, FSR 1.0 RCAS upscale, mirror, and color."""
        s = self.settings

        # 1. Rotation (0 / 90 / 180 / 270)
        rot = s.rotation % 360
        if rot == 90:
            bgr = cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
        elif rot == 180:
            bgr = cv2.rotate(bgr, cv2.ROTATE_180)
        elif rot == 270:
            bgr = cv2.rotate(bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)

        # 2. Horizontal mirror before pan so pan direction matches the user's screen
        if s.mirror:
            bgr = cv2.flip(bgr, 1)

        # 3. Auto 16:9 crop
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

        # 4. Digital zoom + Pan/Tilt
        if s.zoom > 1.01:
            zh, zw = bgr.shape[:2]
            cw = max(64, int(zw / s.zoom))
            ch = max(36, int(zh / s.zoom))
            max_dx = (zw - cw) // 2
            max_dy = (zh - ch) // 2
            cx = (zw - cw) // 2 + int(round(max(-1.0, min(1.0, s.pan_x)) * max_dx))
            cy = (zh - ch) // 2 + int(round(max(-1.0, min(1.0, s.pan_y)) * max_dy))
            cx = max(0, min(zw - cw, cx))
            cy = max(0, min(zh - ch, cy))
            bgr = bgr[cy : cy + ch, cx : cx + cw]

        # 5. Spatial upscaling (Bilinear / Lanczos / FSR 1.0 RCAS)
        bgr = upscale_frame(
            bgr,
            target_w=s.width,
            target_h=s.height,
            mode=s.upscaler,
            fsr_sharpness=s.fsr_sharpness,
        )

        # 6. Lightweight CPU color grading (brightness, contrast, warmth, saturation)
        bgr = apply_color_grading(
            bgr,
            brightness=s.brightness,
            contrast=s.contrast,
            saturation=s.saturation,
            warmth=s.warmth,
        )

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

            if not self._running.is_set() or self.settings.privacy_paused:
                continue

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
        """Generate a 24 FPS simulated Canon 1100D feed to verify 60 FPS & FSR sharpness."""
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
            "Connect your Canon EOS camera via USB and disable Test Signal in Settings",
            (70, 140),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.64,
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
                # Even while privacy-paused, keep pulling EVF & KeepDeviceOn so the
                # camera stays awake and resumes instantly without delay.
                if self.settings.privacy_paused:
                    consecutive_errors = 0
                    with self._frame_lock:
                        self._usb_times.append(time.perf_counter())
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
        frame = np.full((h, w, 3), (18, 20, 26), dtype=np.uint8)
        cv2.putText(
            frame,
            "EOS WEBCAM 60",
            (w // 2 - 190, h // 2 - 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.35,
            (230, 236, 245),
            2,
            cv2.LINE_AA,
        )
        msg = self._status_text[:72]
        cv2.putText(
            frame,
            msg,
            (max(40, w // 2 - len(msg) * 6), h // 2 + 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            (140, 158, 184),
            1,
            cv2.LINE_AA,
        )
        return frame

    def _get_privacy_frame(self, w: int, h: int) -> np.ndarray:
        """Return a cached sleek dark Privacy Pause card."""
        if self._privacy_cache_frame is not None and self._privacy_cache_dims == (w, h):
            return self._privacy_cache_frame

        frame = np.full((h, w, 3), (15, 18, 25), dtype=np.uint8)
        cx, cy = w // 2, h // 2
        # Minimalist pause icon ring
        cv2.circle(frame, (cx, cy - 38), 42, (59, 130, 246), 2, cv2.LINE_AA)
        cv2.rectangle(frame, (cx - 14, cy - 54), (cx - 5, cy - 22), (226, 232, 240), -1)
        cv2.rectangle(frame, (cx + 5, cy - 54), (cx + 14, cy - 22), (226, 232, 240), -1)
        cv2.putText(
            frame,
            "CAMERA PAUSED",
            (cx - 145, cy + 44),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.05,
            (236, 240, 248),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            "EOS Webcam 60  ·  Privacy Mode",
            (cx - 140, cy + 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.58,
            (130, 148, 175),
            1,
            cv2.LINE_AA,
        )
        self._privacy_cache_dims = (w, h)
        self._privacy_cache_frame = frame
        return frame

    def _output_loop(self) -> None:
        """Dedicated 60.0 Hz frame synthesizer, preview feeder (30 Hz), and virtual camera sender."""
        vcam: Optional[VirtualCamera] = None
        vcam_dims: tuple[int, int] = (0, 0)
        last_telemetry = 0.0
        last_preview = 0.0
        next_frame_at = time.perf_counter()

        try:
            while self._running.is_set():
                target_fps = max(15, self.settings.target_fps)
                frame_period = 1.0 / float(target_fps)
                now = time.perf_counter()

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
                        vcam = VirtualCamera(
                            width=cur_dims[0],
                            height=cur_dims[1],
                            fps=target_fps,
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

                if self.settings.privacy_paused:
                    out_frame = self._get_privacy_frame(*cur_dims)
                else:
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

                # Send clean frame (never with focus peaking / grid!) to Virtual Camera
                if vcam is not None:
                    try:
                        vcam.send(out_frame)
                    except Exception as exc:
                        logger.warning("Virtual camera send failed: %s", exc)

                self._out_times.append(now)

                # Local Qt preview at 30 FPS (with optional Focus Peaking / Rule-of-Thirds overlays)
                if self._on_preview_frame is not None and (now - last_preview) >= (1.0 / 30.0):
                    last_preview = now
                    try:
                        preview_bgr = out_frame
                        if not self.settings.privacy_paused and (
                            self.settings.focus_peaking or self.settings.rule_of_thirds
                        ):
                            preview_bgr = apply_preview_overlays(
                                out_frame,
                                focus_peaking=self.settings.focus_peaking,
                                rule_of_thirds=self.settings.rule_of_thirds,
                            )
                        self._on_preview_frame(preview_bgr)
                    except Exception:
                        pass

                if (now - last_telemetry) >= 0.25:
                    last_telemetry = now
                    self._emit_telemetry()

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
            privacy_paused=self.settings.privacy_paused,
            camera_props=self._camera.get_props_snapshot() if self._camera.is_connected else None,
        )

    def _emit_telemetry(self) -> None:
        if self._on_telemetry is not None:
            try:
                self._on_telemetry(self.get_telemetry())
            except Exception:
                pass
