@echo off
setlocal

echo Starting Rakshak Verify Backend...
start "Rakshak Backend" cmd /k "cd /d "%~dp0" && call .venv\Scripts\activate.bat && uvicorn rakshak_verify.main:app --reload --host 0.0.0.0 --port 8000"

echo Starting Rakshak Verify Frontend...
start "Rakshak Frontend" cmd /k "cd /d "%~dp0frontend" && pnpm dev"

echo Both servers are starting in separate windows.
endlocal
