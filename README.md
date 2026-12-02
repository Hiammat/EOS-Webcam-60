# EOS Webcam 60

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/Hiammat/EOS-Webcam-60)](https://github.com/Hiammat/EOS-Webcam-60/releases)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6.svg)](#quick-start)

**100% open-source Canon EOS USB Live View → 60 FPS Virtual Webcam** for **Discord, Google Meet, Zoom, Teams, and OBS** — engineered with **0.00% GPU gaming modes** and zero proprietary Canon SDK files.

---

## Highlights

* **Zero Proprietary Canon DLLs** — Pure Python USB PTP (`pyusb` + `libusb`) tested on **Canon EOS 1100D (Rebel T3)** (~30 FPS native USB Live View → locked **60.0 FPS** output).
* **0.00% GPU Gaming Modes & Auto Game-Mode** — Decoupled 3-thread pipeline (*USB Capture* / *Async DIS Flow* / *60 Hz Output*) with automatic switch to *Gaming / Eco* when a game launches.
* **Lightweight CPU Upscaling (FSR 1.0 RCAS)** — Fast Bilinear, Sharp Lanczos, or ring-free **FSR 1.0 RCAS** contrast-adaptive sharpening (~1.5% CPU at 720p, **0.00% GPU**).
* **Studio Framing & Camera Controls** — Real-time Mode Dial, ISO, Shutter, Aperture, White Balance, Battery badge (`0xD111`), repeatable Live View AF, Focus Peaking & Grid (local preview only), Digital Zoom + Pan/Tilt, Rotation, Color Grading, Privacy Pause card, and saveable **Presets**.
* **Built for Long Calls** — Automatic `KeepDeviceOn` (`0x911D`), camera LCD off by default, USB reset recovery, Windows autostart, and optional minimize-to-tray.
* **Studio Dark UI (EN / IT)** — Clean 2-card inspector, dedicated Settings dialog, first-run language picker, and built-in Zadig WinUSB guide.

---

## Quick Start

### Standalone `.exe` (Recommended — No Python Required)
1. Install **[OBS Studio](https://obsproject.com/)** (provides the *OBS Virtual Camera* device).
2. Download and run **`EOS-Webcam-60.exe`** from **[Releases](https://github.com/Hiammat/EOS-Webcam-60/releases)**.
3. Follow the first-run **Zadig WinUSB** guide *(one-time, 100% reversible via Device Manager)*.
4. Click **Virtual Cam: LIVE** and choose **OBS Virtual Camera** in Discord / Meet / Zoom.

### Run From Source / Build `.exe`
```powershell
git clone https://github.com/Hiammat/EOS-Webcam-60.git
cd EOS-Webcam-60
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

# Launch app (or double-click run.bat)
$env:PYTHONPATH = "src"; .\.venv\Scripts\python -m eos_webcam_60

# Optional: build standalone dist\EOS-Webcam-60.exe
.\scripts\build_exe.ps1
```

*(Optional DirectML AI mode: install `requirements-ai.txt` and place a compatible RIFE ONNX model at `models/rife.onnx`.)*

---

## Benchmarks (Under Simulated Gaming Load)

Measured with a live **Canon EOS 1100D** streaming to **OBS Virtual Camera** alongside **OCCT 3D Adaptive (~84% GPU load)** and **6 simulated gaming CPU workers (~51.5% baseline CPU)** — isolated background pipeline (equivalent to minimized-to-tray gaming):

| Mode | Resolution | App GPU % | App CPU % (Avg / Peak) | RAM | USB Native | Output FPS (Avg / Min) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Gaming / Eco** | `1280×720` | **0.00%** | **5.5%** / 6.9% | 63 MB | 30.0 fps | **60.0** / 60.0 fps |
| **Soft Blend 60 FPS** | `1280×720` | **0.00%** | **6.0%** / 8.9% | 66 MB | 30.0 fps | **60.0** / 60.0 fps |
| **Smooth 60 FPS · DIS Flow** | `1280×720` | **0.00%** | **16.4%** / 20.2% | 95 MB | 30.0 fps | **60.0** / 60.0 fps |
| **Smooth 60 FPS · DIS Flow** | `1920×1080` | **0.00%** | **20.3%** / 25.2% | 156 MB | 30.0 fps | **60.0** / 59.1 fps |

**Test Bench:** Ryzen 7 7800X3D (8C/16T) · Radeon RX 7900 XT (Driver `32.0.31041.1004`) · 32 GB RAM · Windows 11 Pro (`26200`) · 8 s warm-up + 35 s sampling per mode (`psutil` + Windows `\GPU Engine(pid_*)\Utilization Percentage`). Keeping the preview window visible adds ~0.5–1% DWM GPU overhead; minimizing to tray keeps GPU at **0.00%**.

Reproduce locally: `.\.venv\Scripts\python scripts/benchmark_impact.py --warmup 8 --duration 35`

---

## Notes
* **Mode Dial:** Set your camera dial to **M**, **Av**, or **Tv** to unlock manual Aperture/Shutter controls; automatic modes (`A-DEP`, `Auto`, `P`) lock them by firmware.
* **Autofocus:** Older EOS DSLRs use Live View contrast AF (~1.5–2.2 s sweep). Ensure your lens switch is on **AF**, or use the **Near / Far** manual focus buttons for instant desk lock.
* **Long Sessions:** Set *Auto Power Off → Off* in the camera's physical menu for multi-hour streams.

---

## License & Credits

Licensed under **GNU GPL v3.0 or later ([LICENSE](LICENSE))**. All third-party dependencies (*PySide6/Qt, OpenCV, NumPy, PyUSB, libusb-package/libusb, PyInstaller*) are used unmodified; full copyright and license notices are in **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)** (also inside the app under *Settings → View Third-Party Licenses*).

*Canon, EOS, and Rebel are registered trademarks of Canon Inc. AMD, Ryzen, Radeon, and FidelityFX are trademarks of Advanced Micro Devices, Inc. OBS and OBS Studio are trademarks of Wizards of OBS, LLC. This project is independent and not affiliated with Canon Inc. or AMD.*
