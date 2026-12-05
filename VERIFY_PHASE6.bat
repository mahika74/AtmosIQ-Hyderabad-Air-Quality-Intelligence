@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "VENV_PY=%CD%\.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
    echo ERROR: Phase 6 virtual environment is missing. Run RUN_PHASE6.bat first.
    pause
    exit /b 1
)
"%VENV_PY%" backend\scripts\run_phase6_intelligence.py --verify-outputs
if errorlevel 1 (
    echo Phase 6 verification failed.
    pause
    exit /b 1
)
echo Phase 6 verification passed.
pause
exit /b 0
