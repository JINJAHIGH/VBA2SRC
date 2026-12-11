"""チェック、タブ、待機中の文字を、必要な範囲だけ描き直す。"""

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPalette, QPen
from PySide6.QtWidgets import QCheckBox, QLabel, QStyle, QStyleOptionButton, QTabBar, QTabWidget

from .motion import 動きを開始, 画面の動き


class チェックボックス(QCheckBox):
    def __init__(自身, *引数, 青=False):
        super().__init__(*引数)
        自身.青 = 青
        自身.形 = Qt.CheckState.Checked
        自身.動き = None
        自身.checkStateChanged.connect(自身.チェックを描く)

    def チェックを描く(自身, 状態):
        if not 自身.isVisible() or not 画面の動き().有効:
            if 自身.動き is not None:
                自身.動き.stop()
            if 状態 != Qt.CheckState.Unchecked:
                自身.形 = 状態
            自身.update()
            return
        開始 = 0.0 if 状態 != Qt.CheckState.Unchecked else 1.0
        if 自身.動き is None:
            自身.動き = QVariantAnimation(自身, duration=190)
            自身.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
            自身.動き.valueChanged.connect(自身.update)
        elif 自身.動き.state() == QVariantAnimation.State.Running and (
            状態 == Qt.CheckState.Unchecked or 状態 == 自身.形
        ):
            開始 = 自身.動き.currentValue()
        if 状態 != Qt.CheckState.Unchecked:
            自身.形 = 状態
        自身.動き.stop()
        自身.動き.setStartValue(開始)
        自身.動き.setEndValue(float(状態 != Qt.CheckState.Unchecked))
        動きを開始(自身.動き)

    def paintEvent(自身, イベント):
        オプション = QStyleOptionButton()
        自身.initStyleOption(オプション)
        スタイル = 自身.style()
        枠 = スタイル.subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, オプション, 自身)
        オプション.rect = スタイル.subElementRect(QStyle.SubElement.SE_CheckBoxContents, オプション, 自身)
        筆 = QPainter(自身)
        スタイル.drawControl(QStyle.ControlElement.CE_CheckBoxLabel, オプション, 筆, 自身)
        筆.setRenderHint(QPainter.RenderHint.Antialiasing)
        配色 = 自身.palette()
        文字 = 配色.color(QPalette.ColorRole.WindowText)
        背景 = 配色.color(QPalette.ColorRole.Base)
        青 = 配色.color(QPalette.ColorRole.Accent)
        選択色 = 青 if 自身.青 else 文字
        拡大 = min(枠.width(), 枠.height())
        筆.translate(QRectF(枠).center())
        筆.scale(拡大 / 16, 拡大 / 16)
        if not 自身.isEnabled():
            筆.setOpacity(0.57)
        if 自身.hasFocus():
            筆.setPen(QPen(青, 1))
            筆.drawRoundedRect(QRectF(-7.5, -7.5, 15, 15), 4, 4)
        状態 = 自身.checkState()
        if 自身.動き is not None and 自身.動き.state() == QVariantAnimation.State.Running:
            進み = 自身.動き.currentValue()
            形 = 自身.形
        else:
            進み, 形 = float(状態 != Qt.CheckState.Unchecked), 状態
        筆.setBrush(背景)
        筆.setPen(QPen(青 if 自身.underMouse() and 自身.isEnabled() else 文字, 1))
        筆.drawRoundedRect(QRectF(-6, -6, 12, 12), 3, 3)
        if not 進み:
            return
        筆.setOpacity(筆.opacity() * (1 if 状態 != Qt.CheckState.Unchecked else 進み))
        筆.setPen(Qt.PenStyle.NoPen)
        筆.setBrush(選択色)
        筆.drawRoundedRect(QRectF(-6.5, -6.5, 13, 13), 3, 3)
        印の色 = QColor("#181c22") if 選択色.lightness() > 154 else QColor("#ffffff")
        筆.setPen(QPen(印の色, 1.55, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if 形 == Qt.CheckState.PartiallyChecked:
            筆.drawLine(QPointF(-3.3, 0), QPointF(-3.3 + 6.6 * 進み, 0))
        else:
            前半 = min(進み / 0.37, 1.0)
            後半 = max(0.0, (進み - 0.37) / 0.63)
            筆.drawLine(QPointF(-3.3, 0), QPointF(-3.3 + 2.2 * 前半, 2.2 * 前半))
            if 後半:
                筆.drawLine(QPointF(-1.1, 2.2), QPointF(-1.1 + 4.5 * 後半, 2.2 - 4.8 * 後半))


class タブバー(QTabBar):
    def __init__(自身, 親):
        super().__init__(親)
        自身.前の位置 = -1
        自身.動き = QVariantAnimation(自身, duration=210)
        自身.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        自身.動き.setStartValue(0.0)
        自身.動き.setEndValue(1.0)
        自身.動き.valueChanged.connect(自身.update)
        自身.currentChanged.connect(自身.選択を移動)

    def 選択を移動(自身, 位置):
        開始 = 自身.下線位置(自身.前の位置)
        自身.前の位置 = 位置
        自身.動き.stop()
        if 開始.isValid() and 位置 >= 0 and 自身.isVisible() and 画面の動き().有効:
            自身.開始 = 開始
            動きを開始(自身.動き)
        自身.update()

    def 下線位置(自身, 位置):
        枠 = QRectF(自身.tabRect(位置)) if 0 <= 位置 < 自身.count() else QRectF()
        if 枠.isValid() and 自身.動き.state() == QVariantAnimation.State.Running:
            進み = 自身.動き.currentValue()
            枠.setLeft(自身.開始.left() + (枠.left() - 自身.開始.left()) * 進み)
            枠.setRight(自身.開始.right() + (枠.right() - 自身.開始.right()) * 進み)
        return 枠

    def paintEvent(自身, イベント):
        super().paintEvent(イベント)
        枠 = 自身.下線位置(自身.currentIndex())
        if 枠.isValid():
            筆 = QPainter(自身)
            筆.setRenderHint(QPainter.RenderHint.Antialiasing)
            筆.setPen(Qt.PenStyle.NoPen)
            筆.setBrush(自身.palette().color(QPalette.ColorRole.Accent))
            筆.drawRoundedRect(QRectF(枠.left() + 9, 枠.bottom() - 7, max(0, 枠.width() - 21), 2), 1, 1)


class タブウィジェット(QTabWidget):
    def __init__(自身, *引数):
        super().__init__(*引数)
        自身.setTabBar(タブバー(自身))


class 進行ラベル(QLabel):
    def __init__(自身, 種類=""):
        super().__init__()
        自身.setObjectName(種類)
        自身.setTextFormat(Qt.TextFormat.PlainText)
        自身.進行中 = False
        自身.位置 = 0
        自身.タイマー = QTimer(自身, interval=40)
        自身.タイマー.timeout.connect(自身.光を進める)
        画面の動き().変更.connect(自身.再生を更新)

    def 進行を設定(自身, 進行中):
        if 自身.進行中 != 進行中:
            自身.進行中 = 進行中
            自身.再生を更新()

    def 再生を更新(自身):
        再生 = 自身.進行中 and 自身.isVisible() and 画面の動き().有効
        if 再生 and not 自身.タイマー.isActive():
            自身.タイマー.start()
        elif not 再生 and 自身.タイマー.isActive():
            自身.タイマー.stop()
            自身.位置 = 0
        自身.update()

    def showEvent(自身, イベント):
        super().showEvent(イベント)
        自身.再生を更新()

    def hideEvent(自身, イベント):
        自身.タイマー.stop()
        自身.位置 = 0
        super().hideEvent(イベント)

    def 光を進める(自身):
        自身.位置 = (自身.位置 + 1) % 50
        自身.update()

    def paintEvent(自身, イベント):
        if not 自身.タイマー.isActive():
            super().paintEvent(イベント)
            return
        枠 = 自身.contentsRect()
        筆 = QPainter(自身)
        筆.setFont(自身.font())
        本文 = 自身.fontMetrics().elidedText(自身.text(), Qt.TextElideMode.ElideRight, 枠.width())
        幅 = 自身.fontMetrics().horizontalAdvance(本文)
        光幅 = max(14, min(55, 幅 * 0.25))
        中心 = 枠.left() - 光幅 + min(自身.位置 / 42, 1) * (幅 + 光幅 * 2)
        グラデーション = QLinearGradient(中心 - 光幅, 0, 中心 + 光幅, 0)
        文字 = 自身.palette().color(QPalette.ColorRole.WindowText)
        グラデーション.setStops([(0.0, 文字), (0.5, 自身.palette().color(QPalette.ColorRole.Accent)), (1.0, 文字)])
        筆.setPen(QPen(グラデーション, 1))
        筆.drawText(枠, 自身.alignment(), 本文)
