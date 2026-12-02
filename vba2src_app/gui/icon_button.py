"""Font Awesome Free 6.7.2の輪郭を、テーマ色で描画する丸ボタン。"""

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton

# Fonticons, Inc. / CC BY 4.0。出典はassets/fontawesome/README.mdに記載。
輪郭 = {
    'angles-left': ('0 0 512 512', 'M41.4 233.4c-12.5 12.5-12.5 32.8 0 45.3l160 160c12.5 12.5 32.8 12.5 45.3 0s12.5-32.8 0-45.3L109.3 256 246.6 118.6c12.5-12.5 12.5-32.8 0-45.3s-32.8-12.5-45.3 0l-160 160zm352-160l-160 160c-12.5 12.5-12.5 32.8 0 45.3l160 160c12.5 12.5 32.8 12.5 45.3 0s12.5-32.8 0-45.3L301.3 256 438.6 118.6c12.5-12.5 12.5-32.8 0-45.3s-32.8-12.5-45.3 0z'),
    'angles-right': ('0 0 512 512', 'M470.6 278.6c12.5-12.5 12.5-32.8 0-45.3l-160-160c-12.5-12.5-32.8-12.5-45.3 0s-12.5 32.8 0 45.3L402.7 256 265.4 393.4c-12.5 12.5-12.5 32.8 0 45.3s32.8 12.5 45.3 0l160-160zm-352 160l160-160c12.5-12.5 12.5-32.8 0-45.3l-160-160c-12.5-12.5-32.8-12.5-45.3 0s-12.5 32.8 0 45.3L210.7 256 73.4 393.4c-12.5 12.5-12.5 32.8 0 45.3s32.8 12.5 45.3 0z'),
    'right-left': ('0 0 512 512', 'M32 96l320 0 0-64c0-12.9 7.8-24.6 19.8-29.6s25.7-2.2 34.9 6.9l96 96c6 6 9.4 14.1 9.4 22.6s-3.4 16.6-9.4 22.6l-96 96c-9.2 9.2-22.9 11.9-34.9 6.9s-19.8-16.6-19.8-29.6l0-64L32 160c-17.7 0-32-14.3-32-32s14.3-32 32-32zM480 352c17.7 0 32 14.3 32 32s-14.3 32-32 32l-320 0 0 64c0 12.9-7.8 24.6-19.8 29.6s-25.7 2.2-34.9-6.9l-96-96c-6-6-9.4-14.1-9.4-22.6s3.4-16.6 9.4-22.6l96-96c9.2-9.2 22.9-11.9 34.9-6.9s19.8 16.6 19.8 29.6l0 64 320 0z'),
    'magnifying-glass': ('0 0 512 512', 'M416 208c0 45.9-14.9 88.3-40 122.7L502.6 457.4c12.5 12.5 12.5 32.8 0 45.3s-32.8 12.5-45.3 0L330.7 376c-34.4 25.2-76.8 40-122.7 40C93.1 416 0 322.9 0 208S93.1 0 208 0S416 93.1 416 208zM208 352a144 144 0 1 0 0-288 144 144 0 1 0 0 288z'),
}


class 丸アイコンボタン(QPushButton):
    def __init__(自身, アイコン, 名前, 処理):
        super().__init__()
        自身.アイコン = アイコン
        自身.setAccessibleName(名前)
        自身.setToolTip(名前)
        自身.setFixedSize(32, 32)
        自身.clicked.connect(処理)
        自身.描画 = QSvgRenderer(自身)
        自身.描画色 = None

    def paintEvent(自身, イベント):
        配色 = 自身.palette()
        色 = 配色.color(QPalette.ColorRole.ButtonText).name()
        if 色 != 自身.描画色:
            枠, パス = 輪郭[自身.アイコン]
            SVG = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{枠}"><path fill="{色}" d="{パス}"/></svg>'
            自身.描画.load(QByteArray(SVG.encode("ascii")))
            自身.描画.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
            自身.描画色 = 色
        筆 = QPainter(自身)
        筆.setRenderHint(QPainter.RenderHint.Antialiasing)
        # 状態別の色を用い、円形の背景とアイコンを同じ座標系で描く。
        背景 = 配色.color(QPalette.ColorRole.AlternateBase)
        if 自身.isEnabled() and (自身.underMouse() or 自身.hasFocus() or 自身.isDown()):
            背景 = 配色.color(QPalette.ColorRole.Highlight)
        if 自身.isDown():
            背景 = 背景.darker(110)
        筆.setPen(Qt.PenStyle.NoPen)
        筆.setBrush(背景)
        筆.drawEllipse(QRectF(0, 0, 32, 32))
        自身.描画.render(筆, QRectF(8, 8, 16, 16))
