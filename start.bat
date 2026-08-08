@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo   口琴谱转换引擎 - 一键启动
echo ============================================

if not exist "frontend\dist" (
    echo [1/2] 前端尚未构建，正在构建...
    call npm --prefix frontend install
    if errorlevel 1 (
        echo 前端依赖安装失败，请确认已安装 Node.js
        pause
        exit /b 1
    )
    call npm --prefix frontend run build
    if errorlevel 1 (
        echo 前端构建失败
        pause
        exit /b 1
    )
) else (
    echo [1/2] 前端已构建，跳过
)

echo [2/2] 启动后端服务（浏览器 2 秒后自动打开）...
start "" cmd /c "timeout /t 2 /nobreak >nul & start "" http://127.0.0.1:8000"""

where conda >nul 2>nul
if %errorlevel%==0 (
    conda run -n miku python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
) else (
    python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
)

pause
