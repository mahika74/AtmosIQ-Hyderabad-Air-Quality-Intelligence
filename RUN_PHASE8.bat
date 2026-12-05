@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "ROOT=%CD%"

echo.
echo =============================================
echo ATMOSIQ - PHASE 8 TESTING AND LOCAL PRODUCTION
echo =============================================
echo.

call "%ROOT%\VERIFY_PHASE8.bat"
if errorlevel 1 (
  echo Phase 8 checks failed. Production server was not started.
  pause
  exit /b 1
)

powershell -NoProfile -Command "$l=Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue; if($l){exit 1}else{exit 0}"
if not errorlevel 1 goto :start_server

echo ERROR: Port 8000 is already occupied.
echo Stop the existing AtmosIQ backend with Ctrl+C in its server window, then rerun RUN_PHASE8.bat.
pause
exit /b 1

:start_server
start "AtmosIQ Production" cmd /k ""%ROOT%\START_PRODUCTION.bat""

echo Waiting for the production API...
for /l %%I in (1,1,20) do (
  powershell -NoProfile -Command "try { $r=Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 2; if($r.status -eq 'ok'){exit 0}else{exit 1} } catch { exit 1 }" >nul 2>nul
  if not errorlevel 1 goto :ready
  timeout /t 1 /nobreak >nul
)
echo ERROR: Production API did not become healthy within 20 seconds.
echo Inspect the AtmosIQ Production server window.
pause
exit /b 1

:ready
echo.
echo =============================================
echo ATMOSIQ PHASE 8 LOCAL PRODUCTION IS RUNNING
echo =============================================
echo Dashboard: http://127.0.0.1:8000
echo API health: http://127.0.0.1:8000/api/v1/health
echo API docs are disabled in production mode.
echo Keep the AtmosIQ Production window open.
echo Stop the server with Ctrl+C in that window.
start "" "http://127.0.0.1:8000"
pause
exit /b 0
