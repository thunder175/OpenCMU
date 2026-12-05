@echo off
cd /d "%~dp0.."
where py >nul 2>&1
if errorlevel 1 (
    python softcdu.py --live --kusa-trial
) else (
    py -3 softcdu.py --live --kusa-trial
)
if errorlevel 1 pause
