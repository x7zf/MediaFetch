@echo off
rem Builds the app and dist\YTDownloader-Setup.exe
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    py -3.13 -m venv .venv || goto :failed
)
.venv\Scripts\python -m pip install --upgrade pip || goto :failed
.venv\Scripts\python -m pip install --upgrade -r requirements.txt "pyinstaller>=6.11" || goto :failed
.venv\Scripts\python build.py || goto :failed
exit /b 0

:failed
echo.
echo Build failed. Copy the messages above.
exit /b 1
