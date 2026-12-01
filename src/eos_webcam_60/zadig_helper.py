"""Self-contained Zadig (libwdi) downloader and launcher for Windows WinUSB setup.

Works identically both when running from Python source and from a frozen PyInstaller .exe.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from pathlib import Path

GITHUB_RELEASE_API = "https://api.github.com/repos/pbatard/libwdi/releases/latest"


def get_tools_dir(project_root: Path) -> Path:
    """Return a writable directory to store the downloaded Zadig executable."""
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        path = Path(local_app) / "EOS-Webcam-60" / "tools"
    else:
        path = project_root / "tools"
    path.mkdir(parents=True, exist_ok=True)
    return path


def download_and_launch_zadig(project_root: Path) -> Path:
    """Download the latest official Zadig release from GitHub if needed and launch it."""
    tools_dir = get_tools_dir(project_root)

    # Also check legacy repo tools/ directory if present
    candidates = list(tools_dir.glob("zadig-*.exe"))
    legacy_dir = project_root / "tools"
    if legacy_dir.exists():
        candidates.extend(legacy_dir.glob("zadig-*.exe"))

    if candidates:
        zadig_path = max(candidates, key=lambda p: p.stat().st_mtime)
    else:
        req = urllib.request.Request(
            GITHUB_RELEASE_API,
            headers={"User-Agent": "EOS-Webcam-60"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            release = json.loads(resp.read().decode("utf-8"))

        asset_url = None
        asset_name = None
        for asset in release.get("assets", []):
            name = asset.get("name", "")
            if name.lower().startswith("zadig-") and name.lower().endswith(".exe"):
                asset_url = asset.get("browser_download_url")
                asset_name = name
                break

        if not asset_url or not asset_name:
            raise RuntimeError("Could not find Zadig executable in latest libwdi GitHub release.")

        zadig_path = tools_dir / asset_name
        dl_req = urllib.request.Request(asset_url, headers={"User-Agent": "EOS-Webcam-60"})
        with urllib.request.urlopen(dl_req, timeout=60) as dl_resp:
            zadig_path.write_bytes(dl_resp.read())

    # Launch via Windows Explorer so Windows handles the UAC prompt natively
    subprocess.Popen(["explorer.exe", str(zadig_path)])
    return zadig_path
