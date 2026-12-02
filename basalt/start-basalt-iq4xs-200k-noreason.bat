@echo off
setlocal
cd /d "C:\basalt-v0.6.0-windows-x64" || exit /b 1

.venv\Scripts\python.exe -B "%~dp0serve_noreason.py" ^
    --engine-bin bin\basalt.exe ^
    --totals-file "%~dp0..\logs\basalt\coding-noreason-iq4xs.totals.json" ^
    --config "%~dp0qwen38-flash-next-iq4xs-200k-noreason.json" %*

set "SERVER_EXIT=%ERRORLEVEL%"
echo.
echo Server exited with code %SERVER_EXIT%
if not "%SERVER_EXIT%"=="0" pause
exit /b %SERVER_EXIT%
