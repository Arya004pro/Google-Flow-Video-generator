@echo off
echo ============================================================
echo  Launching Brave Browser with Remote Debugging (Port 9222)
echo ============================================================
echo.
echo  IMPORTANT: Close your normal Brave window first!
echo  This opens a separate Brave profile for the automation.
echo.
pause

REM Confirmed path on this machine
start "" "C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe" --remote-debugging-port=9222 --user-data-dir="C:\BraveDebugProfile"

echo.
echo Brave is launching with debug port 9222...
echo.
echo Please:
echo   1. Wait for Brave to fully load
echo   2. Log into your Google account if prompted
echo   3. Then run:  python automation_runner.py
echo.
pause

