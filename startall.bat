@echo off
echo ========================================
echo 🚀 Starting Younite Streaming Services
echo ========================================
echo.

echo 📦 Starting Kit App...
cd kit-app-template-main
start "Kit App" cmd /k "start.bat"
cd ..

echo.
echo 🌐 Building and starting Web Viewer...
cd web-viewer-sample-main
start "Web Viewer" cmd /k "npm run build && npm run dev"
cd ..

echo.
echo ✅ Both services starting!
echo.
echo 💡 Check the new command windows that opened
echo 💡 Kit App: Will build and start the streaming server
echo 💡 Web Viewer: Will build and start the development server
echo.
echo Press any key to exit...
pause >nul