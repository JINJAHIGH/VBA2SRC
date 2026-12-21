# 起動アニメーションと環境確認

## 1.51.12の描画方式

水面・光・粒子・ロゴのアニメーションを維持したまま、端末内のANSI・Unicode文字による描画を、Windows Formsの独立したウィンドウでのピクセル描画へ置き換えた。会社PCの端末能力を推測して静止案内にする処理は廃止した。

背景・ロゴ・日本語・操作案内をバックバッファへ合成し、完成したフレームをまとめて表示する。背景の消去と各要素の更新が別々に見えるちらつきを防ぐ構成。[Microsoftのダブルバッファの説明](https://learn.microsoft.com/en-us/dotnet/desktop/winforms/advanced/how-to-reduce-graphics-flicker-with-double-buffering-for-forms-and-controls)。

- Windows Terminal、conhost、OpenConsoleの判定を描画条件に使わない。
- CP932、端末のフォント・文字幅・選択色・QuickEdit、VTや同期描画の対応に依存しない。描画処理は端末の設定を変更しない（CMD側の日本語パス解釈では従来どおりUTF-8へ切り替える）。
- 背景は320×144ピクセルで計算し、文字とロゴは表示解像度で描く。作業バッファ・Bitmap・Fontを再利用する。
- 800×480を基本に画面拡大率と作業領域へ合わせ、画面移動時のDPI変更に追従する。描画は縦横比を保つ。
- 30fps目標。描画が遅れても現在時刻から計算し、古いフレームを順に再生する遅れを作らない。
- EXE起動は別スレッド。本体の準備完了通知で演出を閉じ、最低再生時間による待ち時間を設けない。
- Esc・閉じるボタンは演出だけを終了する。本体の起動はキャンセルしない。
- Windows標準の.NET Framework/Windows Formsを使用し、外部ライブラリや動画ファイルは追加しない。

1.51.11ではプレビューと通常起動の判定だけを揃えたが、静止表示になり、アニメーションを綺麗に表示したいという目的を満たしていなかった。1.51.12では文字描画の経路自体を取り除いている。会社PC実機での最終的な見え方は再確認が必要で、実機検証済みとは扱わない。

## 開発PCでの検証

Windows PowerShell 5.1で描画・起動連携8ケース、ランチャー・更新・診断16ケース、計24ケースを確認した。テストコードは既存方針によりGit対象外のtestsに保存する。

| 条件 | 結果 |
| --- | --- |
| WT_SESSIONなし・CP932・出力リダイレクト | 2.519秒で75フレーム、準備完了で終了 |
| 旧モード設定simpleが残っている | 2.520秒で75フレーム（静止表示へ切り替わらない） |
| Terminal識別子あり | 2.513秒で75フレーム |
| プロセス作成を32秒遅らせる | 32.051秒で961フレーム、待機中も描画を継続 |
| 起動要求の待機中に演出を閉じる | 約0.8秒で演出が終了、その後も本体の起動要求が完了 |
| すでに本体の準備完了 | 描画待ちなし |
| 本体プロセスの起動失敗 | 演出が残らず終了 |
| 100・125・150・200%相当の画像 | ロゴ位置・色、背景の時間変化を確認 |
| 800×480の90フレームをオフスクリーン描画 | 1.110秒（1枚平均約12.3ms） |

同一C#ソースから作ったプレビュー用検証アプリを画面操作し、水面・光・粒子の時間変化、文字・ロゴ、ドラッグしても選択反転が発生しないこと、Escでの終了を確認した。テスト用アプリは配布には含めない。拡大率は描画サイズによる検証で、物理モニター間の実移動、会社PC・UNC共有での実行、ドライバーごとの描画品質は未検証。

1.51.12を開発モードでdistへビルドし、配布EXEの `--version` が1.51.12・終了コード0であることを確認した。生成したCMDをWT_SESSIONなしで実行し、終了コード0、本体の画面表示を確認した。診断もwindow-v1を識別できる。EXEは191,719,161バイト、CMDは21,053バイト。追加の描画用バイナリは配布しない。

## 更新とプレビュー

通常配布は、新しく生成した `VBA2SRC_START.cmd` と `VBA2SRC_START.NOTICE.txt` をEXEとともに更新する。描画処理はCMD内に収録されるので、EXEだけの更新では演出は変わらない。

プレビューはリポジトリのバッチとソースの両方を更新して実行する。EXEは起動せず、Escを押すまで同じアニメーションが動く。

```powershell
.\scripts\preview-animation.bat
```

旧 `--animation` / `--simple-animation` は同じウィンドウ演出として扱う。`VBA2SRC_INTRO_MODE` は旧版の切り分け用に診断へ表示するが、新しい描画には使わない。明示的な `VBA2SRC_START.cmd --no-animation` とEXEの直接起動は、従来どおり演出を省略する。

## 診断

リポジトリの `起動環境を確認.bat`、またはPowerShellで次を実行する。

```powershell
.\scripts\diagnose_console.ps1
# 別の場所のランチャーを確認する場合（実際に使用するCMDを指定）
.\scripts\diagnose_console.ps1 -LauncherPath 'Z:\配布フォルダ\VBA2SRC_START.cmd'
```

新しいランチャーでは次のように表示される。

```text
Launcher build: 1.51.12
Renderer: double-buffered pixel window (terminal settings do not control animation).
```

現在のフォルダ、スクリプトのフォルダ、その親と各distを探索する。複数あればすべて表示し、見つからなければ未確認と明示する。旧スクリプトで「Launcher revision hints」の直後にEndだけが出た場合は、ランチャーを確認できていない。指定したCMDは実行せず読み取る。

UNCからバッチを開始した際の「UNC パスはサポートされません」はCMDの開始フォルダに関する警告で、アニメーションの色や文字幅とは別の問題。診断バッチはその後 `pushd` で作業場所を切り替える。通常ランチャーとプレビューはソース・EXEへ絶対パスでアクセスする。[pushdの仕様](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/pushd)。

スクリプトが禁止されている場合はポリシーを変更せず、次をPowerShellへ貼り付けて旧端末の基本情報を確認できる。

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

診断は管理者権限不要で、設定変更や通信をしない。端末のインストール状況と使用中の端末は別で、選択色やVT=Trueだけでは描画能力を断定できない。コンソールAPIのフォント名がWindows Terminalの表示フォントと一致するとも限らない。
