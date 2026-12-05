@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Project environment not found. Run RUN_PHASE4.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" backend\scripts\run_phase4_eda.py --verify-outputs
if errorlevel 1 (
    echo Phase 4 output verification failed.
    pause
    exit /b 1
)
echo Phase 4 output verification passed.
pause
exit /b 0
