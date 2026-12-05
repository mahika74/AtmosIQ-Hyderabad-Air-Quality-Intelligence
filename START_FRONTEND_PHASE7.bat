@echo off
setlocal
cd /d "%~dp0"
if not exist "%CD%\frontend\node_modules\vite\bin\vite.js" (
  echo Frontend dependencies are missing. Run RUN_PHASE7.bat first.
  pause
  exit /b 1
)
cd /d "%CD%\frontend"
call npm run dev -- --host 127.0.0.1
