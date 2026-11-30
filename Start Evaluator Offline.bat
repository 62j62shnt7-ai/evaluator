@echo off
setlocal
cd /d "%~dp0."
set "UT_PY=%~dp0runtime\python.exe"
if not exist "%UT_PY%" (
    echo Embedded Windows x64 runtime is missing. Extract the whole ZIP first.
    pause
    exit /b 1
)
"%UT_PY%" -B -c "import evaluator, openpyxl, sqlite3" >nul 2>nul
if errorlevel 1 (
    echo The supplied runtime could not load. No download or installation was attempted.
    echo Re-extract the ZIP into a folder you can read and check with IT if Windows blocks it.
    pause
    exit /b 1
)
set "UT_PROJECT=%LOCALAPPDATA%\UT Evaluator Pilot"
if not "%~1"=="" set "UT_PROJECT=%~1"
echo Starting UT Evaluator at http://127.0.0.1:8765/
echo Your pilot project is separate from existing projects.
"%UT_PY%" -B -m evaluator --project "%UT_PROJECT%"
if errorlevel 1 (
    echo UT Evaluator did not finish normally. Read the output above.
    pause
    exit /b 1
)
