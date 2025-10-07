@echo off
echo Starting Younite USD Composer...
echo ==================================

REM Check if we're in the right directory
if not exist "repo.bat" (
    echo ERROR: repo.bat not found. Please run this script from the kit-app-template-main directory.
    pause
    exit /b 1
)

REM Step 1: Build
echo Building project...
call repo.bat build

if %ERRORLEVEL% neq 0 (
    echo Build failed!
    pause
    exit /b 1
)

echo Build completed successfully!
echo.

REM Step 2: Load UJITSO Composer Configuration
call ujitso_composer_config.bat

REM Step 3: Launch
echo Launching USD Composer...
echo.

call repo.bat launch younite.usd_composer.kit -- --enable-crash-reporter --enable-memory-monitoring --enable omni.ujitso.client %UJITSO_FLAGS% --exec "auto_load_mastah.py"

set LAUNCH_EXIT_CODE=%ERRORLEVEL%

if %LAUNCH_EXIT_CODE% equ 0 (
    echo USD Composer launched successfully!
    echo Press Ctrl+C to stop when done.
    pause
    exit /b 0
) else (
    echo Launch failed with exit code: %LAUNCH_EXIT_CODE%
    echo Try the following troubleshooting steps:
    echo    1. Restart your computer
    echo    2. Check available memory (need at least 8GB free)
    echo    3. Close other GPU-intensive applications
    echo    4. Update NVIDIA drivers
    echo    5. Run as administrator
    pause
    exit /b %LAUNCH_EXIT_CODE%
)
