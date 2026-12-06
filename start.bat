@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo   口琴谱工坊 - 一键启动
echo ============================================

if exist ".venv\Scripts\python.exe" (set "PY=.venv\Scripts\python.exe") else (set "PY=python")
"%PY%" -V >nul 2>&1
if errorlevel 1 (
    echo 找不到 Python，请先按 README 建 venv：python -m venv .venv
    pause
    exit /b 1
)

if not exist "frontend\dist" (
    echo [1/2] 前端尚未构建，正在构建...
    call npm --prefix frontend ci
    if errorlevel 1 (
        echo 前端依赖安装失败，请确认已安装 Node.js 20+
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

echo [2/2] 启动后端服务 http://127.0.0.1:8000 ...
start "" powershell -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8000'"

"%PY%" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 (
    echo 启动失败：请先 pip install -r requirements.txt
    pause
)
