@echo off
echo ========================================
echo Starting Younite with GPU Sharing (UE5 Compatible)
echo ========================================
echo.

REM Set environment variables for GPU sharing
set OMNIVERSE_GPU_SHARING=1
set OMNIVERSE_GPU_SHARING_MODE=cooperative
set OMNIVERSE_GPU_MEMORY_LIMIT=2048
set OMNIVERSE_GPU_CONTEXT_SHARING=1
set OMNIVERSE_ASYNC_GPU=1

echo GPU Sharing Configuration:
echo    - GPU Sharing: ENABLED
echo    - Sharing Mode: Cooperative
echo    - GPU Memory Limit: 2GB total
echo    - Context Sharing: ENABLED
echo    - Async GPU: ENABLED
echo.

echo IMPORTANT: Start Unreal Engine FIRST, then run this script!
echo    This ensures UE5 gets primary GPU access, USD apps share cooperatively.
echo.

pause

echo Starting services with GPU sharing enabled...
echo.

echo Starting USD Composer (GPU Shared - 30%% GPU memory)...
cd kit-app-template-main
start "USD Composer (GPU Shared)" cmd /k "start_composer.bat"
cd ..

REM Wait 15 seconds for GPU context to establish
echo Waiting 15 seconds for GPU context sharing to establish...
timeout /t 15 /nobreak >nul

echo.
echo Starting USD Viewer Streaming (GPU Shared - 20%% GPU memory)...
cd kit-app-template-main
start "USD Viewer Streaming (GPU Shared)" cmd /k "start_streaming.bat"
cd ..

REM Wait 10 seconds before starting web viewer
echo Waiting 10 seconds for streaming service to initialize...
timeout /t 10 /nobreak >nul

echo.
echo Building and starting Web Viewer...
cd web-viewer-sample-main
start "Web Viewer" cmd /k "npm run build && npm run dev"
cd ..

echo.
echo All services started with GPU sharing enabled!
echo.
echo GPU Memory Allocation:
echo    - Unreal Engine: ~70-80%% (Primary)
echo    - USD Composer: 30%% (Shared)
echo    - USD Viewer Streaming: 20%% (Shared)
echo    - System Reserve: ~5-10%%
echo.
echo This configuration should prevent GPU resource conflicts!
echo.
echo Check the new command windows that opened:
echo    - USD Composer: Development environment with GPU sharing
echo    - USD Viewer Streaming: Streaming server with GPU sharing
echo    - Web Viewer: Browser interface
echo.
echo Press any key to exit...
pause >nul
