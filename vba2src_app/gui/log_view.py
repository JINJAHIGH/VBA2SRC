"""処理のログは実行中だけメモリに保持し、明示的な操作で書き出す。"""

import logging
from collections import deque
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from threading import get_ident

from PySide6.QtCore import QObject, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QDialog, QFileDialog, QPlainTextEdit, QVBoxLayout, QWidget

from .animated_widgets import チェックボックス
from .widgets import ボタン, ラベル, 横並び

ログ分類 = ("アプリ", "抽出", "比較", "検索", "Git", "設定")
保持件数 = 1000


class 実行ログ(QObject):
    追加 = Signal(object, object)
    消去 = Signal()
    受信 = Signal(object)

    def __init__(自身, 親):
        super().__init__(親)
        自身.記録 = deque(maxlen=保持件数)
        自身.受信.connect(自身.追記)

    def 書く(自身, 分類, メッセージ, 水準="INFO"):
        時刻 = datetime.now().strftime("%H:%M:%S")
        本文 = " ".join(str(メッセージ).splitlines())[:4000]
        if 本文:
            自身.受信.emit((分類, 水準, f"{時刻}  {水準:<7}  [{分類}]  {本文}"))

    def 追記(自身, 行):
        期限切れ = 自身.記録[0] if len(自身.記録) == 保持件数 else None
        自身.記録.append(行)
        自身.追加.emit(行, 期限切れ)

    def クリア(自身):
        自身.記録.clear()
        自身.消去.emit()

    @contextmanager
    def 収集(自身, 分類):
        ログ = logging.getLogger("vba2src")
        スレッド = get_ident()
        書く = 自身.書く

        class ハンドラー(logging.Handler):
            def emit(内部, 記録):
                if 記録.thread == スレッド:
                    水準 = "ERROR" if "exception=" in 記録.getMessage() else 記録.levelname
                    書く(分類, 記録.getMessage(), 水準)

        通知 = ハンドラー()
        ログ.addHandler(通知)
        try:
            yield
        finally:
            ログ.removeHandler(通知)


class ログ画面(QWidget):
    def __init__(自身, ログ, *, 別窓を開く=None):
        super().__init__()
        自身.ログ = ログ
        配置 = QVBoxLayout(自身)
        自身.すべて = チェックボックス("すべて")
        自身.すべて.setChecked(True)
        自身.分類 = {名前: チェックボックス(名前) for 名前 in ログ分類}
        横並び(配置, 自身.すべて, *自身.分類.values(), None)
        for チェック in 自身.分類.values():
            チェック.setChecked(True)
            チェック.toggled.connect(自身.全件を更新)
        自身.すべて.toggled.connect(自身.全件を切り替える)
        自身.本文 = QPlainTextEdit()
        自身.本文.setObjectName("runtimeLog")
        自身.本文.setAccessibleName("実行ログ")
        自身.本文.setReadOnly(True)
        自身.本文.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        自身.本文.setMaximumBlockCount(保持件数)
        配置.addWidget(自身.本文, 1)
        自身.案内 = ラベル("", "muted")
        操作 = 横並び(配置, 自身.案内, None,
                   ボタン("TXTに書き出す…", 自身.書き出す), ボタン("ログをクリア", ログ.クリア))
        if 別窓を開く is not None:
            操作.addWidget(ボタン("別ウィンドウで表示", 別窓を開く))
        ログ.追加.connect(自身.追加)
        ログ.消去.connect(自身.再表示)
        自身.再表示()

    def 全件を切り替える(自身, 選択):
        for チェック in 自身.分類.values():
            with QSignalBlocker(チェック):
                チェック.setChecked(選択)
        自身.再表示()

    def 全件を更新(自身, *_):
        with QSignalBlocker(自身.すべて):
            自身.すべて.setChecked(all(欄.isChecked() for 欄 in 自身.分類.values()))
        自身.再表示()

    def 表示する(自身, 行):
        return 自身.分類[行[0]].isChecked()

    def 再表示(自身):
        自身.本文.clear()
        for 行 in 自身.ログ.記録:
            if 自身.表示する(行):
                自身.行を追加(行)
        自身.本文.verticalScrollBar().setValue(自身.本文.verticalScrollBar().maximum())

    def 追加(自身, 行, 期限切れ):
        バー = 自身.本文.verticalScrollBar()
        追従 = バー.value() == バー.maximum()
        if 期限切れ and 自身.表示する(期限切れ):
            カーソル = QTextCursor(自身.本文.document())
            if not カーソル.movePosition(QTextCursor.MoveOperation.NextBlock, QTextCursor.MoveMode.KeepAnchor):
                カーソル.select(QTextCursor.SelectionType.Document)
            カーソル.removeSelectedText()
        if 自身.表示する(行):
            自身.行を追加(行)
        if 追従:
            バー.setValue(バー.maximum())

    def 行を追加(自身, 行):
        カーソル = QTextCursor(自身.本文.document())
        カーソル.movePosition(QTextCursor.MoveOperation.End)
        if not 自身.本文.document().isEmpty():
            カーソル.insertBlock()
        書式 = QTextCharFormat()
        色 = {"ERROR": "#ff797e", "CRITICAL": "#ff797e", "WARNING": "#ffd27b", "DEBUG": "#9caec3"}
        書式.setForeground(QColor(色.get(行[1], "#d6e3ec")))
        カーソル.insertText(行[2], 書式)

    def 書き出す(自身):
        パス, _ = QFileDialog.getSaveFileName(自身, "実行ログを書き出す", "VBA2SRC-log.txt", "テキスト (*.txt)")
        if not パス:
            return
        try:
            出力先 = Path(パス)
            if not 出力先.suffix:
                出力先 = 出力先.with_suffix(".txt")
            出力先.write_text(自身.本文.toPlainText() + "\n", encoding="utf-8", newline="\n")
            自身.案内.setText("ログを書き出しました。")
        except OSError:
            自身.案内.setText("ログを書き出せませんでした。")


def ログの別窓(親, ログ):
    窓 = QDialog(親, Qt.WindowType.Window)
    窓.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    窓.setWindowTitle("VBA2SRC | 実行ログ")
    窓.resize(690, 340)
    QVBoxLayout(窓).addWidget(ログ画面(ログ))
    窓.show()
    return 窓
