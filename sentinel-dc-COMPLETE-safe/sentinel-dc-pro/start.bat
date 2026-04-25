@echo off
echo.
echo ╔══════════════════════════════════════════════════════════╗
echo ║          SENTINEL DC — Starting Server                  ║
echo ║  xAI Grok-3 + RAG + opendata.dc.gov                    ║
echo ╚══════════════════════════════════════════════════════════╝
echo.

:: Check venv exists
if not exist "venv\Scripts\activate.bat" (
    echo ERROR: Virtual environment not found.
    echo Please run setup.bat first.
    pause
    exit /b 1
)

:: Activate venv
call venv\Scripts\activate.bat

:: Create dirs if missing
if not exist "rag\chroma_db" mkdir rag\chroma_db
if not exist "data" mkdir data

echo Starting Sentinel DC...
echo Open your browser at: http://localhost:8000
echo Press Ctrl+C to stop the server
echo.

python run.py

pause
