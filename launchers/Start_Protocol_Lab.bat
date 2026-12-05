@echo off
cd /d "%~dp0.."
where py >nul 2>&1
if errorlevel 1 (
    python softcdu.py --protocol-lab
) else (
    py -3 softcdu.py --protocol-lab
)
if errorlevel 1 pause
