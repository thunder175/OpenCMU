@echo off
cd /d "%~dp0.."
where py >nul 2>&1
if errorlevel 1 (
    python softcdu.py
) else (
    py -3 softcdu.py
)
if errorlevel 1 pause
