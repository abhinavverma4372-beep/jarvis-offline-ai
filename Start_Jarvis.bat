@echo off
cd /d "%~dp0"
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" /D "%~dp0" pythonw run_jarvis.py
) else (
    python run_jarvis.py
)
