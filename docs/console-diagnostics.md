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

現在のフォルダ、スクリプトのフォルダ、その親と各distを調べ、見つかったランチャーの更新日時・互換モードの有無を表示します。1.51.11以降の生成物にはビルド番号も表示します。複数あればすべて表示し、見つからなければ未確認と明示します。以前のスクリプトで見出しの直後にEndだけが出た場合は、ランチャーを確認できていません。EXEだけを更新した場合の切り分けにも使えます。

別の場所に置いたランチャーは、実際に使用するCMDのフルパスを指定してください。スクリプトはCMDを実行せずに読み取ります。

```powershell
.\scripts\diagnose_console.ps1 -LauncherPath 'Z:\配布フォルダ\VBA2SRC_START.cmd'
```

UNCからバッチを開始したときの「UNC パスはサポートされません」は、CMDの開始ディレクトリについての警告です。診断バッチはその後 `pushd` で作業場所を切り替えます。演出の文字幅・色・ちらつきとは分けて判断してください。診断スクリプトは起動した作業場所が変わっても、自身の位置を基準にランチャーを探します。

## プレビューと通常起動の違い（1.51.11で修正）

1.51.10以前のプレビューは、モード未指定なら全描画を強制していました。通常起動は `WT_SESSION` がなく、強制指定もない場合に静止案内へ切り替わるため、プレビューだけで崩れることがありました。1.51.11以降は同じ判定を使用します。

```powershell
# 通常起動と同じ環境判定（EXEは起動しない）
.\scripts\preview-animation.bat
# 全描画を強制して互換性を調べる場合だけ指定
.\scripts\preview-animation.bat --animation
# 静止案内の確認
.\scripts\preview-animation.bat --simple-animation
```

この変更は未対応環境での全描画を避けるもので、Console Host上の全描画の品質を改善したという意味ではありません。QuickEdit、選択色、VT=Trueだけで使用中の端末や描画能力は断定できません。CP932の診断結果も、全描画時に一時的にUTF-8へ切り替わる処理とは区別します。

1.51.11の確認では、ランチャー・診断・更新関連の自動テスト16件が成功しました。端末セッション識別子なし・モード未指定のプレビューを実際のコンソールで実行し、静止案内が表示され、Escで終了することを確認しました。診断は異なる作業フォルダからの探索、明示したファイルの不存在、旧ランチャーの読取りを検証しています。会社PCでの再実行とUNC上の実動作は未検証です。

開発モードで1.51.11をdistへビルドし、配布EXEのバージョン表示・終了コード0、GUIの起動と画面表示を確認しました。生成したCMDにも1.51.11の識別子が入っていることを確認しています。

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
