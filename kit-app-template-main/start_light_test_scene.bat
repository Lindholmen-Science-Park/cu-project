@echo off
echo Starting Younite USD Viewer Streaming (Light - test_scene.usda)...
echo =============================================================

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

echo Normal resolution mode: 1920x1080, RT2, no path tracing, dome light disabled, 20fps.
echo Scene: test_scene.usda (dome light disabled via command line, simple sun only)
echo.

if "%MODEL%"=="" set MODEL=llama3.1-younite
echo Using AI model: %MODEL%
echo.

REM RT2 (pt=false, rt2=true) = Real-Time 2.0 raster-style, much lighter than path tracing. If it fails, remove those two --/persistent/rtx/modes/* lines.

call repo.bat launch younite.usd_viewer_streaming.kit -- ^
 --no-window ^
 --enable omni.ujitso.client ^
 --/app/auto_load_usd=./source/data/scenes/test_scene.usda ^
 --/rtx/hydra/geometrystreaming/enabled=false ^
 --/UJITSO/enabled=false ^
 --/persistent/UJITSO/geometry=false ^
 --/persistent/rtx/modes/pt/enabled=false ^
 --/persistent/rtx/modes/rt2/enabled=true ^
 --/app/window/width=1920 ^
 --/app/window/height=1080 ^
 --/app/renderer/resolution/width=1920 ^
 --/app/renderer/resolution/height=1080 ^
 --/rtx/pathtracing/spp=1 ^
 --/rtx/pathtracing/totalSpp=32 ^
 --/rtx/pathtracing/maxBounces=1 ^
 --/rtx/post/aa/op=0 ^
 --/rtx/indirectDiffuse/enabled=false ^
 --/rtx/domeLight/enabled=false ^
 --/rtx-transient/dlssg/enabled=true ^
 --/renderer/multiGpu/enabled=false ^
 --/rtx/hydra/geometrystreaming/gpuBudgetMB=512 ^
 --/rtx/hydra/maxGPUMemoryUsage=0.25 ^
 --/rtx-transient/scenedb/instanceBudget=50000 ^
 --/rtx-transient/scenedb/forceMaxTLASInstancesLimit=50000 ^
 --/rtx-transient/resourcemanager/texturestreaming/memoryBudget=0.25 ^
 --/rtx-transient/resourcemanager/texturestreaming/streamingBudgetMB=50 ^
 --/app/rendergraph/maxFramesInFlight=1 ^
 --/app/rendergraph/targetFPS=20 ^
 --/persistent/app/viewport/defaults/tickRate=20 ^
 --/persistent/app/viewport/defaults/fillViewport=false

set LAUNCH_EXIT_CODE=%ERRORLEVEL%

if %LAUNCH_EXIT_CODE% equ 0 (
    echo USD Viewer Streaming (minimal/3080) launched successfully!
    echo WebRTC Server: 127.0.0.1:49100 (signaling), 49101 (media)
    echo Press Ctrl+C to stop when done.
    pause
    exit /b 0
) else (
    echo Launch failed with exit code: %LAUNCH_EXIT_CODE%
    echo Try: Restart PC, free 8GB+ RAM, close GPU apps, update NVIDIA drivers.
    pause
    exit /b %LAUNCH_EXIT_CODE%
)
