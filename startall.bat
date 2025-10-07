@echo off
echo ========================================
echo Starting Younite Streaming Services
echo ========================================
echo.

REM Step 1: Build kit app
echo Step 1: Building Kit App...
cd kit-app-template-main
call repo.bat build
if %ERRORLEVEL% neq 0 (
    echo ERROR: Kit app build failed!
    pause
    exit /b 1
)
echo SUCCESS: Kit app build completed successfully!
cd ..
echo.

REM Step 2: Start composer
echo Step 2: Starting USD Composer with Geometry Streaming...
cd kit-app-template-main
start "USD Composer" cmd /k "start_composer_nobuild.bat"
cd ..
echo SUCCESS: USD Composer with Geometry Streaming starting...
echo.

REM Step 3: Start USD viewer
echo Step 3: Starting USD Viewer Streaming with Geometry Streaming...
cd kit-app-template-main
start "USD Viewer Streaming" cmd /k "start_streaming_nobuild.bat"
cd ..
echo SUCCESS: USD Viewer Streaming with Geometry Streaming starting...
echo.

REM Step 4: Build web-app
echo Step 4: Building Web App...
cd web-viewer-sample-main
call npm run build
if %ERRORLEVEL% neq 0 (
    echo ERROR: Web app build failed!
    pause
    exit /b 1
)
echo SUCCESS: Web app build completed successfully!
echo.

REM Step 5: Start web-app
echo Step 5: Starting Web App...
start "Web Viewer" cmd /k "npm run dev"
cd ..
echo SUCCESS: Web Viewer starting...
echo.

echo ========================================
echo SUCCESS: All services started successfully!
echo ========================================
echo.
echo Check the new command windows that opened:
echo USD Composer: Development environment with Geometry Streaming enabled
echo USD Viewer Streaming: Lightweight streaming server with Geometry Streaming enabled
echo Web Viewer: Browser interface to view the streaming content
echo.
echo Geometry Streaming is now enabled by default for optimal performance
echo.
echo Press any key to exit...
pause >nul