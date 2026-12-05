@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "VENV_PY=%CD%\.venv\Scripts\python.exe"

echo =============================================
echo AtmosIQ - PHASE 6 ORIGINAL INTELLIGENCE
echo =============================================
echo.

echo [1/10] Checking the project Python environment...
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
    if errorlevel 1 goto :environment_error
)
if not exist "%VENV_PY%" goto :environment_error
"%VENV_PY%" -c "import sys,pathlib; print('Python:',sys.version.split()[0]); print('Executable:',sys.executable); print('Standard library:',pathlib.__file__); raise SystemExit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)"
if errorlevel 1 goto :environment_error

echo.
echo [2/10] Installing locked dependencies for Phases 2-6...
"%VENV_PY%" -m pip install --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 goto :dependency_error

echo.
echo [3/10] Checking backend imports and real Parquet support...
"%VENV_PY%" backend\scripts\run_phase3_pipeline.py --check-import
if errorlevel 1 goto :import_error
"%VENV_PY%" backend\scripts\run_phase4_eda.py --check-import
if errorlevel 1 goto :import_error
"%VENV_PY%" backend\scripts\run_phase5_forecasting.py --check-import
if errorlevel 1 goto :import_error
"%VENV_PY%" backend\scripts\run_phase6_intelligence.py --check-import
if errorlevel 1 goto :import_error
"%VENV_PY%" backend\scripts\run_phase3_pipeline.py --preflight
if errorlevel 1 goto :preflight_error

echo.
echo [4/10] Running Phase 2 regression tests...
"%VENV_PY%" -m pytest backend\tests -q
if errorlevel 1 goto :test_error

echo.
echo [5/10] Running Phase 3 regression tests...
"%VENV_PY%" -m pytest backend\tests_phase3 -q
if errorlevel 1 goto :test_error

echo.
echo [6/10] Running Phase 4 regression tests...
"%VENV_PY%" -m pytest backend\tests_phase4 -q
if errorlevel 1 goto :test_error

echo.
echo [7/10] Running Phase 5 feature, leakage and modelling tests...
"%VENV_PY%" -m pytest backend\tests_phase5 -q
if errorlevel 1 goto :test_error

echo.
echo [8/10] Running Phase 6 anomaly, hyperlocal and forecast-evaluation tests...
"%VENV_PY%" -m pytest backend\tests_phase6 -q
if errorlevel 1 goto :test_error

echo.
echo [9/10] Rebuilding and verifying Phase 3, Phase 4 and Phase 5 prerequisites...
"%VENV_PY%" backend\scripts\run_phase3_pipeline.py
if errorlevel 1 goto :pipeline_error
"%VENV_PY%" backend\scripts\run_phase4_eda.py --preflight
if errorlevel 1 goto :preflight_error
"%VENV_PY%" backend\scripts\run_phase4_eda.py
if errorlevel 1 goto :pipeline_error
"%VENV_PY%" backend\scripts\run_phase4_eda.py --verify-outputs
if errorlevel 1 goto :pipeline_error
"%VENV_PY%" backend\scripts\run_phase5_forecasting.py --preflight
if errorlevel 1 goto :preflight_error
"%VENV_PY%" backend\scripts\run_phase5_forecasting.py
if errorlevel 1 goto :pipeline_error
"%VENV_PY%" backend\scripts\run_phase5_forecasting.py --verify-outputs
if errorlevel 1 goto :pipeline_error

echo.
echo [10/10] Running Phase 6 intelligence and verifying every report, table, GeoJSON and chart hash...
"%VENV_PY%" backend\scripts\run_phase6_intelligence.py --preflight
if errorlevel 1 goto :preflight_error
"%VENV_PY%" backend\scripts\run_phase6_intelligence.py
if errorlevel 1 goto :pipeline_error
"%VENV_PY%" backend\scripts\run_phase6_intelligence.py --verify-outputs
if errorlevel 1 goto :pipeline_error

echo.
echo =============================================
echo PHASE 6 INTELLIGENCE COMPLETED AND VERIFIED
echo =============================================
echo Report: data\reports\phase6\PHASE6_INTELLIGENCE_REPORT.md
echo Summary: data\reports\phase6\phase6_summary.json
echo Versioned outputs: data\reports\phase6\runs\
echo.
echo Original CSV files remain unchanged. No spatial interpolation or model promotion was performed.
echo Station coordinates are external reference candidates and require TSPCB confirmation.
pause
exit /b 0

:environment_error
echo ERROR: Python environment validation or virtual environment creation failed.
pause
exit /b 1

:dependency_error
echo ERROR: Dependency installation failed. Check internet/package-index access and available disk space.
pause
exit /b 1

:import_error
echo ERROR: A backend import check failed. No data pipeline was started.
pause
exit /b 1

:preflight_error
echo ERROR: A dependency, source, Parquet, Phase 3 or Phase 5 preflight failed. No Phase 6 outputs were published.
pause
exit /b 1

:test_error
echo ERROR: A regression test failed. No Phase 6 intelligence run was started.
pause
exit /b 1

:pipeline_error
echo ERROR: A previous phase or Phase 6 output verification failed. Review the phase-specific report/log.
pause
exit /b 1
