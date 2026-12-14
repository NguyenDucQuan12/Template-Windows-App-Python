# Đóng gói Updater.exe (một tệp, không cửa sổ console) vào update_app\dist\Updater.exe
# Chạy trong thư mục update_app:  .\build_updater.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = ".\.venv_update\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Chưa có môi trường ảo .venv_update (xem README.md)" }

# PyInstaller ghi log ra stderr: không để PowerShell coi đó là lỗi
$ErrorActionPreference = "Continue"
& $python -m PyInstaller `
    --noconfirm --clean --onefile --noconsole `
    --name Updater `
    --icon (Join-Path $PSScriptRoot "..\assets\images\ico\ico.ico") `
    --distpath dist --workpath build --specpath build `
    --hidden-import Crypto.Signature.eddsa `
    updater_entry.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller lỗi" }
Write-Host "Đã tạo dist\Updater.exe"
