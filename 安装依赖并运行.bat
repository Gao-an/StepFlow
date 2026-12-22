@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo   StepFlow 依赖安装与启动
echo ============================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo 优先使用 Python 3.11 创建虚拟环境...
    py -3.11 -m venv .venv
    if errorlevel 1 (
        echo 未找到可用的 Python 3.11，改用当前默认 Python...
        python -m venv .venv
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo.
    echo 虚拟环境创建失败。请确认已安装 Python，并在安装时勾选 Add Python to PATH。
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto install_failed

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto install_failed

echo.
echo 依赖安装完成，启动 StepFlow...
".venv\Scripts\python.exe" run_stepflow.py %*
if errorlevel 1 pause
exit /b 0

:install_failed
echo.
echo 依赖安装失败。可尝试安装 Python 3.11 后重新运行本脚本，
echo 或把上方红色错误信息发给开发人员。
pause
exit /b 1
