@echo off
echo ========================================
echo Starting Younite Streaming Services (Viewer Only)
echo ========================================
echo.

REM Optional argument: scene name (without extension) to open from source/data/scenes
IF NOT "%~1"=="" (
    set "YOUNITE_SCENE_NAME=%~1"
    echo Scene argument detected: %YOUNITE_SCENE_NAME%
) ELSE (
    echo No scene argument provided. Defaulting to main_scene.usda
)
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

REM Load credentials from .env (kept out of version control)
if exist "%~dp0.env" (
    for /f "usebackq tokens=1,* delims==" %%A in ("%~dp0.env") do (
        set "%%A=%%B"
    )
) else (
    echo WARNING: .env file not found — AI Agent credentials are not set.
    echo          Copy .env.example to .env and fill in the values.
)

REM Step 1: Start USD viewer streaming (builds and launches)
echo Step 1: Starting USD Viewer Streaming with Geometry Streaming...
cd kit-app-template-main
start "USD Viewer Streaming" cmd /k "set AI_AGENT_API_URL=%AI_AGENT_API_URL%&& set AI_AGENT_USERNAME=%AI_AGENT_USERNAME%&& set AI_AGENT_PASSWORD=%AI_AGENT_PASSWORD%&& set AI_AGENT_LANGUAGE=%AI_AGENT_LANGUAGE%&& set AI_AGENT_DISCONNECT_GRACE=%AI_AGENT_DISCONNECT_GRACE%&& set CESIUM_ION_TOKEN=%CESIUM_ION_TOKEN%&& start_streaming.bat"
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

REM Clean up environment variable in current shell
IF DEFINED YOUNITE_SCENE_NAME (
    set "YOUNITE_SCENE_NAME="
)
