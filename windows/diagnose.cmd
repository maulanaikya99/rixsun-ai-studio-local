@echo off
setlocal
cd /d "%LOCALAPPDATA%\RIXSUN AI Studio" || exit /b 1
set "PY=.venv\Scripts\python.exe"
"%PY%" -X utf8 -m windows.hardware
"%PY%" -X utf8 -m pip check
"%PY%" -X utf8 -m windows.selftest --voice --seconds 30
if errorlevel 1 echo Ekspor gagal. Periksa pesan di atas.
pause
