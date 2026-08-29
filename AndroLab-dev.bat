@echo off
setlocal
chcp 65001 >nul
title AndroLab
cd /d "%~dp0"
python androlab.py
if errorlevel 1 (
    echo.
    echo [!] Gagal menjalankan. Pastikan Python terinstall:
    echo     https://www.python.org/downloads/
    pause
)
