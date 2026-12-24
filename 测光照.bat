@echo off
cd /d "%~dp0src"
set "PY=C://Users//灵梦//.workbuddy//binaries//python//versions//3.13.12//python.exe"
title 光照传感器  A4/B4
"%PY%" -u 测光照.py
echo.
pause
