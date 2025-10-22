@echo off
echo Starting Younite USD Viewer Streaming (Both Systems)...
echo =====================================================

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

REM Load configs
call ujitso_config.bat
call rtx_geometry_streaming_config.bat

echo Launching USD Viewer Streaming with UJITSO + RTX Geometry Streaming...
echo.

REM Note: --enable omni.ujitso.client is still passed for redundancy/clarity
call repo.bat launch younite.usd_viewer_streaming.kit -- ^
 --no-window ^
 --enable-crash-reporter ^
 --enable-memory-monitoring ^
 --enable omni.ujitso.client ^
 %UJITSO_FLAGS% %RTX_GEOMETRY_FLAGS%

set LAUNCH_EXIT_CODE=%ERRORLEVEL%

if %LAUNCH_EXIT_CODE% equ 0 (
    echo USD Viewer Streaming launched successfully!
    echo WebRTC Server: 127.0.0.1:49100 (signaling), 49101 (media)
    echo Press Ctrl+C to stop when done.
    pause
    exit /b 0
) else (
    echo Launch failed with exit code: %LAUNCH_EXIT_CODE%
    echo Try:
    echo   1) Restart PC
    echo   2) Ensure >= 8GB free RAM
    echo   3) Close GPU-intensive apps
    echo   4) Update NVIDIA drivers
    echo   5) Run as admin
    pause
    exit /b %LAUNCH_EXIT_CODE%
)
