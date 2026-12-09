@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  Abiana Pro - Portable EXE Build
echo ============================================================

echo [1/3] Checking Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not available on PATH.
    exit /b 1
)

echo [2/3] Installing / checking requirements...
python -m pip install -r requirements-dev.txt
if errorlevel 1 goto :fail

echo [3/3] Building portable single-file EXE...
python -m PyInstaller AbianaPro.spec --clean --noconfirm
if errorlevel 1 goto :fail

echo.
echo ============================================================
echo  Build complete: %CD%\dist\AbianaPro.exe
echo ============================================================
exit /b 0

:fail
echo.
echo Build failed.
exit /b 1
