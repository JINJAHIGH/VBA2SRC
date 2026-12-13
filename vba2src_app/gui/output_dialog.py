"""比較結果の出力先と出力後の動作を選ぶ。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QPushButton, QVBoxLayout

from .animated_widgets import チェックボックス
from .widgets import パス入力値, パス欄, フォルダ入力, ボタン, ラベル, 出力オプションを配置, 横並び


class OutputButton(QPushButton):
    def __init__(self, title, export):
        super().__init__(title)
        self.export = export
        self.setAcceptDrops(True)
        self.setToolTip("クリックで出力先を選択。フォルダをドロップすると直接出力します。")
        self.clicked.connect(lambda: export(None))

    def dragEnterEvent(self, event):
        if フォルダ入力.ドロップ先(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dropEvent(self, event):
        if folder := フォルダ入力.ドロップ先(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.export(folder)


class OutputDialog(QDialog):
    def __init__(self, parent, html, initial, name, open_after, office):
        super().__init__(parent)
        self.setWindowTitle("HTML出力" if html else "ファイル出力")
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        self.folder = パス欄(layout, "出力先フォルダ", initial, 出力先=True)
        self.folder.setPlaceholderText("フォルダをドロップ、または参照から選択")
        preview = ラベル(("ファイル名の例　" if html else "フォルダ名の例　") + name, "muted")
        preview.setWordWrap(True)
        layout.addWidget(preview)
        self.modules = チェックボックス("モジュール別テキストファイル生成", self)
        self.logs = チェックボックス("詳細ログを保存する", self)
        if not html and office:
            出力オプションを配置(layout, self.modules, self.logs)
        else:
            self.modules.hide()
            self.logs.hide()
        self.open_after = チェックボックス("出力後、ファイルを開く" if html else "出力後、フォルダを開く", 青=True)
        self.open_after.setChecked(open_after)
        layout.addWidget(self.open_after)
        submit = ボタン("出力", self.accept, 強調=True)
        submit.setDefault(True)
        self.folder.textChanged.connect(lambda: submit.setEnabled(bool(パス入力値(self.folder))))
        submit.setEnabled(bool(パス入力値(self.folder)))
        横並び(layout, None, ボタン("キャンセル", self.reject), submit)
