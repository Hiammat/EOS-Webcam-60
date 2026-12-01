"""USB / WinUSB driver and Virtual Camera diagnostics."""

from __future__ import annotations

from dataclasses import dataclass

from .ptp_transport import DiscoveredCamera, list_canon_usb_devices
from .virtual_cam import VirtualCamera


@dataclass
class DiagnosticReport:
    cameras: list[DiscoveredCamera]
    vcam_ok: bool
    vcam_device: str
    vcam_error: str = ""


def run_diagnostics() -> DiagnosticReport:
    """Check connected Canon USB devices (via libusb) and Virtual Camera availability."""
    try:
        cameras = list_canon_usb_devices()
    except Exception:
        cameras = []

    vcam_ok = False
    vcam_device = ""
    vcam_error = ""
    try:
        with VirtualCamera(width=1280, height=720, fps=60) as cam:
            vcam_ok = True
            vcam_device = cam.device
    except Exception as exc:
        vcam_error = str(exc)

    return DiagnosticReport(
        cameras=cameras,
        vcam_ok=vcam_ok,
        vcam_device=vcam_device,
        vcam_error=vcam_error,
    )


def format_report(report: DiagnosticReport, lang: str = "en") -> str:
    """Format a human-readable diagnostic summary in English or Italian."""
    if lang == "it":
        lines = ["=== EOS Webcam 60 — Diagnostica ==="]
        if not report.cameras:
            lines.append("• Fotocamera Canon USB: Nessuna rilevata (accendi e collega la Canon EOS via USB).")
        else:
            for cam in report.cameras:
                status = (
                    "OK (WinUSB / libusb pronto)"
                    if cam.accessible
                    else f"Serve driver WinUSB ({cam.error})"
                )
                lines.append(
                    f"• Canon rilevata: {cam.product_name} "
                    f"[VID=0x{cam.vendor_id:04X}, PID=0x{cam.product_id:04X}] -> {status}"
                )
        if report.vcam_ok:
            lines.append(f"• Webcam Virtuale: PRONTA ({report.vcam_device})")
        else:
            lines.append(f"• Webcam Virtuale: NON DISPONIBILE ({report.vcam_error})")
        return "\n".join(lines)

    lines = ["=== EOS Webcam 60 — Diagnostics ==="]
    if not report.cameras:
        lines.append("• Canon USB Camera: None detected (power on and connect your Canon EOS via USB).")
    else:
        for cam in report.cameras:
            status = (
                "OK (WinUSB / libusb ready)"
                if cam.accessible
                else f"Needs WinUSB driver ({cam.error})"
            )
            lines.append(
                f"• Canon detected: {cam.product_name} "
                f"[VID=0x{cam.vendor_id:04X}, PID=0x{cam.product_id:04X}] -> {status}"
            )

    if report.vcam_ok:
        lines.append(f"• Virtual Webcam: READY ({report.vcam_device})")
    else:
        lines.append(f"• Virtual Webcam: NOT AVAILABLE ({report.vcam_error})")
    return "\n".join(lines)
