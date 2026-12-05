@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
    echo .venv not found. Run RUN_PHASE3.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" backend\scripts\run_phase3_pipeline.py --check-import
if errorlevel 1 goto :failed
".venv\Scripts\python.exe" backend\scripts\run_phase3_pipeline.py --preflight
if errorlevel 1 goto :failed
".venv\Scripts\python.exe" -m pytest backend\tests backend\tests_phase3 -q
if errorlevel 1 goto :failed
echo.
echo Phase 3 verification passed. No data pipeline was run by this verification file.
pause
exit /b 0
:failed
echo.
echo Phase 3 verification failed. No curated data pipeline was run.
pause
exit /b 1
