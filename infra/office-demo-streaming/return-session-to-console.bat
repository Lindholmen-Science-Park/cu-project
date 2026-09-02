@echo off
REM Return THIS Remote Desktop session to the local console GPU.
REM Run from the RDP desktop WHILE Kit is running, then close RDP.
REM After this, Kit keeps the physical/console session (NVENC works);
REM plain "Disconnect" leaves a Disconnected session where stream dies.
REM
REM May require "Run as administrator" on locked-down machines.
REM Usage: infra\office-demo-streaming\return-session-to-console.bat

setlocal
echo.
echo Returning session to local console (tscon /dest:console)...
echo Your RDP window should close; Kit/Vite keep running on the PC.
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0return-session-to-console.ps1"
set "EC=%ERRORLEVEL%"
if not "%EC%"=="0" (
    echo.
    echo FAILED. Try: right-click this bat -^> Run as administrator
    echo Or open elevated PowerShell and run:
    echo   tscon %%SESSIONID%% /dest:console
    echo where SESSIONID is from:  query user
    pause
    exit /b %EC%
)
endlocal
