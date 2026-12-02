@echo off
rem Double-click to start IRONCLAD AI HEALTH, then open http://localhost:8000
rem To let phones on the same Wi-Fi connect, run:  start.bat --lan
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The .venv folder is missing. See engine\README.md - Setup.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m ironclad_engine.api.server %*
pause
