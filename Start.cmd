@echo off
setlocal
for %%E in ("%~dp0DesktopRelease\*.exe") do if exist "%%~fE" (
  start "" /d "%~dp0DesktopRelease" "%%~fE"
  exit /b 0
)
echo The desktop release was not found. Keep the DesktopRelease folder next to this file.
pause
exit /b 1
