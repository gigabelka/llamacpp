@echo off
cd /d "C:\basalt-v0.6.0-windows-x64"

bin\basalt.exe serve models\Qwen3.8-FN-UD-IQ3_XXS.basalt ^
    --python .venv\Scripts\python.exe ^
    --gpu 0,1 --gpu-mode peer ^
    --kv int8 ^
    --open

echo.
echo Server exited with code %ERRORLEVEL%
pause
