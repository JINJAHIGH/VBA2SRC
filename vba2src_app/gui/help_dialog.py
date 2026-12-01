"""画面操作とコピーできるCLI例を表示する。"""

from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QTabWidget, QVBoxLayout

from .widgets import パネル, ボタン, ラベル, 横並び


class 使い方画面(QDialog):
    def __init__(自身, 親):
        super().__init__(親)
        自身.setWindowTitle("VBA2SRC | 使い方")
        自身.resize(620, 375)
        配置 = QVBoxLayout(自身)
        タブ = QTabWidget()
        配置.addWidget(タブ, 1)
        操作, 手順 = パネル(余白=18)
        タブ.addTab(操作, "画面で操作する")
        for 名前, 説明 in (
            ("VBAを抽出", "Officeファイルをドロップするか「参照」で選択します。出力先が空欄なら対象と同じフォルダです。"),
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
        for 例 in (
            r'.\VBA2SRC.exe "C:\Work\売上.xlsm" -o "C:\Work\結果" --no-ui',
            r".\VBA2SRC.exe --help",
        ):
            欄 = QLineEdit(例)
            欄.setReadOnly(True)
            横並び(例欄, 欄, ボタン("コピー", lambda _, 値=例: QApplication.clipboard().setText(値)))
        本文 = ラベル("OfficeファイルをEXEのアイコンにドロップすると、ファイルの隣に結果を作成します。")
        本文.setWordWrap(True)
        例欄.addWidget(本文)
        例欄.addStretch()
        横並び(配置, None, ボタン("閉じる", 自身.accept, 強調=True))
