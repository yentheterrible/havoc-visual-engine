@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  echo Python launcher not found. Install Python 3.11 or newer.
  pause
  exit /b 1
)
py -3 main.py
if errorlevel 1 pause
