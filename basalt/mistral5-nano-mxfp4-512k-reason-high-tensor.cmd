@echo off
setlocal
set "PATH=C:\Basalt\cuda13\bin;%PATH%"
cd /d "C:\Basalt\basalt-v0.11.0-windows-x64" || exit /b 1

.venv\Scripts\python.exe -B "%~dp0scripts\serve_reason-medium.py" ^
    --engine-bin bin\basalt.exe ^
    --totals-file "%~dp0..\logs\basalt\mistral5-nano-512k-reason-high-tensor.totals.json" ^
    --config "%~dp0mistral5-nano-mxfp4-512k-reason-high-tensor.json" %*

set "SERVER_EXIT=%ERRORLEVEL%"
echo.
echo Server exited with code %SERVER_EXIT%
if not "%SERVER_EXIT%"=="0" pause
exit /b %SERVER_EXIT%
