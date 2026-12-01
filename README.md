# EOS WEBCAM 60

**100% open-source Canon EOS USB Live View → 60 FPS Virtual Webcam** for **Discord, Google Meet, Zoom, Teams, and OBS** — built and tested on the **Canon EOS 1100D (Rebel T3)** with **0% GPU gaming modes**.

> Zero proprietary Canon EDSDK DLLs. Pure open-source USB PTP (`pyusb` + `libusb`), decoupled 3-thread 60 FPS motion synthesis, and OBS Virtual Camera / UnityCapture output.

---

## Why This Exists

Older Canon EOS DSLRs (like the **EOS 1100D / DIGIC 4**) natively stream Live View over USB 2.0 at **`1056 × 704` @ ~21–25 FPS** (a hardware limit of the camera's processor and USB 2.0 PTP polling). Official tools either dropped support for older models or put higher quality behind a subscription.

**EOS WEBCAM 60** talks directly to the camera over open-source USB PTP, keeps Live View awake indefinitely, and outputs a rock-solid **60 FPS 16:9 (720p / 1080p)** virtual webcam stream engineered to **keep your GPU free while gaming**:

| Mode | GPU Usage | CPU Usage | Best For |
| :--- | :---: | :---: | :--- |
| **Gaming / Eco** | **0%** | ~1–2% | Heavy gaming + Discord, lowest latency |
| **Smooth 60 FPS CPU (DIS Flow)** | **0%** | ~5–8% | **Smooth 60 FPS even while gaming** (100% GPU free) |
| **Soft Blend 60 FPS** | **0%** | ~2–3% | Gentle motion smoothing with minimal CPU |
| **Ultra Smooth 60 FPS AI (DirectML)** | ~2–4% | ~2% | Video calls & interviews *(optional RIFE ONNX model)* |

---

## Features

* **100% Open-Source Canon EOS PTP Transport**: Pure `pyusb` + `libusb` implementation (`0x9114`, `0x9115`, `0x9110`, `0x9153`, `0x911D`, `0x9154`, `0x9160`, `0x9155`) with automatic USB pipe reset recovery.
* **3-Thread Decoupled 60 FPS Engine**: USB capture, asynchronous optical flow precomputation, and the 60.0 Hz virtual camera pacer run on independent threads so output stays smooth at 60 FPS.
* **No 30-Minute Shutoff**: Periodic `KeepDeviceOn` (`0x911D`) pings prevent camera auto-sleep *(also recommended: set Auto Power Off → Off in your camera menu)*.
* **Camera LCD Off by Default**: Routes EVF directly to PC (`0x02`) to reduce sensor heat and battery drain.
* **Live Camera Controls**: ISO, Shutter Speed, Aperture, White Balance, repeatable non-blocking Live View Autofocus (`0x9154` + `0x9160`), and fast/fine Manual Focus nudging.
* **Webcam Framing**: Automatic 16:9 crop, horizontal mirror, digital zoom, brightness/contrast sliders, and system tray background streaming.
* **Standalone Windows `.exe`**: Build a single self-contained `EOS-Webcam-60.exe` with one command.

---

## Requirements

* **Windows 10 / 11** (64-bit) *(core PTP engine is also cross-platform compatible with Linux/macOS)*
* **OBS Studio** (for *OBS Virtual Camera*) or **UnityCapture** (MIT open-source)
* **Windows USB Driver**: **WinUSB** bound to your Canon EOS camera via **Zadig** (one-time 30-second setup, 100% reversible)
* **Python 3.11+** *(only needed if running from source or building the `.exe`)*

---

## Quick Start (From Source)

```powershell
git clone https://github.com/Hiammat/EOS-Webcam-60.git
cd EOS-Webcam-60
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

### 1. One-Time Windows USB Driver Setup (Zadig)
1. Power on your Canon EOS camera (recommended dial mode: **M** or **Av**) and connect it via USB.
2. Close any running *Canon EOS Utility* or *EOS Webcam Utility*.
3. Click **Setup WinUSB Driver (Zadig)** inside the app, or run:
   ```powershell
   .\scripts\setup_driver_zadig.ps1
   ```
4. In Zadig: **Options → List All Devices** → select your **Canon EOS** camera (`USB ID 04A9`) → choose **WinUSB** → click **Replace Driver**.

*(You can revert to the stock Canon driver anytime via Device Manager → Universal Serial Bus devices → Canon → Uninstall device, then unplug and replug the camera.)*

### 2. Run the App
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

### 3. Use in Discord / Google Meet / Zoom
1. Click **Virtual Camera: ON** in EOS WEBCAM 60.
2. In Discord → **Settings → Voice & Video → Camera** → select **OBS Virtual Camera**.

---

## Build Standalone Windows `.exe`

```powershell
.\scripts\build_exe.ps1
```

This creates a self-contained single executable at **`dist\EOS-Webcam-60.exe`** (bundles `libusb-1.0.dll`, Qt UI, OpenCV, and virtual camera support — no Python installation required to run it).

---

## Optional AI Interpolation (DirectML — AMD / NVIDIA / Intel)

```powershell
.\.venv\Scripts\pip install -r requirements-ai.txt
```

Place a compatible RIFE ONNX model at `models/rife.onnx` and select **Ultra Smooth 60 FPS AI (DirectML GPU)** in the app.

---

## Notes on Hardware Limits & Autofocus
* **USB Native FPS vs Output FPS**: On DIGIC 4 cameras like the EOS 1100D, the camera physically delivers ~21–25 real JPEG frames/second over USB 2.0 (this is shown in the **USB Native** badge). EOS WEBCAM 60 synthesizes a steady **60.0 FPS** stream on the **Output** badge.
* **Live View Autofocus**: Older Canon DSLRs use contrast-detect AF during Live View, which needs decent subject lighting/contrast and takes ~1.5–2.2s to sweep and lock. Make sure your lens switch is set to **AF**, or use the **Near / Far (Fast & Fine)** manual focus buttons for instant lock at your desk distance.

---

## License
Released under the **MIT License** — see [LICENSE](LICENSE).
