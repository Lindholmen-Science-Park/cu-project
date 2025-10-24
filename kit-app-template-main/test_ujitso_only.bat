@echo off
REM Test UJITSO Only - Simple configuration for streaming app testing

echo Testing UJITSO Only Configuration...
echo ====================================

REM Check if we're in the right directory
if not exist "repo.bat" (
    echo ERROR: repo.bat not found. Please run this script from the kit-app-template-main directory.
    pause
    exit /b 1
)

REM Load UJITSO configuration
call ujitso_config.bat

REM Build the project
echo Building project...
call repo.bat build

if %ERRORLEVEL% neq 0 (
    echo Build failed!
    pause
    exit /b 1
)

echo Launching with UJITSO only (RTX Geometry Streaming disabled)...
echo.
echo TEST INSTRUCTIONS:
echo 1. Open web viewer at: http://localhost:49100
echo 2. Navigate around the city
echo 3. Observe which buildings disappear/simplify and when
echo 4. Note any inconsistent LOD behavior
echo 5. Check GPU memory usage in Task Manager
echo 6. Press Ctrl+C to stop when done testing
echo.
echo UJITSO Settings:
echo   - LOD Reduction: 1%% per level (documented default)
echo   - Vertex Threshold: 10,000 vertices (documented default)
echo   - Auto-generate LODs: Enabled
echo.

call repo.bat launch younite.usd_viewer_streaming.kit -- --no-window --enable-crash-reporter --enable-memory-monitoring --enable omni.ujitso.client %UJITSO_FLAGS% --/rtx/hydra/geometrystreaming/enabled=false

set LAUNCH_EXIT_CODE=%ERRORLEVEL%

if %LAUNCH_EXIT_CODE% equ 0 (
    echo UJITSO-only test completed successfully!
) else (
    echo UJITSO-only test failed with exit code: %LAUNCH_EXIT_CODE%
)

pause
