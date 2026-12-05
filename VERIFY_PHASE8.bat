@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "ROOT=%CD%"
set "PY=%ROOT%\.venv\Scripts\python.exe"

echo.
echo =============================================
echo ATMOSIQ - PHASE 8 ACCEPTANCE CHECKS
echo =============================================
echo.

if not exist "%PY%" (
  echo ERROR: .venv Python not found. Run RUN_PHASE7.bat once to create the environment.
  exit /b 1
)

"%PY%" -c "import fastapi,uvicorn,pandas,numpy,pyarrow,httpx,pytest" >nul 2>nul
if errorlevel 1 (
  echo ERROR: Required backend packages are missing. Review backend\requirements.txt.
  exit /b 1
)

set "PYTHONPATH=%ROOT%\backend"

echo [1/7] Phase 2 regression suite...
"%PY%" -m pytest -q "%ROOT%\backend\tests"
if errorlevel 1 goto :failed

echo [2/7] Phase 3 data engineering suite...
"%PY%" -m pytest -q "%ROOT%\backend\tests_phase3"
if errorlevel 1 goto :failed

echo [3/7] Phase 4 full EDA regression suite (real-source integration included)...
"%PY%" -m pytest -q "%ROOT%\backend\tests_phase4"
if errorlevel 1 goto :failed

echo [4/7] Phase 5 forecasting suite...
"%PY%" -m pytest -q "%ROOT%\backend\tests_phase5"
if errorlevel 1 goto :failed

echo [5/7] Phase 6 intelligence suite...
"%PY%" -m pytest -q "%ROOT%\backend\tests_phase6"
if errorlevel 1 goto :failed

echo [6/7] Phase 7 API and Phase 8 production-serving suites...
"%PY%" -m pytest -q "%ROOT%\backend\tests_phase7" "%ROOT%\backend\tests_phase8"
if errorlevel 1 goto :failed

echo [7/7] Frontend production build...
node --version >nul 2>nul
if errorlevel 1 (
  echo ERROR: Node.js is required.
  exit /b 1
)
if not exist "%ROOT%\frontend\node_modules\vite\bin\vite.js" (
  echo Frontend dependencies missing. Running npm install...
  pushd "%ROOT%\frontend"
  call npm install --no-audit --no-fund
  if errorlevel 1 (
    popd
    echo ERROR: npm dependency installation failed.
    exit /b 1
  )
  popd
)
pushd "%ROOT%\frontend"
call npm run build
if errorlevel 1 (
  popd
  goto :failed
)
popd

echo.
echo Running real-data API acceptance against local Phase 3-6 products...
"%PY%" "%ROOT%\backend\scripts\phase8_acceptance.py"
if errorlevel 1 goto :failed

echo.
echo =============================================
echo PHASE 8 VERIFICATION PASSED
echo =============================================
echo Frontend production assets: frontend\dist
echo Data manifests and API products: verified by acceptance script
echo.
exit /b 0

:failed
echo.
echo ERROR: Phase 8 verification failed. Read the first failing test above.
exit /b 1
