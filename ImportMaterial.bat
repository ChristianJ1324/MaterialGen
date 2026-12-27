@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ImportMaterial.ps1" %*
exit /b %errorlevel%
