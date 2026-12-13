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
<li>対象をドロップ枠へドラッグするか、<b>参照</b> で選びます。</li>
<li>画面で確認するときは <b>抽出して表示</b> を押します。保存する場合は <b>ファイル出力</b> をオンにして実行します。</li>
</ol>
<p><img src="extract.png" width="690" alt="抽出設定、ファイルのドロップ枠、ファイル出力"></p>
<table cellspacing="0" cellpadding="8" width="100%">
<tr><th>設定</th><th>使い分け</th></tr>
<tr><td>ファイル出力</td><td>ソースや解析結果を保存します。出力先の指定が空欄なら元ファイルと同じフォルダに保存します。</td></tr>
<tr><td>Excelシートの内容を取得する</td><td>設定の「出力」で切り替えます。コードと合わせてシートの内容も確認できます。</td></tr>
</table>
<p><a href="#top">目次へ</a></p>
<h2><a name="results"></a>抽出結果を見る</h2>
<p>抽出が終わると <b>結果</b> タブに切り替わります。複数のプロジェクトがある場合は上部の欄で対象を選びます。</p>
<p><img src="results.png" width="690" alt="抽出結果の概要と、左側に並ぶVBAソースや参照設定"></p>
<table cellspacing="0" cellpadding="8" width="100%">
<tr><th>項目</th><th>確認できること</th></tr>
<tr><td>概要</td><td>取得状態、ファイル形式、モジュール数など。</td></tr>
<tr><td>VBAソース</td><td>モジュールの内容。右上のコピーボタンでコード全体をコピーできます。</td></tr>
<tr><td>読み込み</td><td>過去に保存した抽出結果のフォルダを指定すると、結果を再表示できます。</td></tr>
</table>
<p><a href="#top">目次へ</a></p>
<h2><a name="compare"></a>ファイルを比較する</h2>
<ol>
<li>サイドバーの <b>比較</b> を開き、ファイルまたはフォルダのフルパスを1行に1件ずつ入力します。</li>
<li>比較モードを選んで実行します。<b>結果</b> タブで基準と比較対象を選べます。</li>
<li>左の一覧で項目を選び、コードや設定の差分を確認します。</li>
</ol>
<p>「読み込み」の「HTMLを開く」で比較とコメントを復元できます。コードを選択して Ctrl+Enter でコメントを追加し、入力後に Ctrl+Enter で送信できます。編集後は「結果」の「HTML出力」で保存してください。</p>
<p><img src="compare.png" width="690" alt="比較結果で追加行が緑、削除行が赤で表示されている画面"></p>
<table cellspacing="0" cellpadding="8" width="100%">
<tr><th>操作</th><th>用途</th></tr>
<tr><td>差分のみ表示</td><td>変更のない行を隠し、追加・削除を追いやすくします。</td></tr>
<tr><td>分割表示</td><td>差分欄の左端のボタンで、変更前と変更後を左右に並べます。</td></tr>
<tr><td>ミニマップ・次の差分</td><td>右端のミニマップで位置を選ぶか、下向き矢印で次の変更箇所へ移動します。</td></tr>
<tr><td>コメント</td><td>行番号を押すか、文字を選択して右クリックすると差分にコメントを付けられます。</td></tr>
<tr><td>ファイル出力</td><td>比較結果をフォルダに保存します。各出力ボタンにフォルダをドロップすると直接出力できます。</td></tr>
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
