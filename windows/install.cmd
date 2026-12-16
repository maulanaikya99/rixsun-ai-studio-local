@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 (
  echo.
  echo Pemasangan belum selesai. Periksa pesan di atas lalu coba lagi.
  pause
  exit /b 1
)
exit /b 0
