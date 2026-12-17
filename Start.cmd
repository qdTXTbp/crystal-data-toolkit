@echo off
setlocal
powershell.exe -NoLogo -NoProfile -NonInteractive -File "%~dp0desktop\packaging\start_verified.ps1"
if not errorlevel 1 exit /b 0
echo No verified v5.0 workspace build. See desktop\docs\HANDOFF.md.
pause
exit /b 1
