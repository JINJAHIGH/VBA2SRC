"""コード欄のコピーと先頭移動を提供する。"""

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation
from PySide6.QtWidgets import QPlainTextEdit

from .icon_button import コピーボタン, 丸アイコンボタン
from .motion import 動きを開始, 画面の動き


class コード欄(QPlainTextEdit):
    def __init__(自身):
        super().__init__()
        自身.setReadOnly(True)
        自身.コピー本文 = 自身.toPlainText
        自身.コピーボタン = コピーボタン(
            "コード全体をコピー", lambda: 自身.コピー本文(), 白背景=True,
        )
        自身.コピーボタン.setParent(自身)
        自身.先頭ボタン = コード先頭ボタン(自身)
        自身.viewport().installEventFilter(自身)
        自身.textChanged.connect(自身.コピー位置を更新)
        自身.コピー位置を更新()

    def eventFilter(自身, 対象, イベント):
        if 対象 is 自身.viewport() and イベント.type() == QEvent.Type.Resize:
            自身.コピー位置を更新()
        return super().eventFilter(対象, イベント)

    def コピー位置を更新(自身):
        ボタン = 自身.コピーボタン
        角 = 自身.viewport().geometry().topRight()
        ボタン.move(角 + QPoint(-ボタン.width() - 10, 10))
        ボタン.setEnabled(not 自身.document().isEmpty())
        ボタン.raise_()

    def 全文をコピー(自身):
        return 自身.コピーボタン.コピーする()


class コード先頭ボタン(丸アイコンボタン):
    def __init__(自身, コード):
        バー = コード.verticalScrollBar()
        super().__init__("arrow-up", "コードの先頭へ戻る", 自身.先頭へ戻る, 白背景=True)
        自身.setParent(コード)
        自身.コード = コード
        自身.前位置 = バー.value()
        自身.動き = QPropertyAnimation(自身, b"pos", 自身)
        自身.動き.setDuration(230)
        自身.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        自身.先頭移動 = QPropertyAnimation(バー, b"value", 自身, duration=410)
        自身.先頭移動.setEasingCurve(QEasingCurve.Type.InOutCubic)
        バー.sliderPressed.connect(自身.先頭移動.stop)
        コード.textChanged.connect(自身.先頭移動.stop)
        コード.viewport().installEventFilter(自身)
        バー.valueChanged.connect(自身.スクロール)
        自身.位置を更新()

    def eventFilter(自身, 対象, イベント):
        if イベント.type() == QEvent.Type.Resize:
            自身.位置を更新()
        elif イベント.type() == QEvent.Type.Wheel:
            自身.先頭移動.stop()
        return super().eventFilter(対象, イベント)

    def 先頭へ戻る(自身):
        バー = 自身.コード.verticalScrollBar()
        自身.先頭移動.stop()
        自身.先頭移動.setStartValue(バー.value())
        自身.先頭移動.setEndValue(バー.minimum())
        動きを開始(自身.先頭移動)

    def 基準位置(自身):
        範囲 = 自身.コード.viewport().geometry()
        return 範囲.bottomRight() - QPoint(自身.width() + 10, 自身.height() + 10)

    def 位置を更新(自身):
        自身.動き.stop()
        自身.move(自身.基準位置())
        自身.setVisible(自身.コード.verticalScrollBar().value() > 自身.コード.verticalScrollBar().minimum())

    def スクロール(自身, 位置):
        差 = 位置 - 自身.前位置
        自身.前位置 = 位置
        自身.位置を更新()
        if (not 差 or not 自身.isVisible() or not 画面の動き().有効
                or 自身.先頭移動.state() == QPropertyAnimation.State.Running):
            return
        # 行送りにもページ送りにも同じ上限を設け、小さな揺れに留める。
        基準 = 自身.基準位置()
        自身.raise_()
        自身.動き.setStartValue(基準 + QPoint(0, max(-4, min(4, 差))))
        自身.動き.setEndValue(基準)
        動きを開始(自身.動き)
