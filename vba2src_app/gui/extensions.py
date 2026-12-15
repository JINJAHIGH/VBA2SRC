"""入力先のファイル名だけをバックグラウンドで確認する。"""

from pathlib import Path
from threading import Event, Thread

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QGridLayout, QWidget

from .widgets import ラベル

種類 = (
    ("Excel", ".xlsx .xlsm .xls .xla .xlsb .xltm .xlam .xltx", "#15834d", "#63df9a"),
    ("Word", ".docx .docm .dotx .dotm .doc .dot", "#2167cc", "#7abaff"),
    ("Access", ".accdb .mdb", "#ce2978", "#ff88bb"),
)


class 対応形式欄(QWidget):
    調査済み = Signal(object, object)

    def __init__(self, 入力):
        super().__init__()
        self.入力 = 入力
        self.中断 = Event()
        self.検出 = set()
        配置 = QGridLayout(self)
        配置.setContentsMargins(0, 0, 0, 0)
        配置.setColumnStretch(1, 1)
        self.一覧 = []
        for i, (名前, 拡張子, *_) in enumerate(種類):
            配置.addWidget(ラベル(名前, "muted"), i, 0)
            欄 = ラベル(拡張子, "muted")
            欄.setWordWrap(True)
            欄.setTextFormat(Qt.TextFormat.RichText)
            配置.addWidget(欄, i, 1)
            self.一覧.append(欄)
        self.待ち = QTimer(self, interval=180, singleShot=True)
        self.待ち.timeout.connect(self.調査)
        self.調査済み.connect(self.反映)
        入力.textChanged.connect(self.予約)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "一覧"):
            self.反映(self.中断, self.検出)

    def 予約(self):
        self.中断.set()
        self.中断 = Event()
        self.反映(self.中断, set())
        self.待ち.start()

    def 調査(self):
        from ..file_compare import フォルダ内のファイル

        対象 = self.入力.toPlainText().splitlines()
        中断 = self.中断

        def run():
            検出 = set()
            for 行 in 対象:
                if 中断.is_set():
                    return
                if not 行.strip().strip('"'):
                    continue
                パス = Path(行.strip().strip('"'))
                try:
                    if パス.is_file():
                        検出.add(パス.suffix.lower())
                    elif パス.is_dir():
                        for 子 in フォルダ内のファイル(パス):
                            if 中断.is_set():
                                return
                            検出.add(子.suffix.lower())
                except (OSError, ValueError):
                    continue
            if not 中断.is_set():
                try:
                    self.調査済み.emit(中断, 検出)
                except RuntimeError:
                    pass  # ウィンドウが閉じられた
        Thread(target=run, daemon=True).start()

    def 反映(self, 中断, 検出):
        if 中断 is not self.中断:
            return
        self.検出 = 検出
        dark = self.palette().base().color().lightness() < 128
        for 欄, (_, 拡張子, 明, 暗) in zip(self.一覧, 種類, strict=True):
            欄.setText("  ".join(f'<b style="color:{暗 if dark else 明}">{ext}</b>' if ext in 検出 else ext
                                for ext in 拡張子.split()))
