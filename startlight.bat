@echo off
echo ========================================
echo Starting Younite Streaming (Light - test_scene)
echo ========================================
echo.

echo Step 1: Starting USD Viewer Streaming (test_scene.usda, light CPU/GPU)...
cd kit-app-template-main
start "USD Viewer Streaming (Light)" cmd /k "start_light_test_scene.bat"
cd ..
echo SUCCESS: USD Viewer Streaming starting...
echo.

echo Step 2: Skipping Web App build.
echo Step 3: Starting Web App (dev only)...
cd web-viewer-sample-main
start "Web Viewer" cmd /k "npm run dev"
cd ..
echo SUCCESS: Web Viewer starting...
echo.

echo ========================================
echo SUCCESS: Streaming started (test_scene.usda, light settings)
echo ========================================
echo.
echo   USD Viewer: test_scene_no_sky (no dynamic sky), 960x540, RT2, 20fps
echo   Web Viewer: browser interface
echo.
echo Run a full build once if needed: cd kit-app-template-main ^& repo.bat build
echo.
echo Press any key to exit...
pause >nul
