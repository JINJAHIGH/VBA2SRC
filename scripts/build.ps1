# Windows PowerShell 5.1 / PowerShell 7 対応。日本語のためUTF-8 BOMで保存する。
[CmdletBinding()]
param(
    [string]$Python指定 = 'python'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'Continue'

# ── 1. 引数・ログ・進捗の共通処理 ──────────────────────
function 引数を引用 {
    param([AllowEmptyString()][string]$値)
    if ($値 -ne '' -and $値 -notmatch '[\s"]') { return $値 }
    # .NET Frameworkにも対応するWindowsネイティブ引数の引用。
    $組立 = New-Object System.Text.StringBuilder
    [void]$組立.Append('"')
    $斜線数 = 0
    foreach ($文字 in $値.ToCharArray()) {
        if ($文字 -eq '\') {
            $斜線数++
        } elseif ($文字 -eq '"') {
            [void]$組立.Append(('\' * ($斜線数 * 2 + 1)))
            [void]$組立.Append('"')
            $斜線数 = 0
        } else {
            [void]$組立.Append(('\' * $斜線数))
            [void]$組立.Append($文字)
            $斜線数 = 0
        }
    }
    [void]$組立.Append(('\' * ($斜線数 * 2)))
    [void]$組立.Append('"')
    return $組立.ToString()
}

function ビルドログを表示 {
    param([string]$内容, [ConsoleColor]$色 = [ConsoleColor]::Gray)
    Write-Host $内容 -ForegroundColor $色
    if ($script:ログ書込器) {
        $script:ログ書込器.WriteLine(('{0:yyyy-MM-dd HH:mm:ss} {1}' -f ([DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(9))), $内容))
    }
}

function 進捗を表示 {
    param([int]$率, [string]$工程)
    $率 = [Math]::Max($script:進捗率, [Math]::Min(100, $率))
    Write-Progress -Id 1 -Activity 'VBA2SRC EXEビルド' -Status "$工程 : $率%" -PercentComplete $率
    if ($工程 -ne $script:直前工程) {
        ビルドログを表示 ''
        ビルドログを表示 ('  > ' + $工程) Cyan
    }
    $script:進捗率 = $率
    $script:直前工程 = $工程
}

function 結果を表示 {
    param([string]$状態, [string]$説明, [string[]]$詳細 = @())
    $色 = switch ($状態) { '完了' { 'Green' }; '中止' { 'Yellow' }; default { 'Red' } }
    # 状態を色と文言の両方で示し、ログでも読み取れる結果ブロックにする。
    ビルドログを表示 ''
    ビルドログを表示 ('  ' + ('─' * 56)) $色
    ビルドログを表示 ('  VBA2SRC  ビルド' + $状態) $色
    ビルドログを表示 ('  ' + $説明)
    foreach ($行 in $詳細) { ビルドログを表示 ('  ' + $行) }
    ビルドログを表示 ('  ' + ('─' * 56)) $色
    ビルドログを表示 ''
}

# ── 2. 外部工程の実行と出力監視 ────────────────────────────
function 外部コマンドを実行 {
    param(
        [string]$実行パス,
        [string[]]$引数一覧,
        [string]$工程名,
        [int]$開始率,
        [int]$終了率,
        [switch]$PyInstaller工程
    )
    進捗を表示 $開始率 $工程名
    ビルドログを表示 ('実行：{0} {1}' -f $実行パス, (($引数一覧 | ForEach-Object { 引数を引用 $_ }) -join ' ')) DarkGray
    $起動情報 = New-Object System.Diagnostics.ProcessStartInfo
    $起動情報.FileName = $実行パス
    $起動情報.Arguments = ($引数一覧 | ForEach-Object { 引数を引用 $_ }) -join ' '
    $起動情報.WorkingDirectory = $script:ルート
    $起動情報.UseShellExecute = $false
    $起動情報.CreateNoWindow = $true
    $起動情報.RedirectStandardOutput = $true
    $起動情報.RedirectStandardError = $true
    $起動情報.RedirectStandardInput = $true
    $起動情報.StandardOutputEncoding = New-Object System.Text.UTF8Encoding($false)
    $起動情報.StandardErrorEncoding = New-Object System.Text.UTF8Encoding($false)
    $起動情報.EnvironmentVariables['PYTHONUTF8'] = '1'
    $起動情報.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
    $起動情報.EnvironmentVariables['PYTHONUNBUFFERED'] = '1'
    $プロセス = New-Object System.Diagnostics.Process
    $プロセス.StartInfo = $起動情報
    $計時 = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        [void]$プロセス.Start()
        $プロセス.StandardInput.Close()
        # 両方を非同期に読み取り、stderrが多いビルドでも詰まらせない。
        $読取待ち = @($プロセス.StandardOutput.ReadLineAsync(), $プロセス.StandardError.ReadLineAsync())
        while (-not $プロセス.HasExited -or $読取待ち[0] -or $読取待ち[1]) {
            foreach ($番号 in 0, 1) {
                if ($読取待ち[$番号] -and $読取待ち[$番号].IsCompleted) {
                    $行 = $読取待ち[$番号].GetAwaiter().GetResult()
                    if ($null -eq $行) {
                        $読取待ち[$番号] = $null
                    } else {
                        $表示色 = if ($行 -match '\bERROR\b|Traceback') { 'Red' } elseif ($行 -match '\bWARNING\b|\bWARN\b') { 'Yellow' } else { 'Gray' }
                        ビルドログを表示 $行 $表示色
                        if ($PyInstaller工程) {
                            # PyInstallerには正確な進捗率APIがないため工程を目安にする。
                            $段階率 = switch -Regex ($行) {
                                'Initializing module dependency graph|Analyzing modules for' { 53; break }
                                'Analyzing .*vba2src.py' { 58; break }
                                'Processing module hooks' { 72; break }
                                'Processing .*hook' { 62; break }
                                'Looking for dynamic libraries' { 76; break }
                                'Building PYZ' { 80; break }
                                'Building PKG' { 83; break }
                                'Building EXE|Copying bootloader' { 86; break }
                                'Build complete' { 88; break }
                                default { $script:進捗率 }
                            }
                            進捗を表示 $段階率 $工程名
                        }
                        $読取待ち[$番号] = if ($番号 -eq 0) { $プロセス.StandardOutput.ReadLineAsync() } else { $プロセス.StandardError.ReadLineAsync() }
                    }
                }
            }
            # 出力が止まっていても、終了前は工程の上限に達しない概算を表示する。
            if (-not $PyInstaller工程) {
                $推定率 = $開始率 + [int](($終了率 - $開始率) * 0.8 * (1 - [Math]::Exp(-$計時.Elapsed.TotalSeconds / 25)))
                進捗を表示 $推定率 $工程名
            } else {
                進捗を表示 $script:進捗率 $工程名
            }
            if (-not $プロセス.HasExited) { [void]$プロセス.WaitForExit(80) }
        }
        $プロセス.WaitForExit()
        if ($プロセス.ExitCode -ne 0) {
            throw "$工程名 に失敗しました（終了コード $($プロセス.ExitCode)）。"
        }
        進捗を表示 $終了率 $工程名
    } finally {
        if ($プロセス.Id -and -not $プロセス.HasExited) { $プロセス.Kill() }
        $プロセス.Dispose()
        $計時.Stop()
    }
}

# ── 3. 実行確認 ──────────────────────────────────────────
$script:ルート = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$script:ログ書込器 = $null
try {
    Write-Host (Get-Content -LiteralPath (Join-Path $script:ルート 'vba2src_app/title.txt') -Raw -Encoding UTF8) -ForegroundColor Cyan
} catch {
    結果を表示 '失敗' 'タイトルファイルを読み込めません。' @('リポジトリ全体を配置して再実行してください。')
    exit 1
}
Write-Host '  WINDOWS EXE BUILDER' -ForegroundColor DarkGray
Write-Host ''
Write-Host '  依存確認の後、Windows用EXEを作成します。'
Write-Host '  不足している依存ライブラリは一件ずつ導入を確認します。' -ForegroundColor DarkGray
Write-Host '  ビルドに進むとdist内の同名成果物を更新します。' -ForegroundColor DarkGray
Write-Host ''
$回答 = Read-Host 'ビルドを実行しますか？ 続行する場合は yes を入力'
if (([string]$回答).Trim() -ne 'yes') {
    結果を表示 '中止' '成果物は更新していません。'
    exit 130
}

# ── 4. 依存確認・ビルド ──────────────────────────────
$script:進捗率 = -1
$script:直前工程 = ''
$script:ログ書込器 = $null
$終了コード = 1
try {
    $ログフォルダ = Join-Path $script:ルート 'build/logs'
    [void][System.IO.Directory]::CreateDirectory($ログフォルダ)
    $ログ保存先 = Join-Path $ログフォルダ ('build_{0}_{1}.log' -f ([DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(9)).ToString('yyyyMMdd_HHmmss')), [Guid]::NewGuid().ToString('N').Substring(0, 8))
    $script:ログ書込器 = New-Object System.IO.StreamWriter($ログ保存先, $false, (New-Object System.Text.UTF8Encoding($false)))
    $script:ログ書込器.AutoFlush = $true
    $script:ログ書込器.NewLine = "`n"
    ビルドログを表示 "ビルドログ：$ログ保存先"
    if (Test-Path -LiteralPath $Python指定 -PathType Leaf) {
        $Pythonコマンド = (Resolve-Path -LiteralPath $Python指定).ProviderPath
        $Python引数 = @()
    } elseif ($Python指定 -eq 'python') {
        $Pythonコマンド = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
        $Python引数 = @()
    } else {
        $Pythonコマンド = (Get-Command py -CommandType Application -ErrorAction Stop).Source
        $Python引数 = @("-$Python指定")
    }
    外部コマンドを実行 $Pythonコマンド ($Python引数 + @('scripts/check_dependencies.py', '--environment-only')) 'Python環境確認' 0 2

    $Pip引数 = $Python引数 + @('-m', 'pip', '--disable-pip-version-check', '--no-input')
    $計画パス = [System.IO.Path]::ChangeExtension($ログ保存先, '.pip.json')
    $計画引数 = $Pip引数 + @('install', '--dry-run', '--quiet', '--report', $計画パス, '-r', 'requirements-build.txt')
    $固定要件 = Get-Content -LiteralPath (Join-Path $script:ルート 'requirements.txt') |
        Where-Object { $_ -match '^tkinterdnd2==' } | Select-Object -First 1
    $固定版 = ($固定要件 -split '==', 2)[1]
    $ローカル元 = ''
    try {
        try {
            外部コマンドを実行 $Pythonコマンド $計画引数 '依存ライブラリの確認' 2 7
        } catch {
            ビルドログを表示 'オンライン依存確認に失敗しました。ローカルの tkinterdnd2 で再試行できます。' Yellow
            $ローカル元 = ([string](Read-Host 'tkinterdnd2 のwheelまたは展開済みフォルダのパス（空欄で中止）')).Trim().Trim('"')
            if (-not $ローカル元) { exit 130 }
        }
        if (-not $ローカル元) {
            $導入計画 = Get-Content -LiteralPath $計画パス -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($導入計画.install | Where-Object { $_.metadata.name -ieq 'tkinterdnd2' }) {
                $回答 = ([string](Read-Host "tkinterdnd2 $固定版 を導入します。yes またはローカルパス（空欄で中止）")).Trim().Trim('"')
                if (-not $回答) { exit 130 }
                if ($回答 -ne 'yes') { $ローカル元 = $回答 }
            }
        }
        if ($ローカル元) {
            $項目 = Get-Item -LiteralPath $ローカル元
            if (-not $項目.PSIsContainer -and $項目.Extension -ine '.whl') {
                throw 'ローカル導入にはwheelまたは展開済みソースフォルダを指定してください。'
            }
            $ローカル引数 = $Pip引数 + @('install', '--no-index', '--no-build-isolation', $項目.FullName)
            try {
                外部コマンドを実行 $Pythonコマンド ($ローカル引数 + @('--dry-run', '--ignore-installed', '--no-deps', '--report', $計画パス)) 'ローカルパッケージの名前と版を確認' 7 8
                $ローカル計画 = Get-Content -LiteralPath $計画パス -Raw -Encoding UTF8 | ConvertFrom-Json
                if (@($ローカル計画.install).Count -ne 1 -or $ローカル計画.install[0].metadata.name -ine 'tkinterdnd2' -or
                    $ローカル計画.install[0].metadata.version -ne $固定版 -or -not $ローカル計画.install[0].is_direct) {
                    throw "指定したパッケージは tkinterdnd2==$固定版 と一致しません。"
                }
                外部コマンドを実行 $Pythonコマンド $ローカル引数 'ローカルパッケージを導入' 8 9
            } catch {
                throw ("ローカル導入に失敗しました。パッケージ名と版、pipのログを確認してください。ソースからの導入では事前にビルド依存が必要です。 " + $_.Exception.Message)
            }
            外部コマンドを実行 $Pythonコマンド $計画引数 '残りの依存ライブラリの確認' 9 10
            $導入計画 = Get-Content -LiteralPath $計画パス -Raw -Encoding UTF8 | ConvertFrom-Json
        }
    } finally {
        if (Test-Path -LiteralPath $計画パス) { Remove-Item -LiteralPath $計画パス }
    }
    $導入対象 = @(foreach ($項目 in $導入計画.install) { '{0}=={1}' -f $項目.metadata.name, $項目.metadata.version })
    foreach ($ライブラリ in $導入対象) {
        if ($ライブラリ -ieq "tkinterdnd2==$固定版") { continue }
        ビルドログを表示 "$ライブラリ を導入しますか？ 同意する場合は yes を入力"
        $回答 = Read-Host '回答'
        if (([string]$回答).Trim() -ne 'yes') {
            結果を表示 '中止' "$ライブラリ の導入が承認されなかったため、ビルドを中止しました。" @("ログ：$ログ保存先")
            exit 130
        }
    }
    if ($導入対象.Count -gt 0) {
        # 間接依存も確認済みのバージョンだけを導入する。
        外部コマンドを実行 $Pythonコマンド ($Pip引数 + @('install', '--no-deps') + $導入対象) '承認済みライブラリの導入' 7 13
    }
    外部コマンドを実行 $Pythonコマンド ($Python引数 + @('scripts/check_dependencies.py')) '依存ライブラリの読込み確認' 13 15
    外部コマンドを実行 $Pythonコマンド ($Python引数 + @('-m', 'pip', 'check')) '依存関係の整合性確認' 15 20
    外部コマンドを実行 $Pythonコマンド ($Python引数 + @('scripts/build_notices.py')) 'ライセンス収集' 20 50
    外部コマンドを実行 $Pythonコマンド ($Python引数 + @('-m', 'PyInstaller', '--clean', '--noconfirm', '--log-level', 'INFO', 'VBA2SRC.spec')) 'PyInstaller EXE作成' 50 88 -PyInstaller工程
    $配布先 = Join-Path $script:ルート 'dist'
    $実行ファイル = Join-Path $配布先 'VBA2SRC.exe'
    外部コマンドを実行 $実行ファイル @('--version') 'EXE起動確認' 88 96
    進捗を表示 97 'ライセンスを配置'
    Copy-Item -LiteralPath (Join-Path $script:ルート 'build/THIRD_PARTY_NOTICES.txt') -Destination $配布先
    Copy-Item -LiteralPath (Join-Path $script:ルート 'LICENSE') -Destination $配布先
    進捗を表示 100 '完了'
    Write-Progress -Id 1 -Activity 'VBA2SRC EXEビルド' -Completed
    結果を表示 '完了' 'EXEの作成と起動確認が完了しました。' @(
        ('EXE：' + $実行ファイル),
        ('ログ：' + $ログ保存先)
    )
    $終了コード = 0
} catch {
    Write-Progress -Id 1 -Activity 'VBA2SRC EXEビルド' -Completed
    $詳細一覧 = @('停止した工程：' + $script:直前工程)
    if ($ログ保存先) { $詳細一覧 += 'ログ：' + $ログ保存先 }
    $詳細一覧 += '詳細ログを確認し、原因を解消して再実行してください。'
    結果を表示 '失敗' $_.Exception.Message $詳細一覧
} finally {
    Write-Progress -Id 1 -Activity 'VBA2SRC EXEビルド' -Completed
    if ($script:ログ書込器) { $script:ログ書込器.Dispose() }
}
exit $終了コード
