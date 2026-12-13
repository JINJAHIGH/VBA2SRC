"""Font Awesome Free 6.7.2の輪郭を、Qtの描画パスで表示する。"""

from functools import cache
from html import escape

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QPalette, QTransform
from PySide6.QtWidgets import QApplication, QPushButton

from .motion import 動きを開始, 画面の動き


def アイコンのヒント(ボタン, 名前, 説明=""):
    ボタン.setAccessibleName(名前)
    ボタン.setAccessibleDescription(説明)
    補足 = "<p>" + escape(説明).replace("\n", "<br>") + "</p>" if 説明 else ""
    ボタン.setToolTip(f"<b>{escape(名前)}</b>{補足}")

# Fonticons, Inc. / CC BY 4.0。16×16に正規化した輪郭。出典はassets/fontawesome/README.md。
輪郭 = {
    'copy': (
        ('M', 5, 1), ('L', 14, 1), ('L', 14, 11), ('L', 12, 11),
        ('L', 12, 3), ('L', 5, 3), ('Z',),
        ('M', 2, 5), ('L', 10, 5), ('L', 10, 15), ('L', 2, 15), ('Z',),
        ('M', 4, 7), ('L', 4, 13), ('L', 8, 13), ('L', 8, 7), ('Z',),
    ),
    'arrow-up': (
        ('M', 8.7063, 1.2937),
        ('C', 8.3156, 0.9031, 7.6813, 0.9031, 7.2906, 1.2937),
        ('L', 2.2906, 6.2938),
        ('C', 1.9, 6.6844, 1.9, 7.3187, 2.2906, 7.7094),
        ('C', 2.6812, 8.1, 3.3156, 8.1, 3.7062, 7.7094),
        ('L', 7.0, 4.4125),
        ('L', 7.0, 14.0),
        ('C', 7.0, 14.5531, 7.4469, 15.0, 8.0, 15.0),
        ('C', 8.5531, 15.0, 9.0, 14.5531, 9.0, 14.0),
        ('L', 9.0, 4.4156),
        ('L', 12.2937, 7.7062),
        ('C', 12.6844, 8.0969, 13.3187, 8.0969, 13.7094, 7.7062),
        ('C', 14.1, 7.3156, 14.1, 6.6813, 13.7094, 6.2906),
        ('L', 8.7094, 1.2906),
        ('Z',),
    ),
    'angles-left': (
        ('M', 1.2937, 7.2938),
        ('C', 0.9031, 7.6844, 0.9031, 8.3187, 1.2937, 8.7094),
        ('L', 6.2938, 13.7094),
        ('C', 6.6844, 14.1, 7.3187, 14.1, 7.7094, 13.7094),
        ('C', 8.1, 13.3187, 8.1, 12.6844, 7.7094, 12.2937),
        ('L', 3.4156, 8.0),
        ('L', 7.7062, 3.7062),
        ('C', 8.0969, 3.3156, 8.0969, 2.6812, 7.7062, 2.2906),
        ('C', 7.3156, 1.9, 6.6813, 1.9, 6.2906, 2.2906),
        ('L', 1.2906, 7.2906),
        ('Z',),
        ('M', 12.2937, 2.2938),
        ('L', 7.2937, 7.2938),
        ('C', 6.9031, 7.6844, 6.9031, 8.3187, 7.2937, 8.7094),
        ('L', 12.2937, 13.7094),
        ('C', 12.6844, 14.1, 13.3187, 14.1, 13.7094, 13.7094),
        ('C', 14.1, 13.3187, 14.1, 12.6844, 13.7094, 12.2937),
        ('L', 9.4156, 8.0),
        ('L', 13.7063, 3.7062),
        ('C', 14.0969, 3.3156, 14.0969, 2.6812, 13.7063, 2.2906),
        ('C', 13.3156, 1.9, 12.6813, 1.9, 12.2906, 2.2906),
        ('Z',),
    ),
    'table-columns': (
        ('M', 1, 3.625),
        ('C', 1, 2.6598, 1.7848, 1.875, 2.75, 1.875),
        ('L', 13.25, 1.875),
        ('C', 14.2152, 1.875, 15, 2.6598, 15, 3.625),
        ('L', 15, 12.375),
        ('C', 15, 13.3402, 14.2152, 14.125, 13.25, 14.125),
        ('L', 2.75, 14.125),
        ('C', 1.7848, 14.125, 1, 13.3402, 1, 12.375),
        ('Z',),
        ('M', 2.75, 5.375),
        ('L', 2.75, 12.375),
        ('L', 7.125, 12.375),
        ('L', 7.125, 5.375),
        ('Z',),
        ('M', 13.25, 5.375),
        ('L', 8.875, 5.375),
        ('L', 8.875, 12.375),
        ('L', 13.25, 12.375),
        ('Z',),
    ),
    'thumbtack': (
        ('M', 3.625, 1.875),
        ('C', 3.625, 1.391, 4.016, 1, 4.5, 1),
        ('L', 11.5, 1),
        ('C', 11.984, 1, 12.375, 1.391, 12.375, 1.875),
        ('C', 12.375, 2.359, 11.984, 2.75, 11.5, 2.75),
        ('L', 10.6934, 2.75),
        ('L', 11.0051, 6.8023),
        ('C', 12.0086, 7.3465, 12.8016, 8.257, 13.1789, 9.3918),
        ('L', 13.2062, 9.4738),
        ('C', 13.2965, 9.7418, 13.25, 10.0344, 13.0859, 10.2613),
        ('C', 12.9219, 10.4883, 12.6566, 10.625, 12.375, 10.625),
        ('L', 3.625, 10.625),
        ('C', 3.3434, 10.625, 3.0809, 10.491, 2.9141, 10.2613),
        ('C', 2.7473, 10.0316, 2.7035, 9.7391, 2.7938, 9.4738),
        ('L', 2.8211, 9.3918),
        ('C', 3.1984, 8.257, 3.9914, 7.3465, 4.9949, 6.8023),
        ('L', 5.3066, 2.75),
        ('L', 4.5, 2.75),
        ('C', 4.016, 2.75, 3.625, 2.359, 3.625, 1.875),
        ('Z',),
        ('M', 7.125, 11.5),
        ('L', 8.875, 11.5),
        ('L', 8.875, 14.125),
        ('C', 8.875, 14.609, 8.484, 15, 8, 15),
        ('C', 7.516, 15, 7.125, 14.609, 7.125, 14.125),
        ('Z',),
    ),
    'right-left': (
        ('M', 1.0, 3.0),
        ('L', 11.0, 3.0),
        ('L', 11.0, 1.0),
        ('C', 11.0, 0.5969, 11.2438, 0.2312, 11.6188, 0.075),
        ('C', 11.9938, -0.0813, 12.4219, 0.0062, 12.7094, 0.2906),
        ('L', 15.7094, 3.2906),
        ('C', 15.8969, 3.4781, 16.0031, 3.7312, 16.0031, 3.9969),
        ('C', 16.0031, 4.2625, 15.8969, 4.5156, 15.7094, 4.7031),
        ('L', 12.7094, 7.7031),
        ('C', 12.4219, 7.9906, 11.9938, 8.075, 11.6188, 7.9188),
        ('C', 11.2438, 7.7625, 11.0, 7.4, 11.0, 6.9938),
        ('L', 11.0, 4.9938),
        ('L', 1.0, 5.0),
        ('C', 0.4469, 5.0, 0.0, 4.5531, 0.0, 4.0),
        ('C', 0.0, 3.4469, 0.4469, 3.0, 1.0, 3.0),
        ('Z',),
        ('M', 15.0, 11.0),
        ('C', 15.5531, 11.0, 16.0, 11.4469, 16.0, 12.0),
        ('C', 16.0, 12.5531, 15.5531, 13.0, 15.0, 13.0),
        ('L', 5.0, 13.0),
        ('L', 5.0, 15.0),
        ('C', 5.0, 15.4031, 4.7562, 15.7688, 4.3812, 15.925),
        ('C', 4.0062, 16.0813, 3.5781, 15.9938, 3.2906, 15.7094),
        ('L', 0.2906, 12.7094),
        ('C', 0.1031, 12.5219, -0.0031, 12.2688, -0.0031, 12.0031),
        ('C', -0.0031, 11.7375, 0.1031, 11.4844, 0.2906, 11.2969),
        ('L', 3.2906, 8.2969),
        ('C', 3.5781, 8.0094, 4.0062, 7.925, 4.3812, 8.0813),
        ('C', 4.7562, 8.2375, 5.0, 8.6, 5.0, 9.0063),
        ('L', 5.0, 11.0063),
        ('L', 15.0, 11.0063),
        ('Z',),
    ),
    'magnifying-glass': (
        ('M', 13.0, 6.5),
        ('C', 13.0, 7.9344, 12.5344, 9.2594, 11.75, 10.3344),
        ('L', 15.7063, 14.2937),
        ('C', 16.0969, 14.6844, 16.0969, 15.3187, 15.7063, 15.7094),
        ('C', 15.3156, 16.1, 14.6813, 16.1, 14.2906, 15.7094),
        ('L', 10.3344, 11.75),
        ('C', 9.2594, 12.5375, 7.9344, 13.0, 6.5, 13.0),
        ('C', 2.9094, 13.0, 0.0, 10.0906, 0.0, 6.5),
        ('C', 0.0, 2.9094, 2.9094, 0.0, 6.5, 0.0),
        ('C', 10.0906, 0.0, 13.0, 2.9094, 13.0, 6.5),
        ('Z',),
        ('M', 6.5, 11.0),
        ('C', 8.9853, 11.0, 11.0, 8.9853, 11.0, 6.5),
        ('C', 11.0, 4.0147, 8.9853, 2.0, 6.5, 2.0),
        ('C', 4.0147, 2.0, 2.0, 4.0147, 2.0, 6.5),
        ('C', 2.0, 8.9853, 4.0147, 11.0, 6.5, 11.0),
        ('Z',),
    ),
}


@cache
def 描画パス(名前):
    if 名前 in {"sun", "moon", "check"}:
        パス = QPainterPath()
        if 名前 == "moon":
            パス.addEllipse(QRectF(1.5, 1.0, 13, 13))
            光 = QPainterPath()
            光.addEllipse(QRectF(6, -1.2, 11, 11))
            return パス.subtracted(光)
        if 名前 == "sun":
            パス.addEllipse(QRectF(4.7, 4.7, 6.6, 6.6))
            for 角 in range(0, 360, 45):
                線 = QPainterPath()
                線.moveTo(8, 1)
                線.lineTo(8, 2.5)
                パス.addPath(QTransform().translate(8, 8).rotate(角).translate(-8, -8).map(線))
        else:
            パス.moveTo(2.8, 8.1)
            パス.lineTo(6.2, 11.4)
            パス.lineTo(13.2, 4.6)
        線幅 = QPainterPathStroker()
        線幅.setWidth(1.6 if 名前 == "sun" else 2.1)
        線幅.setCapStyle(Qt.PenCapStyle.RoundCap)
        線幅.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return 線幅.createStroke(パス)
    if 名前 in {"window", "split-window", "picture-in-picture"}:
        パス = QPainterPath()
        パス.addRoundedRect(QRectF(1, 2, 14, 12), 1.5, 1.5)
        パス.addRect(QRectF(2.5, 5.5, 11, 7))
        if 名前 == "split-window":
            パス.addRect(QRectF(7.25, 5.5, 1.5, 7))
        elif 名前 == "picture-in-picture":
            パス.addRect(QRectF(7.25, 7, 5.25, 4.5))
        return パス
    if 名前 == "arrow-down":
        return QTransform().translate(16, 16).rotate(180).map(描画パス("arrow-up"))
    パス = QPainterPath()
    操作 = {"M": パス.moveTo, "L": パス.lineTo, "C": パス.cubicTo, "Z": パス.closeSubpath}
    for 種類, *座標 in 輪郭[名前]:
        操作[種類](*座標)
    return パス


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
        パス = 描画パス(アイコン)
        if self.交換 is not None:
            self.交換.stop()
        if 交換時間 and self.isVisible() and 画面の動き().有効 and self.アイコン != アイコン:
            if self.交換 is None:
                self.交換 = QVariantAnimation(self)
                self.交換.setStartValue(0.0)
                self.交換.setEndValue(1.0)
                self.交換.setEasingCurve(QEasingCurve.Type.OutCubic)
                self.交換.valueChanged.connect(self.update)
            self.前のパス, self.回転 = self.パス, 回転
            self.交換.setDuration(交換時間)
            動きを開始(self.交換)
        self.アイコン = アイコン
        self.パス = QTransform().translate(8, 8).rotate(傾き).translate(-8, -8).map(パス) if 傾き else パス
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
                    色 = QColor("#0065ce")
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
            筆.fillPath(self.パス, 色)
            return
        進み = self.交換.currentValue()
        for パス, 表示率, 角 in ((self.前のパス, 1 - 進み, self.回転 * 進み),
                             (self.パス, 進み, -self.回転 * (1 - 進み))):
            筆.save()
            筆.setOpacity(表示率)
            筆.translate(8, 8)
            筆.rotate(角)
            拡大 = 0.55 + 0.45 * 表示率
            筆.scale(拡大, 拡大)
            筆.translate(-8, -8)
            筆.fillPath(パス, 色)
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
        クリップボード.setText(本文)
        if クリップボード.text() != 本文:
            return False
        self.表示を設定("check", "コピーしました", 交換時間=150)
        self.戻す.start()
        return True

    def 元に戻す(self):
        self.表示を設定("copy", self.名前, 交換時間=150)
