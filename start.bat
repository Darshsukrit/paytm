@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if /i "%~1"=="backend" goto backend
if /i "%~1"=="frontend" goto frontend

set "PYTHON=.venv\Scripts\python.exe"
where npm.cmd >nul 2>&1
if errorlevel 1 (
    echo npm was not found. Install Node.js and reopen the terminal.
    goto failed
)
if not exist "%PYTHON%" (
    echo Creating the Python virtual environment...
    py -3 -m venv .venv || goto failed
)
"%PYTHON%" -c "import rakshak_verify.main, uvicorn, asyncpg" >nul 2>&1
if errorlevel 1 (
    echo Installing backend dependencies...
    "%PYTHON%" -m pip install -e . || goto failed
)

if not exist frontend\node_modules\next\dist\bin\next (
    echo Installing frontend dependencies with npm...
    pushd frontend || goto failed
    call npm.cmd install --no-package-lock
    if errorlevel 1 (
        popd
        goto failed
    )
    popd
)
if not exist frontend\.env.local (
    if not exist frontend\.env copy frontend\.env.example frontend\.env.local >nul
)

"%PYTHON%" scripts\prepare_local.py || goto failed
if /i "%~1"=="--setup-only" exit /b 0

start "Rakshak Backend" /d "%CD%" "%ComSpec%" /d /k call start.bat backend
start "Rakshak Frontend" /d "%CD%" "%ComSpec%" /d /k call start.bat frontend
echo Backend: http://127.0.0.1:8000/health
echo Frontend: http://127.0.0.1:3000
exit /b 0

:backend
".venv\Scripts\python.exe" -m uvicorn rakshak_verify.main:app --reload --host 127.0.0.1 --port 8000
exit /b %errorlevel%

:frontend
cd frontend || exit /b 1
call npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
exit /b %errorlevel%

:failed
echo Rakshak could not start. See the error above.
if /i not "%~1"=="--setup-only" pause
exit /b 1
