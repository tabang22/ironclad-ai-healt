@echo off
rem ===================================================================
rem  IRONCLAD HEALTH - start the preview (double-click this file).
rem
rem  - If the preview is already running, it just opens it.
rem  - Otherwise it starts it, opens it in your browser, and RESTARTS it
rem    by itself if it ever stops. Close this window to stop it.
rem  - "start-preview.bat hidden" runs it with no window (used by the
rem    automatic start when Windows starts, see tools\preview-autostart-on.bat).
rem  Made-up test patients only.
rem ===================================================================
setlocal
cd /d "%~dp0engine"
set "MODE=%~1"

netstat -ano | findstr /r /c:":8001 .*LISTENING" >nul
if not errorlevel 1 (
  echo Ironclad preview is already running: http://localhost:8001
  if /i not "%MODE%"=="hidden" start "" http://localhost:8001
  exit /b 0
)

if not exist ".venv\Scripts\python.exe" (
  echo Cannot find engine\.venv - the engine is not installed on this computer.
  if /i not "%MODE%"=="hidden" pause
  exit /b 1
)

if /i not "%MODE%"=="hidden" (
  title Ironclad preview - keep this window open
  start "" cmd /c "timeout /t 5 /nobreak >nul & start http://localhost:8001"
)

:loop
if /i "%MODE%"=="hidden" (
  ".venv\Scripts\python.exe" -m ironclad_engine.api.server --port 8001 --lan >> "%~dp0engine\preview.log" 2>&1
) else (
  ".venv\Scripts\python.exe" -m ironclad_engine.api.server --port 8001 --lan
  echo.
  echo The preview stopped. Restarting in 5 seconds... ^(close this window to stop it^)
)
timeout /t 5 /nobreak >nul
goto loop
