"""Real-time 60 FPS frame synthesis with zero-GPU and lightweight-GPU modes.

Modes engineered for gaming setups (e.g. AMD RX 7900 XT):
- 'eco':          0% GPU, ~1-2% CPU. Ultra-low latency 60 Hz frame pacing.
- 'blend':        0% GPU, ~2-3% CPU. Subtle temporal blend for smoother motion.
- 'optical_flow': 0% GPU, ~5-8% CPU. True motion-compensated 60 FPS using
                  OpenCV DIS Optical Flow pre-computed asynchronously on a
                  dedicated worker thread so the 60 Hz output loop never stalls.
- 'ai_directml':  ~2-4% GPU via DirectML ONNX (optional RIFE model in models/).
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Literal, Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)

InterpMode = Literal["eco", "blend", "optical_flow", "ai_directml"]

MODE_LABELS: dict[InterpMode, str] = {
    "eco": "Gaming / Eco (0% GPU · Lowest Latency)",
    "blend": "Soft Blend 60 FPS (0% GPU)",
    "optical_flow": "Smooth 60 FPS CPU (0% GPU · DIS Flow)",
    "ai_directml": "Ultra Smooth 60 FPS AI (DirectML GPU)",
}


class FrameInterpolator:
    """Synthesizes intermediate frames between prev_frame and curr_frame at t in [0, 1]."""

    # Compact flow pyramid keeps CPU DIS Optical Flow under ~2ms per USB frame
    FLOW_WIDTH = 224
    FLOW_HEIGHT = 126

    def __init__(self, mode: InterpMode = "optical_flow", model_path: Optional[Path] = None) -> None:
        self._mode: InterpMode = mode
        self._dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_ULTRAFAST)
        self._dis.setUseSpatialPropagation(True)
        self._dis.setFinestScale(2)

        # Thread-safe precomputed optical flow cache updated by Flow Worker thread
        self._flow_lock = threading.Lock()
        self._pair_id: int = -1
        self._flow_fwd: Optional[np.ndarray] = None
        self._flow_bwd: Optional[np.ndarray] = None

        # Pre-allocated warp buffers (owned by 60 Hz output thread)
        self._grid_x: Optional[np.ndarray] = None
        self._grid_y: Optional[np.ndarray] = None
        self._map_x: Optional[np.ndarray] = None
        self._map_y: Optional[np.ndarray] = None
        self._cached_shape: tuple[int, int] = (0, 0)

        # Optional DirectML ONNX session (RIFE)
        self._ort_session = None
        self._ai_status = "AI model not installed (falling back to CPU DIS Flow)"
        if model_path is not None and model_path.exists():
            self._try_load_onnx(model_path)

    @property
    def mode(self) -> InterpMode:
        return self._mode

    @mode.setter
    def mode(self, value: InterpMode) -> None:
        self._mode = value

    @property
    def ai_available(self) -> bool:
        return self._ort_session is not None

    @property
    def ai_status(self) -> str:
        return self._ai_status

    def _try_load_onnx(self, model_path: Path) -> None:
        try:
            import onnxruntime as ort

            providers = []
            avail = ort.get_available_providers()
            if "DmlExecutionProvider" in avail:
                providers.append("DmlExecutionProvider")
            providers.append("CPUExecutionProvider")

            sess_opts = ort.SessionOptions()
            sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            self._ort_session = ort.InferenceSession(
                str(model_path), sess_options=sess_opts, providers=providers
            )
            active = self._ort_session.get_providers()[0]
            self._ai_status = f"ONNX active ({active})"
            logger.info("Loaded AI interpolation model %s on %s", model_path.name, active)
        except Exception as exc:
            self._ort_session = None
            self._ai_status = f"AI unavailable: {exc}"
            logger.warning("DirectML ONNX init skipped: %s", exc)

    def _ensure_grids(self, height: int, width: int) -> None:
        if self._cached_shape == (height, width) and self._grid_x is not None:
            return
        xs = np.arange(width, dtype=np.float32)
        ys = np.arange(height, dtype=np.float32)
        self._grid_x, self._grid_y = np.meshgrid(xs, ys)
        self._map_x = np.empty((height, width), dtype=np.float32)
        self._map_y = np.empty((height, width), dtype=np.float32)
        self._cached_shape = (height, width)

    def precompute_flow(self, prev_bgr: np.ndarray, curr_bgr: np.ndarray, pair_id: int) -> None:
        """Compute bidirectional optical flow on a background thread (never blocks 60 Hz output)."""
        if prev_bgr.shape != curr_bgr.shape:
            return

        h, w = curr_bgr.shape[:2]
        prev_small = cv2.cvtColor(
            cv2.resize(prev_bgr, (self.FLOW_WIDTH, self.FLOW_HEIGHT), interpolation=cv2.INTER_AREA),
            cv2.COLOR_BGR2GRAY,
        )
        curr_small = cv2.cvtColor(
            cv2.resize(curr_bgr, (self.FLOW_WIDTH, self.FLOW_HEIGHT), interpolation=cv2.INTER_AREA),
            cv2.COLOR_BGR2GRAY,
        )

        flow_f_small = self._dis.calc(prev_small, curr_small, None)
        flow_b_small = self._dis.calc(curr_small, prev_small, None)

        # Scene-cut / sudden whip-pan guard: fall back cleanly to blend
        mag = float(np.mean(np.abs(flow_f_small)))
        if mag > 22.0:
            with self._flow_lock:
                self._pair_id = pair_id
                self._flow_fwd = None
                self._flow_bwd = None
            return

        sx = w / float(self.FLOW_WIDTH)
        sy = h / float(self.FLOW_HEIGHT)

        flow_f = cv2.resize(flow_f_small, (w, h), interpolation=cv2.INTER_LINEAR)
        flow_f[..., 0] *= sx
        flow_f[..., 1] *= sy

        flow_b = cv2.resize(flow_b_small, (w, h), interpolation=cv2.INTER_LINEAR)
        flow_b[..., 0] *= sx
        flow_b[..., 1] *= sy

        with self._flow_lock:
            self._pair_id = pair_id
            self._flow_fwd = flow_f
            self._flow_bwd = flow_b

    def synthesize(
        self,
        prev_bgr: Optional[np.ndarray],
        curr_bgr: np.ndarray,
        t: float,
        pair_id: int,
    ) -> np.ndarray:
        """Return a 60 Hz output frame at interpolation phase t in [0.0, 1.0]."""
        if prev_bgr is None or prev_bgr.shape != curr_bgr.shape:
            return curr_bgr

        mode = self._mode
        if mode == "ai_directml" and self._ort_session is None:
            mode = "optical_flow"

        if mode == "eco":
            return curr_bgr

        t = max(0.0, min(1.0, t))
        if t <= 0.04:
            return prev_bgr
        if t >= 0.96:
            return curr_bgr

        if mode == "blend":
            return cv2.addWeighted(prev_bgr, 1.0 - t, curr_bgr, t, 0.0)

        if mode == "ai_directml" and self._ort_session is not None:
            try:
                return self._run_ai_rife(prev_bgr, curr_bgr, t)
            except Exception as exc:
                logger.debug("AI inference fallback to optical_flow: %s", exc)

        # Grab precomputed flow without stalling the 60 Hz output thread.
        # If the flow worker is still finishing this fresh pair (~2ms), blend cleanly
        # for this single tick instead of dropping below 60 FPS.
        with self._flow_lock:
            flow_ready = self._pair_id == pair_id
            flow_fwd = self._flow_fwd if flow_ready else None
            flow_bwd = self._flow_bwd if flow_ready else None

        h, w = curr_bgr.shape[:2]
        if (
            flow_fwd is None
            or flow_bwd is None
            or flow_fwd.shape[0] != h
            or flow_fwd.shape[1] != w
        ):
            return cv2.addWeighted(prev_bgr, 1.0 - t, curr_bgr, t, 0.0)

        self._ensure_grids(h, w)
        assert self._grid_x is not None and self._grid_y is not None
        assert self._map_x is not None and self._map_y is not None

        np.multiply(flow_fwd[..., 0], -t, out=self._map_x)
        np.add(self._map_x, self._grid_x, out=self._map_x)
        np.multiply(flow_fwd[..., 1], -t, out=self._map_y)
        np.add(self._map_y, self._grid_y, out=self._map_y)
        warp0 = cv2.remap(
            prev_bgr,
            self._map_x,
            self._map_y,
            interpolation=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )

        inv_t = 1.0 - t
        np.multiply(flow_bwd[..., 0], -inv_t, out=self._map_x)
        np.add(self._map_x, self._grid_x, out=self._map_x)
        np.multiply(flow_bwd[..., 1], -inv_t, out=self._map_y)
        np.add(self._map_y, self._grid_y, out=self._map_y)
        warp1 = cv2.remap(
            curr_bgr,
            self._map_x,
            self._map_y,
            interpolation=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )

        return cv2.addWeighted(warp0, inv_t, warp1, t, 0.0)

    def _run_ai_rife(self, prev_bgr: np.ndarray, curr_bgr: np.ndarray, t: float) -> np.ndarray:
        """Run a standard RIFE ONNX model expecting concatenated RGB NCHW tensors."""
        assert self._ort_session is not None
        h, w = curr_bgr.shape[:2]
        ph = ((h - 1) // 32 + 1) * 32
        pw = ((w - 1) // 32 + 1) * 32

        def prep(bgr: np.ndarray) -> np.ndarray:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            if ph != h or pw != w:
                rgb = cv2.copyMakeBorder(rgb, 0, ph - h, 0, pw - w, cv2.BORDER_REPLICATE)
            return np.transpose(rgb, (2, 0, 1))[None, ...]

        i0 = prep(prev_bgr)
        i1 = prep(curr_bgr)
        inputs = self._ort_session.get_inputs()
        feed = {}
        if len(inputs) == 1:
            feed[inputs[0].name] = np.concatenate([i0, i1], axis=1)
        elif len(inputs) == 2:
            feed[inputs[0].name] = i0
            feed[inputs[1].name] = i1
        else:
            feed[inputs[0].name] = i0
            feed[inputs[1].name] = i1
            feed[inputs[2].name] = np.array([t], dtype=np.float32)

        out = self._ort_session.run(None, feed)[0][0]
        out = np.clip(np.transpose(out, (1, 2, 0))[:h, :w, :] * 255.0, 0, 255).astype(np.uint8)
        return cv2.cvtColor(out, cv2.COLOR_RGB2BGR)
