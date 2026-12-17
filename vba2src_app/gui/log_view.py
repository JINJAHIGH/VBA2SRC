"""処理のログは実行中だけメモリに保持し、明示的な操作で書き出す。"""

import logging
import re
import subprocess
import traceback
from collections import deque
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from threading import get_ident

from PySide6.QtCore import QObject, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QDialog, QFileDialog, QPlainTextEdit, QVBoxLayout, QWidget

from .animated_widgets import チェックボックス
from .path_click import PathClick
from .widgets import ボタン, ラベル, 横並び

ログ分類 = ("アプリ", "抽出", "比較", "検索", "Git", "SQL", "設定")
保持件数 = 1000


class 実行ログ(QObject):
    追加 = Signal(object, object)
    消去 = Signal()
    受信 = Signal(object)

    def __init__(self, 親):
        super().__init__(親)
        # 比較だけを使う場合も、抽出用の run.py の読み込み順に依存しない。
        logger = logging.getLogger("vba2src")
        logger.setLevel(logging.DEBUG)
        logger.propagate = False
        if not logger.handlers:
            logger.addHandler(logging.NullHandler())
        self.記録 = deque(maxlen=保持件数)
        self.受信.connect(self.追記)

    def 書く(self, 分類, メッセージ, 水準="INFO"):
        時刻 = datetime.now().strftime("%H:%M:%S")
        for line in str(メッセージ).splitlines():
            line = re.sub(r"(?i)((?:password|token|パスワード|authorization)\s*[:=]\s*).*", r"\1***", line)
            self.受信.emit((分類, 水準, f"{時刻}  {水準:<7}  [{分類}]  {line}"))

    def 例外(self, 分類, error):
        self.書く(分類, "".join(traceback.format_exception(error)), "ERROR")
        cause = error
        seen = set()
        while cause is not None and id(cause) not in seen:
            seen.add(id(cause))
            if isinstance(cause, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
                for name in ("stdout", "stderr"):
                    output = getattr(cause, name, None)
                    if output:
                        if isinstance(output, bytes):
                            output = output.decode("utf-8", "replace")
                        self.書く(分類, f"{name}\n{output}", "ERROR")
            cause = cause.__cause__

    def 追記(self, 行):
        期限切れ = self.記録[0] if len(self.記録) == 保持件数 else None
        self.記録.append(行)
        self.追加.emit(行, 期限切れ)

    def クリア(self):
        self.記録.clear()
        self.消去.emit()

    @contextmanager
    def 収集(self, 分類):
        ログ = logging.getLogger("vba2src")
        スレッド = get_ident()
        書く = self.書く

        class ハンドラー(logging.Handler):
            def emit(内部, 記録):
                if 記録.thread == スレッド:
                    if error := getattr(記録, "failure", None):
                        書く(分類, 記録.getMessage().splitlines()[0], "ERROR")
                        self.例外(分類, error)
                    else:
                        書く(分類, 内部.format(記録), 記録.levelname)

        通知 = ハンドラー()
        ログ.addHandler(通知)
        try:
            yield
        finally:
            ログ.removeHandler(通知)


class ログ画面(QWidget):
    def __init__(self, ログ, *, 別窓を開く=None):
        super().__init__()
        self.ログ = ログ
        配置 = QVBoxLayout(self)
        self.すべて = チェックボックス("すべて")
        self.すべて.setChecked(True)
        self.分類 = {名前: チェックボックス(名前) for 名前 in ログ分類}
        横並び(配置, self.すべて, *self.分類.values(), None)
        for チェック in self.分類.values():
            チェック.setChecked(True)
            チェック.toggled.connect(self.全件を更新)
        self.すべて.toggled.connect(self.全件を切り替える)
        self.本文 = QPlainTextEdit()
        self.path_click = PathClick(self.本文)
        self.本文.setToolTip("Ctrl+クリックでパスのフォルダを開きます")
        self.本文.setObjectName("runtimeLog")
        self.本文.setAccessibleName("実行ログ")
        self.本文.setReadOnly(True)
        self.本文.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.本文.setMaximumBlockCount(保持件数)
        配置.addWidget(self.本文, 1)
        self.案内 = ラベル("", "muted")
        操作 = 横並び(配置, self.案内, None,
                   ボタン("TXTに書き出す…", self.書き出す), ボタン("ログをクリア", ログ.クリア))
        if 別窓を開く is not None:
            操作.addWidget(ボタン("別ウィンドウで表示", 別窓を開く))
        ログ.追加.connect(self.追加)
        ログ.消去.connect(self.再表示)
        self.再表示()

    def 全件を切り替える(self, 選択):
        for チェック in self.分類.values():
            with QSignalBlocker(チェック):
                チェック.setChecked(選択)
        self.再表示()

    def 全件を更新(self, *_):
        with QSignalBlocker(self.すべて):
            self.すべて.setChecked(all(欄.isChecked() for 欄 in self.分類.values()))
        self.再表示()

    def 表示する(self, 行):
        return self.分類[行[0]].isChecked()

    def 再表示(self):
        self.本文.clear()
        for 行 in self.ログ.記録:
            if self.表示する(行):
                self.行を追加(行)
        self.本文.verticalScrollBar().setValue(self.本文.verticalScrollBar().maximum())

    def 追加(self, 行, 期限切れ):
        バー = self.本文.verticalScrollBar()
        追従 = バー.value() == バー.maximum()
        if 期限切れ and self.表示する(期限切れ):
            カーソル = QTextCursor(self.本文.document())
            if not カーソル.movePosition(QTextCursor.MoveOperation.NextBlock, QTextCursor.MoveMode.KeepAnchor):
                カーソル.select(QTextCursor.SelectionType.Document)
            カーソル.removeSelectedText()
        if self.表示する(行):
            self.行を追加(行)
        if 追従:
            バー.setValue(バー.maximum())

    def 行を追加(self, 行):
        カーソル = QTextCursor(self.本文.document())
        カーソル.movePosition(QTextCursor.MoveOperation.End)
        if not self.本文.document().isEmpty():
            カーソル.insertBlock()
        書式 = QTextCharFormat()
        色 = {"ERROR": "#ff797e", "CRITICAL": "#ff797e", "WARNING": "#ffd27b", "DEBUG": "#9caec3"}
        書式.setForeground(QColor(色.get(行[1], "#d6e3ec")))
        カーソル.insertText(行[2], 書式)

    def 書き出す(self):
        from ..paths import 出力ファイル名

        設定 = self.ログ.parent().設定
        名前 = 出力ファイル名("実行ログ", 設定.実行ログ名, ".txt")
        パス, _ = QFileDialog.getSaveFileName(self, "実行ログを書き出す", str(Path(設定.保存先) / 名前), "テキスト (*.txt)")
        if not パス:
            return
        try:
            出力先 = Path(パス)
            if not 出力先.suffix:
                出力先 = 出力先.with_suffix(".txt")
            出力先.write_text(self.本文.toPlainText() + "\n", encoding="utf-8", newline="\n")
            self.案内.setText("ログを書き出しました。")
        except OSError:
            self.案内.setText("ログを書き出せませんでした。")


def ログの別窓(親, ログ):
    窓 = QDialog(親, Qt.WindowType.Window)
    窓.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    窓.setWindowTitle("VBA2SRC | 実行ログ")
    窓.resize(690, 340)
    QVBoxLayout(窓).addWidget(ログ画面(ログ))
    窓.show()
    return 窓
