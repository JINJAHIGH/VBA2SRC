"""Qtの画面効果を設定に合わせて再生する。"""

from weakref import WeakSet

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QEvent,
    QObject,
    QPropertyAnimation,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtWidgets import QApplication, QComboBox, QGraphicsEffect, QMenu, QPushButton, QToolButton
from shiboken6 import isValid


class 動きの設定(QObject):
    変更 = Signal()

    def __init__(self, アプリ):
        super().__init__(アプリ)
        self.有効 = True
        self.短い動き = WeakSet()
        # ポップアップの効果を二重にかけないよう、Qt標準の効果を止める。
        for 効果 in (Qt.UIEffect.UI_AnimateMenu, Qt.UIEffect.UI_FadeMenu, Qt.UIEffect.UI_AnimateCombo,
                   Qt.UIEffect.UI_AnimateTooltip, Qt.UIEffect.UI_FadeTooltip):
            アプリ.setEffectEnabled(効果, False)
        アプリ.installEventFilter(self)

    def 設定する(self, 有効):
        if self.有効 == 有効:
            return
        self.有効 = 有効
        if not 有効:
            for 動き in tuple(self.短い動き):
                if isValid(動き) and 動き.state() == QAbstractAnimation.State.Running:
                    動き.setCurrentTime(動き.duration())
        self.変更.emit()

    def eventFilter(self, 部品, イベント):
        種類 = イベント.type()
        if (self.有効 and 種類 in (QEvent.Type.MouseButtonRelease, QEvent.Type.KeyRelease)
                and isinstance(部品, (QPushButton, QToolButton)) and 部品.isDown()
                and 部品.graphicsEffect() is None):
            効果 = ボタンのバウンド(部品)
            部品.setGraphicsEffect(効果)
            動きを開始(効果.動き)
        if 種類 not in (QEvent.Type.Show, QEvent.Type.Hide) or not 部品.isWidgetType() or not 部品.isWindow():
            return False
        if not (isinstance(部品, QMenu) or (
            部品.windowType() == Qt.WindowType.Popup and isinstance(部品.parent(), QComboBox)
        )):
            return False
        動き = 部品.findChild(QPropertyAnimation, "popupMotion", Qt.FindChildOption.FindDirectChildrenOnly)
        if 種類 == QEvent.Type.Hide:
            if 動き is not None:
                動き.stop()
                部品.setWindowOpacity(1.0)
            return False
        if not self.有効:
            return False
        if 動き is None:
            動き = QPropertyAnimation(部品, b"windowOpacity", 部品)
            動き.setObjectName("popupMotion")
            動き.setDuration(175)
            動き.setEasingCurve(QEasingCurve.Type.OutCubic)
            動き.setStartValue(0.0)
            動き.setEndValue(1.0)
        部品.setWindowOpacity(0.0)
        動きを開始(動き)
        return False


class ボタンのバウンド(QGraphicsEffect):
    def __init__(self, ボタン):
        super().__init__(ボタン)
        self.倍率 = ボタン.property("tapScale") or 0.96
        self.動き = QVariantAnimation(self, duration=210)
        self.動き.setStartValue(self.倍率)
        self.動き.setEndValue(1.0)
        self.動き.setEasingCurve(QEasingCurve.Type.OutBack)
        self.動き.valueChanged.connect(self.倍率を更新)
        self.動き.finished.connect(lambda: ボタン.setGraphicsEffect(None))

    def 倍率を更新(self, 値):
        self.倍率 = 値
        self.update()

    def draw(self, 筆):
        中央 = self.sourceBoundingRect().center()
        筆.save()
        筆.translate(中央)
        筆.scale(self.倍率, self.倍率)
        筆.translate(-中央)
        self.drawSource(筆)
        筆.restore()


def 画面の動き():
    アプリ = QApplication.instance()
    設定 = getattr(アプリ, "動き", None)
    if 設定 is None:
        設定 = アプリ.動き = 動きの設定(アプリ)
    return 設定


def 動きを開始(動き):
    設定 = 画面の動き()
    if 設定.有効:
        設定.短い動き.add(動き)
    動き.start()
    if not 設定.有効:
        # 同じイベント内で、補間と終了処理を完了する。
        動き.setCurrentTime(動き.duration())
