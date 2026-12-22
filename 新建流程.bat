@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

echo ============================================
echo   StepFlow 流程创建工具
echo ============================================
echo.
%PYTHON_EXE% scripts\create_workflow.py %*
echo.
pause
