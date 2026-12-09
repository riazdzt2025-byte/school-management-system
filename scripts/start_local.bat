@echo off
REM Start the school system on the office computer (Windows) for the school's
REM own Wi-Fi/LAN - internet not required. See docs/OFFLINE_LOCAL_SERVER_BN.md
REM
REM First time on this computer? Run this once, in this folder:
REM     .venv\Scripts\python manage.py offline_setup
REM Then just double-click this file every morning.
setlocal
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
    echo Python environment not found.
    echo Open a Command Prompt in this folder and run:
    echo     python -m venv .venv
    echo     .venv\Scripts\pip install -r requirements.txt
    echo     .venv\Scripts\pip install waitress
    echo     .venv\Scripts\python manage.py offline_setup
    pause
    exit /b 1
)

if not exist ".env" (
    echo No .env found. Run this once first:
    echo     .venv\Scripts\python manage.py offline_setup
    pause
    exit /b 1
)

set TZ=Asia/Dhaka
title School Management System - office server (do not close)
.venv\Scripts\python.exe manage.py serve_local --port 8000
echo.
echo The server stopped. Press any key to close this window.
pause >nul
