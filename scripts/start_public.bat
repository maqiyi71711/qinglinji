@echo off
cd /d "%~dp0\.."
powershell.exe -NoProfile -File "%~dp0start_public.ps1"
pause
