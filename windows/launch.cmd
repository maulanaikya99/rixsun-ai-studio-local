@echo off
setlocal
cd /d "%LOCALAPPDATA%\RIXSUN AI Studio" || exit /b 1
".venv\Scripts\python.exe" -X utf8 -m windows.app
if errorlevel 1 pause
