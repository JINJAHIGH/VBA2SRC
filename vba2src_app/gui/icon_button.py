"""Font Awesome Free 6.7.2の輪郭を、SVGで表示する。"""

from functools import lru_cache
from html import escape

from PySide6.QtCore import QEasingCurve, QMimeData, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from ..fontawesome import svg
from .motion import 動きを開始, 画面の動き


def アイコンのヒント(ボタン, 名前, 説明=""):
    ボタン.setAccessibleName(名前)
    ボタン.setAccessibleDescription(説明)
    補足 = "<p>" + escape(説明).replace("\n", "<br>") + "</p>" if 説明 else ""
    ボタン.setToolTip(f"<b>{escape(名前)}</b>{補足}")


@lru_cache(maxsize=160)
def renderer(name, color):
    return QSvgRenderer(svg(name, color).encode())


def draw_icon(painter, name, color, rect, angle=0):
    painter.save()
    painter.setOpacity(painter.opacity() * QColor(color).alphaF())
    painter.translate(rect.center())
    painter.rotate(angle)
    painter.translate(-rect.width() / 2, -rect.height() / 2)
    renderer(name, QColor(color).name()).render(painter, QRectF(0, 0, rect.width(), rect.height()))
    painter.restore()


def icon(name, color=None, angle=0):
    pixmap = QPixmap(40, 40)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    draw_icon(painter, name, color or QApplication.palette().buttonText().color(), QRectF(0, 0, 20, 20), angle)
    painter.end()
    return QIcon(pixmap)


class アイコンラベル(QLabel):
    def paintEvent(self, event):
        painter = QPainter(self)
        draw_icon(painter, self.text(), self.palette().windowText().color(), QRectF(self.rect()))
        painter.end()


class 丸アイコンボタン(QPushButton):
    def __init__(self, アイコン, 名前, 処理, *, 白背景=False, アイコンサイズ=16, ボタンサイズ=32, 説明=""):
        super().__init__()
        self.白背景 = 白背景
        self.アイコンサイズ = アイコンサイズ
        self.交換 = None
        self.表示を設定(アイコン, 名前, 説明=説明)
        self.setFixedSize(ボタンサイズ, ボタンサイズ)
        self.clicked.connect(処理)

    def 表示を設定(self, アイコン, 名前, *, 傾き=0, 説明="", 交換時間=0, 回転=0):
        if self.交換 is not None:
            self.交換.stop()
        if 交換時間 and self.isVisible() and 画面の動き().有効 and self.アイコン != アイコン:
            if self.交換 is None:
                self.交換 = QVariantAnimation(self)
                self.交換.setStartValue(0.0)
                self.交換.setEndValue(1.0)
                self.交換.setEasingCurve(QEasingCurve.Type.OutCubic)
                self.交換.valueChanged.connect(self.update)
            self.previous_icon, self.回転 = self.アイコン, 回転
            self.交換.setDuration(交換時間)
            動きを開始(self.交換)
        self.アイコン = アイコン
        self.傾き = 傾き
        アイコンのヒント(self, 名前, 説明)
        self.update()

    def paintEvent(self, イベント):
        配色 = self.palette()
        背景 = QColor("#ffffff") if self.白背景 else 配色.color(QPalette.ColorRole.AlternateBase)
        色 = QColor("#202128") if self.白背景 else 配色.color(QPalette.ColorRole.ButtonText)
        if not self.isEnabled():
            色.setAlpha(100)
        if self.isEnabled():
            if self.白背景:
                if self.isDown():
                    背景 = QColor("#d5d7dc")
                elif self.underMouse():
                    背景 = QColor("#e7e8ec")
                elif self.hasFocus():
                    色 = 配色.color(QPalette.ColorRole.Accent)
            elif self.underMouse() or self.hasFocus() or self.isDown():
                背景 = 配色.color(QPalette.ColorRole.Highlight)
                if self.isDown():
                    背景 = 背景.darker(110)
        筆 = QPainter(self)
        筆.setRenderHint(QPainter.RenderHint.Antialiasing)
        筆.setPen(Qt.PenStyle.NoPen)
        筆.setBrush(背景)
        幅, 高さ = self.width(), self.height()
        直径 = min(幅, 高さ) - (1 if self.白背景 else 0)
        筆.drawEllipse(QRectF((幅 - 直径) / 2, (高さ - 直径) / 2, 直径, 直径))
        筆.translate((幅 - self.アイコンサイズ) / 2, (高さ - self.アイコンサイズ) / 2)
        倍率 = self.アイコンサイズ / 16
        筆.scale(倍率, 倍率)
        if self.交換 is None or self.交換.state() != QVariantAnimation.State.Running:
            draw_icon(筆, self.アイコン, 色, QRectF(0, 0, 16, 16), self.傾き)
            return
        進み = self.交換.currentValue()
        for symbol, 表示率, 角 in ((self.previous_icon, 1 - 進み, self.回転 * 進み),
                             (self.アイコン, 進み, -self.回転 * (1 - 進み))):
            筆.save()
            筆.setOpacity(表示率)
            筆.translate(8, 8)
            筆.rotate(角)
            拡大 = 0.55 + 0.45 * 表示率
            筆.scale(拡大, 拡大)
            筆.translate(-8, -8)
            draw_icon(筆, symbol, 色, QRectF(0, 0, 16, 16))
            筆.restore()


class コピーボタン(丸アイコンボタン):
    def __init__(self, 名前, 本文を取得, **設定):
        super().__init__("copy", 名前, self.コピーする, **設定)
        self.名前 = 名前
        self.本文を取得 = 本文を取得
        self.戻す = QTimer(self, singleShot=True, interval=2300)
        self.戻す.timeout.connect(self.元に戻す)

    def コピーする(self):
        本文 = self.本文を取得()
        if not 本文:
            return False
        クリップボード = QApplication.clipboard()
        if isinstance(本文, QMimeData):
            データ, 本文 = 本文, 本文.text()
            クリップボード.setMimeData(データ)
        else:
            クリップボード.setText(本文)
        if クリップボード.text() != 本文:
            return False
        self.表示を設定("check", "コピーしました", 交換時間=150)
        self.戻す.start()
        return True

    def 元に戻す(self):
        self.表示を設定("copy", self.名前, 交換時間=150)
