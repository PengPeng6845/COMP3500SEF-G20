@echo off
setlocal
cd /d "%~dp0"

set "PY="
python --version >nul 2>nul && set "PY=python"
if not defined PY py --version >nul 2>nul && set "PY=py"
if not defined PY (
    echo Python 3.10 or newer was not found on this computer.
    echo Install Python from https://www.python.org/downloads/ and run this file again.
    pause
    exit /b 1
)

if not exist "lms.db" (
    echo Creating the database and filling the demo data...
    "%PY%" db.py
    if errorlevel 1 (
        echo Database setup failed.
        pause
        exit /b 1
    )
)

echo Starting Harbour LMS at http://127.0.0.1:5000
echo Close this window or press Ctrl+C to stop the server.
if not "%~1"=="--no-browser" start "" /min cmd /c "ping -n 4 127.0.0.1 >nul & start http://127.0.0.1:5000"
"%PY%" app.py

pause
