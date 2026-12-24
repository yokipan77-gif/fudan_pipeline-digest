@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m src.studio
) else (
  python -m src.studio
)
if errorlevel 1 (
  echo Please install Python 3.10+ with Tk, then see USAGE.md.
  pause
  exit /b 1
)
