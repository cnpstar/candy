@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "VENV_DIR=.venv"
if exist "venv\Scripts\python.exe" if not exist ".venv\Scripts\python.exe" (
    set "VENV_DIR=venv"
)

if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo Sanal ortam ^(%VENV_DIR%^) bulunamadi, olusturuluyor...
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -m venv "%VENV_DIR%"
    ) else (
        where python >nul 2>nul
        if errorlevel 1 (
            echo HATA: Python 3.10+ bulunamadi. Lutfen python.org adresinden kurun.
            pause
            exit /b 1
        )
        python -m venv "%VENV_DIR%"
    )
    if errorlevel 1 (
        echo HATA: Sanal ortam olusturulamadi.
        pause
        exit /b 1
    )
)

set "PY=%VENV_DIR%\Scripts\python.exe"

"%PY%" -c "import cv2, numpy, mss, PySide6, pynput, PIL" >nul 2>nul
if errorlevel 1 (
    echo Eksik paketler tespit edildi. requirements.txt kuruluyor...
    "%PY%" -m pip install --upgrade pip
    "%PY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo HATA: Paket kurulumu basarisiz oldu.
        pause
        exit /b 1
    )
)

"%PY%" app.py %*
if errorlevel 1 (
    echo.
    echo Uygulama hata kodu ile kapandi: %errorlevel%
    pause
    exit /b %errorlevel%
)
