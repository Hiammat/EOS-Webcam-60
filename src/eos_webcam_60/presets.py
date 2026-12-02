"""User preset storage (JSON in %LOCALAPPDATA%\\EOS-Webcam-60\\presets.json)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional


@dataclass
class StudioPreset:
    """Saved framing, upscaling, color, interpolation, and optional camera exposure settings."""

    name: str
    mode: str = "optical_flow"
    width: int = 1280
    height: int = 720
    upscaler: str = "fsr"
    fsr_sharpness: float = 0.55
    mirror: bool = True
    crop_16_9: bool = True
    rotation: int = 0
    zoom: float = 1.0
    pan_x: float = 0.0
    pan_y: float = 0.0
    brightness: int = 0
    contrast: float = 1.0
    saturation: float = 1.0
    warmth: int = 0
    iso_code: Optional[int] = None
    shutter_code: Optional[int] = None
    aperture_code: Optional[int] = None
    wb_code: Optional[int] = None


def _presets_file(create_dir: bool = False) -> Path:
    base = os.environ.get("LOCALAPPDATA")
    folder = Path(base) / "EOS-Webcam-60" if base else Path.home() / ".eos-webcam-60"
    if create_dir:
        folder.mkdir(parents=True, exist_ok=True)
    return folder / "presets.json"


def load_presets() -> dict[str, StudioPreset]:
    try:
        path = _presets_file(create_dir=False)
        if not path.exists():
            return {}
        raw = json.loads(path.read_text(encoding="utf-8"))
        out: dict[str, StudioPreset] = {}
        for name, item in raw.items():
            if isinstance(item, dict):
                valid_fields = {k: v for k, v in item.items() if k in StudioPreset.__dataclass_fields__}
                valid_fields["name"] = name
                out[name] = StudioPreset(**valid_fields)
        return out
    except Exception:
        return {}


def save_presets(presets: dict[str, StudioPreset]) -> None:
    path = _presets_file(create_dir=True)
    payload = {name: asdict(preset) for name, preset in presets.items()}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
