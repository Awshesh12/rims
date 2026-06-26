@echo off
setlocal enabledelayedexpansion
title RIMS - Retail & Inventory Management System

echo ============================================
echo  RIMS - Retail ^& Inventory Management
echo ============================================
echo.

:: Check uv
where uv >nul 2>&1
if errorlevel 1 (
    echo ERROR: 'uv' not found.
    echo Install it from: https://docs.astral.sh/uv/getting-started/installation/
    echo Or run: powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
    pause
    exit /b 1
)

:: Create venv with Python 3.11 if missing
if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating virtual environment with Python 3.11...
    uv python install 3.11
    uv venv --python 3.11
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment
        pause
        exit /b 1
    )
)

:: Install/upgrade requirements
echo [2/4] Checking dependencies...
uv pip install -r requirements.txt -q
if errorlevel 1 (
    echo ERROR: Failed to install dependencies
    pause
    exit /b 1
)

:: Create data directory
if not exist "data" mkdir data

:: Run migrations
echo [3/4] Running database migrations...
.venv\Scripts\python -m alembic upgrade head
if errorlevel 1 (
    echo WARNING: Migration issue, continuing with auto-create...
)

:: Open browser after 2 second delay
echo [4/4] Starting server...
echo.
echo  Application: http://127.0.0.1:8000
echo  Default login: admin / admin
echo  Press Ctrl+C to stop
echo.

start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"

:: Start uvicorn
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

pause
