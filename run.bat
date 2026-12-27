@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
) else if exist "venv\Scripts\activate.bat" (
    call "venv\Scripts\activate.bat"
)

python app.py %*
if errorlevel 1 (
    echo.
    echo Uygulama hata kodu ile kapandi: %errorlevel%
    pause
)
