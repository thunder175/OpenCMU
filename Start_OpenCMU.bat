@echo off
setlocal
pushd "%~dp0" || exit /b 1
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
    if not errorlevel 1 (
        py -3 -c "import tkinter" >nul 2>&1
        if errorlevel 1 goto missing_tk
        py -3 "softcdu.py" %*
        goto finish
    )
)
where python >nul 2>&1
if errorlevel 1 goto missing_python
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 goto missing_python
python -c "import tkinter" >nul 2>&1
if errorlevel 1 goto missing_tk
python "softcdu.py" %*
goto finish

:missing_python
echo OpenCMU needs Python 3.11 or newer available as py or python.
goto failed

:missing_tk
echo OpenCMU needs Tkinter. Install or enable Tcl/Tk for your Python installation.
goto failed

:finish
if not errorlevel 1 (
    popd
    exit /b 0
)

:failed
pause
popd
exit /b 1
