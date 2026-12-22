@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set LOG=诊断结果.txt
echo 诊断时间：%date% %time% > "%LOG%"

echo ==== Python ==== >> "%LOG%"
where python >> "%LOG%" 2>&1
python -V >> "%LOG%" 2>&1

echo. >> "%LOG%"
echo ==== 虚拟环境 ==== >> "%LOG%"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -V >> "%LOG%" 2>&1
  ".venv\Scripts\python.exe" -c "import fastapi,uvicorn;print('fastapi/uvicorn 已安装')" >> "%LOG%" 2>&1
) else (
  echo 未创建 .venv >> "%LOG%"
)

echo. >> "%LOG%"
echo ==== 端口占用（8000-8003）==== >> "%LOG%"
netstat -ano | findstr ":8000" >> "%LOG%" 2>&1
netstat -ano | findstr ":8001" >> "%LOG%" 2>&1

echo. >> "%LOG%"
echo ==== 本机是否已有服务在跑 ==== >> "%LOG%"
powershell -NoProfile -Command "try{(Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8000/api/health).Content}catch{'8000 无响应'}" >> "%LOG%" 2>&1

type "%LOG%"
echo.
echo   诊断结果已写入 诊断结果.txt
pause
