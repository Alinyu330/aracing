@echo off
cd /d "%~dp0"
ARacing.exe run --debug
echo.
echo ARacing exited. Press any key to close.
pause >nul
