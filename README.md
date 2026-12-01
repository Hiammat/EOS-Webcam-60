# EOS Webcam 60

**100% open-source Canon EOS USB Live View → 60 FPS Virtual Webcam** for **Discord, Google Meet, Zoom, Teams, and OBS** — built and tested on the **Canon EOS 1100D (Rebel T3)** with **0% GPU gaming modes**, bilingual **English / Italian UI**, and standalone Windows `.exe` builds.

> Zero proprietary Canon EDSDK DLLs. Pure open-source USB PTP (`pyusb` + `libusb`), decoupled 3-thread 60 FPS motion synthesis, and clean-room OBS Virtual Camera IPC output.

---

## Why This Exists

Older Canon EOS DSLRs (like the **EOS 1100D / DIGIC 4**) natively stream Live View over USB 2.0 at **`1056 × 704` @ ~25–30 FPS** (a hardware limit of the camera's processor and USB 2.0 PTP polling). Official utilities either dropped support for older bodies or put higher quality behind a paid subscription.

**EOS Webcam 60** talks directly to the camera over open-source USB PTP, keeps Live View awake indefinitely, and outputs a locked **60.0 FPS 16:9 (720p / 1080p)** virtual webcam stream engineered to **keep your GPU free while gaming**:

| Mode | GPU Usage | CPU Usage | Best For |
| :--- | :---: | :---: | :--- |
| **Gaming / Eco** | **0%** | ~1–2% | Heavy gaming + Discord, lowest latency |
| **Smooth 60 FPS CPU (DIS Flow)** | **0%** | ~5–8% | **Smooth 60 FPS even while gaming** (100% GPU free) |
| **Soft Blend 60 FPS** | **0%** | ~2–3% | Gentle motion smoothing with minimal CPU |
| **Ultra Smooth 60 FPS AI (DirectML)** | ~2–4% | ~2% | Video calls & interviews *(optional RIFE ONNX model)* |

---

## Features

* **100% Open-Source Canon EOS PTP Transport**: Pure `pyusb` + `libusb` implementation (`0x9114`, `0x9115`, `0x9110`, `0x9153`, `0x911D`, `0x9154`, `0x9160`, `0x9155`) with automatic USB pipe reset recovery.
* **3-Thread Decoupled 60 FPS Engine**: USB capture, asynchronous optical flow precomputation, and the 60.0 Hz virtual camera pacer run on independent threads for rock-solid 60.0 FPS output.
* **Dynamic Canon Exposure Sync**: Parses live `0xC189` / `0xC18A` PTP events so **Mode Dial, ISO, Shutter Speed, Aperture, and White Balance** automatically match the exact values supported by your camera and attached lens.
* **No 30-Minute Shutoff**: Periodic `KeepDeviceOn` (`0x911D`) pings prevent camera auto-sleep *(also recommended: set Auto Power Off → Off in your camera menu)*.
* **Camera LCD Off by Default**: Routes EVF directly to PC (`0x02`) to reduce sensor heat and battery drain.
* **Repeatable Live View Autofocus & Manual Focus**: Non-blocking Live View AF (`0x9154` + `0x9160`) plus 2×2 Fast/Fine manual focus nudge buttons.
* **Bilingual UI (English & Italian)** with first-run language picker, first-run Zadig driver setup guide, and live flag dropdown in settings.
* **Configurable Minimize-to-Tray**: Choose whether closing the window quits cleanly or keeps streaming quietly in the system tray.
* **Standalone Windows `.exe`**: Ready to download from [Releases](https://github.com/Hiammat/EOS-Webcam-60/releases) or build locally in one command.

---

## Requirements

* **Windows 10 / 11** (64-bit)
* **OBS Studio** installed *(provides the **OBS Virtual Camera** DirectShow device)*
* **Windows USB Driver**: **WinUSB** bound to your Canon EOS camera via **Zadig** *(guided automatically on first launch; 100% reversible)*
* **Python 3.11+** *(only needed if running from source or building the `.exe`)*

---

## Quick Start

### Option A — Download Standalone `.exe` (No Python Required)
1. Download **`EOS-Webcam-60.exe`** from the latest [GitHub Release](https://github.com/Hiammat/EOS-Webcam-60/releases).
2. Double-click `EOS-Webcam-60.exe`.
3. Follow the built-in first-run language selector and **Zadig WinUSB** setup guide.
4. Click **Virtual Camera: ON** and select **OBS Virtual Camera** in Discord, Google Meet, or Zoom.

### Option B — Run From Source

```powershell
git clone https://github.com/Hiammat/EOS-Webcam-60.git
cd EOS-Webcam-60
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

Double-click `run.bat`, or run from a terminal:
```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m eos_webcam_60
```

CLI diagnostics (USB + Virtual Camera check):
```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m eos_webcam_60 --check
```

### Build Standalone Windows `.exe`

```powershell
.\scripts\build_exe.ps1
```

This builds a self-contained single executable at **`dist\EOS-Webcam-60.exe`** (bundling `libusb-1.0.dll`, Qt UI, OpenCV, and license notices).

---

## Optional AI Interpolation (DirectML — AMD / NVIDIA / Intel)

```powershell
.\.venv\Scripts\pip install -r requirements-ai.txt
```

Place a compatible RIFE ONNX model at `models/rife.onnx` and select **Ultra Smooth 60 FPS AI (DirectML GPU)** in the app.

---

## Notes on Hardware Limits & Autofocus
* **USB Native FPS vs Output FPS**: On DIGIC 4 cameras like the EOS 1100D, the camera physically delivers ~25–30 real JPEG frames/second over USB 2.0 (shown in **USB Native**). EOS Webcam 60 synthesizes a steady **60.0 FPS** stream on **Output**.
* **Live View Autofocus**: Older Canon DSLRs use contrast-detect AF during Live View, which needs decent subject lighting/contrast and takes ~1.5–2.2s to sweep and lock. Make sure your lens switch is set to **AF**, or use the **Near / Far (Fast & Fine)** manual focus buttons for instant focus at desk distance.

---

## License & Third-Party Credits

This project is licensed under the **GNU General Public License v3.0 or later (GPL-3.0-or-later)** — see [LICENSE](LICENSE).

All third-party open-source dependencies are used **unmodified** from their upstream releases and are fully documented with copyright notices and license links in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) (also accessible inside the app via **About & Licenses**):

* **PySide6 / shiboken6 (Qt for Python)** — LGPL-3.0-only / GPL-3.0-only (The Qt Company Ltd.)
* **OpenCV (`opencv-python`)** — Apache-2.0 (OpenCV Team)
* **NumPy** — BSD-3-Clause (NumPy Developers)
* **PyUSB** — BSD-3-Clause (Wander Lairson Costa & contributors)
* **libusb-package & libusb** — Apache-2.0 / LGPL-2.1-or-later (Chris Reed; libusb contributors)
* **PyInstaller** *(build-time only)* — GPL-2.0-or-later with Bootloader Exception
* **Zadig (`libwdi`)** *(downloaded by user on demand, not bundled)* — GPL-3.0 (Pete Batard)
* **OBS Virtual Camera** *(external software installed by user, not bundled)* — GPL-2.0-or-later (OBS Project)
* **Canon PTP Protocol Documentation Reference** — publicly documented by the open-source **`libgphoto2`** community (zero `libgphoto2` code or Canon EDSDK files included).

**Trademark Notice:** *Canon*, *EOS*, and *Rebel* are registered trademarks of Canon Inc. *OBS* and *OBS Studio* are trademarks of Wizards of OBS, LLC. This project is an independent open-source application and is not affiliated with or endorsed by Canon Inc.
