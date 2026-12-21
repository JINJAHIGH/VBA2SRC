# Windows PowerShell 5.1 compatible. Read-only, no administrator rights needed.
[CmdletBinding()]
param([string]$LauncherPath = '')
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
$launcherCandidates = @()
if ($LauncherPath) {
    $launcherCandidates += [PSCustomObject]@{Source='explicit file'; Path=$LauncherPath}
} else {
    $launcherRoots = @([PSCustomObject]@{Source='current directory'; Path=(Get-Location).Path})
    if ($PSScriptRoot) {
        $launcherRoots += [PSCustomObject]@{Source='script directory'; Path=$PSScriptRoot}
        $launcherRoots += [PSCustomObject]@{Source='script parent'; Path=(Split-Path -Parent $PSScriptRoot)}
    }
    foreach ($launcherRoot in $launcherRoots) {
        foreach ($relativeLauncher in @('VBA2SRC_START.cmd', 'dist\VBA2SRC_START.cmd')) {
            $launcherCandidates += [PSCustomObject]@{
                Source=($launcherRoot.Source + ' / ' + $relativeLauncher)
                Path=(Join-Path $launcherRoot.Path $relativeLauncher)
            }
        }
    }
}
$seenLaunchers = @{}
$launcherCount = 0
foreach ($launcherCandidate in $launcherCandidates) {
    if (-not (Test-Path -LiteralPath $launcherCandidate.Path -PathType Leaf)) { continue }
    try {
        $launcherInfo = Get-Item -LiteralPath $launcherCandidate.Path -ErrorAction Stop
        if ($seenLaunchers.ContainsKey($launcherInfo.FullName)) { continue }
        $seenLaunchers[$launcherInfo.FullName] = $true
        $launcherCount++
        Write-Output ('Launcher source: {0}' -f $launcherCandidate.Source)
        $launcherSource = Get-Content -LiteralPath $launcherInfo.FullName -Raw -Encoding UTF8 -ErrorAction Stop
        $launcherVersion = [regex]::Match($launcherSource, '(?m)^rem VBA2SRC-LAUNCHER-VERSION: ([0-9.]+)\r?$')
        if ($launcherVersion.Success) { Write-Output ('Launcher build: {0}' -f $launcherVersion.Groups[1].Value) }
        else { Write-Output 'Launcher build: unmarked (older or customized launcher)' }
        Write-Output ('Launcher modified: {0:yyyy-MM-dd HH:mm:ss}; bytes: {1}' -f $launcherInfo.LastWriteTime, $launcherInfo.Length)
        if ($launcherSource.Contains('rem VBA2SRC-RENDERER: window-v1')) {
            Write-Output 'Renderer: double-buffered pixel window (terminal settings do not control animation).'
        } else {
            Write-Output 'Renderer: legacy terminal or unmarked launcher.'
            Write-Output ('Simple-mode option: {0}; mode detection: {1}; synchronized output: {2}' -f $launcherSource.Contains('--simple-animation'), $launcherSource.Contains('VBA2SRC_INTRO_MODE'), $launcherSource.Contains('?2026h'))
        }
    } catch { Write-Output 'Launcher inspection failed (file unavailable or access denied).' }
}
if (-not $launcherCount) {
    Write-Output 'Launcher not found. No launcher version was checked.'
    Write-Output 'Run again with -LauncherPath followed by the full path of the CMD you double-click.'
}
Write-Output '=== End (no settings changed) ==='
