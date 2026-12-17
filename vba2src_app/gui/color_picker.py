"""外観とSQL接続先で共通の色選択。"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

from .icon_button import icon
from .widgets import ボタン


def 色候補(候補, 選ぶ):
    一覧 = {}
    for name, value in 候補:
        button = ボタン("", lambda _, color=value: 選ぶ(color))
        button.setAccessibleName(name)
        button.setToolTip(f"{name}  {value}")
        button.setFixedSize(30, 30)
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setStyleSheet(f"QPushButton {{background: {value}; border: none; border-radius: 15px; padding: 0;}}"
                             "QPushButton:hover, QPushButton:focus {border: 2px solid palette(window-text);}")
        一覧[value] = button
    return 一覧


def 色を表示(一覧, カスタム, コード, 値):
    for color, button in 一覧.items():
        selected = color == 値
        button.setChecked(selected)
        ink = "#181818" if QColor(color).lightness() > 160 or QColor(color).green() > 190 else "white"
        button.setIcon(icon("check", ink) if selected else QIcon())
    カスタム.setIcon(icon("circle-dot", 値) if 値 not in 一覧 else QIcon())
    コード.setText(値.upper())


def 接続色(欄, 番号, 色):
    径 = max(6, round(欄.fontMetrics().height() * 0.45))
    欄.setIconSize(QSize(径, 径))
    画像 = QPixmap(32, 32)
    画像.fill(Qt.transparent)
    筆 = QPainter(画像)
    筆.setRenderHint(QPainter.Antialiasing)
    筆.setPen(Qt.NoPen)
    筆.setBrush(QColor(色))
    筆.drawEllipse(1, 1, 30, 30)
    筆.end()
    欄.setItemIcon(番号, QIcon(画像))
