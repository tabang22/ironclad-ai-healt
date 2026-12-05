@echo off
rem IRONCLAD HEALTH - stop starting the preview automatically, and stop it now.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Ironclad preview.lnk';" ^
  "if (Test-Path $lnk) { Remove-Item $lnk; Write-Host 'Automatic start is OFF.' } else { Write-Host 'Automatic start was already off.' };" ^
  "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*start-preview.bat*hidden*' -or $_.CommandLine -like '*ironclad_engine.api.server --port 8001*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue };" ^
  "Write-Host 'The preview has been stopped.'"
if /i not "%~1"=="quiet" pause
