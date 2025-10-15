@echo off
echo ========================================
echo Starting Younite USD Composer
echo ========================================
echo.

REM Navigate to kit-app-template-main and run Composer with Geometry Streaming
echo Starting Composer with Geometry Streaming...
cd kit-app-template-main
call start_composer.bat
cd ..

echo.
echo ========================================
echo USD Composer process completed
echo ========================================
