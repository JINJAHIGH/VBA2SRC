# Windows PowerShell 5.1 compatible. Read-only, no administrator rights needed.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Continue'
Write-Output '=== VBA2SRC console diagnostics ==='
Write-Output ('PowerShell: {0} / {1} / {2}' -f $PSVersionTable.PSVersion, $PSVersionTable.PSEdition, $ExecutionContext.SessionState.LanguageMode)
Write-Output ('Host: {0} {1}' -f $Host.Name, $Host.Version)
Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue | Select-Object Caption, Version, BuildNumber | Format-List
Write-Output ('WT_SESSION present: {0}' -f [bool]$env:WT_SESSION)
Write-Output ('WT_PROFILE_ID present: {0}' -f [bool]$env:WT_PROFILE_ID)
Write-Output ('TERM={0}; COLORTERM={1}; VBA2SRC_INTRO_MODE={2}' -f $env:TERM, $env:COLORTERM, $env:VBA2SRC_INTRO_MODE)
Write-Output ('Input encoding: {0}; output encoding: {1}' -f [Console]::InputEncoding.WebName, [Console]::OutputEncoding.WebName)
Write-Output ('Redirected input: {0}; output: {1}' -f [Console]::IsInputRedirected, [Console]::IsOutputRedirected)
cmd.exe /d /c chcp
$Host.UI.RawUI | Select-Object WindowSize, BufferSize, ForegroundColor, BackgroundColor | Format-List
Write-Output '=== Installed terminal versions (not proof of active host) ==='
Get-AppxPackage Microsoft.WindowsTerminal* -ErrorAction SilentlyContinue | Select-Object Name, Version | Format-Table -AutoSize
Get-Process WindowsTerminal, OpenConsole, conhost -ErrorAction SilentlyContinue | ForEach-Object {
    [PSCustomObject]@{Process=$_.ProcessName; Version=$_.MainModule.FileVersionInfo.FileVersion}
} | Sort-Object Process, Version -Unique | Format-Table -AutoSize
Write-Output '=== Current shell parent chain (names only) ==='
$consoleProcessId = $PID
for ($i = 0; $i -lt 6 -and $consoleProcessId; $i++) {
    $consoleProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$consoleProcessId" -ErrorAction SilentlyContinue
    if (-not $consoleProcess) { break }
    Write-Output $consoleProcess.Name
    $consoleProcessId = $consoleProcess.ParentProcessId
}
Write-Output '=== Active console API state ==='
try {
    if (-not ('Vba2srcConsoleDiagnostics' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class Vba2srcConsoleDiagnostics {
    [StructLayout(LayoutKind.Sequential)] public struct Coord { public short X, Y; }
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    public struct FontInfo {
        public uint cbSize, nFont;
        public Coord dwFontSize;
        public uint FontFamily, FontWeight;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string FaceName;
    }
    [DllImport("kernel32.dll")] public static extern IntPtr GetStdHandle(int n);
    [DllImport("kernel32.dll", SetLastError=true)] public static extern bool GetConsoleMode(IntPtr h, out uint mode);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool GetCurrentConsoleFontEx(IntPtr h, bool maximum, ref FontInfo info);
}
'@ -ErrorAction Stop
    }
    [uint32]$inputMode = 0
    [uint32]$outputMode = 0
    $inputOk = [Vba2srcConsoleDiagnostics]::GetConsoleMode([Vba2srcConsoleDiagnostics]::GetStdHandle(-10), [ref]$inputMode)
    $outputHandle = [Vba2srcConsoleDiagnostics]::GetStdHandle(-11)
    $outputOk = [Vba2srcConsoleDiagnostics]::GetConsoleMode($outputHandle, [ref]$outputMode)
    Write-Output ('InputMode: success={0}, 0x{1:X}; QuickEdit={2}' -f $inputOk, $inputMode, [bool]($inputMode -band 0x40))
    Write-Output ('OutputMode: success={0}, 0x{1:X}; VT={2}; Wrap={3}' -f $outputOk, $outputMode, [bool]($outputMode -band 4), [bool]($outputMode -band 2))
    $fontInfo = New-Object Vba2srcConsoleDiagnostics+FontInfo
    $fontInfo.cbSize = [Runtime.InteropServices.Marshal]::SizeOf($fontInfo)
    if ([Vba2srcConsoleDiagnostics]::GetCurrentConsoleFontEx($outputHandle, $false, [ref]$fontInfo)) {
        Write-Output ('Console API font: {0}; cell={1}x{2}; weight={3}' -f $fontInfo.FaceName, $fontInfo.dwFontSize.X, $fontInfo.dwFontSize.Y, $fontInfo.FontWeight)
    } else { Write-Output 'Console API font unavailable.' }
    Write-Output 'Note: Windows Terminal may use a different font from the Console API font.'
    Write-Output 'Note: VT flag alone does not prove true-color or synchronized-output support.'
} catch {
    Write-Output 'Console API inspection unavailable (policy/restricted language/no console). Basic results above remain valid.'
}
Write-Output '=== Launcher revision hints ==='
foreach ($launcherCandidate in @('.\VBA2SRC_START.cmd', '.\dist\VBA2SRC_START.cmd')) {
    if (Test-Path -LiteralPath $launcherCandidate -PathType Leaf) {
        $launcherInfo = Get-Item -LiteralPath $launcherCandidate
        $launcherSource = Get-Content -LiteralPath $launcherCandidate -Raw -Encoding UTF8
        Write-Output ('Launcher modified: {0:yyyy-MM-dd HH:mm:ss}; bytes: {1}' -f $launcherInfo.LastWriteTime, $launcherInfo.Length)
        Write-Output ('Simple-mode option: {0}; mode detection: {1}; synchronized output: {2}' -f $launcherSource.Contains('--simple-animation'), $launcherSource.Contains('VBA2SRC_INTRO_MODE'), $launcherSource.Contains('?2026h'))
        break
    }
}
Write-Output '=== End (no settings changed) ==='
