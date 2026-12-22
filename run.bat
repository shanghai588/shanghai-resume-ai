@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo.
echo   ==================================================
echo     上海大学生 AI 简历智能分析求职助手
echo   ==================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo   [X] 没有检测到 python 命令。
  echo       先安装 Python 3.10 或更高版本，安装时务必勾选
  echo       "Add python.exe to PATH"，装完重开这个窗口。
  echo       下载地址：https://www.python.org/downloads/
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo   [1/3] 首次运行，创建虚拟环境 .venv ...
  python -m venv .venv
  if errorlevel 1 (
    echo   [X] 虚拟环境创建失败，请检查 Python 安装是否完整。
    pause
    exit /b 1
  )
) else (
  echo   [1/3] 虚拟环境已存在，跳过创建。
)

echo   [2/3] 检查并安装依赖（首次约 20-60 秒）...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo   [X] 依赖安装失败，多半是网络问题。换清华镜像重试：
  echo       .venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
  echo.
  pause
  exit /b 1
)

echo   [3/3] 启动服务，稍等 2-3 秒浏览器会自动打开 ...
echo.
".venv\Scripts\python.exe" app.py

echo.
echo   服务已停止。若上面有红色报错，把报错内容发我。
pause
