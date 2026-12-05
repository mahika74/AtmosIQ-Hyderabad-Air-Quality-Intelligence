@echo off
setlocal
cd /d "%~dp0"
set "VENV_PY=%CD%\.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
    echo ERROR: Project virtual environment is missing. Run RUN_PHASE5.bat first.
    pause
    exit /b 1
)
"%VENV_PY%" backend\scripts\run_phase5_forecasting.py --verify-outputs
if errorlevel 1 (
    echo ERROR: Phase 5 outputs could not be verified.
    pause
    exit /b 1
)
echo Phase 5 output integrity verification passed.
pause
exit /b 0
