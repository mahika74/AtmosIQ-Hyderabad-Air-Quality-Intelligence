@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "VENV_PY=%CD%\.venv\Scripts\python.exe"

echo =============================================
echo AtmosIQ - PHASE 5 PM2.5 FORECAST MODELLING
echo =============================================
echo.

echo [1/9] Checking the project Python environment...
if not exist "%VENV_PY%" (
    where py >nul 2>nul
    if errorlevel 1 (
        echo ERROR: Python Launcher 'py' was not found.
        echo Install Python 3.11, 3.12 or 3.13 and enable the Python Launcher.
        pause
        exit /b 1
    )
    py -3 -c "import sys; print('Base Python:',sys.version); raise SystemExit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)"
    if errorlevel 1 (
        echo ERROR: Python 3.11, 3.12 or 3.13 is required.
        pause
        exit /b 1
    )
    py -3 -m venv .venv
    if errorlevel 1 (
        echo ERROR: Virtual environment creation failed.
        pause
        exit /b 1
    )
)
if not exist "%VENV_PY%" (
    echo ERROR: Virtual environment Python executable is missing.
    pause
    exit /b 1
)
"%VENV_PY%" -c "import sys,pathlib,csv,json; print('Python:',sys.version.split()[0]); print('Executable:',sys.executable); print('Standard library:',pathlib.__file__); raise SystemExit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)"
if errorlevel 1 (
    echo ERROR: Python environment validation failed. No data was processed.
    pause
    exit /b 1
)

echo.
echo [2/9] Installing locked Phase 2-5 dependencies (including SciPy and scikit-learn)...
"%VENV_PY%" -m pip install --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 (
    echo ERROR: Dependency installation failed. Check internet access, package index access and free disk space.
    pause
    exit /b 1
)

echo.
echo [3/9] Checking Phase 3, Phase 4 and Phase 5 imports...
"%VENV_PY%" backend\scripts\run_phase3_pipeline.py --check-import
if errorlevel 1 goto :import_error
"%VENV_PY%" backend\scripts\run_phase4_eda.py --check-import
if errorlevel 1 goto :import_error
"%VENV_PY%" backend\scripts\run_phase5_forecasting.py --check-import
if errorlevel 1 goto :import_error
"%VENV_PY%" backend\scripts\run_phase3_pipeline.py --preflight
if errorlevel 1 goto :preflight_error

echo.
echo [4/9] Running Phase 2 regression tests...
"%VENV_PY%" -m pytest backend\tests -q
if errorlevel 1 goto :test_error

echo.
echo [5/9] Running Phase 3 regression tests...
"%VENV_PY%" -m pytest backend\tests_phase3 -q
if errorlevel 1 goto :test_error

echo.
echo [6/9] Running Phase 4 regression tests...
"%VENV_PY%" -m pytest backend\tests_phase4 -q
if errorlevel 1 goto :test_error

echo.
echo [7/9] Running Phase 5 unit, leakage and synthetic end-to-end tests...
"%VENV_PY%" -m pytest backend\tests_phase5 -q
if errorlevel 1 goto :test_error

echo.
echo [8/9] Rebuilding and verifying Phase 3 and Phase 4 inputs...
"%VENV_PY%" backend\scripts\run_phase3_pipeline.py
if errorlevel 1 goto :pipeline_error
"%VENV_PY%" backend\scripts\run_phase4_eda.py --preflight
if errorlevel 1 goto :pipeline_error
"%VENV_PY%" backend\scripts\run_phase4_eda.py
if errorlevel 1 goto :pipeline_error
"%VENV_PY%" backend\scripts\run_phase4_eda.py --verify-outputs
if errorlevel 1 goto :pipeline_error

echo.
echo [9/9] Running Phase 5 forecasting and verifying every model/report/chart hash...
"%VENV_PY%" backend\scripts\run_phase5_forecasting.py --preflight
if errorlevel 1 goto :preflight_error
"%VENV_PY%" backend\scripts\run_phase5_forecasting.py
if errorlevel 1 goto :pipeline_error
"%VENV_PY%" backend\scripts\run_phase5_forecasting.py --verify-outputs
if errorlevel 1 goto :pipeline_error

echo.
echo =============================================
echo PHASE 5 FORECAST MODELLING COMPLETED AND VERIFIED
echo =============================================
echo Report: data\reports\phase5\PHASE5_FORECAST_REPORT.md
echo Summary: data\reports\phase5\phase5_summary.json
echo Models and detailed outputs: data\reports\phase5\runs\
echo.
echo Original source CSVs and Phase 3 Parquet products remain unchanged by Phase 5.
echo No model is automatically promoted to production.
pause
exit /b 0

:import_error
echo ERROR: One or more backend import checks failed. No pipeline was started.
pause
exit /b 1

:preflight_error
echo ERROR: Source, dependency or Phase 3 Parquet preflight failed. No Phase 5 model was trained.
pause
exit /b 1

:test_error
echo ERROR: A regression test failed. No Phase 5 model was trained.
pause
exit /b 1

:pipeline_error
echo ERROR: A pipeline stage or output verification failed. See the phase-specific diagnostic log.
pause
exit /b 1
