@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Virtual muhit topilmadi! Avval python -m venv .venv va pip install -r requirements.txt bajaring.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m bot.main
pause
