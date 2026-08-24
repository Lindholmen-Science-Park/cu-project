@echo off
REM Stage web-viewer dist for office HAProxy (or local static upstream on :8080).
REM Run from repo root. Requires npm deps already installed in web-viewer-sample-main.

setlocal
cd /d "%~dp0..\web-viewer-sample-main" || exit /b 1
call npm run build || exit /b 1
echo.
echo Build OK: %CD%\dist
echo Point HAProxy web_viewer backend at a static server, e.g.:
echo   npx --yes serve -l 8080 dist
echo Then open https://oulu.youniteai.com/ from the phone.
endlocal
