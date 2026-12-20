"""VBA2SRCの既定値。UTF-8で保存し、EXEへの反映は再ビルドする。"""

# ── 1. VBAプロジェクト保護の候補 ───────────────────────────
# 設定順で照合する。Office文書全体の復号パスワードとは別の設定。
# 公開用のサンプル。実運用の候補は各利用者がアプリの設定で管理する。
VBA保護パスワード候補 = ("AAADEV", "AAAPAS", "BBBDEV")

# ── 2. Gitのコミット作成者 ─────────────────────────────────
# 作成者のメールは Windows のユーザー名 + @ + このドメイン。
Gitメールドメイン = "jinjadevelopment.net"

# ── 3. Gitの実行ファイル ──────────────────────────────────
# 空欄の場合はPATH上のGitを使う。固定する場合は r"C:\Git\cmd\git.exe" のように指定。
Git実行ファイル = ""

# リリースモードで使う絶対パス。UNC共有も指定できる。
リリース先フォルダ = ""
配布用フォルダ = ""

# GUIの既定の出力名。固定の文字列と {filename} {stem} {ext} {YYYYMMDD} {HHmmss} {user} を組み合わせられます。
出力フォルダ名 = "{filename}_{YYYYMMDD}_{HHmmss}"
比較フォルダ名 = "比較結果_{YYYYMMDD}_{HHmmss}"
抽出HTML名 = "{stem}_抽出_{YYYYMMDD}_{HHmmss}.html"
比較HTML名 = "比較データ_{YYYYMMDD}_{HHmmss}.html"
検索フォルダ名 = "検索作業_{YYYYMMDD}_{HHmmss}"
GitHTML名 = "比較データ_{YYYYMMDD}_{HHmmss}.html"
テキスト変更前名 = "変更前"
テキスト変更後名 = "変更後"
テキストHTML名 = "テキスト比較.html"
SQL定義フォルダ名 = "SQL定義_{YYYYMMDD}_{HHmmss}"
SQL定義HTML名 = "SQL定義_{YYYYMMDD}_{HHmmss}.html"
SQL比較フォルダ名 = "SQL比較_{YYYYMMDD}_{HHmmss}"
SQL比較HTML名 = "SQL比較_{YYYYMMDD}_{HHmmss}.html"
権限ログ名 = "権限設定_{YYYYMMDD}_{HHmmss}.md"
移行フォルダ名 = "{YYYYMMDD}_{HHmmss}"
移行Excel名 = "移行対象_{YYYYMMDD}.xlsx"
移行ひな形名 = "移行ひな形.xlsx"
実行ログ名 = "VBA2SRC-log.txt"
設定ファイル名 = "個人設定_{user}_{YYYYMMDD}_{HHmmss}.json"

# ── 4. SQL Server（サンプル。変更後は再ビルド） ───────────────
# 認証は Windows または SQL。SQL の場合は実行端末の環境変数
# VBA2SRC_SQL_<接続名>_USER / _PASSWORD を使う。秘密情報はここに書かない。
# 表示名を省略すると接続名と環境名を表示。本番は True のときのみ本番扱い。
# 実アドレスはGit管理外のAGENTS.mdに置く。ビルド時に接続名で対応付ける。
SQLサーバー = {
    "DEV": {"表示名": "DEV 開発", "色": "#234bff", "アドレス": "sql-dev.example.invalid", "認証": "Windows", "証明書を信頼": False},
    "PRD": {"表示名": "PRD 本番", "色": "#ff2438", "アドレス": "sql-prd.example.invalid", "本番": True, "認証": "Windows", "証明書を信頼": False},
}
SQL大容量行数 = 1000000
SQLスキーマ候補 = ["SampleDB.dbo", "SalesDB.sales", "ReportDB.dbo"]
SQL権限ロール候補 = ["SampleReader", "SampleEditor"]
