"""画面操作とコピーできるCLI例を表示する。"""

from PySide6.QtWidgets import QDialog, QLineEdit, QVBoxLayout

from .animated_widgets import タブウィジェット
from .icon_button import コピーボタン
from .widgets import パネル, ボタン, ラベル, 横並び


class 使い方画面(QDialog):
    def __init__(自身, 親):
        super().__init__(親)
        自身.setWindowTitle("VBA2SRC | 使い方・CLI")
        自身.resize(760, 460)
        配置 = QVBoxLayout(自身)
        タブ = タブウィジェット()
        配置.addWidget(タブ, 1)
        操作, 手順 = パネル(余白=18)
        タブ.addTab(操作, "画面で操作する")
        for 名前, 説明 in (
            ("Officeファイル抽出", "Officeファイルをドロップするか「参照」で選択します。保存する場合は「ファイル出力」をオンにします。出力先が空欄なら対象ファイルと同じフォルダです。"),
            ("結果を開く", "抽出後は結果が自動で開きます。以前の結果は「読み込み」でフォルダを選びます。"),
            ("比較する", "差分の行番号や選択範囲にコメントを付けられます。右端のミニマップをクリックすると移動します。"),
        ):
            手順.addWidget(ラベル(名前, "section"))
            本文 = ラベル(説明)
            本文.setWordWrap(True)
            手順.addWidget(本文)
        手順.addStretch()
        CLI, 例欄 = パネル(余白=18)
        タブ.addTab(CLI, "コマンドライン")
        for 説明, 例 in (
            ("抽出", r'.\VBA2SRC.exe extract "C:\Work\売上.xlsm" -o "C:\Work\結果"'),
            ("抽出情報を取得", r'.\VBA2SRC.exe inspect "C:\Work\売上.xlsm" --tsv "C:\Work\情報.tsv"'),
            ("比較してHTMLに保存", r'.\VBA2SRC.exe compare "旧.xlsm" "新.xlsm" --html "比較.html"'),
            ("複数ファイルを検索", r'.\VBA2SRC.exe search "旧.xlsm" "新.xlsm" --query "集計" -o "結果"'),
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
        横並び(配置, None, ボタン("閉じる", 自身.accept, 強調=True))
