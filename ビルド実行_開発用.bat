@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build.ps1" -Mode Development -Python 3 %*
set "BUILD_EXIT=%errorlevel%"
popd
pause
exit /b %BUILD_EXIT%
