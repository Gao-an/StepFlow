@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

echo ============================================
echo   StepFlow 手势分步助手 - 图形演示
echo ============================================
echo.
echo 如缺少依赖，请先运行“安装依赖并运行.bat”。
echo 没有摄像头时会自动进入键盘备用模式。
echo.

%PYTHON_EXE% run_stepflow.py %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo 程序异常退出，错误码：%EXIT_CODE%
    pause
)
