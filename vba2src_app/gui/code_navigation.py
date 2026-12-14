"""コード欄のコピーと先頭移動を提供する。"""

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation
from PySide6.QtWidgets import QPlainTextEdit

from .icon_button import コピーボタン, 丸アイコンボタン
from .motion import 動きを開始, 画面の動き


class コード欄(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.コピー本文 = self.toPlainText
        self.コピーボタン = コピーボタン(
            "コード全体をコピー", lambda: self.コピー本文(), 白背景=True,
        )
        self.コピーボタン.setParent(self)
        self.先頭ボタン = コード先頭ボタン(self)
        self.viewport().installEventFilter(self)
        self.textChanged.connect(self.コピー位置を更新)
        self.コピー位置を更新()

    def eventFilter(self, 対象, イベント):
        if 対象 is self.viewport() and イベント.type() == QEvent.Type.Resize:
            self.コピー位置を更新()
        return super().eventFilter(対象, イベント)

    def コピー位置を更新(self):
        ボタン = self.コピーボタン
        ボタン.setEnabled(not self.document().isEmpty())
        if ボタン.parentWidget() is not self:
            return
        角 = self.viewport().geometry().topRight()
        ボタン.move(角 + QPoint(-ボタン.width() - 10, 10))
        ボタン.raise_()

    def 全文をコピー(self):
        return self.コピーボタン.コピーする()


class コード先頭ボタン(丸アイコンボタン):
    def __init__(self, コード):
        バー = コード.verticalScrollBar()
        super().__init__("arrow-up", "コードの先頭へ戻る", self.先頭へ戻る, 白背景=True)
        self.setParent(コード)
        self.コード = コード
        self.前位置 = バー.value()
        self.動き = QPropertyAnimation(self, b"pos", self)
        self.動き.setDuration(230)
        self.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.先頭移動 = QPropertyAnimation(バー, b"value", self, duration=410)
        self.先頭移動.setEasingCurve(QEasingCurve.Type.InOutCubic)
        バー.sliderPressed.connect(self.先頭移動.stop)
        コード.textChanged.connect(self.先頭移動.stop)
        コード.viewport().installEventFilter(self)
        バー.valueChanged.connect(self.スクロール)
        self.位置を更新()

    def eventFilter(self, 対象, イベント):
        if イベント.type() == QEvent.Type.Resize:
            self.位置を更新()
        elif イベント.type() == QEvent.Type.Wheel:
            self.先頭移動.stop()
        return super().eventFilter(対象, イベント)

    def 先頭へ戻る(self):
        バー = self.コード.verticalScrollBar()
        self.先頭移動.stop()
        self.先頭移動.setStartValue(バー.value())
        self.先頭移動.setEndValue(バー.minimum())
        動きを開始(self.先頭移動)

    def 基準位置(self):
        範囲 = self.コード.viewport().geometry()
        return 範囲.bottomRight() - QPoint(self.width() + 10, self.height() + 10)

    def 位置を更新(self):
        self.動き.stop()
        self.move(self.基準位置())
        self.setVisible(self.コード.verticalScrollBar().value() > self.コード.verticalScrollBar().minimum())

    def スクロール(self, 位置):
        差 = 位置 - self.前位置
        self.前位置 = 位置
        self.位置を更新()
        if (not 差 or not self.isVisible() or not 画面の動き().有効
                or self.先頭移動.state() == QPropertyAnimation.State.Running):
            return
        # 行送りにもページ送りにも同じ上限を設け、小さな揺れに留める。
        基準 = self.基準位置()
        self.raise_()
        self.動き.setStartValue(基準 + QPoint(0, max(-4, min(4, 差))))
        self.動き.setEndValue(基準)
        動きを開始(self.動き)
