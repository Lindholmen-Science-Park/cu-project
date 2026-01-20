@echo off
echo ========================================
echo Starting Younite Streaming Services (Test Scene - Viewer Only)
echo ========================================
echo.

REM Step 0: Check if Ollama is running (non-blocking)
echo Step 0: Checking Ollama service...
curl -s http://localhost:11434/api/tags >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo WARNING: Ollama does not appear to be running!
    echo.
    echo The app will start, but AI chat features will not work.
    echo.
    echo To enable AI chat:
    echo   1. Install Ollama from https://ollama.ai
    echo   2. Start Ollama (it runs as a service after installation)
    echo   3. Train your model: starttraining.bat ollama llama3.1
    echo.
    echo Continuing with app startup...
    echo.
) else (
    echo SUCCESS: Ollama is running - AI chat will be available
)
echo.

REM Step 1: Start USD viewer streaming with test_scene.usda (builds and launches)
echo Step 1: Starting USD Viewer Streaming with test_scene.usda...
cd kit-app-template-main
start "USD Viewer Streaming (Test Scene)" cmd /k "start_streaming_test_scene.bat"
cd ..
echo SUCCESS: USD Viewer Streaming with test_scene.usda starting...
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
echo SUCCESS: Streaming services started with test_scene.usda!
echo ========================================
echo.
echo Check the new command windows that opened:
echo USD Viewer Streaming: Lightweight streaming server (test_scene.usda)
echo Web Viewer: Browser interface to view the streaming content
echo.
echo NOTE: USD Composer was skipped - this is viewer-only mode
echo Geometry Streaming is now enabled by default for optimal performance
echo.
echo Press any key to exit...
pause >nul
