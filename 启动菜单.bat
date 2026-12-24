@echo off
cd /d "%~dp0src"

set "PY=C:/Users/灵梦/.workbuddy/binaries/python/versions/3.13.12/python.exe"
if not exist "%PY%" set "PY=python"

:menu
cls
echo ============================================
echo    485 温湿度采集  -  操作菜单
echo ============================================
echo   解释器: %PY%
echo ============================================
echo.
echo   [1] 扫描串口，找设备地址和波特率
echo   [2] 读一次，看看能不能读到数
echo   [3] 开始持续采集（写 CSV 到 data 目录）
echo   [4] 无硬件自测（假数据，验证脚本）
echo   [5] 打开工具目录（驱动、串口助手、配置软件）
echo   [6] 打开手册目录
echo   [7] 打开 data 目录（看采集的 CSV）
echo   [0] 退出
echo.
set /p choice=请输入编号后回车: 

if "%choice%"=="1" "%PY%" -u scan.py & pause & goto menu
if "%choice%"=="2" "%PY%" -u read.py & pause & goto menu
if "%choice%"=="3" "%PY%" -u watch.py & pause & goto menu
if "%choice%"=="4" "%PY%" -u read.py --sim & pause & goto menu
if "%choice%"=="5" start "" "%~dp0tools" & goto menu
if "%choice%"=="6" start "" "%~dp0docs" & goto menu
if "%choice%"=="7" start "" "%~dp0data" & goto menu
if "%choice%"=="0" exit
goto menu
