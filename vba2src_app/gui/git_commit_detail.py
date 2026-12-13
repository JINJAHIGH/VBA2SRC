"""履歴のコミットを固定した、選択・コピー可能な詳細画面。"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QFormLayout, QLineEdit, QPlainTextEdit, QVBoxLayout

from ..git_preview import 変更の表示名, 状態名
from .widgets import ボタン, ラベル, 横並び


class コピー欄(QLineEdit):
    def __init__(self, 内容):
        super().__init__(内容)
        self.setReadOnly(True)
        self.setToolTip("ダブルクリックで全体をコピー")

    def mouseDoubleClickEvent(self, イベント):
        if イベント.button() == Qt.MouseButton.LeftButton:
            self.selectAll()
            QApplication.clipboard().setText(self.text())
            イベント.accept()
        else:
            super().mouseDoubleClickEvent(イベント)


class 複数行コピー欄(QPlainTextEdit):
    def __init__(self, 内容):
        super().__init__(内容)
        self.setReadOnly(True)
        self.setToolTip("ダブルクリックで全体をコピー")

    def mouseDoubleClickEvent(self, イベント):
        if イベント.button() == Qt.MouseButton.LeftButton:
            self.selectAll()
            QApplication.clipboard().setText(self.toPlainText())
            イベント.accept()
        else:
            super().mouseDoubleClickEvent(イベント)


class コミット詳細画面(QDialog):
    def __init__(self, 親, リポジトリ, コミット, 待機, 実行):
        super().__init__(親, Qt.WindowType.Window | Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowCloseButtonHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(f"コミット {コミット.ID[:8]} | VBA2SRC")
        self.resize(690, 580)
        self.配置 = QVBoxLayout(self)
        self.配置.addWidget(ラベル(リポジトリ.パス.name, "section"))
        self.案内 = ラベル("コミットの詳細を読み込んでいます…", "muted")
        self.案内.setWordWrap(True)
        self.配置.addWidget(self.案内)
        self.待機 = 待機
        self.実行 = 実行
        self.タイマー = QTimer(self, interval=40)
        self.タイマー.timeout.connect(self.読み込みを確認)
        self.finished.connect(lambda *_: 待機.cancel())
        self.タイマー.start()

    def 読み込みを確認(self):
        if not self.待機.done():
            return
        self.タイマー.stop()
        try:
            値, 変更 = self.待機.result()
        except (OSError, RuntimeError, ValueError) as 例外:
            self.案内.setText(str(例外))
            return
        self.案内.hide()
        設定 = QFormLayout()
        self.配置.addLayout(設定)
        for 項目, 内容 in 値.items():
            if 項目 == "説明":
                continue
            欄 = コピー欄(内容)
            欄.setAccessibleName(項目)
            設定.addRow(項目, 欄)
        self.配置.addWidget(ラベル("説明", "section"))
        説明 = 複数行コピー欄(値["説明"])
        説明.setAccessibleName("説明")
        self.配置.addWidget(説明, 2)
        self.配置.addWidget(ラベル(f"変更ファイル {len(変更)} 件", "section"))
        ファイル = 複数行コピー欄("\n".join(f"{状態名.get(行.種別, 行.種別)}  {変更の表示名(行)}" for 行 in 変更))
        ファイル.setAccessibleName("変更ファイル")
        self.配置.addWidget(ファイル, 1)
        self.配置.addWidget(self.案内)
        操作 = ("HEADと比較", "タグを作成…", "Revert…", "Cherry-pick…", "Reset…")
        横並び(self.配置, *(ボタン(名前, lambda _, 名前=名前: self.対象に実行(名前)) for 名前 in 操作))

    def 対象に実行(self, 名前):
        案内 = self.実行(名前)
        self.案内.setText(案内 or "")
        self.案内.setVisible(bool(案内))
