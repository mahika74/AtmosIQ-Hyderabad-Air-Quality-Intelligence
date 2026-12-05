@echo off
setlocal EnableExtensions
cd /d "%~dp0"

rem Remove inherited interpreter overrides; do not require manual venv activation.
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
set "VENV_PY=.venv\Scripts\python.exe"

echo =============================================
echo AtmosIQ - PHASE 4 EXPLORATORY DATA ANALYSIS
echo =============================================
echo.

if not exist "%VENV_PY%" (
    echo [1/8] Creating the project Python environment...
    where py >nul 2>nul
    if errorlevel 1 (
        echo ERROR: Python Launcher 'py' was not found.
        echo Install Python 3.11, 3.12 or 3.13 and enable the Python Launcher.
        pause
        exit /b 1
    )
    py -3 -c "import sys; print('Base Python:', sys.version); raise SystemExit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)"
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

echo [2/8] Validating the Python runtime...
"%VENV_PY%" -c "import sys, pathlib, csv, json; print('Python:',sys.version.split()[0]); print('Executable:',sys.executable); print('Standard library:',pathlib.__file__); raise SystemExit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)"
if errorlevel 1 (
    echo ERROR: Python environment validation failed. No data was processed.
    echo If the platform-independent library warning persists, repair the base Python installation.
    pause
    exit /b 1
)

echo.
echo [3/8] Installing locked Phase 3 and Phase 4 dependencies...
"%VENV_PY%" -m pip install --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 (
    echo ERROR: Dependency installation failed. Check network access and free disk space.
    pause
    exit /b 1
)

echo.
echo [4/8] Verifying backend imports and actual PyArrow Parquet read/write support...
"%VENV_PY%" backend\scripts\run_phase3_pipeline.py --check-import
if errorlevel 1 (
    echo ERROR: Phase 3 backend import check failed.
    pause
    exit /b 1
)
"%VENV_PY%" backend\scripts\run_phase4_eda.py --check-import
if errorlevel 1 (
    echo ERROR: Phase 4 backend import check failed.
    pause
    exit /b 1
)
"%VENV_PY%" backend\scripts\run_phase3_pipeline.py --preflight
if errorlevel 1 (
    echo ERROR: Parquet support or original source checksum preflight failed. No data was processed.
    pause
    exit /b 1
)

echo.
echo [5/8] Running Phase 2 and Phase 3 regression tests...
"%VENV_PY%" -m pytest backend\tests backend\tests_phase3 -q
if errorlevel 1 (
    echo ERROR: Phase 2/3 regression tests failed. No data processing was started.
    pause
    exit /b 1
)

echo.
echo [6/8] Running Phase 4 unit and real-source EDA tests in a separate process...
"%VENV_PY%" -m pytest backend\tests_phase4 -q
if errorlevel 1 (
    echo ERROR: Phase 4 tests failed. No pipeline output was published.
    pause
    exit /b 1
)

echo.
echo [7/8] Rebuilding the two verified Phase 3 Parquet datasets...
"%VENV_PY%" backend\scripts\run_phase3_pipeline.py
if errorlevel 1 (
    echo ERROR: Phase 3 data engineering did not complete. Original CSVs remain unchanged.
    pause
    exit /b 1
)

"%VENV_PY%" backend\scripts\run_phase4_eda.py --preflight
if errorlevel 1 (
    echo ERROR: Phase 4 could not verify the Phase 3 input datasets. No Phase 4 reports were changed.
    pause
    exit /b 1
)

echo.
echo [8/8] Running Phase 4 analysis and verifying every generated file...
"%VENV_PY%" backend\scripts\run_phase4_eda.py
if errorlevel 1 (
    echo ERROR: Phase 4 EDA did not complete. See data\reports\phase4_error.log.
    pause
    exit /b 1
)
"%VENV_PY%" backend\scripts\run_phase4_eda.py --verify-outputs
if errorlevel 1 (
    echo ERROR: Phase 4 output hashes or chart verification failed.
    pause
    exit /b 1
)

echo.
echo =============================================
echo PHASE 4 COMPLETED AND OUTPUTS VERIFIED
echo =============================================
echo Report: data\reports\phase4\PHASE4_EDA_REPORT.md
echo Charts: data\reports\phase4\charts\
echo Tables: data\reports\phase4\*.csv
echo.
echo Raw CSV files and Phase 3 Parquet inputs were not modified by Phase 4.
pause
exit /b 0
