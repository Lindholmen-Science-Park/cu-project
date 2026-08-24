@echo off
setlocal enabledelayedexpansion
echo Starting Younite USD Viewer Streaming...
echo =============================================================

REM Always reload repo-root .env when present. When startstream.bat passes
REM CESIUM_ION_TOKEN into this child, we must still read CESIUM_ION_DISABLED
REM (do not clear DISABLED then skip .env — that was dropping DISABLED=1).
REM AI agent also re-reads .env in Python (passwords with ! survive there).
if exist "%~dp0..\.env" (
    for /f "usebackq tokens=1,* delims==" %%A in ("%~dp0..\.env") do (
        set "%%A=%%B"
    )
)

REM Optional scene argument handling (inherited from startstream.bat or passed as %~1)
if not defined YOUNITE_SCENE_NAME (
    if not "%~1"=="" (
        set "YOUNITE_SCENE_NAME=%~1"
        echo Scene argument detected: !YOUNITE_SCENE_NAME!
    )
)

REM Build --/app/auto_load_usd arg (default: main_scene.usda)
set "scene_name=main_scene.usda"
if defined YOUNITE_SCENE_NAME (
    set "scene_name=!YOUNITE_SCENE_NAME!"
    if not "!scene_name:~-5!"==".usda" set "scene_name=!scene_name!.usda"
    echo Loading scene: !scene_name!
) else (
    echo Using default scene: main_scene.usda
)
set "AUTO_LOAD_ARG=--/app/auto_load_usd=./source/data/scenes/!scene_name!"
echo.

REM Optional: advertise public IP in WebRTC candidates (office internet demo / NAT).
REM Example: set YOUNITE_STREAM_PUBLIC_IP=80.75.102.162 before startstream.bat
set "PUBLIC_IP_ARG="
if defined YOUNITE_STREAM_PUBLIC_IP (
    set "PUBLIC_IP_ARG=--/exts/omni.kit.livestream.app/primaryStream/publicIp=!YOUNITE_STREAM_PUBLIC_IP!"
    echo Stream publicIp override: !YOUNITE_STREAM_PUBLIC_IP!
)

REM Optional iOS Safari H.264 cap: set YOUNITE_H264_MAX_PROFILE=1|2|3 before launch.
REM NVST enum: 1=Baseline, 2=Main, 3=High (default when unset). Do NOT use 0
REM (Constrained Baseline) — caused black video on iOS in testing.
set "H264_PROFILE_ARGS="
if defined YOUNITE_H264_MAX_PROFILE (
    set "H264_PROFILE_ARGS=--/video/maxH264Profile=!YOUNITE_H264_MAX_PROFILE!"
    echo H.264 max profile capped: !YOUNITE_H264_MAX_PROFILE!
)

REM Optional: match Kit viewport tick rate to NVST connect fps (office iOS demo).
REM Example: set YOUNITE_VIEWPORT_TICK_RATE=30 before launch.
set "TICK_RATE_ARG="
if defined YOUNITE_VIEWPORT_TICK_RATE (
    set "TICK_RATE_ARG=--/app/viewport/defaults/tickRate=!YOUNITE_VIEWPORT_TICK_RATE!"
    echo Viewport tickRate: !YOUNITE_VIEWPORT_TICK_RATE!
)
echo.

if not exist "repo.bat" (
    echo ERROR: repo.bat not found. Run from kit-app-template-main.
    pause
    exit /b 1
)

echo Building project...
call repo.bat build
if %ERRORLEVEL% neq 0 (
    echo Build failed!
    pause
    exit /b 1
)
echo Build completed successfully!
echo.

echo Launching USD Viewer Streaming with RTX Geometry Streaming...
echo UJITSO LOD disabled (full-quality geometry for walkthrough experience).
if /i "%CESIUM_ION_DISABLED%"=="1" (
    echo Cesium Ion: disabled locally ^(CESIUM_ION_DISABLED=1^) — no imagery sessions
) else if defined CESIUM_ION_TOKEN (
    echo Cesium Ion token: loaded from environment
) else (
    echo WARNING: CESIUM_ION_TOKEN is not set — Cesium terrain will fail to load.
)
echo.

call repo.bat launch younite.usd_viewer_streaming_dev.kit -- ^
 !AUTO_LOAD_ARG! ^
 !PUBLIC_IP_ARG! ^
 !H264_PROFILE_ARGS! ^
 !TICK_RATE_ARG! ^
 --no-window ^
 --enable-crash-reporter ^
 --enable-memory-monitoring ^
 --enable omni.ujitso.client ^
 --/rtx/hydra/geometrystreaming/enabled=true ^
 --/UJITSO/enabled=false ^
 --/persistent/UJITSO/geometry=false

set "LAUNCH_EXIT_CODE=!ERRORLEVEL!"

if !LAUNCH_EXIT_CODE! equ 0 (
    echo USD Viewer Streaming launched successfully!
    echo WebRTC Server: 127.0.0.1:49100 ^(signaling^), 49101 ^(media^)
    echo Press Ctrl+C to stop when done.
    pause
    exit /b 0
) else (
    echo Launch failed with exit code: !LAUNCH_EXIT_CODE!
    echo Try:
    echo   1) Restart PC
    echo   2) Ensure >= 8GB free RAM
    echo   3) Close GPU-intensive apps
    echo   4) Update NVIDIA drivers
    echo   5) Run as admin
    pause
    exit /b !LAUNCH_EXIT_CODE!
)
