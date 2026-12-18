# Build the Windows app. Run from the project folder in PowerShell.
#   .\build_exe.ps1
$ErrorActionPreference = "Stop"

if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller waifu-jarvis.spec --noconfirm

Write-Host ""
Write-Host "Done. Run: dist\WaifuJarvis\WaifuJarvis.exe"
Write-Host "To share it, zip the dist\WaifuJarvis folder."
