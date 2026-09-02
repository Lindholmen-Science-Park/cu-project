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

REM Media UDP must match office edge DNAT (see firewall rules):
REM   UDP 49101-49200 → workstation. NVIDIA default 47998 is NOT forwarded here.
set "YOUNITE_STREAM_MEDIA_PORT=49101"

REM Skip native rebuild when corporate App Control blocks premake5.exe (WinError 4551).
REM Safe for Python / .kit / launch-arg changes; unset when you need a real repo build.
set "YOUNITE_SKIP_BUILD=1"

REM Do NOT set YOUNITE_VIEWPORT_TICK_RATE=24 — NVST connect failed; Kit default 60 is OK.

echo ============================================================
echo Office internet demo
echo   YOUNITE_STREAM_PUBLIC_IP=%YOUNITE_STREAM_PUBLIC_IP%
echo   YOUNITE_H264_MAX_PROFILE=%YOUNITE_H264_MAX_PROFILE% (Baseline)
echo   YOUNITE_STREAM_MEDIA_PORT=%YOUNITE_STREAM_MEDIA_PORT% (UDP media)
echo   YOUNITE_SKIP_BUILD=%YOUNITE_SKIP_BUILD%
echo iOS 18+: frontend caps connect to 1280x720 @ 30fps.
echo Public URL: http://%YOUNITE_STREAM_PUBLIC_IP%:5173
echo Edge DNAT: TCP 5173, TCP/UDP 49100, UDP 49101-49200 -^> this PC.
echo ============================================================
echo.

call "%~dp0startstream.bat" %*
