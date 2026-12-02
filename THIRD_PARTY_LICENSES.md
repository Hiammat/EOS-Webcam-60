# Third-Party Open-Source Licenses & Attribution

**EOS Webcam 60** is licensed under the **GNU General Public License v3.0 or later (GPL-3.0-or-later)** — see [LICENSE](LICENSE).

Every bundled dependency is used **unmodified** from its official upstream release and is fully compatible with GPL-3.0-or-later. Complete source code and build instructions for this project are available at:
https://github.com/Hiammat/EOS-Webcam-60

---

## Bundled Runtime Dependencies

### 1. PySide6 & shiboken6 (Qt for Python)
- **Version:** `6.12.1`
- **License:** LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only *(used under GPL-3.0-only in standalone binary builds)*
- **Copyright:** The Qt Company Ltd. and contributors
- **Project:** https://www.qt.io/qt-for-python
- **Modifications:** None (unmodified official wheel)

### 2. OpenCV (`opencv-python`)
- **Version:** `5.1.0.95` (Apache-2.0 licensed OpenCV distribution)
- **License:** Apache License 2.0 (Apache-2.0)
- **Copyright:** OpenCV team and contributors
- **Project:** https://github.com/opencv/opencv-python / https://opencv.org/
- **Modifications:** None (unmodified official wheel)

### 3. NumPy
- **Version:** `2.5.5`
- **License:** BSD-3-Clause (with bundled permissive components under 0BSD / MIT / Zlib / CC0-1.0)
- **Copyright:** NumPy Developers
- **Project:** https://numpy.org/
- **Modifications:** None (unmodified official wheel)

### 4. PyUSB
- **Version:** `1.3.1`
- **License:** BSD-3-Clause
- **Copyright:** Wander Lairson Costa and PyUSB contributors
- **Project:** https://github.com/pyusb/pyusb
- **Modifications:** None (unmodified official wheel)

### 5. libusb-package & libusb
- **Version:** `libusb-package 1.0.30.1` (bundling `libusb 1.0.x` shared library)
- **License:**
  - `libusb-package` Python wrapper: **Apache License 2.0 (Apache-2.0)**
  - `libusb-1.0.dll` native library: **GNU Lesser General Public License v2.1 or later (LGPL-2.1-or-later)**
- **Copyright:** Chris Reed (`libusb-package`); Johannes Erdfelt, Daniel Drake, Nathan Hjelm, and libusb contributors (`libusb`)
- **Project:** https://github.com/pyusb/libusb-package / https://libusb.info/
- **Modifications:** None (unmodified official wheel & binary)

### 6. psutil
- **Version:** `7.2.2`
- **License:** BSD-3-Clause
- **Copyright:** Giampaolo Rodola and psutil contributors
- **Project:** https://github.com/giampaolo/psutil
- **Modifications:** None (unmodified official wheel)

---

## Build-Time Tooling (Not Redistributed as Source Code)

### 6. PyInstaller
- **Version:** `6.22.3`
- **License:** GPL-2.0-or-later with a special Bootloader Exception allowing distribution of bundled executables under any license
- **Copyright:** PyInstaller Development Team
- **Project:** https://pyinstaller.org/
- **Modifications:** None

---

## Optional Runtime Dependencies & External Software (Not Bundled)

### 7. ONNX Runtime DirectML *(optional AI mode — installed separately via `requirements-ai.txt`)*
- **License:** MIT License
- **Copyright:** Microsoft Corporation
- **Project:** https://github.com/microsoft/onnxruntime

### 8. Zadig (`libwdi`) *(downloaded directly by the user from GitHub on request; NOT bundled)*
- **License:** GNU General Public License v3.0 (GPL-3.0)
- **Copyright:** Pete Batard (`pbatard/libwdi`)
- **Project:** https://zadig.akeo.ie/ / https://github.com/pbatard/libwdi

### 9. OBS Virtual Camera (OBS Studio) *(external software installed separately by the user; NOT bundled)*
- **License:** GNU General Public License v2.0 or later (GPL-2.0-or-later)
- **Copyright:** OBS Project Contributors
- **Project:** https://obsproject.com/
- **Note:** EOS Webcam 60 does not contain any OBS Studio source code or binaries; it communicates with the user's already-installed OBS Virtual Camera DirectShow filter via Windows shared-memory IPC (`OBSVirtualCamVideo`).

---

## Protocol References & Trademark Disclaimers

- **USB PTP & Canon Vendor Extensions:** Implemented from scratch in Python using the standard ISO 15740 (PTP) specification and publicly documented Canon EOS vendor opcode conventions researched by the open-source **`libgphoto2`** community (https://github.com/gphoto/libgphoto2). **No `libgphoto2` code or proprietary Canon EDSDK binaries/headers are included in this repository.**
- **Spatial Upscaling & RCAS:** The optional CPU **FSR 1.0 (RCAS)** sharpening mode in `upscaler.py` is an independent clean-room OpenCV/NumPy implementation inspired by the MIT-licensed **AMD FidelityFX™ FSR 1.0** Robust Contrast-Adaptive Sharpening algorithm (https://github.com/GPUOpen-Effects/FidelityFX-FSR). **No AMD binary or shader source files are redistributed.**
- **Trademarks:** **Canon**, **EOS**, and **Rebel** are registered trademarks of Canon Inc. **AMD**, **Ryzen**, **Radeon**, and **FidelityFX** are trademarks of Advanced Micro Devices, Inc. **OBS** and **OBS Studio** are trademarks of Wizards of OBS, LLC. **OCCT** is a trademark of OCBASE. **Discord**, **Google Meet**, **Zoom**, and **Windows** are trademarks of their respective owners. **EOS Webcam 60** is an independent open-source project and is not affiliated with, endorsed by, or sponsored by Canon Inc., AMD, or any other trademark holder.
