@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title AtmosIQ - Phase 2 Hyderabad Data Audit

echo =============================================
echo AtmosIQ - PHASE 2 / EXTENDED LOCAL AUDIT
echo =============================================
echo The bundled source catalogue contains the four-station pilot only.
echo This profile audits all local CSV files under data\raw\opencity.
echo No remote download is attempted.
echo.
choice /C YN /M "Continue with the local source audit"
if errorlevel 2 exit /b 0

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
    %PYTHON_LAUNCHER% -m venv .venv
    if errorlevel 1 goto :environment_error
)

".venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)"
if errorlevel 1 goto :venv_version

".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 goto :dependency_error
".venv\Scripts\python.exe" -m pytest backend\tests -q
if errorlevel 1 goto :test_error
".venv\Scripts\python.exe" backend\scripts\phase2_data_audit.py all --profile full
if errorlevel 1 goto :application_error

if not exist "data\reports\phase2\FEASIBILITY_REPORT.md" goto :report_missing
start "" "data\reports\phase2\FEASIBILITY_REPORT.md"
pause
exit /b 0

:python_missing
echo Python was not found. Install Python 3.11+.
goto :failed
:python_version
echo AtmosIQ requires Python 3.11 or newer.
goto :failed
:venv_version
echo The existing .venv uses an unsupported Python version. Delete .venv and rerun this file.
goto :failed
:environment_error
echo Python virtual environment setup failed.
goto :failed
:dependency_error
echo Dependency installation failed. Check internet access.
goto :failed
:test_error
echo The offline test suite failed. Do not proceed.
goto :failed
:application_error
echo The local Phase 2 program encountered an unexpected defect.
goto :failed
:report_missing
echo The report was not generated.
goto :failed
:failed
echo Original source files remain untouched.
pause
exit /b 1
