# 起動演出の環境確認

会社PCで表示が崩れる原因は、選択色の違いだけでは確定できません。端末ホスト、Windowsのビルド、フォントの文字幅、VTシーケンスの対応を比較します。今回の変更は診断機能の追加です。会社PC上での演出の解消はまだ確認できていません。

リポジトリの `起動環境を確認.bat` を実行するか、PowerShellで次を実行します。

```powershell
.\scripts\diagnose_console.ps1
```

同じ端末ホストから実行してください。実行ポリシーでスクリプトが禁止されている場合は、設定を変更せず、次のコマンドをPowerShellへ貼り付けて基本情報を確認できます。

```powershell
$PSVersionTable
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber
Get-AppxPackage Microsoft.WindowsTerminal* | Select-Object Name,Version
Get-Process WindowsTerminal,OpenConsole,conhost -ErrorAction SilentlyContinue |
  Select-Object ProcessName,@{n='Version';e={$_.MainModule.FileVersionInfo.FileVersion}}
"WT_SESSION present: $([bool]$env:WT_SESSION)"
"TERM=$env:TERM / COLORTERM=$env:COLORTERM / INTRO_MODE=$env:VBA2SRC_INTRO_MODE"
chcp
[Console]::OutputEncoding
$Host.UI.RawUI | Select-Object WindowSize,BufferSize
```

診断スクリプトはさらに現在のコンソールモード・QuickEdit・APIが返すフォント名を表示します。管理者権限は不要で、設定変更や通信は行いません。制限言語モードでAdd-Typeが使えない場合は基本結果だけを表示します。ユーザー名、PC名、プロセスの引数、文書のパスは収集しません。

現在のフォルダまたはdistにランチャーがある場合は更新日時と互換モードの有無も表示します。EXEだけを入れ替えて以前のランチャーを使っている場合の切り分けに使えます。

- Windows Terminalのインストール状況と、そのウィンドウで使用中の端末は別です。親プロセス名・動作中のホスト・環境変数も比較してください。
- `WT_SESSION` がない場合でも、既定端末への引き渡しでTerminalが使用される場合があります。
- `VT=True` だけではTrue Colorや同期描画対応を証明できません。ランチャーは描画開始時にVTを有効化するため、診断時の値と異なる場合があります。
- Windows Terminalの表示フォントと、Console APIが返す互換コンソールのフォントが異なる場合があります。
- 出力をパイプやファイルへリダイレクトするとコンソールAPIの取得に失敗する場合があります。画面に表示した結果をコピーしてください。

切り分けのために一時的に演出を省略する場合は、配布フォルダで以下を使えます。

```powershell
.\VBA2SRC_START.cmd --simple-animation
# または演出なし
.\VBA2SRC_START.cmd --no-animation
```

参考：[Console APIとVT](https://learn.microsoft.com/windows/console/classic-vs-vt)、[GetConsoleMode](https://learn.microsoft.com/en-us/windows/console/getconsolemode)、[GetCurrentConsoleFontEx](https://learn.microsoft.com/en-us/windows/console/getcurrentconsolefontex)。
