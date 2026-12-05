@echo off

setlocal EnableExtensions

cd /d "%~dp0"



rem Do not inherit a Python home/path override from an activated shell.

set "PYTHONHOME="

set "PYTHONPATH="

set "PYTHONUTF8=1"



set "VENV_PY=.venv\Scripts\python.exe"



echo =============================================

echo AtmosIQ - PHASE 3 DATA ENGINEERING

echo =============================================

echo.



if not exist "%VENV_PY%" (

    echo [1/5] Creating the project virtual environment...

    where py >nul 2>nul

    if errorlevel 1 (

        echo ERROR: Python Launcher 'py' was not found.

        echo Install Python 3.11, 3.12 or 3.13 and enable the Python Launcher.

        pause

        exit /b 1

    )

    py -3 -c "import sys; ok=(3,11) <= sys.version_info[:2] < (3,14); print('Base Python:', sys.version); raise SystemExit(0 if ok else 1)"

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

    echo ERROR: The virtual environment Python executable is missing.

    pause

    exit /b 1

)



echo [2/5] Checking Python and standard-library paths...

"%VENV_PY%" -c "import sys, pathlib, csv, json, venv; print('Python:', sys.version.split()[0]); print('Executable:', sys.executable); print('Environment:', sys.prefix); print('Base environment:', sys.base_prefix); print('Standard library:', pathlib.__file__); raise SystemExit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)"

if errorlevel 1 (

    echo ERROR: Python environment validation failed.

    echo Delete only the .venv folder and rerun this launcher. If the warning persists, repair the base Python installation.

    pause

    exit /b 1

)



echo.

echo [3/5] Installing the tested Phase 3 dependencies...

"%VENV_PY%" -m pip install --disable-pip-version-check -r backend\requirements.txt

if errorlevel 1 (

    echo ERROR: Dependency installation failed. Check internet access and available disk space.

    pause

    exit /b 1

)



echo.

echo [4/5] Verifying imports, Parquet support, source checksums and automated tests...

"%VENV_PY%" backend\scripts\run_phase3_pipeline.py --check-import

if errorlevel 1 (

    echo ERROR: Backend import preflight failed. No data processing was started.

    pause

    exit /b 1

)

"%VENV_PY%" backend\scripts\run_phase3_pipeline.py --preflight

if errorlevel 1 (

    echo ERROR: Parquet or source-integrity preflight failed. No curated data was written.

    pause

    exit /b 1

)

"%VENV_PY%" -m pytest backend\tests backend\tests_phase3 -q

if errorlevel 1 (

    echo ERROR: Automated tests failed. No data processing was started.

    pause

    exit /b 1

)



echo.

echo [5/5] Building the curated Parquet datasets and reports...

"%VENV_PY%" backend\scripts\run_phase3_pipeline.py

if errorlevel 1 (

    echo ERROR: Pipeline did not complete. See data\reports\phase3\phase3_error.log.

    pause

    exit /b 1

)



echo.

echo =============================================

if not exist "data\processed\historical_aqi\hourly_aqi.parquet" (

    echo ERROR: Historical AQI Parquet output is missing.

    pause

    exit /b 1

)

if not exist "data\processed\pollutant_observations\pollutant_observations.parquet" (

    echo ERROR: Pollutant Parquet output is missing.

    pause

    exit /b 1

)

if not exist "data\reports\phase3\PHASE3_DATA_ENGINEERING_REPORT.md" (

    echo ERROR: Phase 3 report is missing.

    pause

    exit /b 1

)

echo PHASE 3 COMPLETED SUCCESSFULLY

echo =============================================

echo Report: data\reports\phase3\PHASE3_DATA_ENGINEERING_REPORT.md

echo.

pause

exit /b 0

