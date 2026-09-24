@echo off
REM Office internet demo WITH Kit auto-recycle on NVST_R_INVALID_STATE.
REM Starts Vite once (like startstream.bat), then a PowerShell supervisor that
REM owns Kit launch/log/restart — does not rebuild Kit on each recycle.
REM
REM Usage: startstream_office_demo_supervised.bat [scene]

setlocal
cd /d "%~dp0"

REM --- Same Kit overrides as startstream_office_demo.bat ---
set "YOUNITE_STREAM_PUBLIC_IP=80.75.102.162"
set "YOUNITE_H264_MAX_PROFILE=1"
set "YOUNITE_STREAM_MEDIA_PORT=49101"
set "YOUNITE_SKIP_BUILD=1"

IF NOT "%~1"=="" (
    set "YOUNITE_SCENE_NAME=%~1"
) ELSE (
    if not defined YOUNITE_SCENE_NAME set "YOUNITE_SCENE_NAME=main_scene"
)

REM Ignore INVALID_STATE during first ~90s of Kit boot; min 30s between INVALID_STATE/RDP recycles.
REM After viewer disconnect, wait 30s for reconnect then recycle Kit immediately (no extra cooldown).
if not defined YOUNITE_KIT_RECYCLE_GRACE_SEC set "YOUNITE_KIT_RECYCLE_GRACE_SEC=90"
if not defined YOUNITE_KIT_RECYCLE_COOLDOWN_SEC set "YOUNITE_KIT_RECYCLE_COOLDOWN_SEC=30"
if not defined YOUNITE_KIT_RECONNECT_WAIT_SEC set "YOUNITE_KIT_RECONNECT_WAIT_SEC=30"

echo ============================================================
echo Office internet demo ^(supervised^)
echo   YOUNITE_STREAM_PUBLIC_IP=%YOUNITE_STREAM_PUBLIC_IP%
echo   YOUNITE_STREAM_MEDIA_PORT=%YOUNITE_STREAM_MEDIA_PORT%
echo   YOUNITE_H264_MAX_PROFILE=%YOUNITE_H264_MAX_PROFILE%
echo   Scene=%YOUNITE_SCENE_NAME%
echo   Recycle on: viewer disconnect ^(wait %YOUNITE_KIT_RECONNECT_WAIT_SEC%s^) / NVST_R_INVALID_STATE
echo   Grace=%YOUNITE_KIT_RECYCLE_GRACE_SEC%s  Cooldown=%YOUNITE_KIT_RECYCLE_COOLDOWN_SEC%s  ReconnectWait=%YOUNITE_KIT_RECONNECT_WAIT_SEC%s
echo   Log: infra\office-demo-streaming\logs\kit-stream.log
echo Public URL: http://%YOUNITE_STREAM_PUBLIC_IP%:5173
echo ============================================================
echo.

REM Load .env for AI / Cesium / etc. (same as startstream.bat)
set "AI_AGENT_USERNAME="
set "AI_AGENT_PASSWORD="
set "CESIUM_ION_DISABLED="
set "CMS_API_BASE_URL="
if exist "%~dp0.env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%~dp0.env") do (
        set "%%A=%%B"
    )
)

REM Build web once, then start Vite if not already listening on 5173
echo Building web viewer...
cd web-viewer-sample-main
call npm run build
if errorlevel 1 (
    echo ERROR: web build failed
    pause
    exit /b 1
)
netstat -aon | findstr ":5173" | findstr "LISTENING" >nul 2>&1
if errorlevel 1 (
    echo Starting Vite on :5173...
    start "Web Viewer" cmd /k "npm run dev"
) else (
    echo Vite already listening on :5173 — leaving it running.
)
cd ..

echo.
echo Starting Kit recycle supervisor ^(Ctrl+C to stop^)...
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0infra\office-demo-streaming\watch-kit-invalid-state.ps1" -Scene "%YOUNITE_SCENE_NAME%"

echo.
echo Supervisor exited.
pause
endlocal
