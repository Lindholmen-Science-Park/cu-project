@echo off
REM Test RTX Geometry Streaming Only - Simple configuration for streaming app testing

echo Testing RTX Geometry Streaming Only Configuration...
echo ==================================================

REM Check if we're in the right directory
if not exist "repo.bat" (
    echo ERROR: repo.bat not found. Please run this script from the kit-app-template-main directory.
    pause
    exit /b 1
)

REM Load RTX configuration
call rtx_geometry_streaming_config.bat

REM Build the project
echo Building project...
call repo.bat build

if %ERRORLEVEL% neq 0 (
    echo Build failed!
    pause
    exit /b 1
)

echo Launching with RTX Geometry Streaming only (UJITSO disabled)...
echo.
echo TEST INSTRUCTIONS:
echo 1. Open web viewer at: http://localhost:49100
echo 2. Navigate around the city
echo 3. Observe which buildings disappear/simplify and when
echo 4. Compare LOD behavior to UJITSO-only test
echo 5. Check GPU memory usage in Task Manager
echo 6. Press Ctrl+C to stop when done testing
echo.
echo RTX Geometry Streaming Settings:
echo   - Instance Budget: 1,000,000
echo   - GPU Budget Priority: 50%% textures, 50%% geometry
echo.

call repo.bat launch younite.usd_viewer_streaming.kit -- --no-window --enable-crash-reporter --enable-memory-monitoring %RTX_GEOMETRY_FLAGS% --/UJITSO/enabled=false

set LAUNCH_EXIT_CODE=%ERRORLEVEL%

if %LAUNCH_EXIT_CODE% equ 0 (
    echo RTX-only test completed successfully!
) else (
    echo RTX-only test failed with exit code: %LAUNCH_EXIT_CODE%
)

pause
