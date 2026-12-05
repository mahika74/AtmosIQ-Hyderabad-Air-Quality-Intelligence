@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title AtmosIQ - Phase 2 Hyderabad Data Audit

echo =============================================
echo AtmosIQ - PHASE 2 / QUICK DATA AUDIT
echo =============================================
echo.
echo Pilot stations: ECIL Kapra, IITH Kandi, Zoo Park, New Malakpet
echo Source catalogue is loaded locally. No OpenCity API/download request is made.
echo Add original CSV or CSV.GZ files under data\raw\opencity.
echo.

where py >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_LAUNCHER=py -3"
) else (
    where python >nul 2>&1
    if errorlevel 1 goto :python_missing
    set "PYTHON_LAUNCHER=python"
)

%PYTHON_LAUNCHER% -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)"
if errorlevel 1 goto :python_version

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating Python 3.11+ virtual environment...
    %PYTHON_LAUNCHER% -m venv .venv
    if errorlevel 1 goto :environment_error
) else (
    echo [1/4] Using existing virtual environment...
)

".venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)"
if errorlevel 1 goto :venv_version

 echo.
echo [2/4] Installing/verifying backend dependencies...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 goto :dependency_error

echo.
echo [3/4] Running the offline automated test suite...
".venv\Scripts\python.exe" -m pytest backend\tests -q
if errorlevel 1 goto :test_error

echo.
echo [4/4] Building the local source catalogue and auditing local CSV files...
".venv\Scripts\python.exe" backend\scripts\phase2_data_audit.py all --profile quick
if errorlevel 1 goto :application_error

if not exist "data\reports\phase2\FEASIBILITY_REPORT.md" goto :report_missing

echo.
echo =============================================
echo PHASE 2 TOOLING RUN COMPLETED
echo =============================================
echo.
echo Review:
echo data\reports\phase2\FEASIBILITY_REPORT.md
echo.
echo A successful tooling run does not mean source measurements were audited.
echo The report states whether local CSV files were found and what remains to be done.
start "" "data\reports\phase2\FEASIBILITY_REPORT.md"
echo.
pause
exit /b 0

:python_missing
echo Python was not found. Install Python 3.11+ and enable the Python Launcher or add python.exe to PATH.
goto :failed
:python_version
echo AtmosIQ requires Python 3.11 or newer.
goto :failed
:venv_version
echo The existing .venv uses an unsupported Python version. Delete .venv and rerun this file.
goto :failed
:environment_error
echo Python virtual environment setup failed. Confirm Python 3.11+ is installed.
goto :failed
:dependency_error
echo Dependency installation failed. Check internet access and backend\requirements.txt.
goto :failed
:test_error
echo The offline test suite failed. Do not proceed; share the test output for diagnosis.
goto :failed
:application_error
echo The local Phase 2 program encountered an unexpected defect. Share the terminal output.
goto :failed
:report_missing
echo The report was not generated. Share the terminal output.
goto :failed

:failed
echo.
echo Original source CSV files are never overwritten by the audit.
pause
exit /b 1
