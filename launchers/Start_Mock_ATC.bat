@echo off
cd /d "%~dp0.."
where py >nul 2>&1
if errorlevel 1 (
    python softcdu.py --mock-atc
) else (
    py -3 softcdu.py --mock-atc
)
if errorlevel 1 pause
