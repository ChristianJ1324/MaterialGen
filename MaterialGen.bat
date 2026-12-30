@echo off
setlocal
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0MaterialGen_GUI.py" %*
    exit /b 0
)
where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw "%~dp0MaterialGen_GUI.py" %*
    exit /b 0
)
python "%~dp0MaterialGen_GUI.py" %*
exit /b %errorlevel%
