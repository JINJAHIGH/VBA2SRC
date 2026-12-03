# VBA2SRC CLI

VBAの抽出、抽出情報の取得、ファイル比較、横断検索をWindowsのコマンドラインから実行できます。対象ファイルは読み取り専用で開きます。

| コマンド | 主な入力 | 結果 |
| --- | --- | --- |
| `extract` | Officeファイル1件以上 | ファイルごとのVBAソースと設定情報 |
| `inspect` | Officeファイル1件 | VBA本文以外の情報。JSONまたはExcel用TSV |
| `compare` | ファイルまたはフォルダ2件以上 | 比較結果フォルダ、HTML、または両方 |
| `search` | Officeファイルまたはフォルダ | 抽出した情報の検索結果と作業フォルダ |
| `html` | 保存済みの比較結果フォルダ | 指定した基準と対象のHTML |
| `gui` | ページ名、入力パス、保存済み比較など | デスクトップ画面 |

配布版は `VBA2SRC.exe`、ソースからの実行は `python vba2src.py` に続けて、同じコマンドと引数を指定します。引数なしでは抽出画面が開きます。OfficeファイルをEXEへドロップする操作と、旧形式の `VBA2SRC.exe "入力.xlsm" --no-ui` も利用できます。

```powershell
.\VBA2SRC.exe --help
.\VBA2SRC.exe compare --help
.\VBA2SRC.exe --version
```

スペースを含むパスはダブルクォートで囲みます。相対パスは実行時の作業フォルダが基準です。複数件を扱う `extract`、`compare`、`search`、`gui` では、`--input-list FILE` で一覧を渡せます。UTF-8（BOM可）の1行1パスで、空行は無視します。コマンド行のパスと併用した場合は、一覧の内容を後ろに追加します。

## 抽出と情報取得

```powershell
.\VBA2SRC.exe extract "C:\Work\集計.xlsm" -o "C:\Work\抽出結果"
.\VBA2SRC.exe extract --input-list "C:\Work\対象.txt" -o "C:\Work\抽出結果" --group-by-type
.\VBA2SRC.exe inspect "C:\Work\集計.xlsm" --tsv "C:\Work\抽出情報.tsv"
```

- `extract` の `-o` / `--output` は結果ディレクトリを作成する親フォルダです。省略時は各入力ファイルの隣に保存します。一括抽出では個別の失敗があっても残りを実行します。
- `--group-by-type` でモジュール種類別のテキスト、`--debug-log` で詳細ログを追加します。どちらも `compare` と `search` のOffice抽出時に使えます。
- `inspect` の `fields` に `key`、`kind`、`value` が入ります。SHA-256、参照設定、条件付きコンパイル引数、名前定義、フォーム情報などを取得できます。`--tsv` でキーと値をファイルにも保存します。VBA本文とパスワード項目はこの応答の対象外です。

## 比較とHTML出力

```powershell
.\VBA2SRC.exe compare "旧.xlsm" "新.xlsm" "次版.xlsm" -o "C:\Work\比較" --html "C:\Work\比較.html"
.\VBA2SRC.exe compare "C:\Work\旧" "C:\Work\新" --mode files --html "C:\Work\差分.html"
.\VBA2SRC.exe html "C:\Work\比較\比較結果_20261202_093000" -o "C:\Work\再出力.html" --base 1 --target 3
```

| 引数 | 動作 |
| --- | --- |
| `compare -o DIR` | 読み込み直せる比較結果を親フォルダの下に保存 |
| `compare --name NAME` | `-o` で保存するときに使う結果フォルダ名 |
| `compare --html FILE` | HTMLを指定先に出力。3件以上の場合は、1件目との組み合わせを上部で切り替え |
| `compare --mode auto` | 既定。OfficeファイルのVBAを抽出し、その他はファイルの内容を比較 |
| `compare --mode office` | 対応するOfficeファイルを抽出して比較 |
| `compare --mode files` | ファイル内容を比較。Officeファイルも通常ファイルとして処理 |
| `html --base N --target N` | 保存済み比較の1始まりの位置。既定値はそれぞれ `1` と `2` |
| `--all-files` | 一致ファイルを含めてHTMLを開く。`compare` では `--html` と併用 |

`compare` には `-o` と `--html` の少なくとも一方を指定します。`-o` のみを指定すると `auto` と `files` は結果フォルダに `比較データ_yyyymmdd_hhmmss.html` を作成します。日時は日本時間です。`office` のHTMLが必要な場合は `--html` を指定します。HTMLの拡張子は `.html` または `.htm` です。

## 横断検索

```powershell
.\VBA2SRC.exe search "C:\Work\帳票" --recursive --exclude-dir "旧版" --exclude-file "見本.xlsm" -q "請求先" --kind "VBAコード" -o "C:\Work\検索" --tsv "C:\Work\一致.tsv"
```

| 引数 | 動作 |
| --- | --- |
| `-q TEXT` / `--query TEXT` | 大文字・小文字を区別しない部分一致 |
| `--kind NAME` | `すべて`（既定）、`VBAコード`、`参照設定`、`名前定義一覧` など |
| `--recursive` | フォルダ指定時にサブフォルダを含める |
| `--exclude-dir NAME` / `--exclude-file NAME` | フォルダ走査時の除外名。複数回指定可能 |
| `-o DIR` | ファイルごとの抽出結果を作る作業フォルダの親 |
| `--tsv FILE` | 一致を `path`、`kind`、`location`、`value` の4列で出力 |

検索結果はJSONの `count` と `matches` でも取得できます。対象の処理が成功し、一致がない場合は `count: 0` で終了コードは `0` です。

## デスクトップ画面を開く

```powershell
.\VBA2SRC.exe gui --page extract "C:\Work\集計.xlsm"
.\VBA2SRC.exe gui --page compare --run --input-list "C:\Work\対象.txt"
.\VBA2SRC.exe gui --page compare --comparison "C:\Work\比較\比較結果_20261202_093000"
.\VBA2SRC.exe gui --page search "C:\Work\集計.xlsm"
```

入力パスは画面へ設定されます。比較ページの `--mode` は比較モードを設定します。`--run` を付けると現在の入力で比較を実行し、結果ページへ進みます。`--comparison` は保存済みの比較を読み込みます。

## 結果の取り込み

名前付きの非GUIコマンドは、処理結果をUTF-8の1行JSONで標準出力に書きます。共通フィールドは `schema`（`vba2src.cli.v1`）、`command`、`exit_code` です。引数の解析や処理の準備段階で失敗した場合は、標準エラーとプロセスの終了コードを確認します。

Windowsの配布EXEで終了を待ち、JSONを取得するには、標準出力をリダイレクトして起動します。

```powershell
$argsForVba2src = 'inspect "C:\Work\集計.xlsm"'
$p = Start-Process '.\VBA2SRC.exe' -ArgumentList $argsForVba2src -Wait -PassThru -RedirectStandardOutput '.\inspection.json' -RedirectStandardError '.\inspection.err'
if ($p.ExitCode -in 0, 3) {
    $result = Get-Content '.\inspection.json' -Encoding utf8 -Raw | ConvertFrom-Json
    $result.fields | Where-Object kind -eq '参照設定'
}
```

| 終了コード | 意味 |
| ---: | --- |
| `0` | 正常終了。VBAなし・一致なしも含む |
| `1` | 実行に失敗 |
| `2` | CLIの構文・引数の解析に失敗 |
| `3` | 一部成功。取得済みの結果と各ファイルの状態を確認 |
| `130` | 抽出を中止 |

TSVはUTF-8（BOMなし）、LF区切りでヘッダーを付けます。セル内のバックスラッシュ、タブ、CR、LFは順に `\\`、`\t`、`\r`、`\n` で表します。分割後、一方向に走査してエスケープを戻せば、文字列中のリテラルな `\n` と実際の改行を区別できます。`inspect` の値はすべて文字列です。元の階層と型が必要な場合は、`extract` の出力JSONを使います。

## Excelから呼び出す

1. [VBA2SRCサンプル.xlsm](../examples/VBA2SRCサンプル.xlsm) をWindows版Excelで開きます。
2. 「設定」の `B2` に、この版の `VBA2SRC.exe` のフルパスを入力します。同じフォルダにEXEを置いた場合は空欄で使えます。
3. 用途別シートで入力して、青い実行ボタンを押します。

| シート | 入力するセル | 出力 |
| --- | --- | --- |
| 単体抽出 | `A2` ファイル、`A3` 出力先フォルダ | VBA抽出結果 |
| 一括抽出 | `A2` から下にファイル、`B2` 出力先フォルダ | 複数ファイルの抽出結果 |
| 抽出情報 | `A2` ファイル | `A8:B` に項目キーと値。VBAの `LastInspection` にも保持 |
| 比較HTML | `A2` から下にファイル、`B2` 出力先フォルダ、`B4` モード | 日時付きHTML |
| 比較画面 | `A2` から下にファイル、`B2` モード | 比較結果を表示したVBA2SRC |
| 検索 | `A2` から下に対象、`B2` 出力先フォルダ、`B4` 検索語 | `B8:E` に一致箇所 |
| 保存比較をHTML化 | `A2` 比較結果フォルダ、`B2` HTMLの保存パス、`A4` / `B4` 基準と対象の番号 | 指定ペアのHTML |

[VBAソース](../examples/VBA2SRC_Sample.bas) はブック内の標準モジュール `VBA2SRC_Sample` と同じ内容です。TSVから辞書を作る場合は `ReadInspectionFields(tsvPath)` を使います。「抽出情報」の実行後は `LastInspection.Exists("SHA256.txt / SHA-256")` でキーの存在を確認し、`LastInspection("SHA256.txt / SHA-256")` で値を取得できます。辞書はブックを閉じると破棄されます。

サンプルはWindows版ExcelのVBA7で、`Scripting.Dictionary` と `ADODB.Stream` を遅延バインディングで使います。比較画面の起動は非同期です。この操作で使う入力一覧は、EXEが起動後に読み込めるようWindowsの一時フォルダに残ります。それ以外の実行はEXEの完了を待ち、その場で結果と終了状態を表示します。
