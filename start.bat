@echo off
setlocal enabledelayedexpansion
title DiagramAI - Local 3D Academic Diagram Studio

echo ==================================================
echo   DiagramAI - Local Startup Launcher
echo ==================================================

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not on PATH.
    echo Please install Python 3.10+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

python --version

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] Creating virtual environment in .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [WARN] Could not create .venv; falling back to system Python.
        set "PY_CMD=python"
        goto :install_deps
    )
)

if exist ".venv\Scripts\python.exe" (
    set "PY_CMD=.venv\Scripts\python.exe"
) else (
    set "PY_CMD=python"
)

:install_deps
"%PY_CMD%" -c "import flask, flask_cors, PIL, networkx, requests" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing required Python dependencies...
    "%PY_CMD%" -m pip install --upgrade pip
    "%PY_CMD%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies from requirements.txt
        pause
        exit /b 1
    )
)

echo [INFO] Launching DiagramAI 3D Studio at http://localhost:8501 ...
start "" http://localhost:8501
"%PY_CMD%" app.py
endlocal
