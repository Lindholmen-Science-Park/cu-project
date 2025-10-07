@echo off
echo Starting Younite USD Viewer Streaming...
echo ==================================

REM Check if we're in the right directory
if not exist "repo.bat" (
    echo ERROR: repo.bat not found. Please run this script from the kit-app-template-main directory.
    pause
    exit /b 1
)

REM Step 1: Build
echo Building project...
call repo.bat build

if %ERRORLEVEL% neq 0 (
    echo Build failed!
    pause
    exit /b 1
)

echo Build completed successfully!
echo.

REM Step 2: Load UJITSO Configuration
call ujitso_config.bat

REM Step 3: Launch
echo Launching USD Viewer Streaming...
echo.

call repo.bat launch younite.usd_viewer_streaming.kit -- --no-window --enable-crash-reporter --enable-memory-monitoring --enable omni.ujitso.client %UJITSO_FLAGS%

set LAUNCH_EXIT_CODE=%ERRORLEVEL%

if %LAUNCH_EXIT_CODE% equ 0 (
    echo USD Viewer Streaming launched successfully!
    echo WebRTC Server: 127.0.0.1:49100 (signaling), 49101 (media)
    echo Press Ctrl+C to stop when done.
    pause
    exit /b 0
) else (
    echo Launch failed with exit code: %LAUNCH_EXIT_CODE%
    echo Try the following troubleshooting steps:
    echo    1. Restart your computer
    echo    2. Check available memory (need at least 8GB free)
    echo    3. Close other GPU-intensive applications
    echo    4. Update NVIDIA drivers
    echo    5. Run as administrator
    pause
    exit /b %LAUNCH_EXIT_CODE%
)
