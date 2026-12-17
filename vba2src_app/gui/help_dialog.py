"""画面操作とコピーできるCLI例を表示する。"""

from pathlib import Path

from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QDialog, QLineEdit, QTextBrowser, QVBoxLayout

from .animated_widgets import タブウィジェット
from .icon_button import コピーボタン
from .widgets import パネル, ボタン, ラベル, 横並び

ガイド = """
<h1>VBA2SRC 利用ガイド</h1>
<p><a href="#extract">Office ファイルを抽出する</a>　／　
<a href="#results">抽出結果を見る</a>　／　<a href="#compare">ファイルを比較する</a></p>
<h2><a name="extract"></a>Office ファイルを抽出する</h2>
<ol>
<li>サイドバーの <b>ファイル抽出</b> を開きます。</li>
<li>Officeファイルかフォルダをドロップまたは参照で指定します。</li>
<li><b>抽出を実行</b> を押します。サブフォルダの有無と件数に応じて確認が表示されます。</li>
</ol>
<p><img src="extract.png" width="690" alt="抽出設定、対象の指定と保存結果の読み込み"></p>
<table cellspacing="0" cellpadding="8" width="100%">
<tr><th>設定</th><th>使い分け</th></tr>
<tr><td>全ファイル出力</td><td>結果タブから全件をフォルダに保存します。HTML出力では全件を1つのHTMLに保存できます。</td></tr>
<tr><td>Excelシートの内容を取得する</td><td>設定の「出力」で切り替えます。コードと合わせてシートの内容も確認できます。</td></tr>
</table>
<p><a href="#top">目次へ</a></p>
<h2><a name="results"></a>抽出結果を見る</h2>
<p>抽出・比較の結果表は、列見出しの右クリックで並べ替えやフィルターを選べます。CtrlやShiftで複数のセル・列を選択し、Ctrl+Cで選択した値だけをExcelに貼り付けられる形式でコピーします。抽出した数式は保存済みの計算結果がある場合にその値を使い、ない場合は式を文字列にします。</p>
<p>抽出が終わると <b>結果</b> タブに切り替わります。ファイルやプロジェクトが複数ある場合は上部で切り替えます。</p>
<p><img src="results.png" width="690" alt="抽出結果の概要と、左側に並ぶVBAソースや参照設定"></p>
<table cellspacing="0" cellpadding="8" width="100%">
<tr><th>項目</th><th>確認できること</th></tr>
<tr><td>概要</td><td>取得状態、ファイル形式、モジュール数など。</td></tr>
<tr><td>VBAソース</td><td>モジュールの内容。右上のコピーボタンでコード全体をコピーできます。</td></tr>
<tr><td>Excelシート</td><td>値、数式、結合、入力規則、条件付き書式、保護、名前定義のタブで表示内容を切り替えます。</td></tr>
<tr><td>抽出データ</td><td>抽出したファイルごとに内容を確認できます。</td></tr>
<tr><td>読み込み</td><td>抽出設定の下部で抽出HTMLや結果フォルダを指定すると、結果を再表示できます。</td></tr>
</table>
<p><a href="#top">目次へ</a></p>
<h2><a name="compare"></a>ファイルを比較する</h2>
<ol>
<li>サイドバーの <b>比較</b> を開き、ファイルまたはフォルダのフルパスを1行に1件ずつ入力します。</li>
<li>「ファイル・フォルダ比較」で比較モードを選んで実行します。同じタブに結果が表示され、基準と比較対象を選べます。</li>
<li>左の一覧で項目を選び、コードや設定の差分を確認します。</li>
</ol>
<p>抽出・比較・検索・SQLの入力欄では Ctrl+Enter で該当する処理を実行できます。結果のパス欄では読み込みを実行します。</p>
<p>「テキスト比較」の「ファイル出力」は表示中の言語に合わせた拡張子で変更前と変更後の全文を保存します。</p>
<p>「SQLオブジェクト比較」では接続先か環境を左右で変えてください。ExcelのDB、スキーマ、オブジェクト名を3列まとめて貼り付けられます。SQLの「履歴」は定義取得が対象です。</p>
<p>「ファイル・フォルダ比較」の「保存した結果を読み込む」で比較とコメントを復元できます。コードを選択して Ctrl+Space でコメントを追加し、入力後に Ctrl+Enter で送信できます。編集後は比較結果の「HTML出力」で保存してください。</p>
<p><img src="compare.png" width="690" alt="比較条件と保存した結果の読み込み"></p>
<table cellspacing="0" cellpadding="8" width="100%">
<tr><th>操作</th><th>用途</th></tr>
<tr><td>差分のみ表示</td><td>変更のない行を隠し、追加・削除を追いやすくします。</td></tr>
<tr><td>分割表示</td><td>差分欄の左端のボタンで、変更前と変更後を左右に並べます。</td></tr>
<tr><td>ミニマップ・次の差分</td><td>右端のミニマップで位置を選ぶか、下向き矢印で次の変更箇所へ移動します。</td></tr>
<tr><td>コメント</td><td>行番号を押すか、文字を選択して右クリックすると差分にコメントを付けられます。</td></tr>
<tr><td>全ファイル出力</td><td>比較結果をフォルダに保存します。各出力ボタンにフォルダをドロップすると直接出力できます。</td></tr>
<tr><td>HTML出力</td><td>差分をブラウザーで読めるレポートとして保存します。</td></tr>
</table>
<p><a href="#top">目次へ</a></p>
"""


class 使い方画面(QDialog):
    def __init__(self, 親):
        super().__init__(親)
        self.setWindowTitle("VBA2SRC | 使い方・CLI")
        self.resize(820, 650)
        配置 = QVBoxLayout(self)
        タブ = タブウィジェット()
        配置.addWidget(タブ, 1)
        本文欄 = QTextBrowser()
        本文欄.setSearchPaths([str(Path(__file__).absolute().parents[1] / "assets/help")])
        配色 = 本文欄.palette()
        見出し背景 = 配色.color(QPalette.ColorRole.Highlight).name()
        枠 = 配色.color(QPalette.ColorRole.Mid).name()
        本文欄.document().setDefaultStyleSheet(
            f"th {{ background-color: {見出し背景}; }} td, th {{ border: 1px solid {枠}; }}"
        )
        本文欄.document().setDocumentMargin(22)
        本文欄.setHtml('<a name="top"></a>' + ガイド)
        タブ.addTab(本文欄, "使い方")
        CLI, 例欄 = パネル(余白=18)
        タブ.addTab(CLI, "コマンドライン")
        for 説明, 例 in (
            ("抽出", r'.\VBA2SRC.exe extract "C:\Work\売上.xlsm" -o "C:\Work\結果"'),
            ("抽出情報を取得", r'.\VBA2SRC.exe inspect "C:\Work\売上.xlsm" --tsv "C:\Work\情報.tsv"'),
            ("比較してHTMLに保存", r'.\VBA2SRC.exe compare "旧.xlsm" "新.xlsm" --html "比較.html"'),
            ("比較ページを起動", r'.\VBA2SRC.exe gui --page compare "旧.xlsm" "新.xlsm"'),
        ):
            例欄.addWidget(ラベル(説明, "section"))
            欄 = QLineEdit(例)
            欄.setReadOnly(True)
            横並び(例欄, 欄, コピーボタン("コマンドをコピー", 欄.text))
        本文 = ラベル("引数の一覧は VBA2SRC.exe --help、各コマンドの引数は VBA2SRC.exe compare --help のように確認できます。")
        本文.setWordWrap(True)
        例欄.addWidget(本文)
        例欄.addStretch()
        横並び(配置, None, ボタン("閉じる", self.accept, 強調=True))
