@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "ROOT=%CD%"
set "PY=%ROOT%\.venv\Scripts\python.exe"

echo.
echo =============================================
echo ATMOSIQ - PHASE 7 APPLICATION INTEGRATION
echo =============================================
echo.

if not exist "%ROOT%\backend\app\main.py" (
  echo ERROR: backend\app\main.py was not found. Extract the complete project ZIP first.
  pause
  exit /b 1
)

if not exist "%PY%" (
  echo Creating the project virtual environment...
  py -3.13 -m venv "%ROOT%\.venv"
  if errorlevel 1 (
    echo ERROR: Could not create the Python 3.13 virtual environment.
    pause
    exit /b 1
  )
)

"%PY%" -c "import fastapi, uvicorn, pandas, numpy, pyarrow, pytest, httpx" >nul 2>nul
if errorlevel 1 (
  echo Installing missing backend dependencies...
  "%PY%" -m ensurepip --upgrade >nul 2>nul
  "%PY%" -m pip install --disable-pip-version-check -r "%ROOT%\backend\requirements.txt"
  if errorlevel 1 (
    echo ERROR: Backend dependency installation failed. Check disk space and pip output.
    pause
    exit /b 1
  )
)

echo Verifying Phase 6 outputs...
"%PY%" "%ROOT%\backend\scripts\run_phase6_intelligence.py" --verify-outputs
if errorlevel 1 (
  echo ERROR: Phase 6 output verification failed. Run RUN_PHASE6.bat and resolve its errors before Phase 7.
  pause
  exit /b 1
)

echo Running Phase 7 API regression tests...
"%PY%" -m pytest -q "%ROOT%\backend\tests_phase7"
if errorlevel 1 (
  echo ERROR: Phase 7 API tests failed. The application will not be launched.
  pause
  exit /b 1
)

node --version >nul 2>nul
if errorlevel 1 (
  echo ERROR: Node.js is required for the React frontend. Install a current Node.js LTS release and rerun this launcher.
  pause
  exit /b 1
)

if not exist "%ROOT%\frontend\node_modules\vite\bin\vite.js" (
  echo Installing frontend dependencies. This is normally needed only once...
  pushd "%ROOT%\frontend"
  call npm install
  if errorlevel 1 (
    popd
    echo ERROR: Frontend dependency installation failed. Check Node.js/npm and network access.
    pause
    exit /b 1
  )
  popd
)

echo Building the React dashboard...
pushd "%ROOT%\frontend"
call npm run build
if errorlevel 1 (
  popd
  echo ERROR: Frontend build failed. Review the TypeScript/Vite output above.
  pause
  exit /b 1
)
popd

echo Starting the read-only FastAPI backend...
start "AtmosIQ API" cmd /k ""%ROOT%\START_BACKEND_PHASE7.bat""

echo Starting the React dashboard...
start "AtmosIQ Frontend" cmd /k ""%ROOT%\START_FRONTEND_PHASE7.bat""

timeout /t 4 /nobreak >nul
start "" "http://127.0.0.1:5173"
echo.
echo =============================================
echo PHASE 7 APPLICATION LAUNCH REQUESTED
echo =============================================
echo Dashboard : http://127.0.0.1:5173
echo API docs  : http://127.0.0.1:8000/docs
echo API health: http://127.0.0.1:8000/api/v1/health
echo.
echo Keep both server windows open while using AtmosIQ.
echo Press Ctrl+C in each server window to stop it.
echo.
pause
exit /b 0
