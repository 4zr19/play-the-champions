@echo off
rem Starts the app. On a new computer the first start also sets it up.
setlocal
title Play the Champions
cd /d "%~dp0"
set "UV=tools\uv\uv.exe"
set "PY=.venv\Scripts\python.exe"
if not exist "%UV%" goto play
set "AT="
if exist ".venv\ready" set /p AT=<".venv\ready"
if [%AT%]==["%CD%"] goto play

set "UV_PYTHON_INSTALL_DIR=%CD%\tools\python"
set "UV_CACHE_DIR=%CD%\tools\cache"
set "UV_PYTHON_PREFERENCE=only-managed"
set "UV_NO_CONFIG=1"
set "KIND=cpu"
set "SIZE=0.2 GB and takes 1 GB of space"
nvidia-smi -L >nul 2>nul && set "KIND=gpu" && set "SIZE=2.2 GB and takes 4 GB of space"
if /i "%~1"=="cpu" set "KIND=cpu" & set "SIZE=0.2 GB and takes 1 GB of space"
echo.
echo   Setting up. This happens once.
if "%KIND%"=="gpu" echo   NVIDIA graphics card found: a move takes about 5 seconds, up to 12 on battery.
if "%KIND%"=="cpu" echo   No NVIDIA graphics card in use: a move can take 25 seconds or more, longer on battery.
echo   It downloads about %SIZE%. Nothing is installed outside this folder.
echo.
"%UV%" venv --quiet --clear --python 3.12 .venv || goto failed
"%UV%" pip install --python "%PY%" --require-hashes --index-strategy unsafe-best-match -r "packaging\%KIND%.txt" || goto failed
"%UV%" pip install --quiet --python "%PY%" --no-deps --no-build-isolation --offline -e . || goto failed
"%PY%" -m styleengine.check || goto failed
>".venv\ready" echo "%CD%"
echo.

:play
if not exist "%PY%" goto failed
if /i "%~1"=="cpu" shift
"%PY%" -m styleengine.web %1 %2 %3
if errorlevel 1 pause
exit /b

:failed
echo.
echo   The setup did not finish. Check the internet connection and the free space on this drive, then start this file again.
echo   If it says that a DLL is missing, install Microsoft's free "Visual C++ Redistributable (x64)" from microsoft.com first.
echo.
pause
exit /b 1
