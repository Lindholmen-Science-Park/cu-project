@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

if "%~1"=="" goto usage
if /I "%~1"=="help" goto usage
if /I "%~1"=="--help" goto usage
if /I "%~1"=="-h" goto usage

set "VISUAL_UI_DIR=%~dp0scripts\visual-ui"
if not exist "%VISUAL_UI_DIR%\node_modules" (
    echo Installing visual-ui dependencies...
    pushd "%VISUAL_UI_DIR%"
    call npm install
    if errorlevel 1 exit /b 1
    call npx playwright install chromium
    if errorlevel 1 exit /b 1
    popd
)

if /I "%~1"=="capture" goto do_capture
if /I "%~1"=="list-views" goto do_list_views
if /I "%~1"=="clean" goto do_clean

echo Unknown command: %~1
goto usage

:do_capture
shift
pushd "%VISUAL_UI_DIR%"
node capture.mjs %*
set "ERR=!ERRORLEVEL!"
popd
exit /b !ERR!

:do_list_views
pushd "%VISUAL_UI_DIR%"
node capture.mjs --list-views
popd
exit /b 0

:do_clean
if exist "%VISUAL_UI_DIR%\output" rmdir /s /q "%VISUAL_UI_DIR%\output"
mkdir "%VISUAL_UI_DIR%\output\current"
echo Cleared scripts\visual-ui\output\
exit /b 0

:usage
echo.
echo Goteverse Visual UI — screenshot capture (real SPA layout, no Kit/stream)
echo.
echo   visual-ui.bat list-views
echo   visual-ui.bat capture --name LABEL --view settings --region panel --theme light
echo   visual-ui.bat clean
echo.
echo Output is ephemeral — safe to clean after each review. Re-run capture anytime.
echo.
exit /b 1
