@echo off
echo ============================================================
echo  Setup: Installing Python dependencies
echo ============================================================
echo.

pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: pip install failed. Check your Python installation.
    pause
    exit /b 1
)

echo.
echo Installing Playwright Chromium browser...
playwright install chromium
if errorlevel 1 (
    echo.
    echo ERROR: Playwright browser install failed.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  Setup complete! Next steps:
echo   1. Double-click  launch_brave_debug.bat
echo   2. Log into Google in the Brave window that opens
echo   3. Run:  python automation_runner.py
echo ============================================================
pause

