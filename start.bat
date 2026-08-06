@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   B 站视频实时数据观测站 - 一键启动
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] 首次运行，正在创建 Python 虚拟环境...
    python -m venv .venv
    if errorlevel 1 (
        echo 创建虚拟环境失败，请确认已安装 Python 3.10+ 并加入 PATH
        pause
        exit /b 1
    )
) else (
    echo [1/3] 虚拟环境已存在
)

echo [2/3] 安装依赖（首次较慢，请稍候）...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
    echo 依赖安装失败，请检查网络后重试
    pause
    exit /b 1
)

echo [3/3] 启动服务...
echo 浏览器将自动打开；手机可访问下方"手机访问"地址（需同一 WiFi）
echo.
".venv\Scripts\python.exe" -m app.main
pause
endlocal