@echo off
echo ========================================
echo Web Twin foyer splat capture (Kit overlay)
echo ========================================
echo.
echo This is NOT startstream.bat. CU web is not started.
echo The streaming .kit files are not modified.
echo Stop the existing USD Viewer Streaming window first if port 49100 is busy.
echo.

set "REPO_ROOT=%~dp0"
set "EXT_FOLDER=%REPO_ROOT%web-twin\kit-capture"

if exist "%REPO_ROOT%.env" (
    for /f "usebackq tokens=1,* delims==" %%A in ("%REPO_ROOT%.env") do (
        set "%%A=%%B"
    )
)

set "scene_name=main_scene.usda"
if not "%~1"=="" (
    if /i "%~x1"==".usda" (set "scene_name=%~1") else (set "scene_name=%~1.usda")
)

cd /d "%REPO_ROOT%kit-app-template-main"
if not exist "repo.bat" (
    echo ERROR: repo.bat not found under kit-app-template-main.
    pause
    exit /b 1
)

if /i not "%YOUNITE_SKIP_BUILD%"=="1" (
    echo Building Kit ^(set YOUNITE_SKIP_BUILD=1 to skip^)...
    call repo.bat build
    if %ERRORLEVEL% neq 0 (
        echo Build failed.
        pause
        exit /b 1
    )
)

echo Launching streaming kit + Web Twin capture overlay...
echo   --ext-folder %EXT_FOLDER%
echo   scene %scene_name%
echo.

call repo.bat launch younite.usd_viewer_streaming_dev.kit -- ^
 --/app/auto_load_usd=./source/data/scenes/%scene_name% ^
 --ext-folder "%EXT_FOLDER%" ^
 --enable younite.splat_view_capture_extension ^
 --/exts/younite.splat_view_capture_extension/auto_capture=true ^
 --no-window ^
 --enable-crash-reporter ^
 --enable-memory-monitoring ^
 --enable omni.ujitso.client ^
 --/rtx/hydra/geometrystreaming/enabled=true ^
 --/UJITSO/enabled=false ^
 --/persistent/UJITSO/geometry=false

set "LAUNCH_EXIT_CODE=%ERRORLEVEL%"
cd /d "%REPO_ROOT%"
if %LAUNCH_EXIT_CODE% neq 0 (
    echo Launch failed with exit code %LAUNCH_EXIT_CODE%.
    pause
    exit /b %LAUNCH_EXIT_CODE%
)

echo Capture overlay launched. PNG + transforms.json go to gaussian-splat-lab\input\foyer when that tree exists.
pause
