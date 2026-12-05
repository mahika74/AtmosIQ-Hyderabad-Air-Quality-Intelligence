@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo ERROR: Project virtual environment not found. Run RUN_PHASE7.bat first.
  pause
  exit /b 1
)
echo Verifying Phase 6 integration inputs...
"%PY%" "%CD%\backend\scripts\run_phase6_intelligence.py" --verify-outputs
if errorlevel 1 exit /b 1
echo.
echo Running Phase 7 API tests...
"%PY%" -m pytest -q "%CD%\backend\tests_phase7"
if errorlevel 1 exit /b 1
echo.
echo Phase 7 verification checks passed.
pause
exit /b 0
