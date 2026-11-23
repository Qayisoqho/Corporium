@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "CORPORIUM_PYTHON=%~dp0.desktop-venv-3.15.2\Scripts\pythonw.exe"
if /I "%CORPORIUM_DEV_RUNTIME%"=="3.12.16" set "CORPORIUM_PYTHON=%~dp0.desktop-venv-3.12.16\Scripts\pythonw.exe"
if not exist "%CORPORIUM_PYTHON%" set "CORPORIUM_PYTHON=%~dp0.desktop-venv-3.12.16\Scripts\pythonw.exe"
if not exist "%CORPORIUM_PYTHON%" set "CORPORIUM_PYTHON=%~dp0.desktop-venv\Scripts\pythonw.exe"
if not exist "%CORPORIUM_PYTHON%" (
    echo Corporium development environment was not found.
    echo Expected: .desktop-venv-3.15.2\Scripts\pythonw.exe
    echo See packaging\README.md for development setup.
    pause
    exit /b 1
)
start "" "%CORPORIUM_PYTHON%" "%~dp0desktop.py" --dev --project "%~dp0."
exit /b
