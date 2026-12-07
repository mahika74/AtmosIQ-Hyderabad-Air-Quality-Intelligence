@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "VENV_PY=%CD%\.venv\Scripts\python.exe"

echo ==============================================
echo AtmosIQ - OPTIONAL PYTORCH LSTM EXPERIMENT
echo ==============================================
echo.

if not exist "%VENV_PY%" (
    echo ERROR: AtmosIQ .venv was not found.
    echo Run RUN_PHASE5.bat once to create and prepare the project environment.
    pause
    exit /b 1
)

echo [1/5] Installing the optional CPU PyTorch build...
"%VENV_PY%" -m pip install --disable-pip-version-check -r backend\requirements-lstm.txt --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 (
    echo ERROR: PyTorch installation failed. Check disk space and network access.
    pause
    exit /b 1
)

echo.
echo [2/5] Checking PyTorch and verified Phase 3 inputs...
"%VENV_PY%" backend\scripts\run_lstm_forecasting.py --preflight
if errorlevel 1 goto :failed

echo.
echo [3/5] Running the focused LSTM unit and leakage tests...
"%VENV_PY%" -m pytest backend\tests_phase5\test_lstm_forecasting.py -q
if errorlevel 1 goto :failed

echo.
echo [4/5] Training the four station-specific multi-horizon LSTMs...
"%VENV_PY%" backend\scripts\run_lstm_forecasting.py --device auto
if errorlevel 1 goto :failed

echo.
echo [5/5] Verifying reports, predictions, model checkpoints and SHA-256 hashes...
"%VENV_PY%" backend\scripts\run_lstm_forecasting.py --verify-outputs
if errorlevel 1 goto :failed

echo.
echo ==============================================
echo ATMOSIQ PYTORCH LSTM EXPERIMENT COMPLETED
echo ==============================================
echo Report: data\reports\phase5\lstm_runs\LSTM_FORECAST_REPORT.md
echo Metrics: data\reports\phase5\lstm_runs\lstm_metrics_by_station_horizon.csv
echo Versioned models and predictions: data\reports\phase5\lstm_runs\runs\
echo Existing Phase 5 HistGradientBoosting outputs were not modified.
pause
exit /b 0

:failed
echo.
echo ERROR: LSTM experiment did not complete. Existing Phase 5 outputs remain unchanged.
pause
exit /b 1
