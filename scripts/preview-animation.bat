@echo off
setlocal DisableDelayedExpansion
set "VBA2SRC_PREVIEW_SOURCE=%~dp0..\vba2src_app\assets\launcher.ps1"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command "$ErrorActionPreference = 'Stop'; & ([scriptblock]::Create([IO.File]::ReadAllText($env:VBA2SRC_PREVIEW_SOURCE, [Text.Encoding]::UTF8))) -Preview"
if errorlevel 1 (
    echo Animation preview could not start.
    pause
    exit /b 1
)
exit /b 0
