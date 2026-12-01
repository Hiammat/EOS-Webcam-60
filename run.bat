@echo off
setlocal
cd /d "%~dp0"
set PYTHONPATH=%~dp0src
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m eos_webcam_60 %*
) else if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m eos_webcam_60 %*
) else (
    python -m eos_webcam_60 %*
)
