@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -File "%~dp0scripts\diagnose_console.ps1"
set "DIAGNOSTIC_EXIT=%errorlevel%"
popd
pause
exit /b %DIAGNOSTIC_EXIT%
