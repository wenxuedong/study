@echo off
setlocal
cd /d "%~dp0"

where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw -3 "%~dp0douyin_downloader_gui_v2.py"
    exit /b 0
)

where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw "%~dp0douyin_downloader_gui_v2.py"
    exit /b 0
)

echo Python's windowless launcher (pyw or pythonw) was not found.
echo Please install Python 3 with the Python launcher enabled.
pause
exit /b 1
