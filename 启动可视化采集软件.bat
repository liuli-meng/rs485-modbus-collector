@echo off
cd /d "%~dp0"

set "PY=C:\Program Files\Python312\python.exe"
set "PYW=C:\Program Files\Python312\pythonw.exe"
if not exist "%PY%" (
    set "PY=python"
    set "PYW=pythonw"
)

"%PY%" -c "import PIL, serial, tkinter" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Missing dependencies in: %PY%
    echo Please run: "%PY%" -m pip install pillow pyserial
    pause
    exit /b 1
)

start "" "%PYW%" "%~dp0gui_app\app.py"
