"""Pure open-source USB PTP (Picture Transfer Protocol) transport over libusb/WinUSB.

Zero proprietary SDK dependencies. Works with any PTP-capable USB camera
(tuned for Canon EOS USB 2.0 Hi-Speed cameras such as the EOS 1100D / Rebel T3).
"""

from __future__ import annotations

import logging
import struct
from dataclasses import dataclass
from typing import Iterable, Optional

import usb.core
import usb.util

try:
    import libusb_package
except ImportError:  # pragma: no cover
    libusb_package = None

logger = logging.getLogger(__name__)

# Canon USB Vendor ID
CANON_VENDOR_ID = 0x04A9

# USB Still Image Capture (PTP) class
USB_CLASS_IMAGE = 0x06

# PTP Container Types
PTP_CONTAINER_COMMAND = 1
PTP_CONTAINER_DATA = 2
PTP_CONTAINER_RESPONSE = 3
PTP_CONTAINER_EVENT = 4

# Standard PTP Response Codes
PTP_RC_OK = 0x2001
PTP_RC_GENERAL_ERROR = 0x2002
PTP_RC_SESSION_NOT_OPEN = 0x2003
PTP_RC_INVALID_TRANSACTION_ID = 0x2004
PTP_RC_OPERATION_NOT_SUPPORTED = 0x2005
PTP_RC_PARAMETER_NOT_SUPPORTED = 0x2006
PTP_RC_INCOMPLETE_TRANSFER = 0x2007
PTP_RC_DEVICE_BUSY = 0x2019
PTP_RC_SESSION_ALREADY_OPEN = 0x201E

# Canon EOS Vendor Response Codes
CANON_RC_NOT_READY = 0xA102


class PTPError(RuntimeError):
    """Error raised when a PTP transaction or USB transfer fails."""

    def __init__(self, message: str, code: Optional[int] = None) -> None:
        super().__init__(message)
        self.code = code


class WinUSBDriverError(PTPError):
    """Raised when a Canon USB device is found but not bound to WinUSB/libusb."""


@dataclass
class PTPResponse:
    """Result of a single PTP transaction."""

    code: int
    tx_id: int
    params: tuple[int, ...] = ()
    data: bytes = b""


@dataclass
class DiscoveredCamera:
    """Basic USB metadata for a detected Canon camera."""

    vendor_id: int
    product_id: int
    bus: Optional[int]
    address: Optional[int]
    product_name: str
    manufacturer: str
    accessible: bool
    error: str = ""


def _get_usb_backend():
    """Return a libusb1 backend, preferring the bundled libusb-package DLL on Windows."""
    if libusb_package is not None:
        backend = libusb_package.get_libusb1_backend()
        if backend is not None:
            return backend
    import usb.backend.libusb1

    return usb.backend.libusb1.get_backend()


def list_canon_usb_devices() -> list[DiscoveredCamera]:
    """Scan the USB bus for Canon devices and check whether libusb can access them."""
    backend = _get_usb_backend()
    if backend is None:
        raise PTPError("libusb backend is not available. Install 'libusb-package' or libusb-1.0.")

    results: list[DiscoveredCamera] = []
    devices = list(usb.core.find(find_all=True, idVendor=CANON_VENDOR_ID, backend=backend))
    for dev in devices:
        manufacturer = "Canon"
        product = f"Canon USB Device (0x{dev.idProduct:04X})"
        accessible = True
        error = ""
        try:
            if dev.iManufacturer:
                manufacturer = usb.util.get_string(dev, dev.iManufacturer) or manufacturer
            if dev.iProduct:
                product = usb.util.get_string(dev, dev.iProduct) or product
        except usb.core.USBError as exc:
            accessible = False
            error = str(exc)

        results.append(
            DiscoveredCamera(
                vendor_id=dev.idVendor,
                product_id=dev.idProduct,
                bus=getattr(dev, "bus", None),
                address=getattr(dev, "address", None),
                product_name=product,
                manufacturer=manufacturer,
                accessible=accessible,
                error=error,
            )
        )
    return results


class PTPUSBTransport:
    """Low-level USB Bulk PTP transport layer."""

    BULK_READ_CHUNK = 262_144  # 256 KB reads maximize USB 2.0 Hi-Speed throughput

    def __init__(
        self,
        vendor_id: int = CANON_VENDOR_ID,
        product_id: Optional[int] = None,
        timeout_ms: int = 3000,
    ) -> None:
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.timeout_ms = timeout_ms
        self._dev: Optional[usb.core.Device] = None
        self._intf = None
        self._ep_in = None
        self._ep_out = None
        self._ep_int = None
        self._tx_id: int = 0
        self._kernel_detached = False

    @property
    def is_connected(self) -> bool:
        return self._dev is not None and self._ep_in is not None and self._ep_out is not None

    def open(self) -> str:
        """Open the USB device, claim the PTP interface, and locate bulk endpoints."""
        backend = _get_usb_backend()
        if backend is None:
            raise PTPError("libusb backend is not available.")

        find_kwargs = {"idVendor": self.vendor_id, "backend": backend}
        if self.product_id is not None:
            find_kwargs["idProduct"] = self.product_id

        dev = usb.core.find(**find_kwargs)
        if dev is None:
            raise PTPError(
                "No Canon camera detected via USB. "
                "Make sure your EOS camera is powered on and connected via USB."
            )

        self._dev = dev

        # Detach kernel driver on Linux/macOS if needed
        try:
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
                self._kernel_detached = True
        except (NotImplementedError, usb.core.USBError):
            pass

        try:
            dev.set_configuration()
        except usb.core.USBError as exc:
            err_msg = str(exc)
            self._dev = None
            if "not supported" in err_msg.lower() or "access" in err_msg.lower() or exc.errno in (12, 13):
                raise WinUSBDriverError(
                    "Canon camera detected, but the WinUSB driver is not installed yet. "
                    "Click 'Setup WinUSB Driver (Zadig)' to bind WinUSB to your camera."
                ) from exc
            raise PTPError(f"Failed to configure USB device: {exc}") from exc

        cfg = dev.get_active_configuration()
        # Prefer Still Image (PTP) interface class 0x06, fallback to first interface
        intf = None
        for candidate in cfg:
            if candidate.bInterfaceClass == USB_CLASS_IMAGE:
                intf = candidate
                break
        if intf is None:
            intf = cfg[(0, 0)]

        self._intf = intf
        try:
            usb.util.claim_interface(dev, intf.bInterfaceNumber)
        except usb.core.USBError as exc:
            self._dev = None
            raise WinUSBDriverError(
                f"Cannot claim USB interface ({exc}). "
                "Close Canon EOS Utility / EOS Webcam Utility and verify the WinUSB driver."
            ) from exc

        for ep in intf:
            ep_type = usb.util.endpoint_type(ep.bmAttributes)
            ep_dir = usb.util.endpoint_direction(ep.bEndpointAddress)
            if ep_type == usb.util.ENDPOINT_TYPE_BULK:
                if ep_dir == usb.util.ENDPOINT_IN:
                    self._ep_in = ep
                elif ep_dir == usb.util.ENDPOINT_OUT:
                    self._ep_out = ep
            elif ep_type == usb.util.ENDPOINT_TYPE_INTR and ep_dir == usb.util.ENDPOINT_IN:
                self._ep_int = ep

        if self._ep_in is None or self._ep_out is None:
            self.close()
            raise PTPError("USB Bulk IN/OUT endpoints were not found on the camera.")

        # Clear any stale halts on bulk pipes and drain leftover unread bytes
        for ep in (self._ep_in, self._ep_out):
            try:
                dev.clear_halt(ep.bEndpointAddress)
            except usb.core.USBError:
                pass
        self.drain_bulk_in()

        self._tx_id = 0
        try:
            product_name = usb.util.get_string(dev, dev.iProduct) or f"Canon 0x{dev.idProduct:04X}"
        except usb.core.USBError:
            product_name = f"Canon 0x{dev.idProduct:04X}"

        logger.info("Connected to USB PTP device: %s (PID=0x%04X)", product_name, dev.idProduct)
        return product_name

    def drain_bulk_in(self) -> None:
        """Flush any leftover bytes sitting in the camera's Bulk IN buffer."""
        if self._ep_in is None:
            return
        for _ in range(4):
            try:
                data = self._ep_in.read(self.BULK_READ_CHUNK, timeout=40)
                if not data:
                    break
            except usb.core.USBError:
                break

    def reset_device(self) -> None:
        """Issue a USB bus reset to recover from a stuck PTP session (e.g. Errno 10060)."""
        if self._dev is None:
            return
        try:
            logger.warning("Resetting Canon USB device to recover PTP state...")
            self._dev.reset()
        except usb.core.USBError as exc:
            logger.debug("USB reset notice: %s", exc)
        finally:
            self.close()

    def close(self) -> None:
        """Release USB interface and resources safely."""
        if self._dev is not None:
            try:
                if self._intf is not None:
                    usb.util.release_interface(self._dev, self._intf.bInterfaceNumber)
            except usb.core.USBError:
                pass
            try:
                if self._kernel_detached:
                    self._dev.attach_kernel_driver(0)
            except (NotImplementedError, usb.core.USBError):
                pass
            try:
                usb.util.dispose_resources(self._dev)
            except usb.core.USBError:
                pass

        self._dev = None
        self._intf = None
        self._ep_in = None
        self._ep_out = None
        self._ep_int = None
        self._kernel_detached = False

    def _next_tx_id(self) -> int:
        self._tx_id += 1
        if self._tx_id > 0xFFFFFFFE:
            self._tx_id = 1
        return self._tx_id

    def _read_container(self, timeout_ms: Optional[int] = None) -> tuple[int, int, int, bytes]:
        """Read one complete PTP container from the Bulk IN endpoint."""
        assert self._ep_in is not None
        timeout = timeout_ms or self.timeout_ms

        first = bytes(self._ep_in.read(self.BULK_READ_CHUNK, timeout=timeout))
        if len(first) < 12:
            raise PTPError(f"Truncated PTP container ({len(first)} bytes received).")

        total_len, ctype, code, tx_id = struct.unpack_from("<IHHI", first, 0)
        if total_len < 12:
            raise PTPError(f"Invalid PTP container length: {total_len}")

        if len(first) >= total_len:
            return ctype, code, tx_id, first[12:total_len]

        buf = bytearray(total_len)
        received = len(first)
        buf[:received] = first

        while received < total_len:
            remaining = total_len - received
            chunk_size = max(remaining, self._ep_in.wMaxPacketSize)
            chunk_size = min(chunk_size, self.BULK_READ_CHUNK)
            chunk = bytes(self._ep_in.read(chunk_size, timeout=timeout))
            if not chunk:
                raise PTPError("PTP transfer ended prematurely.")
            take = min(len(chunk), total_len - received)
            buf[received : received + take] = chunk[:take]
            received += take

        return ctype, code, tx_id, bytes(buf[12:total_len])

    def transaction(
        self,
        opcode: int,
        params: Iterable[int] = (),
        data_out: Optional[bytes] = None,
        tx_id_override: Optional[int] = None,
        timeout_ms: Optional[int] = None,
    ) -> PTPResponse:
        """Execute a complete PTP Command -> [Data] -> Response transaction."""
        if not self.is_connected:
            raise PTPError("USB PTP transport is not connected.")

        assert self._ep_out is not None
        timeout = timeout_ms or self.timeout_ms
        param_tuple = tuple(params)
        tx_id = tx_id_override if tx_id_override is not None else self._next_tx_id()

        # 1. Command phase
        cmd_len = 12 + 4 * len(param_tuple)
        cmd_pkt = struct.pack(
            f"<IHHI{len(param_tuple)}I",
            cmd_len,
            PTP_CONTAINER_COMMAND,
            opcode,
            tx_id,
            *param_tuple,
        )
        try:
            self._ep_out.write(cmd_pkt, timeout=timeout)

            # 2. Optional host-to-camera Data phase
            if data_out is not None:
                data_len = 12 + len(data_out)
                data_pkt = (
                    struct.pack("<IHHI", data_len, PTP_CONTAINER_DATA, opcode, tx_id)
                    + data_out
                )
                self._ep_out.write(data_pkt, timeout=timeout)

            # 3. Camera-to-host Data (optional) + Response phase
            data_in = b""
            ctype, code, resp_tx, payload = self._read_container(timeout_ms=timeout)
            if ctype == PTP_CONTAINER_DATA:
                data_in = payload
                ctype, code, resp_tx, payload = self._read_container(timeout_ms=timeout)

            if ctype != PTP_CONTAINER_RESPONSE:
                raise PTPError(
                    f"Expected PTP Response container (3), got type {ctype} (code=0x{code:04X})."
                )

            resp_params = ()
            if payload and len(payload) % 4 == 0:
                resp_params = struct.unpack(f"<{len(payload) // 4}I", payload)

            return PTPResponse(code=code, tx_id=resp_tx, params=resp_params, data=data_in)

        except usb.core.USBError as exc:
            raise PTPError(f"USB error during opcode 0x{opcode:04X}: {exc}") from exc
