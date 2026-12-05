@echo off
setlocal
cd /d "%~dp0"
set "ROOT=%CD%"
set "PY=%ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo ERROR: Project virtual environment not found. Run RUN_PHASE8.bat first.
  pause
  exit /b 1
)
if not exist "%ROOT%\frontend\dist\index.html" (
  echo ERROR: Production frontend build is missing. Run VERIFY_PHASE8.bat first.
  pause
  exit /b 1
)
cd /d "%ROOT%\backend"
set "ATMOSIQ_ENV=production"
set "PORT=8000"
echo Starting AtmosIQ production server on http://127.0.0.1:8000
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
