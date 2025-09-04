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

REM Step 2: Launch
echo 🚀 Launching kit app...
call repo.bat launch younite.usd_viewer_streaming.kit -- --no-window

if %ERRORLEVEL% neq 0 (
    echo ❌ Launch failed!
    pause
    exit /b 1
)

echo 🎉 Kit app launched successfully!
echo WebRTC Server: 127.0.0.1:49100 (signaling), 49101 (media)
echo Press Ctrl+C to stop when done.
pause
