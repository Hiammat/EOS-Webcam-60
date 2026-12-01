# Helper script to download and launch official Zadig (libwdi) for Windows WinUSB setup
$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  EOS WEBCAM 60 — Windows WinUSB Driver Setup (Zadig)" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Quick steps (100% reversible via Device Manager):" -ForegroundColor Yellow
Write-Host "  1. Power on your Canon EOS camera and connect it via USB."
Write-Host "  2. In Zadig, open: Options -> List All Devices"
Write-Host "  3. Select your Canon EOS camera (USB ID 04A9 ...)"
Write-Host "  4. Choose 'WinUSB' as the target driver."
Write-Host "  5. Click 'Replace Driver' and wait for completion."
Write-Host ""
Write-Host "To restore the original Canon driver later:" -ForegroundColor DarkGray
Write-Host "  Device Manager -> Universal Serial Bus devices -> Canon -> Uninstall device" -ForegroundColor DarkGray
Write-Host "  (check 'Attempt to remove the driver'), then unplug and replug the camera." -ForegroundColor DarkGray
Write-Host ""

$toolsDir = Join-Path $PSScriptRoot "..\tools"
New-Item -ItemType Directory -Force -Path $toolsDir | Out-Null

$existing = Get-ChildItem -Path $toolsDir -Filter "zadig-*.exe" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($existing) {
    $zadigPath = $existing.FullName
    Write-Host "Launching local Zadig: $zadigPath" -ForegroundColor Green
} else {
    Write-Host "Downloading latest official Zadig from GitHub (pbatard/libwdi)..." -ForegroundColor Green
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/pbatard/libwdi/releases/latest" -Headers @{ "User-Agent" = "EOS-Webcam-60" }
    $asset = $release.assets | Where-Object { $_.name -match "^zadig-.*\.exe$" } | Select-Object -First 1
    if (-not $asset) {
        throw "Could not find Zadig executable in the latest GitHub release."
    }
    $zadigPath = Join-Path $toolsDir $asset.name
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zadigPath
    Write-Host "Downloaded: $zadigPath" -ForegroundColor Green
}

Start-Process -FilePath "explorer.exe" -ArgumentList "`"$zadigPath`""
