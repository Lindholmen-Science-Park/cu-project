@echo off
REM Office internet demo — ALL Kit launch overrides for mobile / NAT testing live HERE.
REM Usage: startstream_office_demo.bat [scene]

REM --- Stop stale Kit (startstream.bat opens a NEW window; old one keeps port 49100) ---
echo Stopping previous Kit on signaling port 49100...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :49100 ^| findstr LISTENING') do (
    taskkill /F /PID %%a >nul 2>&1
)
taskkill /FI "WINDOWTITLE eq USD Viewer Streaming*" /T /F >nul 2>&1
timeout /t 2 /nobreak >nul

REM --- NAT / WebRTC media candidates (required behind office router) ---
set "YOUNITE_STREAM_PUBLIC_IP=80.75.102.162"

REM --- H.264 profile (NVST) for iOS 18+ Safari ---
REM 1 = Baseline (Safari-friendly). NEVER use 0 (Constrained Baseline — black screen).
set "YOUNITE_H264_MAX_PROFILE=1"

REM Do NOT set YOUNITE_VIEWPORT_TICK_RATE=24 — NVST connect failed; Kit default 60 is OK.

echo ============================================================
echo Office internet demo
echo   YOUNITE_STREAM_PUBLIC_IP=%YOUNITE_STREAM_PUBLIC_IP%
echo   YOUNITE_H264_MAX_PROFILE=%YOUNITE_H264_MAX_PROFILE% (Baseline)
echo iOS 18+: frontend caps connect to 1280x720 @ 30fps.
echo Loading overlay shows "iOS stream WxH @ 30fps" on iPad.
echo UDP 49100-49200 must reach this PC.
echo ============================================================
echo.

call "%~dp0startstream.bat" %*
