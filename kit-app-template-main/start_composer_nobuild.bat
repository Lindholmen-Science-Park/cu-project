@echo off
echo Starting Younite USD Composer (No Build)...
echo ==================================

REM Check if we're in the right directory
if not exist "repo.bat" (
    echo ERROR: repo.bat not found. Please run this script from the kit-app-template-main directory.
    pause
    exit /b 1
)

REM Optional scene argument handling (if not already provided by caller)
if not defined YOUNITE_SCENE_NAME (
    if not "%~1"=="" (
        set "YOUNITE_SCENE_NAME=%~1"
        echo Scene argument detected: %YOUNITE_SCENE_NAME%
    ) else (
        echo No scene argument provided. Defaulting to main_scene.usda
    )
)

REM Skip build step - assume project is already built
echo Skipping build step (assuming project is already built)...
echo.

REM Load UJITSO Composer Configuration
call ujitso_composer_config.bat

REM Launch directly
echo Launching USD Composer...
echo.

call repo.bat launch younite.usd_composer.kit -- --enable-crash-reporter --enable-memory-monitoring --enable omni.ujitso.client %UJITSO_FLAGS% --exec "auto_load_mastah.py"

set LAUNCH_EXIT_CODE=%ERRORLEVEL%

if %LAUNCH_EXIT_CODE% equ 0 (
    echo SUCCESS: USD Composer launched successfully!
    echo Press Ctrl+C to stop when done.
    pause
    exit /b 0
) else (
    echo ERROR: Launch failed with exit code: %LAUNCH_EXIT_CODE%
    echo Try the following troubleshooting steps:
    echo    1. Restart your computer
    echo    2. Check available memory (need at least 8GB free)
    echo    3. Close other GPU-intensive applications
    echo    4. Update NVIDIA drivers
    echo    5. Run as administrator
    pause
    exit /b %LAUNCH_EXIT_CODE%
)
