"""Clean-room Windows Virtual Camera IPC writer for OBS Virtual Camera.

Communicates with an already-installed OBS Virtual Camera DirectShow filter
over the Windows shared-memory IPC ring buffer ('OBSVirtualCamVideo') using
only standard Python ctypes, mmap, numpy, and OpenCV.

No GPL-2.0-only C++ wrapper dependency required.
"""

from __future__ import annotations

import mmap
import struct
import time
import winreg
from typing import Optional

import cv2
import numpy as np

# OBS Virtual Camera DirectShow CLSID (used solely to detect whether installed)
OBS_VCAM_CLSID = r"CLSID\{A3FCE0F5-3493-419F-958A-ABA1250EC20B}"

# Shared-memory IPC constants
OBS_SHM_NAME = "OBSVirtualCamVideo"
QUEUE_STATE_INVALID = 0
QUEUE_STATE_STARTING = 1
QUEUE_STATE_READY = 2
QUEUE_STATE_STOPPING = 3
QUEUE_TYPE_VIDEO = 0

# struct queue_header (80 bytes on x64 Windows):
#   uint32 write_idx, read_idx, state
#   uint32 offsets[3]
#   uint32 type, cx, cy
#   uint32 _pad (8-byte alignment for uint64 interval)
#   uint64 interval
#   uint32 reserved[8]
HEADER_STRUCT = struct.Struct("<10IQ8I")
TS_STRUCT = struct.Struct("<Q")
U32_STRUCT = struct.Struct("<I")


def _align32(size: int) -> int:
    return (size + 31) & ~31


def is_obs_virtualcam_installed() -> bool:
    """Return True if the OBS Virtual Camera DirectShow filter is registered on Windows."""
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, OBS_VCAM_CLSID):
            return True
    except OSError:
        return False


def bgr_to_nv12(bgr: np.ndarray) -> bytes:
    """Convert a BGR uint8 frame (even width & height) into packed NV12 bytes."""
    h, w = bgr.shape[:2]
    yuv_i420 = cv2.cvtColor(bgr, cv2.COLOR_BGR2YUV_I420)
    y_size = w * h
    uv_h = h // 2
    uv_w = w // 2
    flat = yuv_i420.reshape(-1)
    y_plane = flat[:y_size]
    u_plane = flat[y_size : y_size + uv_h * uv_w]
    v_plane = flat[y_size + uv_h * uv_w : y_size + 2 * uv_h * uv_w]

    nv12 = np.empty(y_size + 2 * uv_h * uv_w, dtype=np.uint8)
    nv12[:y_size] = y_plane
    nv12[y_size::2] = u_plane
    nv12[y_size + 1 :: 2] = v_plane
    return nv12.tobytes()


class VirtualCamera:
    """Writes BGR video frames to the installed OBS Virtual Camera over Windows IPC."""

    def __init__(self, width: int, height: int, fps: int = 60) -> None:
        if not is_obs_virtualcam_installed():
            raise RuntimeError(
                "OBS Virtual Camera is not installed. Please install OBS Studio "
                "(https://obsproject.com/) to register the Virtual Camera device."
            )
        if width % 2 != 0 or height % 2 != 0:
            raise ValueError("Virtual camera width and height must be even numbers.")

        self.width = width
        self.height = height
        self.fps = max(1, int(fps))
        self.device = "OBS Virtual Camera"

        self._header_size = _align32(HEADER_STRUCT.size)  # 96 bytes
        self._frame_header_size = _align32(TS_STRUCT.size)  # 32 bytes
        self._nv12_size = width * height * 3 // 2
        self._slot_size = _align32(self._frame_header_size + self._nv12_size)
        self._offsets = (
            self._header_size,
            self._header_size + self._slot_size,
            self._header_size + 2 * self._slot_size,
        )
        self._total_size = self._header_size + 3 * self._slot_size

        self._mmap: Optional[mmap.mmap] = mmap.mmap(
            -1, self._total_size, tagname=OBS_SHM_NAME, access=mmap.ACCESS_WRITE
        )
        self._write_idx = 0
        self._started = False
        self._start_ns = time.perf_counter_ns()

        interval_100ns = 10_000_000 // self.fps
        header_bytes = HEADER_STRUCT.pack(
            0,  # write_idx
            0,  # read_idx
            QUEUE_STATE_STARTING,  # state
            self._offsets[0],
            self._offsets[1],
            self._offsets[2],
            QUEUE_TYPE_VIDEO,
            self.width,
            self.height,
            0,  # alignment pad
            interval_100ns,
            0, 0, 0, 0, 0, 0, 0, 0,  # reserved[8]
        )
        self._mmap[0 : HEADER_STRUCT.size] = header_bytes

    def send(self, bgr: np.ndarray) -> None:
        """Convert BGR frame to NV12 and publish it into the next IPC ring slot."""
        if self._mmap is None:
            return
        if bgr.shape[1] != self.width or bgr.shape[0] != self.height:
            bgr = cv2.resize(bgr, (self.width, self.height), interpolation=cv2.INTER_LINEAR)

        nv12 = bgr_to_nv12(bgr)
        next_idx = (self._write_idx + 1) & 0xFFFFFFFF
        slot_offset = self._offsets[next_idx % 3]

        # Timestamp in 100-nanosecond units
        ts_100ns = (time.perf_counter_ns() - self._start_ns) // 100
        self._mmap[slot_offset : slot_offset + 8] = TS_STRUCT.pack(ts_100ns)
        data_start = slot_offset + self._frame_header_size
        self._mmap[data_start : data_start + self._nv12_size] = nv12

        # Publish monotonic write_idx and read_idx (offsets 0 and 4 in queue_header)
        self._write_idx = next_idx
        self._mmap[0:4] = U32_STRUCT.pack(next_idx)
        self._mmap[4:8] = U32_STRUCT.pack(next_idx)

        if not self._started:
            self._started = True
            self._mmap[8:12] = U32_STRUCT.pack(QUEUE_STATE_READY)

    def close(self) -> None:
        """Signal STOPPING state and release shared memory mapping."""
        if self._mmap is not None:
            try:
                self._mmap[8:12] = U32_STRUCT.pack(QUEUE_STATE_STOPPING)
            except Exception:
                pass
            try:
                self._mmap.close()
            except Exception:
                pass
            self._mmap = None

    def __enter__(self) -> "VirtualCamera":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
