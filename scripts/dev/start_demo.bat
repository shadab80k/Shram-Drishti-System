@echo off
rem ============================================================
rem  Shram-Drishti AI - Start Everything (one click)
rem  Starts: backend API (port 8000) + dashboard (port 3000)
rem  Prereq: `pip install -e ".[dev]"` and `bootstrap.py --reset`
rem          must have run at least once.
rem ============================================================
setlocal
cd /d "%~dp0\..\.."

echo [1/2] Starting backend API on http://localhost:8000 ...
start "ShramDrishti API" cmd /k ".venv\Scripts\python -m uvicorn app.main:app --port 8000"

echo [2/2] Starting dashboard on http://localhost:3000 ...
cd frontend
start "ShramDrishti Dashboard" cmd /k "npm run dev"

timeout /t 8 /nobreak >nul
echo.
echo ============================================================
echo  Shram-Drishti AI is starting:
echo    Dashboard : http://localhost:3000
echo    API docs  : http://localhost:8000/docs
echo    Demo token: inspector-token-1  (switch roles in the navbar)
echo ============================================================
endlocal
