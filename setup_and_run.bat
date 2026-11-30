@echo off
echo.
echo ╔══════════════════════════════════════╗
echo ║   VoteSecure Flask Setup (Windows)  ║
echo ╚══════════════════════════════════════╝
echo.

where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo ERROR: Python not found. Download from https://python.org
    pause
    exit /b 1
)

echo Creating virtual environment...
if not exist venv (
    python -m venv venv
)

echo Activating virtual environment...
call venv\Scripts\activate.bat

echo Installing dependencies...
pip install --upgrade pip --quiet
pip install -r requirements.txt --quiet

if not exist .env (
    copy .env.example .env
    echo.
    echo .env file created. OTPs will print to console in dev mode.
    echo.
)

echo.
echo Starting VoteSecure...
echo Open your browser at: http://localhost:5000
echo Admin credentials are read from your local .env file.
echo.

python app.py
pause
