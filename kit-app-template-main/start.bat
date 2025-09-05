@echo off
echo 🚀 Starting Younite USD Viewer...
echo ==================================

REM Check if we're in the right directory
if not exist "repo.bat" (
    echo ❌ Error: repo.bat not found. Please run this script from the kit-app-template-main directory.
    pause
    exit /b 1
)

REM Step 1: Build
echo 📦 Building project...
call repo.bat build

if %ERRORLEVEL% neq 0 (
    echo ❌ Build failed!
    pause
    exit /b 1
)

echo ✅ Build completed successfully!
echo.

REM Step 2: Launch with enhanced error handling
echo 🚀 Launching kit app with stability monitoring...
echo.

REM Set environment variables for better stability
set OM_KIT_VERBOSE=1
set NVDA_KIT_ARGS=--enable-crash-reporter --enable-memory-monitoring
set KIT_LOG_LEVEL=info

REM Launch with retry mechanism
set RETRY_COUNT=0
set MAX_RETRIES=3

:launch_retry
echo Attempt %RETRY_COUNT% of %MAX_RETRIES%...
call repo.bat launch younite.usd_viewer_streaming.kit -- --no-window --enable-crash-reporter --enable-memory-monitoring

set LAUNCH_EXIT_CODE=%ERRORLEVEL%

if %LAUNCH_EXIT_CODE% equ 0 (
    echo 🎉 Kit app launched successfully!
    echo WebRTC Server: 127.0.0.1:49100 (signaling), 49101 (media)
    echo Press Ctrl+C to stop when done.
    pause
    exit /b 0
) else (
    echo ❌ Launch failed with exit code: %LAUNCH_EXIT_CODE%
    
    if %LAUNCH_EXIT_CODE% equ 2147483651 (
        echo 🔍 Detected server crash (error code 2147483651)
        echo 💡 This usually indicates memory issues or resource conflicts
        echo 🧹 Cleaning up and retrying...
        
        REM Clean up any remaining processes
        taskkill /f /im kit.exe 2>nul
        taskkill /f /im younite.usd_viewer_streaming.kit.bat 2>nul
        
        REM Wait a moment before retry
        timeout /t 5 /nobreak >nul
    )
    
    set /a RETRY_COUNT+=1
    if %RETRY_COUNT% lss %MAX_RETRIES% (
        echo 🔄 Retrying launch...
        goto launch_retry
    ) else (
        echo ❌ All retry attempts failed!
        echo 💡 Try the following troubleshooting steps:
        echo    1. Restart your computer
        echo    2. Check available memory (need at least 8GB free)
        echo    3. Close other GPU-intensive applications
        echo    4. Update NVIDIA drivers
        echo    5. Run as administrator
        pause
        exit /b %LAUNCH_EXIT_CODE%
    )
)
