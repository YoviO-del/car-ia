@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Follow README.md to set up Python and configure the database first.
  pause
  exit /b 1
)
echo First Read: http://127.0.0.1:8000/app
echo Sample: http://127.0.0.1:8000/app/sample
if not defined SESSION_HTTPS_ONLY set SESSION_HTTPS_ONLY=false
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
if errorlevel 1 pause
