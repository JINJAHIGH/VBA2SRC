@echo off
setlocal DisableDelayedExpansion
title VBA2SRC - Animation Preview
if /i "%~1"=="--simple-animation" set "VBA2SRC_INTRO_MODE=simple"
if /i "%~1"=="--animation" set "VBA2SRC_INTRO_MODE=full"
rem The shared renderer fills a 100 x 30 window; Esc is shown inside the bottom-left corner.
set "VBA2SRC_PREVIEW_SOURCE=%~dp0..\vba2src_app\assets\launcher.ps1"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command "$ErrorActionPreference = 'Stop'; & ([scriptblock]::Create([IO.File]::ReadAllText($env:VBA2SRC_PREVIEW_SOURCE, [Text.Encoding]::UTF8))) -Preview"
if errorlevel 1 (
    echo Animation preview could not start.
    pause
    exit /b 1
)
exit /b 0
