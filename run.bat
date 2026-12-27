@echo off
setlocal
cd /d "%~dp0"
title Driver Drowsiness Detection - DriveSafe AI
set PYTHONUTF8=1

where py >nul 2>nul
if %errorlevel%==0 (
    py -3.11 --version >nul 2>nul
    if %errorlevel%==0 (
        set "PY=py -3.11"
    ) else (
        echo Python 3.11 was not found. Install 64-bit Python 3.11 and try again.
        pause
        exit /b 1
    )
) else (
    python -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3,11) else 1)" >nul 2>nul
    if errorlevel 1 (
        echo Python 3.11 was not found. Install 64-bit Python 3.11 and try again.
        pause
        exit /b 1
    )
    set "PY=python"
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating the project environment...
    %PY% -m venv .venv
    if errorlevel 1 goto failed
)
echo [2/3] Installing or checking required packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo [3/3] Starting Driver Drowsiness Detection...
".venv\Scripts\python.exe" main.py
if errorlevel 1 goto failed
goto end

:failed
echo.
echo Startup failed. Check that 64-bit Python 3.11 and an internet connection are available.
echo Read README.md for troubleshooting.
pause
:end
endlocal
