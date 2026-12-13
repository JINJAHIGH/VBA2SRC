"""幅を切り替えられるナビゲーションと移動する選択枠。"""

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QPushButton, QSizePolicy, QWidget

from .. import __version__
from .icon_button import draw_icon, icon
from .motion import 動きを開始
from .widgets import パネル, ラベル


class ナビ項目(QPushButton):
    def __init__(self, bar, name, symbol, action, beta=False):
        super().__init__(name)
        self.bar = bar
        self.symbol = symbol
        self.beta = beta
        self.setObjectName("navigation")
        self.setAccessibleName(name + ("（BETA）" if beta else ""))
        self.setToolTip(self.accessibleName())
        self.setFixedHeight(44)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(action)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        accent = palette.color(QPalette.ColorRole.Accent)
        text = palette.buttonText().color()
        muted = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
        if self.underMouse() or self.isDown() or self.hasFocus():
            tint = text.toRgb()
            tint.setAlpha(22 if self.isDown() else 13)
            painter.setBrush(tint)
            painter.setPen(accent if self.hasFocus() else Qt.PenStyle.NoPen)
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 13, 13)
        rect = QRectF(13, 12, 20, 20)
        draw_icon(painter, self.symbol, muted, rect)
        if self.isCheckable():
            frame = self.bar.選択背景.geometry().translated(-self.pos())
            painter.save()
            painter.setClipRect(frame)
            draw_icon(painter, self.symbol, accent, rect)
            painter.restore()
        if self.width() > 52:
            painter.setOpacity(min(1, (self.width() - 52) / 115))
            font = self.font()
            font.setBold(self.isChecked())
            painter.setFont(font)
            painter.setPen(text)
            painter.drawText(self.rect().adjusted(46, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, self.text())
            if self.beta and self.width() >= 150:
                font.setPointSize(7)
                font.setBold(True)
                painter.setFont(font)
                painter.setPen(muted)
                painter.drawText(self.rect().adjusted(0, 0, -14, 0),
                                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "BETA")
        painter.end()


class サイドバー(QWidget):
    幅 = 226
    折りたたみ幅 = 68

    def __init__(self, ページ, 外観切替):
        super().__init__()
        self.固定 = True
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.欄, self.ナビ = パネル(余白=10, 種類="sidebar")
        self.ナビ.setSpacing(5)
        self.欄.setFixedWidth(self.幅)
        layout.addWidget(self.欄)
        layout.addWidget(ページ, 1)
        self.選択中 = None
        self.項目 = []
        self.選択背景 = QFrame(self.欄)
        self.選択背景.setObjectName("navigationIndicator")
        self.選択背景.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.選択背景.hide()
        self.選択移動 = QPropertyAnimation(self.選択背景, b"geometry", self, duration=265)
        self.選択移動.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.選択移動.valueChanged.connect(self.色を更新)
        self.header = QWidget()
        self.ナビ.addWidget(self.header)
        self.logo = ラベル("")
        self.logo.setParent(self.header)
        app_icon = QApplication.windowIcon()
        self.logo.setPixmap((app_icon if not app_icon.isNull() else icon("file-code")).pixmap(32, 32))
        self.logo.setGeometry(7, 8, 32, 32)
        self.title = ラベル("VBA2SRC", "brand")
        self.title.setParent(self.header)
        self.閉じる = QPushButton(self.header)
        self.閉じる.setObjectName("sidebarToggle")
        self.閉じる.setFixedSize(32, 32)
        self.閉じる.setCursor(Qt.CursorShape.PointingHandCursor)
        self.閉じる.clicked.connect(self.固定を切り替える)
        self.外観 = ナビ項目(self, "ダークモード", "moon", 外観切替)
        self.バージョン = ラベル(f"v{__version__}", "sidebarVersion")
        self.バージョン.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.バージョン.setFixedHeight(24)
        self.幅ハンドル = QWidget(self.欄)
        self.幅ハンドル.setCursor(Qt.CursorShape.SplitHCursor)
        self.幅ハンドル.setToolTip("ドラッグしてサイドバーの幅を調整")
        self.ドラッグ開始 = None
        self.幅ハンドル.installEventFilter(self)
        self.欄.installEventFilter(self)
        self.動き = QVariantAnimation(self, duration=220)
        self.動き.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.動き.valueChanged.connect(self.幅を反映)
        self.幅を反映(self.幅)
        self.開閉表示()

    def 追加(self, name, symbol, action, beta=False):
        button = ナビ項目(self, name, symbol, action, beta)
        self.ナビ.addWidget(button)
        self.項目.append(button)
        return button

    def 区切り(self):
        line = QFrame()
        line.setObjectName("sidebarLine")
        line.setFixedHeight(1)
        self.ナビ.addSpacing(6)
        self.ナビ.addWidget(line)
        self.ナビ.addSpacing(6)

    def 開閉表示(self):
        name = "サイドバーを折りたたむ" if self.固定 else "サイドバーを展開する"
        self.閉じる.setToolTip(name)
        self.閉じる.setAccessibleName(name)
        self.閉じる.setIcon(icon("chevron-left" if self.固定 else "chevron-right"))

    def 外観を表示(self, ダーク):
        name = "ライトモード" if ダーク else "ダークモード"
        self.外観.symbol = "sun" if ダーク else "moon"
        self.外観.setText(name)
        self.外観.setAccessibleName(name + "に切り替える")
        self.外観.setToolTip(self.外観.accessibleName())
        self.外観.update()
        self.開閉表示()
        self.色を更新()

    def 色を更新(self):
        for button in self.項目:
            button.update()

    def ナビ選択を表示(self, ボタン):
        if self.選択中 is not None:
            self.選択中.removeEventFilter(self)
        self.選択中 = ボタン
        ボタン.installEventFilter(self)
        self.選択移動.stop()
        if self.選択背景.isVisible():
            self.選択移動.setStartValue(self.選択背景.geometry())
            self.選択移動.setEndValue(ボタン.geometry())
            動きを開始(self.選択移動)
        else:
            self.選択背景.setGeometry(ボタン.geometry())
            self.選択背景.show()
            self.選択背景.lower()
        self.色を更新()

    def 幅を反映(self, width):
        self.欄.setFixedWidth(width)
        compact = width < 178
        self.header.setFixedHeight(52 + round(40 * max(0, min(1, (178 - width) / 110))))
        self.title.setVisible(not compact)
        self.title.setGeometry(47, 0, max(0, width - 105), 48)
        progress = (self.header.height() - 52) / 40
        self.閉じる.move(round(7 * progress + (width - 58) * (1 - progress)), round(8 + 46 * progress))
        self.バージョン.setVisible(not compact)
        self.幅ハンドル.setVisible(self.固定)

    def 固定を切り替える(self):
        self.固定 = not self.固定
        self.開閉表示()
        self.動き.stop()
        self.動き.setStartValue(self.欄.width())
        self.動き.setEndValue(self.幅 if self.固定 else self.折りたたみ幅)
        動きを開始(self.動き)

    def eventFilter(self, 部品, イベント):
        種類 = イベント.type()
        if 部品 is self.幅ハンドル:
            if 種類 == QEvent.Type.MouseButtonPress and イベント.button() == Qt.MouseButton.LeftButton:
                self.動き.stop()
                self.ドラッグ開始 = イベント.globalPosition().x(), self.欄.width()
                return True
            if 種類 == QEvent.Type.MouseMove and self.ドラッグ開始 is not None:
                x, width = self.ドラッグ開始
                self.幅 = max(206, min(360, round(width + イベント.globalPosition().x() - x)))
                self.幅を反映(self.幅)
                return True
            if 種類 in (QEvent.Type.MouseButtonRelease, QEvent.Type.UngrabMouse):
                self.ドラッグ開始 = None
        if 部品 is self.選択中 and 種類 in (QEvent.Type.Move, QEvent.Type.Resize):
            if self.選択移動.state() == QPropertyAnimation.State.Running:
                self.選択移動.setEndValue(部品.geometry())
            else:
                self.選択背景.setGeometry(部品.geometry())
        if 部品 is self.欄:
            if 種類 == QEvent.Type.Resize:
                self.幅ハンドル.setGeometry(self.欄.width() - 5, 0, 5, self.欄.height())
                self.幅ハンドル.raise_()
            elif 種類 == QEvent.Type.MouseButtonDblClick and イベント.button() == Qt.MouseButton.LeftButton:
                self.固定を切り替える()
                return True
        return super().eventFilter(部品, イベント)
