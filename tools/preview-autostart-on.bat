@echo off
rem IRONCLAD HEALTH - start the preview automatically, with no window,
rem every time you log in to Windows. It also restarts itself if it stops.
rem To undo: double-click preview-autostart-off.bat
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Ironclad preview.lnk';" ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk);" ^
  "$s.TargetPath = 'wscript.exe';" ^
  "$s.Arguments = '\"' + (Join-Path '%~dp0' 'preview-hidden.vbs') + '\"';" ^
  "$s.WorkingDirectory = '%~dp0';" ^
  "$s.Save(); Write-Host ('Automatic start is ON: ' + $lnk)"
rem Start it now too, so you do not have to restart the computer.
wscript.exe "%~dp0preview-hidden.vbs"
echo The preview is starting. Open http://localhost:8001 in a few seconds.
if /i not "%~1"=="quiet" pause
