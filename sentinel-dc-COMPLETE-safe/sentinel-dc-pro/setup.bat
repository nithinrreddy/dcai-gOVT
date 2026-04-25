@echo off
echo.
echo ╔══════════════════════════════════════════════════════════╗
echo ║          SENTINEL DC — Windows Setup                    ║
echo ╚══════════════════════════════════════════════════════════╝
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found.
    echo Please install Python 3.10+ from https://python.org
    echo Make sure to check "Add Python to PATH" during install
    pause
    exit /b 1
)

echo [1/4] Python found
python --version

:: Create virtual environment
if not exist "venv" (
    echo [2/4] Creating virtual environment...
    python -m venv venv
) else (
    echo [2/4] Virtual environment already exists
)

:: Activate and install
echo [3/4] Installing dependencies (may take 2-3 minutes)...
call venv\Scripts\activate.bat
python -m pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

:: Create dirs
echo [4/4] Creating directories...
if not exist "rag\chroma_db" mkdir rag\chroma_db
if not exist "data" mkdir data

echo.
echo ╔══════════════════════════════════════════════════════════╗
echo ║  Setup complete!                                        ║
echo ║                                                          ║
echo ║  To start Sentinel DC, run:                             ║
echo ║      start.bat                                           ║
echo ║                                                          ║
echo ║  Then open: http://localhost:8000                       ║
echo ╚══════════════════════════════════════════════════════════╝
echo.
pause
