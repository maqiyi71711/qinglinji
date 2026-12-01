@echo off
cd /d "%~dp0\.."
powershell.exe -NoProfile -File "%~dp0start_lan.ps1" %*
pause
