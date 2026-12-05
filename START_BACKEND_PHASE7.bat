@echo off
setlocal
cd /d "%~dp0"
set "ROOT=%CD%"
set "PY=%ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Python virtual environment was not found. Run RUN_PHASE7.bat first.
  pause
  exit /b 1
)
cd /d "%ROOT%\backend"
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
