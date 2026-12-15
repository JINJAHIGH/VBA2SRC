"""幅を切り替えられるナビゲーションと移動する選択枠。"""

from math import hypot

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QPainter, QPainterPath, QPalette
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QPushButton, QSizePolicy, QToolTip, QWidget

from .. import __version__
from .animated_widgets import glass_selection
from .classic_icons import 描く
from .icon_button import draw_icon, icon
from .motion import 動きを開始, 画面の動き
from .widgets import ツールロゴ, パネル, ラベル


class ナビ項目(QPushButton):
    def __init__(self, bar, name, symbol, action, beta=False):
        super().__init__(name)
        self.bar = bar
        self.symbol = symbol
        self.beta = beta
        self.keyboard_focus = False
        self.setObjectName("navigation")
        self.setAccessibleName(name + ("（BETA）" if beta else ""))
        self.hover = QTimer(self, singleShot=True, interval=1000, timerType=Qt.TimerType.PreciseTimer)
        self.hover.timeout.connect(self.show_name)
        self.setFixedHeight(44)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.angle = 0
        if symbol == "gear":
            self.spin = QVariantAnimation(self, duration=1650)
            self.spin.setStartValue(0.0)
            self.spin.setEndValue(1.0)
            self.spin.valueChanged.connect(self.rotate)
            self.clicked.connect(self.回転を開始)
        self.clicked.connect(action)

    def 回転を開始(self):
        self.spin.stop()
        動きを開始(self.spin)

    def rotate(self, progress):
        self.angle = 360 * progress ** 2 * (3 - 2 * progress)
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        if not self.bar.expanded:
            self.hover.start()

    def leaveEvent(self, event):
        self.hover.stop()
        QToolTip.hideText()
        super().leaveEvent(event)

    def show_name(self):
        if self.underMouse() and not self.bar.expanded:
            QToolTip.showText(self.mapToGlobal(self.rect().topRight()), self.text(), self, self.rect())

    def focusInEvent(self, event):
        self.keyboard_focus = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(event)

    def mousePressEvent(self, event):
        self.hover.stop()
        QToolTip.hideText()
        self.keyboard_focus = False
        super().mousePressEvent(event)

    def paint_symbol(self, painter, color, rect):
        if self.bar.classic:
            描く(painter, self.bar.classic, self.symbol, rect, self.angle)
        else:
            draw_icon(painter, self.symbol, color, rect, self.angle)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        accent = palette.color(QPalette.ColorRole.Accent)
        text = palette.buttonText().color()
        muted = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
        keyboard = self.hasFocus() and self.keyboard_focus
        if self.underMouse() or self.isDown() or keyboard:
            tint = text.toRgb()
            tint.setAlpha(22 if self.isDown() else 13)
            painter.setBrush(tint)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 13, 13)
            if keyboard:
                painter.setBrush(muted)
                painter.drawRoundedRect(QRectF(4, 15, 3, 14), 1.5, 1.5)
        rect = QRectF(13, 12, 20, 20)
        self.paint_symbol(painter, muted, rect)
        if self.isCheckable() and not self.bar.classic:
            frame = self.bar.選択背景.geometry().translated(-self.pos())
            painter.save()
            painter.setClipRect(frame.adjusted(3, 3, -3, -4))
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


class ThemeReveal(QWidget):
    """変更前の画面を重ね、ボタンから広がる円の内側に新しい配色を見せる。"""

    def __init__(self, window):
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self.animation = QVariantAnimation(self, duration=480)
        self.animation.setStartValue(0.)
        self.animation.setEndValue(1.)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.update)
        self.animation.finished.connect(self.clear)

    def clear(self):
        self.parentWidget().removeEventFilter(self)
        self.animation.stop()
        self.hide()
        self.snapshot = None

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Hide):
            self.clear()
        return False

    def start(self, snapshot, button):
        self.snapshot = snapshot
        self.parentWidget().installEventFilter(self)
        self.setGeometry(self.parentWidget().rect())
        self.origin = QPointF(button.mapTo(self.parentWidget(), button.rect().center()))
        self.radius = hypot(max(self.origin.x(), self.width() - self.origin.x()),
                            max(self.origin.y(), self.height() - self.origin.y()))
        self.show()
        self.raise_()
        動きを開始(self.animation)

    def paintEvent(self, event):
        if self.snapshot is None:
            return
        radius = self.radius * self.animation.currentValue()
        mask = QPainterPath()
        mask.addRect(QRectF(self.rect()))
        mask.addEllipse(self.origin, radius, radius)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipPath(mask)
        painter.drawPixmap(0, 0, self.snapshot)
        painter.end()


class ThemeButton(ナビ項目):
    colors = {"sun": "#ed9400", "moon": "#c4abff"}

    def __init__(self, bar, action):
        super().__init__(bar, "外観モード", "sun", action)
        self.setProperty("tapScale", .97)
        self.swap = QVariantAnimation(self, duration=300)
        self.swap.setStartValue(0.0)
        self.swap.setEndValue(1.0)
        ease = QEasingCurve(QEasingCurve.Type.BezierSpline)
        ease.addCubicBezierSegment(QPointF(.23, 1), QPointF(.32, 1), QPointF(1, 1))
        self.swap.setEasingCurve(ease)
        self.swap.valueChanged.connect(self.update)

    def set_theme(self, dark, animate):
        symbol = "moon" if dark else "sun"
        mode = "ダークモード" if dark else "ライトモード"
        self.setAccessibleDescription(f"現在は{mode}")

        if self.symbol == symbol:
            return
        self.swap.stop()
        self.previous, self.symbol = self.symbol, symbol
        if animate and self.isVisible() and 画面の動き().有効:
            動きを開始(self.swap)
        self.update()

    def paint_symbol(self, painter, color, rect):
        if self.swap.state() != QVariantAnimation.State.Running:
            super().paint_symbol(painter, self.colors[self.symbol], rect)
            return
        progress = self.swap.currentValue()
        for symbol, opacity, angle in ((self.previous, 1 - progress, 90 * progress),
                                       (self.symbol, progress, 90 * (progress - 1))):
            if opacity <= 0:
                continue
            color = self.colors[symbol]
            inset = rect.width() * .25 * (1 - opacity)
            bounds = rect.adjusted(inset, inset, -inset, -inset)
            # 小さなアイコンだけを中心と周囲の重ね描きでぼかす。
            blur = 2 * (1 - opacity)
            painter.save()
            if blur > .1:
                painter.setOpacity(opacity * (1 - opacity) / 8)
                for x, y in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (1, -1), (-1, 1)):
                    draw_icon(painter, symbol, color, bounds.translated(x * blur, y * blur), angle)
            painter.setOpacity(opacity ** 2)
            draw_icon(painter, symbol, color, bounds, angle)
            painter.restore()


class GlassIndicator(QWidget):
    def paintEvent(self, event):
        painter = QPainter(self)
        glass_selection(painter, QRectF(self.rect()).adjusted(3, 3, -3, -4), 12)
        painter.end()


class サイドバー(QWidget):
    pinChanged = Signal(bool)
    幅 = 226
    折りたたみ幅 = 68

    def __init__(self, ページ, 外観切替):
        super().__init__()
        self.classic = None
        self.固定 = False
        self.expanded = False
        self.auto_close = QTimer(self, singleShot=True, interval=1000, timerType=Qt.TimerType.PreciseTimer)
        self.auto_close.timeout.connect(self.collapse)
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
        self.選択背景 = GlassIndicator(self.欄)
        self.選択背景.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.選択背景.hide()
        self.選択移動 = QPropertyAnimation(self.選択背景, b"geometry", self, duration=265)
        self.選択移動.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.選択移動.valueChanged.connect(self.色を更新)
        self.header = QWidget()
        self.ナビ.addWidget(self.header)
        self.logo = ツールロゴ(self.header)
        self.logo.setGeometry(7, 8, 32, 32)
        self.title = ラベル("VBA2SRC", "brand")
        self.title.setParent(self.header)
        self.閉じる = QPushButton(self.header)
        self.閉じる.setObjectName("sidebarToggle")
        self.閉じる.setFixedSize(32, 32)
        self.閉じる.setCursor(Qt.CursorShape.PointingHandCursor)
        self.閉じる.clicked.connect(self.固定を切り替える)
        self.外観 = ThemeButton(self, 外観切替)
        self.バージョン = ラベル(f"v{__version__}", "sidebarVersion")
        self.バージョン.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.バージョン.setContentsMargins(13, 0, 0, 0)
        self.バージョン.setFixedHeight(24)
        self.幅ハンドル = QWidget(self.欄)
        self.幅ハンドル.setCursor(Qt.CursorShape.SplitHCursor)
        self.幅ハンドル.setToolTip("ドラッグしてサイドバーの幅を調整")
        self.ドラッグ開始 = None
        self.幅ハンドル.installEventFilter(self)
        self.欄.installEventFilter(self)
        self.欄.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.欄.customContextMenuRequested.connect(self.開閉メニュー)
        self.動き = QVariantAnimation(self, duration=220)
        self.動き.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.動き.valueChanged.connect(self.幅を反映)
        self.幅を反映(self.折りたたみ幅)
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
        if self.expanded:
            name = "固定を解除して折りたたむ" if self.固定 else "サイドバーを固定する"
            image = (icon("thumbtack", self.欄.palette().color(QPalette.ColorRole.Accent))
                     if self.固定 else icon("thumbtack", angle=32))
        else:
            name, image = "サイドバーを展開する", icon("chevron-right")
        self.閉じる.setToolTip(name)
        self.閉じる.setAccessibleName(name)
        self.閉じる.setIcon(image)

    def 外観を表示(self, ダーク, animate=False, theme=None):
        self.classic = theme if theme in ("xp", "win7") else None
        self.logo.classic = self.classic
        self.logo.update()
        self.外観.set_theme(ダーク, animate)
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

    def apply_pin(self, pinned):
        self.auto_close.stop()
        self.動き.stop()
        self.expanded = self.固定 = pinned
        self.幅を反映(self.幅 if pinned else self.折りたたみ幅)
        self.開閉表示()

    def 開閉メニュー(self, 位置):
        メニュー = QMenu(self.欄)
        一時 = メニュー.addAction("展開（一時）")
        固定 = メニュー.addAction("展開（固定）")
        メニュー.addAction("折りたたむ")
        self.auto_close.stop()
        選択 = メニュー.exec(self.欄.mapToGlobal(位置))
        メニュー.deleteLater()
        if 選択 is not None:
            self.固定 = 選択 is 固定
            self.expanded = 選択 in (固定, 一時)
            self.幅ハンドル.setVisible(self.固定)
            self.animate_width()
            self.pinChanged.emit(self.固定)
        if self.expanded and not self.固定 and not self.欄.underMouse():
            self.auto_close.start()

    def 固定を切り替える(self):
        if not self.expanded:
            self.expanded = True
            self.animate_width()
        elif not self.固定:
            self.auto_close.stop()
            self.固定 = True
            self.幅ハンドル.show()
            self.開閉表示()
        else:
            self.固定 = False
            self.collapse()
        self.pinChanged.emit(self.固定)

    def collapse(self):
        if self.expanded and not self.固定:
            self.expanded = False
            self.animate_width()

    def animate_width(self):
        self.auto_close.stop()
        self.開閉表示()
        self.動き.stop()
        self.動き.setStartValue(self.欄.width())
        self.動き.setEndValue(self.幅 if self.expanded else self.折りたたみ幅)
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
            if 種類 == QEvent.Type.Enter:
                self.auto_close.stop()
            elif 種類 == QEvent.Type.Leave and self.expanded and not self.固定:
                self.auto_close.start()
            elif 種類 == QEvent.Type.Resize:
                self.幅ハンドル.setGeometry(self.欄.width() - 5, 0, 5, self.欄.height())
                self.幅ハンドル.raise_()
            elif 種類 == QEvent.Type.MouseButtonDblClick and イベント.button() == Qt.MouseButton.LeftButton:
                self.固定を切り替える()
                return True
        return super().eventFilter(部品, イベント)
