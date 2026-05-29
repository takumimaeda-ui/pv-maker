@echo off
REM setup.bat — One-command setup for Windows
echo ===============================
echo   PV Maker Setup (Windows)
echo ===============================

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [error] Python not found. Install Python 3.10+ from https://python.org
    pause
    exit /b 1
)

REM Create virtual environment
if not exist "venv\" (
    echo [setup] Creating virtual environment...
    python -m venv venv
)

REM Activate
call venv\Scripts\activate.bat

REM Upgrade pip
pip install --upgrade pip --quiet

REM Install dependencies
echo [setup] Installing dependencies...
pip install -r requirements.txt

REM Check ffmpeg
where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo.
    echo [warn] ffmpeg not found. Please install it:
    echo   Option 1 ^(winget^): winget install Gyan.FFmpeg
    echo   Option 2 ^(choco^):  choco install ffmpeg
    echo   Option 3: Download from https://ffmpeg.org/download.html
    echo             and add the bin\ folder to your PATH.
) else (
    for /f "tokens=*" %%i in ('where ffmpeg') do echo [setup] ffmpeg found: %%i
)

echo.
echo [done] Setup complete!
echo.
echo To activate the environment in future sessions:
echo   venv\Scripts\activate.bat
echo.
echo Quick start:
echo   python pv_maker.py --audio song.mp3 --images .\images --lyrics song.lrc --output output\pv.mp4
pause
