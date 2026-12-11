@echo off
title LM Reference Engine - 前后台启动器
echo [LM Reference Engine / 前后台启动器] Backend: http://127.0.0.1:18080  Frontend: http://localhost:5173
REM 启动 LM Reference Engine 后端 + GUI 前端（dev 模式）；健康的现有服务会复用。
REM 用途：本地试用（外部用户）、SCS 服务器上的手动/冒烟测试运行。
REM 生产环境常驻部署仍走 systemd/服务化 + Nginx，不用本脚本常驻。
setlocal
set "ROOT=%~dp0"

REM Reuse an existing LM backend instead of binding a second process to port 18080.
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { $x=Invoke-RestMethod 'http://127.0.0.1:18080/openapi.json'; if ($x.info.title -eq 'LifeMatters API') { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
if not errorlevel 1 (
  echo Reusing LM Backend at http://127.0.0.1:18080
) else (
  set "BACKEND_PID="
  for /f "tokens=5" %%P in ('netstat -ano -p tcp ^| findstr /R /C:":18080 .*LISTENING"') do set "BACKEND_PID=%%P"
  if defined BACKEND_PID (
    echo ERROR: port 18080 is occupied, but it is not responding as the LM API.
    echo Close that process or free port 18080, then run this script again.
    endlocal
    exit /b 1
  )
  start "LM Reference Engine Backend - 后台 API" /D "%ROOT%reference_engine" cmd /k python src\api_server.py
)

REM Reuse an existing page; do not let Vite silently move to port 5174.
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { $r=Invoke-WebRequest 'http://127.0.0.1:5173' -UseBasicParsing; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
if not errorlevel 1 (
  echo Reusing frontend at http://127.0.0.1:5173
) else (
  set "FRONTEND_PID="
  for /f "tokens=5" %%P in ('netstat -ano -p tcp ^| findstr /R /C:":5173 .*LISTENING"') do set "FRONTEND_PID=%%P"
  if defined FRONTEND_PID (
    echo ERROR: port 5173 is occupied, but no page answered there.
    echo Close that process or free port 5173, then run this script again.
    endlocal
    exit /b 1
  )
  start "LM Reference Engine Frontend - Vite UI" /D "%ROOT%gui" cmd /k npm run dev
)

echo.
echo Backend:  http://127.0.0.1:18080
echo Frontend: http://localhost:5173
echo 关闭本次新开的窗口可停止对应服务；复用的服务请关闭原窗口。检查占用请运行 stop.cmd --list。
echo.
endlocal
