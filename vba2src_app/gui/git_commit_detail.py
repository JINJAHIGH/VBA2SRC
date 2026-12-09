"""履歴のコミットを固定した、選択・コピー可能な詳細画面。"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QFormLayout, QLineEdit, QPlainTextEdit, QVBoxLayout

from ..git_preview import 変更の表示名, 状態名
from .widgets import ボタン, ラベル, 横並び


class コピー欄(QLineEdit):
    def __init__(自身, 内容):
        super().__init__(内容)
        自身.setReadOnly(True)
        自身.setToolTip("ダブルクリックで全体をコピー")

    def mouseDoubleClickEvent(自身, イベント):
        if イベント.button() == Qt.MouseButton.LeftButton:
            自身.selectAll()
            QApplication.clipboard().setText(自身.text())
            イベント.accept()
        else:
            super().mouseDoubleClickEvent(イベント)


class 複数行コピー欄(QPlainTextEdit):
    def __init__(自身, 内容):
        super().__init__(内容)
        自身.setReadOnly(True)
        自身.setToolTip("ダブルクリックで全体をコピー")

    def mouseDoubleClickEvent(自身, イベント):
        if イベント.button() == Qt.MouseButton.LeftButton:
            自身.selectAll()
            QApplication.clipboard().setText(自身.toPlainText())
            イベント.accept()
        else:
            super().mouseDoubleClickEvent(イベント)


class コミット詳細画面(QDialog):
    def __init__(自身, 親, リポジトリ, コミット, 待機, 実行):
        super().__init__(親, Qt.WindowType.Window | Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowCloseButtonHint)
        自身.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        自身.setWindowTitle(f"コミット {コミット.ID[:8]} | VBA2SRC")
        自身.resize(690, 580)
        自身.配置 = QVBoxLayout(自身)
        自身.配置.addWidget(ラベル(リポジトリ.パス.name, "section"))
        自身.案内 = ラベル("コミットの詳細を読み込んでいます…", "muted")
        自身.案内.setWordWrap(True)
        自身.配置.addWidget(自身.案内)
        自身.待機 = 待機
        自身.実行 = 実行
        自身.タイマー = QTimer(自身, interval=40)
        自身.タイマー.timeout.connect(自身.読み込みを確認)
        自身.finished.connect(lambda *_: 待機.cancel())
        自身.タイマー.start()

    def 読み込みを確認(自身):
        if not 自身.待機.done():
            return
        自身.タイマー.stop()
        try:
            値, 変更 = 自身.待機.result()
        except (OSError, RuntimeError, ValueError) as 例外:
            自身.案内.setText(str(例外))
            return
        自身.案内.hide()
        設定 = QFormLayout()
        自身.配置.addLayout(設定)
        for 項目, 内容 in 値.items():
            if 項目 == "説明":
                continue
            欄 = コピー欄(内容)
            欄.setAccessibleName(項目)
            設定.addRow(項目, 欄)
        自身.配置.addWidget(ラベル("説明", "section"))
        説明 = 複数行コピー欄(値["説明"])
        説明.setAccessibleName("説明")
        自身.配置.addWidget(説明, 2)
        自身.配置.addWidget(ラベル(f"変更ファイル {len(変更)} 件", "section"))
        ファイル = 複数行コピー欄("\n".join(f"{状態名.get(行.種別, 行.種別)}  {変更の表示名(行)}" for 行 in 変更))
        ファイル.setAccessibleName("変更ファイル")
        自身.配置.addWidget(ファイル, 1)
        自身.配置.addWidget(自身.案内)
        操作 = ("HEADと比較", "タグを作成…", "Revert…", "Cherry-pick…", "Reset…")
        横並び(自身.配置, *(ボタン(名前, lambda _, 名前=名前: 自身.対象に実行(名前)) for 名前 in 操作))

    def 対象に実行(自身, 名前):
        案内 = 自身.実行(名前)
        自身.案内.setText(案内 or "")
        自身.案内.setVisible(bool(案内))
