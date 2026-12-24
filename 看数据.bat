@echo off
cd /d "%~dp0src"
set "PY=C:\Users\灵梦\.workbuddy\binaries\python\versions\3.13.12\python.exe"
title 485 温湿度采集 - 实时读数
"%PY%" -u read.py
echo.
echo --------------------------------------------
pause
