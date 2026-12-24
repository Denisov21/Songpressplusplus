@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 dipendenze_py.py
) else (
    python dipendenze_py.py
)
if errorlevel 1 pause
