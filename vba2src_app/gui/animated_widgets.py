"""チェック、タブ、待機中の文字を、必要な範囲だけ描き直す。"""

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QGraphicsOpacityEffect,
    QLabel,
    QStyle,
    QStyleOptionButton,
    QStyleOptionTab,
    QTabBar,
    QTabWidget,
)
from shiboken6 import isValid

from .icon_button import draw_icon
from .motion import 動きを開始, 画面の動き


class チェックボックス(QCheckBox):
    def __init__(self, *引数):
        super().__init__(*引数)
        self.形 = Qt.CheckState.Checked
        self.動き = None
        self.checkStateChanged.connect(self.チェックを描く)

    def チェックを描く(self, 状態):
        if not self.isVisible() or not 画面の動き().有効:
            if self.動き is not None:
                self.動き.stop()
            if 状態 != Qt.CheckState.Unchecked:
                self.形 = 状態
            self.update()
            return
        開始 = 0.0 if 状態 != Qt.CheckState.Unchecked else 1.0
        if self.動き is None:
            self.動き = QVariantAnimation(self, duration=360)
            self.動き.setEasingCurve(QEasingCurve.Type.InOutCubic)
            self.動き.valueChanged.connect(self.update)
        elif self.動き.state() == QVariantAnimation.State.Running and (
            状態 == Qt.CheckState.Unchecked or 状態 == self.形
        ):
            開始 = self.動き.currentValue()
        if 状態 != Qt.CheckState.Unchecked:
            self.形 = 状態
        self.動き.stop()
        self.動き.setStartValue(開始)
        self.動き.setEndValue(float(状態 != Qt.CheckState.Unchecked))
        動きを開始(self.動き)

    def paintEvent(self, イベント):
        オプション = QStyleOptionButton()
        self.initStyleOption(オプション)
        スタイル = self.style()
        枠 = スタイル.subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, オプション, self)
        オプション.rect = スタイル.subElementRect(QStyle.SubElement.SE_CheckBoxContents, オプション, self)
        筆 = QPainter(self)
        スタイル.drawControl(QStyle.ControlElement.CE_CheckBoxLabel, オプション, 筆, self)
        筆.setRenderHint(QPainter.RenderHint.Antialiasing)
        配色 = self.palette()
        背景 = 配色.color(QPalette.ColorRole.Base)
        選択色 = 配色.color(QPalette.ColorRole.Accent)
        拡大 = min(枠.width(), 枠.height())
        筆.translate(QRectF(枠).center())
        筆.scale(拡大 / 16, 拡大 / 16)
        if not self.isEnabled():
            筆.setOpacity(0.57)
        if self.hasFocus():
            筆.setPen(QPen(選択色, 1))
            筆.drawRoundedRect(QRectF(-7.5, -7.5, 15, 15), 4, 4)
        状態 = self.checkState()
        if self.動き is not None and self.動き.state() == QVariantAnimation.State.Running:
            進み = self.動き.currentValue()
            形 = self.形
        else:
            進み, 形 = float(状態 != Qt.CheckState.Unchecked), 状態
        筆.setBrush(背景)
        筆.setPen(QPen(選択色, 1))
        筆.drawRoundedRect(QRectF(-6, -6, 12, 12), 3, 3)
        if not 進み:
            return
        筆.setOpacity(筆.opacity() * (1 if 状態 != Qt.CheckState.Unchecked else 進み))
        筆.setPen(Qt.PenStyle.NoPen)
        筆.setBrush(選択色)
        筆.drawRoundedRect(QRectF(-6.5, -6.5, 13, 13), 3, 3)
        印の色 = QColor("#181c22") if 選択色.lightness() > 154 else QColor("#ffffff")
        symbol = "minus" if 形 == Qt.CheckState.PartiallyChecked else "check"
        筆.setClipRect(QRectF(-5, -5, 10 * 進み, 10), Qt.ClipOperation.IntersectClip)
        draw_icon(筆, symbol, 印の色, QRectF(-5, -5, 10, 10))


class トグル(QCheckBox):
    """ラベルとスイッチの両方をクリックできる二状態の設定。"""

    def __init__(self, 名前):
        super().__init__(名前)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.動き = QVariantAnimation(self, duration=225)
        self.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.動き.valueChanged.connect(self.update)
        self.toggled.connect(self.切り替える)

    def sizeHint(self):
        計測 = self.fontMetrics()
        return QSize(53 + 計測.horizontalAdvance(self.text()), max(28, 計測.height() + 6))

    def hitButton(self, 位置):
        return self.rect().contains(位置)

    def 切り替える(self, 有効):
        開始 = self.動き.currentValue() if self.動き.state() == QVariantAnimation.State.Running else float(not 有効)
        self.動き.stop()
        if self.isVisible() and 画面の動き().有効:
            self.動き.setStartValue(開始)
            self.動き.setEndValue(float(有効))
            動きを開始(self.動き)
        self.update()

    def paintEvent(self, イベント):
        配色 = self.palette()
        強調 = 配色.color(QPalette.ColorRole.Accent)
        進み = float(self.isChecked())
        if self.動き.state() == QVariantAnimation.State.Running:
            進み = self.動き.currentValue()
        with QPainter(self) as 筆:
            筆.setRenderHint(QPainter.RenderHint.Antialiasing)
            if not self.isEnabled():
                筆.setOpacity(0.5)
            筆.setPen(配色.color(QPalette.ColorRole.WindowText))
            筆.drawText(self.rect().adjusted(50, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, self.text())
            筆.translate(4, (self.height() - 20) / 2)
            筆.scale(.76, .76)
            枠 = QRectF(0, 0, 50, 26)
            if self.hasFocus():
                筆.setPen(QPen(強調, 1.5))
                筆.drawRoundedRect(枠.adjusted(-2.5, -2.5, 2.5, 2.5), 15.5, 15.5)
            筆.setPen(Qt.PenStyle.NoPen)
            無地 = QColor("#535359" if 配色.window().color().lightness() < 128 else "#d5d5da")
            筆.setBrush(無地)
            筆.drawRoundedRect(枠, 13, 13)
            強調.setAlphaF(進み)
            筆.setBrush(強調)
            筆.drawRoundedRect(枠, 13, 13)
            幅 = 33 if self.isDown() else 29
            つまみ = QRectF(2.5 + (45 - 幅) * 進み, 2.5, 幅, 21)
            筆.setBrush(QColor(0, 0, 0, 32))
            筆.drawRoundedRect(つまみ.translated(0, 1), 10.5, 10.5)
            筆.setBrush(Qt.GlobalColor.white)
            筆.drawRoundedRect(つまみ, 10.5, 10.5)


def glass_selection(painter, rect, radius):
    """タブとサイドバーで共通の影、半透明の面、上辺の反射を描く。"""
    dark = QApplication.palette().color(QPalette.ColorRole.Base).lightness() < 128
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    for spread, opacity in ((3, 4), (2, 9), (1, 17)):
        shadow = rect.translated(0, 1).adjusted(-spread, -spread, spread, spread)
        painter.setBrush(QColor(0, 0, 0, opacity * (2 if dark else 1)))
        painter.drawRoundedRect(shadow, radius + spread, radius + spread)
    surface = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    colors = (("#ed424348", "#ef34353a", "#ed303136", "#ed38393e") if dark else
              ("#ffffffff", "#faffffff", "#effbfbfc", "#faffffff"))
    surface.setStops([(y, QColor(c)) for y, c in zip((0., .28, .78, 1.), colors, strict=True)])
    edge = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    edge.setStops([(0., QColor(255, 255, 255, 76 if dark else 255)),
                   (.55, QColor(255, 255, 255, 20 if dark else 120)),
                   (1., QColor(255, 255, 255, 32 if dark else 200))])
    painter.setBrush(surface)
    painter.setPen(QPen(edge, 1))
    painter.drawRoundedRect(rect, radius, radius)
    painter.restore()


class タブバー(QTabBar):
    def __init__(self, 親, 演出=True):
        super().__init__(親)
        self.演出 = 演出
        self.setDrawBase(False)
        self.setExpanding(False)
        self.前の位置 = -1
        self.動き = QVariantAnimation(self, duration=250)
        self.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.動き.setStartValue(0.0)
        self.動き.setEndValue(1.0)
        self.動き.valueChanged.connect(self.update)
        self.currentChanged.connect(self.選択を移動)

    def 選択を移動(self, 位置):
        開始 = self.選択背景の位置(self.前の位置)
        self.前の位置 = 位置
        self.動き.stop()
        if self.演出 and 開始.isValid() and 位置 >= 0 and self.isVisible() and 画面の動き().有効:
            self.開始 = 開始
            動きを開始(self.動き)
        self.update()

    def 選択背景の位置(self, 位置):
        枠 = QRectF(self.tabRect(位置)).adjusted(3, 3, -3, -3) if 0 <= 位置 < self.count() else QRectF()
        if 枠.isValid() and self.動き.state() == QVariantAnimation.State.Running:
            進み = self.動き.currentValue()
            枠.setLeft(self.開始.left() + (枠.left() - self.開始.left()) * 進み)
            枠.setRight(self.開始.right() + (枠.right() - self.開始.right()) * 進み)
        return 枠

    def paintEvent(self, イベント):
        筆 = QPainter(self)
        筆.setRenderHint(QPainter.RenderHint.Antialiasing)
        筆.setPen(Qt.PenStyle.NoPen)
        配色 = self.palette()
        筆.setBrush(配色.color(QPalette.ColorRole.Midlight))
        筆.drawRoundedRect(QRectF(self.rect()), 9, 9)
        選択 = self.選択背景の位置(self.currentIndex())
        if 選択.isValid():
            glass_selection(筆, 選択, 7)
        for 番号 in range(self.count()):
            if not self.isTabVisible(番号):
                continue
            オプション = QStyleOptionTab()
            self.initStyleOption(オプション, 番号)
            if self.tabData(番号) in ("folder", "database"):
                選択中 = 番号 == self.currentIndex()
                明色 = 選択中 or bool(オプション.state & QStyle.StateFlag.State_MouseOver)
                色 = 配色.windowText().color() if 明色 else 配色.color(QPalette.Disabled, QPalette.WindowText)
                筆.save()
                書体 = self.font()
                書体.setBold(選択中)
                筆.setFont(書体)
                筆.setPen(色)
                辺 = 筆.fontMetrics().height()
                枠 = QRectF(オプション.rect)
                幅 = 筆.fontMetrics().horizontalAdvance(オプション.text)
                左 = 枠.center().x() - (幅 + 辺 + 6) / 2
                draw_icon(筆, self.tabData(番号), 色, QRectF(左, 枠.center().y() - 辺 / 2, 辺, 辺))
                筆.drawText(枠.adjusted(辺 + 6, 0, 0, 0), Qt.AlignCenter, オプション.text)
                筆.restore()
            else:
                self.style().drawControl(QStyle.ControlElement.CE_TabBarTabLabel, オプション, 筆, self)
            フォーカス = QStyle.StateFlag.State_HasFocus | QStyle.StateFlag.State_KeyboardFocusChange
            if オプション.state & フォーカス == フォーカス:
                筆.save()
                筆.setBrush(Qt.BrushStyle.NoBrush)
                筆.setPen(QPen(配色.color(QPalette.ColorRole.WindowText), 1, Qt.PenStyle.DotLine))
                筆.drawRoundedRect(QRectF(オプション.rect).adjusted(2.5, 2.5, -2.5, -2.5), 7, 7)
                筆.restore()


class タブの切り替え(QGraphicsOpacityEffect):
    def __init__(self, ページ, 移動量):
        super().__init__(ページ)
        self.移動量 = 移動量
        self.動き = QVariantAnimation(self, duration=200)
        self.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.動き.setStartValue(0.0)
        self.動き.setEndValue(1.0)
        self.動き.valueChanged.connect(self.表示を更新)
        self.動き.finished.connect(self.取り除く)
        self.setOpacity(0.65)

    def 表示を更新(self, 進み):
        self.setOpacity(0.65 + 0.35 * 進み)

    def draw(self, 筆):
        筆.save()
        筆.setClipRect(self.sourceBoundingRect(), Qt.ClipOperation.IntersectClip)
        筆.translate(self.移動量 * (1 - self.動き.currentValue()), 0)
        super().draw(筆)
        筆.restore()

    def 取り除く(self):
        ページ = self.parent()
        if ページ.graphicsEffect() is self:
            ページ.setGraphicsEffect(None)


class タブウィジェット(QTabWidget):
    def __init__(self, *引数, 先頭を即時表示=False, ページ演出=True):
        super().__init__(*引数)
        self.先頭を即時表示 = 先頭を即時表示
        self.setTabBar(タブバー(self, ページ演出))
        self.前の位置 = -1
        self.効果 = None
        if ページ演出:
            self.currentChanged.connect(self.ページを切り替える)

    def ページを切り替える(self, 位置):
        以前, self.前の位置 = self.前の位置, 位置
        if self.効果 is not None and isValid(self.効果):
            self.効果.取り除く()
        self.効果 = None
        # 大きいページは選択背景だけ動かし、画面全体の半透明描画を避ける。
        if self.height() > 260 or (位置 == 0 and self.先頭を即時表示):
            return
        ページ = self.currentWidget()
        if (以前 < 0 or ページ is None or not ページ.isVisible()
                or not 画面の動き().有効 or ページ.graphicsEffect() is not None):
            return
        方向 = 1 if 位置 > 以前 else -1
        if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            方向 *= -1
        self.効果 = タブの切り替え(ページ, 方向 * 9)
        ページ.setGraphicsEffect(self.効果)
        動きを開始(self.効果.動き)


class 進行ラベル(QLabel):
    def __init__(self, 種類=""):
        super().__init__()
        self.setObjectName(種類)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.進行中 = False
        self.位置 = 0
        self.タイマー = QTimer(self, interval=20)
        self.タイマー.timeout.connect(self.光を進める)
        画面の動き().変更.connect(self.再生を更新)

    def 進行を設定(self, 進行中):
        if self.進行中 != 進行中:
            self.進行中 = 進行中
            self.再生を更新()

    def 再生を更新(self):
        再生 = self.進行中 and self.isVisible() and 画面の動き().有効
        if 再生 and not self.タイマー.isActive():
            self.タイマー.start()
        elif not 再生 and self.タイマー.isActive():
            self.タイマー.stop()
            self.位置 = 0
        self.update()

    def showEvent(self, イベント):
        super().showEvent(イベント)
        self.再生を更新()

    def hideEvent(self, イベント):
        self.タイマー.stop()
        self.位置 = 0
        super().hideEvent(イベント)

    def 光を進める(self):
        self.位置 = (self.位置 + 1) % 100
        self.update()

    def paintEvent(self, イベント):
        if not self.タイマー.isActive():
            super().paintEvent(イベント)
            return
        枠 = self.contentsRect()
        筆 = QPainter(self)
        筆.setFont(self.font())
        本文 = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, 枠.width())
        幅 = self.fontMetrics().horizontalAdvance(本文)
        光幅 = max(22, min(92, 幅 * 0.32))
        中心 = 枠.left() - 光幅 + min(self.位置 / 82, 1) * (幅 + 光幅 * 2)
        グラデーション = QLinearGradient(中心 - 光幅, 0, 中心 + 光幅, 枠.height() * 0.7)
        文字 = self.palette().color(QPalette.ColorRole.WindowText)
        薄色 = QColor(文字)
        薄色.setAlphaF(0.58)
        光 = self.palette().color(QPalette.ColorRole.Accent)
        グラデーション.setStops([(0, 薄色), (0.28, 文字), (0.5, 光), (0.72, 文字), (1, 薄色)])
        筆.setPen(QPen(グラデーション, 1))
        筆.drawText(枠, self.alignment(), 本文)
