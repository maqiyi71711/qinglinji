@echo off
cd /d "%~dp0\.."
set /p PUBLIC_ORIGIN=Enter exact HTTPS public origin:
powershell.exe -NoProfile -File "%~dp0start_public.ps1" -PublicOrigin "%PUBLIC_ORIGIN%"
pause
