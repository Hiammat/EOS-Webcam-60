"""Canon EOS PTP high-level controller (tuned for Canon EOS 1100D / DIGIC 4+).

Implements pure open-source Canon EOS vendor PTP commands:
- Open/Close session + Remote/Event mode with automatic USB reset recovery
- Live View (EVF) enable/disable & fast MJPEG frame polling (0x9153)
- Keep-Alive (0x911D) to prevent auto-power-off & 30-minute Live View shutoff
- Live Canon event parser (0xC189 PropValueChanged & 0xC18A AvailListChanged)
  so ISO, Aperture, Shutter Speed, White Balance, and Mode Dial stay synced to
  the exact values supported by the camera + attached lens.
- Non-blocking Live View Autofocus (0x9154 + 0x9160) and Manual Focus nudging.
"""

from __future__ import annotations

import logging
import struct
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from .ptp_transport import (
    CANON_RC_NOT_READY,
    PTP_RC_DEVICE_BUSY,
    PTP_RC_OK,
    PTP_RC_SESSION_ALREADY_OPEN,
    PTPError,
    PTPUSBTransport,
)

logger = logging.getLogger(__name__)

# Standard PTP opcodes
OC_GET_DEVICE_INFO = 0x1001
OC_OPEN_SESSION = 0x1002
OC_CLOSE_SESSION = 0x1003

# Canon EOS Vendor PTP opcodes (per libgphoto2 camlibs/ptp2/ptp.h)
OC_CANON_SET_DEVICE_PROP_EX = 0x9110
OC_CANON_SET_REMOTE_MODE = 0x9114
OC_CANON_SET_EVENT_MODE = 0x9115
OC_CANON_GET_EVENT = 0x9116
OC_CANON_RESET_UI_LOCK = 0x911C
OC_CANON_KEEP_DEVICE_ON = 0x911D
OC_CANON_GET_VIEWFINDER_DATA = 0x9153
OC_CANON_DO_AF = 0x9154
OC_CANON_DRIVE_LENS = 0x9155
OC_CANON_AF_CANCEL = 0x9160

# Canon EOS Event Record Types (returned inside 0x9116 GetEvent)
EC_CANON_PROP_VALUE_CHANGED = 0xC189
EC_CANON_AVAIL_LIST_CHANGED = 0xC18A

# Canon EOS Property Codes (used with 0x9110 SetDevicePropValueEx)
PROP_APERTURE = 0xD101
PROP_SHUTTER_SPEED = 0xD102
PROP_ISO = 0xD103
PROP_EXPOSURE_COMP = 0xD104
PROP_AE_MODE = 0xD105
PROP_WHITE_BALANCE = 0xD109
PROP_BATTERY_LEVEL = 0xD111
PROP_EVF_OUTPUT_DEVICE = 0xD1B0
PROP_EVF_MODE = 0xD1B1

# Canon EOS EVF Output Device bitmask
EVF_OUTPUT_OFF = 0x00
EVF_OUTPUT_TFT = 0x01
EVF_OUTPUT_PC = 0x02
EVF_OUTPUT_PC_AND_TFT = 0x03

# Canon EOS Lens Drive steps (0x9155)
LENS_NEAR_1 = 0x0001
LENS_NEAR_2 = 0x0002
LENS_NEAR_3 = 0x0003
LENS_FAR_1 = 0x8001
LENS_FAR_2 = 0x8002
LENS_FAR_3 = 0x8003

# Accurate Canon EOS APEX code -> label tables (per Canon EDSDK & libgphoto2)
ISO_CODE_TO_LABEL: dict[int, str] = {
    0x00: "Auto",
    0x40: "50",
    0x48: "100",
    0x4B: "125",
    0x4D: "160",
    0x50: "200",
    0x53: "250",
    0x55: "320",
    0x58: "400",
    0x5B: "500",
    0x5D: "640",
    0x60: "800",
    0x63: "1000",
    0x65: "1250",
    0x68: "1600",
    0x6B: "2000",
    0x6D: "2500",
    0x70: "3200",
    0x73: "4000",
    0x75: "5000",
    0x78: "6400",
    0x80: "12800",
    0x88: "25600",
}

SHUTTER_CODE_TO_LABEL: dict[int, str] = {
    0x0C: "Bulb",
    0x10: '30"',
    0x13: '25"',
    0x14: '20"',
    0x15: '20"',
    0x18: '15"',
    0x1B: '13"',
    0x1C: '10"',
    0x1D: '10"',
    0x20: '8"',
    0x23: '6"',
    0x24: '6"',
    0x25: '5"',
    0x28: '4"',
    0x2B: '3.2"',
    0x2C: '3"',
    0x2D: '2.5"',
    0x30: '2"',
    0x33: '1.6"',
    0x34: '1.5"',
    0x35: '1.3"',
    0x38: '1"',
    0x3B: '0.8"',
    0x3C: '0.7"',
    0x3D: '0.6"',
    0x40: '0.5"',
    0x43: '0.4"',
    0x44: '0.3"',
    0x45: '0.3"',
    0x48: "1/4",
    0x4B: "1/5",
    0x4C: "1/6",
    0x4D: "1/6",
    0x50: "1/8",
    0x53: "1/10",
    0x54: "1/10",
    0x55: "1/13",
    0x58: "1/15",
    0x5B: "1/20",
    0x5C: "1/20",
    0x5D: "1/25",
    0x60: "1/30",
    0x63: "1/40",
    0x64: "1/45",
    0x65: "1/50",
    0x68: "1/60",
    0x6B: "1/80",
    0x6C: "1/90",
    0x6D: "1/100",
    0x70: "1/125",
    0x73: "1/160",
    0x74: "1/180",
    0x75: "1/200",
    0x78: "1/250",
    0x7B: "1/320",
    0x7C: "1/350",
    0x7D: "1/400",
    0x80: "1/500",
    0x83: "1/640",
    0x84: "1/750",
    0x85: "1/800",
    0x88: "1/1000",
    0x8B: "1/1250",
    0x8C: "1/1500",
    0x8D: "1/1600",
    0x90: "1/2000",
    0x93: "1/2500",
    0x94: "1/3000",
    0x95: "1/3200",
    0x98: "1/4000",
}

APERTURE_CODE_TO_LABEL: dict[int, str] = {
    0x08: "f/1.0",
    0x0B: "f/1.1",
    0x0C: "f/1.2",
    0x0D: "f/1.2",
    0x10: "f/1.4",
    0x13: "f/1.6",
    0x14: "f/1.8",
    0x15: "f/1.8",
    0x18: "f/2.0",
    0x1B: "f/2.2",
    0x1C: "f/2.5",
    0x1D: "f/2.5",
    0x20: "f/2.8",
    0x23: "f/3.2",
    0x24: "f/3.5",
    0x25: "f/3.5",
    0x28: "f/4.0",
    0x2B: "f/4.5",
    0x2C: "f/4.5",
    0x2D: "f/5.0",
    0x30: "f/5.6",
    0x33: "f/6.3",
    0x34: "f/6.7",
    0x35: "f/7.1",
    0x38: "f/8.0",
    0x3B: "f/9.0",
    0x3C: "f/9.5",
    0x3D: "f/10",
    0x40: "f/11",
    0x43: "f/13",
    0x44: "f/13",
    0x45: "f/14",
    0x48: "f/16",
    0x4B: "f/18",
    0x4C: "f/19",
    0x4D: "f/20",
    0x50: "f/22",
    0x53: "f/25",
    0x54: "f/27",
    0x55: "f/29",
    0x58: "f/32",
    0x5B: "f/36",
}

WHITE_BALANCE_CODE_TO_LABEL: dict[int, str] = {
    0x00: "Auto",
    0x01: "Daylight",
    0x02: "Cloudy",
    0x03: "Tungsten",
    0x04: "Fluorescent",
    0x05: "Flash",
    0x06: "Custom",
    0x08: "Shade",
    0x09: "Color Temp",
}

AE_MODE_CODE_TO_LABEL: dict[int, str] = {
    0x00: "P (Program)",
    0x01: "Tv (Shutter Priority)",
    0x02: "Av (Aperture Priority)",
    0x03: "M (Manual)",
    0x04: "Bulb",
    0x05: "A-DEP",
    0x09: "Auto",
    0x0B: "Portrait",
    0x0C: "Landscape",
    0x0D: "Close-up",
    0x0E: "Sports",
    0x0F: "Night Portrait",
    0x10: "Flash Off",
    0x13: "Creative Auto (CA)",
    0x14: "Movie",
}


def format_prop_value(prop_code: int, value: int) -> str:
    """Convert a raw Canon APEX property code into a readable UI label."""
    if prop_code == PROP_ISO:
        return ISO_CODE_TO_LABEL.get(value, f"ISO 0x{value:02X}")
    if prop_code == PROP_SHUTTER_SPEED:
        return SHUTTER_CODE_TO_LABEL.get(value, f"Tv 0x{value:02X}")
    if prop_code == PROP_APERTURE:
        return APERTURE_CODE_TO_LABEL.get(value, f"Av 0x{value:02X}")
    if prop_code == PROP_WHITE_BALANCE:
        return WHITE_BALANCE_CODE_TO_LABEL.get(value, f"WB 0x{value:02X}")
    if prop_code == PROP_AE_MODE:
        return AE_MODE_CODE_TO_LABEL.get(value, f"Mode 0x{value:02X}")
    return f"0x{value:02X}"


@dataclass
class CameraPropsState:
    """Live snapshot of current property values and camera-reported valid choices."""

    version: int = 0
    ae_mode_code: Optional[int] = None
    ae_mode_label: str = "Unknown"
    battery_raw: Optional[int] = None
    battery_label: str = ""
    battery_low: bool = False
    iso_current: Optional[int] = None
    iso_choices: list[tuple[int, str]] = field(default_factory=list)
    shutter_current: Optional[int] = None
    shutter_choices: list[tuple[int, str]] = field(default_factory=list)
    aperture_current: Optional[int] = None
    aperture_choices: list[tuple[int, str]] = field(default_factory=list)
    wb_current: Optional[int] = None
    wb_choices: list[tuple[int, str]] = field(default_factory=list)


def format_battery_level(raw: int) -> tuple[str, bool]:
    """Decode Canon EOS 0xD111 BatteryLevel into (display_label, is_low)."""
    # Canon DIGIC 4/5/6 uses 0=Empty/Critical, 1=Low, 2=Half (50%), 3=High (75%), 4=Full (100%),
    # 5=AC/Dummy battery, while some newer bodies report 0..100 percentages.
    if raw == 5 or raw == 0xFFFFFFFF:
        return "AC", False
    if raw <= 4:
        mapping = {
            0: ("Low!", True),
            1: ("25%", True),
            2: ("50%", False),
            3: ("75%", False),
            4: ("100%", False),
        }
        return mapping.get(raw, ("", False))
    if raw <= 100:
        return f"{raw}%", raw <= 20
    return "", False


@dataclass
class CameraInfo:
    """Metadata for a connected Canon EOS camera."""

    model: str
    product_id: int
    live_view_active: bool = False


def extract_jpeg_from_evf(payload: bytes) -> Optional[bytes]:
    """Extract a valid JPEG image from a Canon 0x9153 GetViewFinderData payload."""
    if len(payload) < 64:
        return None
    start = payload.find(b"\xff\xd8")
    if start < 0:
        return None
    end = payload.rfind(b"\xff\xd9")
    if end <= start:
        return None
    return payload[start : end + 2]


class CanonEOSCamera:
    """Thread-safe Canon EOS USB Live View & remote control interface."""

    def __init__(self, product_id: Optional[int] = None) -> None:
        self._transport = PTPUSBTransport(product_id=product_id, timeout_ms=2500)
        self._lock = threading.RLock()
        self._session_open = False
        self._live_view_active = False
        self._model_name = "Canon EOS"
        self._last_keepalive = 0.0
        self._last_event_drain = 0.0
        self._props = CameraPropsState()

    @property
    def is_connected(self) -> bool:
        return self._transport.is_connected and self._session_open

    @property
    def is_live_view_active(self) -> bool:
        return self._live_view_active

    @property
    def model_name(self) -> str:
        return self._model_name

    def get_props_snapshot(self) -> CameraPropsState:
        """Return a thread-safe shallow copy of the camera's live property state."""
        with self._lock:
            p = self._props
            return CameraPropsState(
                version=p.version,
                ae_mode_code=p.ae_mode_code,
                ae_mode_label=p.ae_mode_label,
                battery_raw=p.battery_raw,
                battery_label=p.battery_label,
                battery_low=p.battery_low,
                iso_current=p.iso_current,
                iso_choices=list(p.iso_choices),
                shutter_current=p.shutter_current,
                shutter_choices=list(p.shutter_choices),
                aperture_current=p.aperture_current,
                aperture_choices=list(p.aperture_choices),
                wb_current=p.wb_current,
                wb_choices=list(p.wb_choices),
            )

    def connect(self) -> CameraInfo:
        """Open USB connection, start PTP session, and enable Canon remote mode."""
        with self._lock:
            self._props = CameraPropsState()
            self._model_name = self._transport.open()

            # Open PTP session (session ID = 1, tx_id = 0 per PTP spec).
            # If the camera was left in a stuck USB pipe state (Errno 10060),
            # perform a USB bus reset and retry cleanly.
            try:
                resp = self._transport.transaction(
                    OC_OPEN_SESSION, params=(1,), tx_id_override=0, timeout_ms=2500
                )
            except PTPError as exc:
                if "10060" in str(exc) or "timed out" in str(exc).lower():
                    logger.warning("OpenSession timed out; resetting USB pipe and retrying...")
                    self._transport.reset_device()
                    time.sleep(0.8)
                    self._model_name = self._transport.open()
                    resp = self._transport.transaction(
                        OC_OPEN_SESSION, params=(1,), tx_id_override=0, timeout_ms=3000
                    )
                else:
                    self._transport.close()
                    raise

            if resp.code == PTP_RC_SESSION_ALREADY_OPEN:
                logger.warning("PTP session already open; closing and reopening cleanly.")
                try:
                    self._transport.transaction(OC_CLOSE_SESSION)
                except PTPError:
                    pass
                resp = self._transport.transaction(OC_OPEN_SESSION, params=(1,), tx_id_override=0)

            if resp.code not in (PTP_RC_OK, PTP_RC_SESSION_ALREADY_OPEN):
                self._transport.close()
                raise PTPError(
                    f"OpenSession failed with code 0x{resp.code:04X}",
                    code=resp.code,
                )
            self._session_open = True

            # Parse exact model name from PTP DeviceInfo
            try:
                info_resp = self._transport.transaction(OC_GET_DEVICE_INFO)
                if info_resp.code == PTP_RC_OK and info_resp.data:
                    parsed_model = self._parse_device_info_model(info_resp.data)
                    if parsed_model:
                        self._model_name = parsed_model
            except PTPError:
                pass

            # Enter Canon EOS Remote Mode & Event Mode
            self._check_ok(
                self._transport.transaction(OC_CANON_SET_REMOTE_MODE, params=(1,)),
                "SetRemoteMode(1)",
            )
            self._check_ok(
                self._transport.transaction(OC_CANON_SET_EVENT_MODE, params=(1,)),
                "SetEventMode(1)",
            )

            # Immediately ping KeepDeviceOn (0x911D) and read full initial property burst
            self.keep_alive()
            for _ in range(3):
                data = self.drain_events()
                if len(data) <= 8:
                    break
            self._last_keepalive = time.monotonic()
            self._last_event_drain = time.monotonic()

            pid = self._transport._dev.idProduct if self._transport._dev else 0
            logger.info(
                "Canon EOS session active: %s (Mode Dial: %s)",
                self._model_name,
                self._props.ae_mode_label,
            )
            return CameraInfo(model=self._model_name, product_id=pid, live_view_active=False)

    def disconnect(self) -> None:
        """Stop Live View, exit remote mode, close PTP session, and release USB."""
        with self._lock:
            if self._transport.is_connected and self._session_open:
                try:
                    if self._live_view_active:
                        self.stop_live_view()
                except PTPError:
                    pass
                for opcode, params in (
                    (OC_CANON_AF_CANCEL, ()),
                    (OC_CANON_SET_EVENT_MODE, (0,)),
                    (OC_CANON_SET_REMOTE_MODE, (0,)),
                    (OC_CLOSE_SESSION, ()),
                ):
                    try:
                        self._transport.transaction(opcode, params=params, timeout_ms=800)
                    except PTPError:
                        pass
            self._live_view_active = False
            self._session_open = False
            self._props = CameraPropsState()
            self._transport.close()
            logger.info("Canon EOS disconnected cleanly.")

    def set_property(self, prop_code: int, value: int) -> None:
        """Send Canon 0x9110 SetDevicePropValueEx (12-byte little-endian payload)."""
        with self._lock:
            payload = struct.pack("<III", 12, prop_code, value)
            resp = self._transport.transaction(OC_CANON_SET_DEVICE_PROP_EX, data_out=payload)
            if resp.code == PTP_RC_DEVICE_BUSY:
                time.sleep(0.06)
                resp = self._transport.transaction(OC_CANON_SET_DEVICE_PROP_EX, data_out=payload)
            self._check_ok(resp, f"SetDevicePropValueEx(0x{prop_code:04X}=0x{value:02X})")
            self.drain_events()

    def start_live_view(self, keep_lcd_on: bool = False) -> None:
        """Enable Live View and route EVF JPEG frames to the host PC over USB."""
        with self._lock:
            if not self.is_connected:
                raise PTPError("Camera is not connected.")

            try:
                self.set_property(PROP_EVF_MODE, 1)
            except PTPError as exc:
                logger.debug("EvfMode=1 notice: %s", exc)

            target = EVF_OUTPUT_PC_AND_TFT if keep_lcd_on else EVF_OUTPUT_PC
            self.set_property(PROP_EVF_OUTPUT_DEVICE, target)
            self._live_view_active = True

            time.sleep(0.25)
            self.drain_events()
            self._last_keepalive = time.monotonic()
            logger.info("Canon Live View started (output=0x%02X).", target)

    def stop_live_view(self) -> None:
        """Disable Live View output and lower the DSLR mirror."""
        with self._lock:
            if not self.is_connected:
                self._live_view_active = False
                return
            try:
                self.set_property(PROP_EVF_OUTPUT_DEVICE, EVF_OUTPUT_OFF)
            except PTPError:
                pass
            try:
                self.set_property(PROP_EVF_MODE, 0)
            except PTPError:
                pass
            self._live_view_active = False
            logger.info("Canon Live View stopped.")

    def keep_alive(self) -> None:
        """Send 0x911D KeepDeviceOn to prevent Canon auto-power-off / EVF timeout."""
        with self._lock:
            if not self.is_connected:
                return
            try:
                self._transport.transaction(OC_CANON_KEEP_DEVICE_ON, timeout_ms=1000)
                self._last_keepalive = time.monotonic()
            except PTPError as exc:
                logger.debug("KeepDeviceOn (0x911D) warning: %s", exc)

    def drain_events(self) -> bytes:
        """Poll Canon's internal event queue (0x9116) and update live property state."""
        with self._lock:
            if not self.is_connected:
                return b""
            try:
                resp = self._transport.transaction(OC_CANON_GET_EVENT, timeout_ms=1000)
                self._last_event_drain = time.monotonic()
                if resp.data:
                    self._parse_events(resp.data)
                return resp.data
            except PTPError:
                return b""

    def _parse_events(self, raw: bytes) -> None:
        """Parse Canon 0xC189 (current value) and 0xC18A (valid choice list) events."""
        pos = 0
        changed = False
        total = len(raw)

        while pos + 8 <= total:
            size, ev_type = struct.unpack_from("<II", raw, pos)
            if size < 8 or pos + size > total:
                break

            if ev_type == EC_CANON_PROP_VALUE_CHANGED and size >= 16:
                prop, val = struct.unpack_from("<II", raw, pos + 8)
                if prop == PROP_AE_MODE:
                    self._props.ae_mode_code = val
                    self._props.ae_mode_label = format_prop_value(PROP_AE_MODE, val)
                    changed = True
                elif prop == PROP_ISO:
                    self._props.iso_current = val
                    changed = True
                elif prop == PROP_SHUTTER_SPEED:
                    self._props.shutter_current = val
                    changed = True
                elif prop == PROP_APERTURE:
                    self._props.aperture_current = val
                    changed = True
                elif prop == PROP_WHITE_BALANCE:
                    self._props.wb_current = val
                    changed = True
                elif prop == PROP_BATTERY_LEVEL:
                    self._props.battery_raw = val
                    lbl, low = format_battery_level(val)
                    self._props.battery_label = lbl
                    self._props.battery_low = low
                    changed = True

            elif ev_type == EC_CANON_AVAIL_LIST_CHANGED and size >= 20:
                prop, _dtype, count = struct.unpack_from("<III", raw, pos + 8)
                if count <= 256 and pos + 20 + count * 4 <= pos + size:
                    vals = struct.unpack_from(f"<{count}I", raw, pos + 20)
                    choices = [(v, format_prop_value(prop, v)) for v in vals]
                    if prop == PROP_ISO:
                        self._props.iso_choices = choices
                        changed = True
                    elif prop == PROP_SHUTTER_SPEED:
                        self._props.shutter_choices = choices
                        changed = True
                    elif prop == PROP_APERTURE:
                        self._props.aperture_choices = choices
                        changed = True
                    elif prop == PROP_WHITE_BALANCE:
                        self._props.wb_choices = choices
                        changed = True

            pos += size

        if changed:
            self._props.version += 1

    def grab_evf_jpeg(self) -> Optional[bytes]:
        """Pull the next Live View JPEG frame over USB (0x9153)."""
        with self._lock:
            if not self.is_connected or not self._live_view_active:
                return None

            now = time.monotonic()
            if now - self._last_keepalive >= 12.0:
                self.keep_alive()
            if now - self._last_event_drain >= 2.0:
                self.drain_events()

            resp = self._transport.transaction(
                OC_CANON_GET_VIEWFINDER_DATA,
                params=(0x00100000,),
                timeout_ms=2500,
            )

            if resp.code in (CANON_RC_NOT_READY, PTP_RC_DEVICE_BUSY):
                return None
            if resp.code != PTP_RC_OK:
                raise PTPError(
                    f"GetViewFinderData failed with code 0x{resp.code:04X}",
                    code=resp.code,
                )
            return extract_jpeg_from_evf(resp.data)

    # --- Camera exposure & focus controls (direct raw Canon APEX code) ---

    def set_iso_code(self, code: int) -> None:
        self.set_property(PROP_ISO, code)

    def set_shutter_code(self, code: int) -> None:
        self.set_property(PROP_SHUTTER_SPEED, code)

    def set_aperture_code(self, code: int) -> None:
        self.set_property(PROP_APERTURE, code)

    def set_white_balance_code(self, code: int) -> None:
        self.set_property(PROP_WHITE_BALANCE, code)

    def trigger_autofocus(
        self,
        duration_s: float = 2.2,
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Run non-blocking Live View contrast autofocus and cleanly release with 0x9160."""
        with self._lock:
            if not self.is_connected or not self._live_view_active:
                return
            try:
                self._transport.transaction(OC_CANON_AF_CANCEL, timeout_ms=1500)
            except PTPError:
                pass
            self.drain_events()

            resp = self._transport.transaction(OC_CANON_DO_AF, timeout_ms=3500)
            if resp.code == PTP_RC_DEVICE_BUSY:
                time.sleep(0.15)
                resp = self._transport.transaction(OC_CANON_DO_AF, timeout_ms=3500)
            if resp.code not in (PTP_RC_OK, PTP_RC_DEVICE_BUSY):
                raise PTPError(f"Autofocus (0x9154) returned 0x{resp.code:04X}", code=resp.code)

        try:
            deadline = time.monotonic() + duration_s
            while time.monotonic() < deadline:
                if cancel_event is not None and cancel_event.is_set():
                    break
                if not self.is_connected or not self._live_view_active:
                    return
                time.sleep(0.08)
        finally:
            with self._lock:
                if not self.is_connected:
                    return
                for _ in range(3):
                    try:
                        cancel_resp = self._transport.transaction(
                            OC_CANON_AF_CANCEL, timeout_ms=1500
                        )
                        if cancel_resp.code != PTP_RC_DEVICE_BUSY:
                            break
                        time.sleep(0.12)
                    except PTPError:
                        break
                self.drain_events()
                self.keep_alive()

    def drive_focus(self, direction: str, step: int = 2) -> None:
        """Nudge lens focus ring manually during Live View ('near' or 'far', step 1..3)."""
        table = {
            ("near", 1): LENS_NEAR_1,
            ("near", 2): LENS_NEAR_2,
            ("near", 3): LENS_NEAR_3,
            ("far", 1): LENS_FAR_1,
            ("far", 2): LENS_FAR_2,
            ("far", 3): LENS_FAR_3,
        }
        code = table.get((direction, max(1, min(3, step))), LENS_NEAR_2)
        with self._lock:
            if not self.is_connected or not self._live_view_active:
                return
            self._transport.transaction(OC_CANON_DRIVE_LENS, params=(code,))

    @staticmethod
    def _check_ok(resp, op_name: str) -> None:
        if resp.code != PTP_RC_OK:
            raise PTPError(f"{op_name} failed (PTP code 0x{resp.code:04X})", code=resp.code)

    @staticmethod
    def _parse_device_info_model(data: bytes) -> Optional[str]:
        """Extract UTF-16LE model string from standard PTP DeviceInfo dataset."""
        try:
            for needle in ("Canon EOS", "Canon PowerShot", "Canon"):
                marker = needle.encode("utf-16-le")
                idx = data.rfind(marker)
                if idx < 0:
                    continue
                chars = bytearray()
                pos = idx
                while pos + 1 < len(data):
                    pair = data[pos : pos + 2]
                    if pair == b"\x00\x00":
                        break
                    chars.extend(pair)
                    pos += 2
                text = chars.decode("utf-16-le", errors="ignore").strip()
                if len(text) >= 5 and text != "Canon Inc.":
                    return text
            return None
        except Exception:
            return None
