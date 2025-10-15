@echo off
echo ========================================
echo Starting Younite Streaming Services (Viewer Only)
echo ========================================
echo.

REM Step 1: Start USD viewer streaming (builds and launches)
echo Step 1: Starting USD Viewer Streaming with Geometry Streaming...
cd kit-app-template-main
start "USD Viewer Streaming" cmd /k "start_streaming.bat"
cd ..
echo SUCCESS: USD Viewer Streaming with Geometry Streaming starting...
echo.

REM Step 2: Build web-app
echo Step 2: Building Web App...
cd web-viewer-sample-main
call npm run build
if %ERRORLEVEL% neq 0 (
    echo ERROR: Web app build failed!
    pause
    exit /b 1
)
echo SUCCESS: Web app build completed successfully!
echo.

REM Step 3: Start web-app
echo Step 3: Starting Web App...
start "Web Viewer" cmd /k "npm run dev"
cd ..
echo SUCCESS: Web Viewer starting...
echo.

echo ========================================
echo SUCCESS: Streaming services started successfully!
echo ========================================
echo.
echo Check the new command windows that opened:
echo USD Viewer Streaming: Lightweight streaming server with Geometry Streaming enabled
echo Web Viewer: Browser interface to view the streaming content
echo.
echo NOTE: USD Composer was skipped - this is viewer-only mode
echo Geometry Streaming is now enabled by default for optimal performance
echo.
echo Press any key to exit...
pause >nul
