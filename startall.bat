@echo off
echo ========================================
echo 🚀 Starting Younite Streaming Services
echo ========================================
echo.

echo 📦 Starting USD Composer (Development)...
cd kit-app-template-main
start "USD Composer" cmd /k "start_composer.bat"
cd ..

echo.
echo 🌐 Starting USD Viewer Streaming (Lightweight)...
cd kit-app-template-main
start "USD Viewer Streaming" cmd /k "start_streaming.bat"
cd ..

echo.
echo 🌐 Building and starting Web Viewer...
cd web-viewer-sample-main
start "Web Viewer" cmd /k "npm run build && npm run dev"
cd ..

echo.
echo ✅ All three services starting!
echo.
echo 💡 Check the new command windows that opened:
echo 💡 USD Composer: Development environment for creating/editing USD files
echo 💡 USD Viewer Streaming: Lightweight streaming server with mastah.usda auto-loaded
echo 💡 Web Viewer: Browser interface to view the streaming content
echo.
echo Press any key to exit...
pause >nul