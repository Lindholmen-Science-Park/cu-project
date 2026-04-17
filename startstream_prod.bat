@echo off
echo ========================================
echo Starting Younite Streaming (PRODUCTION Kit profile)
echo ========================================
echo.
echo Kit loads younite.usd_viewer_streaming_base.kit — production extensions only.
echo Web UI: same dev build as startstream.bat (swap for production web later).
echo.

REM Optional argument: scene name (without extension) to open from source/data/scenes
IF NOT "%~1"=="" (
    set "YOUNITE_SCENE_NAME=%~1"
    echo Scene argument detected: %YOUNITE_SCENE_NAME%
) ELSE (
    echo No scene argument provided. Defaulting to main_scene.usda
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

REM Step 1: USD viewer streaming — prod kit (builds inside start_streaming_prod.bat)
echo Step 1: Starting USD Viewer Streaming (production extension set)...
cd kit-app-template-main
start "USD Viewer Streaming (Prod)" cmd /k "set AI_AGENT_API_URL=%AI_AGENT_API_URL%&& set AI_AGENT_USERNAME=%AI_AGENT_USERNAME%&& set AI_AGENT_PASSWORD=%AI_AGENT_PASSWORD%&& set AI_AGENT_LANGUAGE=%AI_AGENT_LANGUAGE%&& set AI_AGENT_DISCONNECT_GRACE=%AI_AGENT_DISCONNECT_GRACE%&& set CESIUM_ION_TOKEN=%CESIUM_ION_TOKEN%&& start_streaming_prod.bat"
cd ..
echo.

REM Step 2: Build web-app (same as startstream.bat for now)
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

REM Step 3: Start web-app dev server
echo Step 3: Starting Web App...
start "Web Viewer" cmd /k "npm run dev"
cd ..
echo.

echo ========================================
echo SUCCESS: Production Kit + web dev viewer started
echo ========================================
echo.
echo USD Viewer Streaming (Prod): production Kit profile
echo Web Viewer: Browser interface (dev build — replace for real prod later)
echo.
echo Press any key to exit...
pause >nul

IF DEFINED YOUNITE_SCENE_NAME (
    set "YOUNITE_SCENE_NAME="
)
