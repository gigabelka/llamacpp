@echo off
setlocal
set "PATH=C:\Basalt\cuda13\bin;%PATH%"
cd /d "C:\Basalt\basalt-v0.11.0-windows-x64" || exit /b 1

.venv\Scripts\python.exe -B "%~dp0scripts\serve_reason-xhigh.py" ^
    --engine-bin bin\basalt.exe ^
    --totals-file "%~dp0..\logs\basalt\coding-reason-xhigh-opt-nvfp4-dq6k-256k.totals.json" ^
    --config "%~dp0qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.json" %*

set "SERVER_EXIT=%ERRORLEVEL%"
echo.
echo Server exited with code %SERVER_EXIT%
if not "%SERVER_EXIT%"=="0" pause
exit /b %SERVER_EXIT%
