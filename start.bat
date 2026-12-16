@echo off
title NIIKON BUST bot
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
echo.
echo Bot stopped. Press any key to close...
pause >nul
