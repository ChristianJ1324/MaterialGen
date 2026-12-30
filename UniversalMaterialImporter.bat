@echo off
setlocal
cd /d "%~dp0"
where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw "%~dp0UniversalMaterialImporter_GUI.py" %*
    exit /b 0
)
where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw "%~dp0UniversalMaterialImporter_GUI.py" %*
    exit /b 0
)
where python >nul 2>nul
if not errorlevel 1 (
    python "%~dp0UniversalMaterialImporter_GUI.py" %*
    exit /b %errorlevel%
)
where py >nul 2>nul
if not errorlevel 1 (
    py "%~dp0UniversalMaterialImporter_GUI.py" %*
    exit /b %errorlevel%
)
echo Universal Material Importer needs Python 3.
echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
echo Then open a terminal here and run: pip install -r requirements.txt
pause
exit /b 1
