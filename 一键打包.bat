@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==========================================
echo   抖音视频高清下载器 - Windows 打包工具
echo ==========================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 没有找到 Python。请先安装 Python 3.10 或更高版本，并勾选 Add Python to PATH。
    pause
    exit /b 1
)

if not exist "douyin_downloader_gui_v2.py" (
    echo [错误] 缺少 douyin_downloader_gui_v2.py
    pause
    exit /b 1
)
if not exist "download_douyin_fixed_v4.py" (
    echo [错误] 缺少 download_douyin_fixed_v4.py
    pause
    exit /b 1
)

echo [1/4] 安装 PyInstaller...
python -m pip install --upgrade pyinstaller
if errorlevel 1 goto failed

echo.
echo [2/4] 清理旧打包结果...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist "抖音视频高清下载器.spec" del /q "抖音视频高清下载器.spec"

echo.
echo [3/4] 打包 GUI...
python -m PyInstaller --noconfirm --clean --windowed --onedir ^
  --name "抖音视频高清下载器" ^
  --add-data "douyin_downloader_icon.png;." ^
  douyin_downloader_gui_v2.py
if errorlevel 1 goto failed

echo.
echo [4/4] 复制下载脚本、图标和独立 Python 运行环境...
set "APP_OUT=dist\抖音视频高清下载器"
copy /y "download_douyin_fixed_v4.py" "%APP_OUT%\download_douyin_fixed_v4.py" >nul
copy /y "douyin_downloader_icon.png" "%APP_OUT%\douyin_downloader_icon.png" >nul

if exist "douyin_downloader_icon.ico" (
    copy /y "douyin_downloader_icon.ico" "%APP_OUT%\douyin_downloader_icon.ico" >nul
)

python copy_runtime.py "%CD%\%APP_OUT%\_runtime"
if errorlevel 1 goto failed

echo.
echo ==========================================
echo 打包完成！
echo 程序位置：%CD%\%APP_OUT%\抖音视频高清下载器.exe
echo.
echo 注意：请整个复制“抖音视频高清下载器”文件夹，
echo 不要只拿 exe 文件。首次运行 PR 修复版仍需联网获取源码。
echo ==========================================
pause
exit /b 0

:failed
echo.
echo [失败] 打包过程中出现错误，请检查上方报错信息。
pause
exit /b 1
