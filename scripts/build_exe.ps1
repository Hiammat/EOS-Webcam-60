# Build standalone Windows executable: dist\EOS-Webcam-60.exe
$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$pyinstaller = Join-Path $repoRoot ".venv\Scripts\pyinstaller.exe"

if (-not (Test-Path $pyinstaller)) {
    Write-Host "Installing PyInstaller into .venv..." -ForegroundColor Yellow
    & (Join-Path $repoRoot ".venv\Scripts\pip.exe") install -r (Join-Path $repoRoot "requirements-build.txt")
}

Push-Location $repoRoot
try {
    Write-Host "Building standalone EOS-Webcam-60.exe..." -ForegroundColor Cyan
    & $pyinstaller `
        --noconfirm `
        --clean `
        --onefile `
        --windowed `
        --name "EOS-Webcam-60" `
        --paths "src" `
        --collect-binaries "libusb_package" `
        --collect-data "libusb_package" `
        --collect-all "pyvirtualcam" `
        --exclude-module "PySide6.QtWebEngineCore" `
        --exclude-module "PySide6.QtWebEngineWidgets" `
        --exclude-module "PySide6.QtWebEngineQuick" `
        --exclude-module "PySide6.QtPdf" `
        --exclude-module "PySide6.QtPdfWidgets" `
        --exclude-module "PySide6.QtQml" `
        --exclude-module "PySide6.QtQuick" `
        --exclude-module "PySide6.QtQuickWidgets" `
        --exclude-module "PySide6.Qt3DCore" `
        --exclude-module "PySide6.Qt3DRender" `
        --exclude-module "PySide6.QtMultimedia" `
        --exclude-module "PySide6.QtCharts" `
        --exclude-module "PySide6.QtGraphs" `
        "src\eos_webcam_60\launcher.py"

    $exePath = Join-Path $repoRoot "dist\EOS-Webcam-60.exe"
    if (Test-Path $exePath) {
        $sizeMB = [math]::Round((Get-Item $exePath).Length / 1MB, 1)
        Write-Host ""
        Write-Host "Build complete: $exePath ($sizeMB MB)" -ForegroundColor Green
    } else {
        throw "Build finished but executable was not found at $exePath"
    }
} finally {
    Pop-Location
}
