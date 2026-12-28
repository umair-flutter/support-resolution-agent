@echo off
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist ".venv\Scripts\python.exe" (
  echo First start: installing packages. Please wait...
  %PY% -m venv .venv || goto :nopython
  ".venv\Scripts\python.exe" -m pip install -q -r requirements-dev.txt || goto :fail
)
if /i "%1"=="test" ( ".venv\Scripts\python.exe" -m pytest -q & pause & exit /b )
if /i "%1"=="eval" ( ".venv\Scripts\python.exe" eval\run_eval.py & pause & exit /b )
start "" /min cmd /c "timeout /t 4 /nobreak >nul & start http://localhost:8101"
".venv\Scripts\python.exe" -m uvicorn app.main:factory --factory --host 127.0.0.1 --port 8101
pause
exit /b
:nopython
echo Python was not found. Install Python 3.11 or newer from python.org and tick "Add python.exe to PATH".
pause
exit /b 1
:fail
echo Installing packages failed. Check your internet connection and run this file again.
rmdir /s /q .venv
pause
exit /b 1
