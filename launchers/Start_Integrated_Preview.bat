@echo off
cd /d "%~dp0.."
where py >nul 2>&1
if errorlevel 1 (
    python softcdu.py --preview-integrated
) else (
    py -3 softcdu.py --preview-integrated
)
if errorlevel 1 pause
