@echo off
cd /d "%~dp0src"
set "PY=C://Users//灵梦//.workbuddy//binaries//python//versions//3.13.12//python.exe"
title 温湿度传感器  A2/B2
"%PY%" -u 测温湿度.py
echo.
pause
