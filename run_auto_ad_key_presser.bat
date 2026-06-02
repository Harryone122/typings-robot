@echo off
set "SCRIPT=%~dp0auto_ad_key_presser.py"
set "BUNDLED_PYTHON=C:\Users\User\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%SCRIPT%" && exit /b 0
)

where python >nul 2>nul
if %errorlevel%==0 (
    python "%SCRIPT%" && exit /b 0
)

if exist "%BUNDLED_PYTHON%" (
    "%BUNDLED_PYTHON%" "%SCRIPT%" && exit /b 0
)

echo Python was not found. Please install Python or fix the Python launcher.
pause
