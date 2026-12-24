@echo off
setlocal
cd /d "%~dp0"
set "EXTRAS=asr,browser"
if /i "%~1"=="--gpu" goto gpu
if /i "%~1"=="--standard" goto setup
echo Pipeline Digest ^| This installs Python packages in .venv inside this folder.
echo [1] Audio, video, and icourse. Choose this if CUDA libraries are already installed.
echo [2] Same tools plus NVIDIA CUDA 12 libraries. Requires a compatible NVIDIA driver.
echo [3] Exit. Reading the demo and importing subtitles need no extra packages.
choice /C 123 /N /M "Choose 1, 2, or 3: "
if errorlevel 3 exit /b 0
if errorlevel 2 goto gpu
goto setup

:gpu
set "EXTRAS=asr,browser,cuda"

:setup
if exist ".venv\Scripts\python.exe" goto install
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 goto failed
python -m venv .venv
if errorlevel 1 goto failed

:install
".venv\Scripts\python.exe" -m pip --version >nul 2>&1
if errorlevel 1 ".venv\Scripts\python.exe" -m ensurepip
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install ".[%EXTRAS%]"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m src.pipeline --doctor
if errorlevel 1 goto failed
echo Ready. Run start.cmd to open Pipeline Digest.
if "%~1"=="" pause
exit /b 0

:failed
echo Setup failed. Check Python 3.10+ and see USAGE.md for manual installation.
if "%~1"=="" pause
exit /b 1
