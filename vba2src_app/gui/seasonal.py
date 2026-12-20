"""操作部品を避けて背景に降らせる、上限付きの季節の雪。"""

from dataclasses import dataclass
from math import cos, pi, sin
from random import Random
from time import monotonic
from weakref import WeakSet

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen, QRegion
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractScrollArea,
    QAbstractSlider,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QFrame,
    QLabel,
    QLineEdit,
    QMenuBar,
    QProgressBar,
    QScrollArea,
    QStackedWidget,
    QStatusBar,
    QTabBar,
    QTabWidget,
    QWidget,
)
from shiboken6 import isValid

粒子上限 = 100
積雪箇所上限 = 100
部品積雪上限 = 9.0
下端積雪上限 = 30.0


@dataclass
class 雪粒:
    x: float
    y: float
    半径: float
    速度: float
    揺れ: float
    位相: float
    濃さ: float
    結晶: bool


@dataclass
class 積雪:
    x: float
    y: float
    幅: float
    上限: float
    輪郭: tuple
    量: float = 0.0

    def 増やす(self, 量):
        self.量 = min(1.0, self.量 + max(0.0, 量))

    def 雪がある(self, x):
        if not self.x <= x <= self.x + self.幅:
            return False
        i = min(len(self.輪郭) - 1, round((x - self.x) / max(1, self.幅) * (len(self.輪郭) - 1)))
        return self.輪郭[i] > .03

    def パス(self):
        path = QPainterPath()
        点 = [QPointF(self.x + self.幅 * i / (len(self.輪郭) - 1),
                     self.y - self.上限 * self.量 * h) for i, h in enumerate(self.輪郭)]
        start = None
        for i, height in enumerate(self.輪郭):
            if height > .01 and start is None:
                start = max(0, i - 1)
            if start is not None and (height <= .01 or i == len(点) - 1):
                山 = 点[start:i + 1]
                path.moveTo(山[0].x(), self.y)
                for a, b in zip(山, 山[1:]):
                    path.quadTo(a, (a + b) / 2)
                path.lineTo(山[-1])
                path.lineTo(山[-1].x(), self.y)
                path.closeSubpath()
                start = None
        return path


class 雪のレイヤー(QWidget):
    def __init__(self, controller):
        super().__init__(controller.ホスト)
        self.管理 = controller
        self.setObjectName("seasonalSnow")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()

    def paintEvent(self, event):
        管理 = self.管理
        if 管理.テーマ != "snow" or 管理.前面演出:
            return
        with QPainter(self) as 筆:
            筆.setRenderHint(QPainter.RenderHint.Antialiasing)
            筆.setClipRegion(管理.背景領域)
            暗い = self.palette().color(QPalette.ColorRole.Window).lightness() < 128
            for 粒 in 管理.粒子:
                x, y, r = 粒.x * self.width(), 粒.y * self.height(), 粒.半径
                alpha = round(粒.濃さ * (230 if 暗い else 220))
                if 粒.結晶:
                    筆.save()
                    筆.translate(x, y)
                    筆.rotate(粒.位相 * 30 + 管理.経過 * 8)
                    筆.setPen(QPen(QColor(242 if 暗い else 176, 249 if 暗い else 208, 255 if 暗い else 233, alpha), max(1.0, r * .115),
                                  Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    # 六角形の芯と三段の枝。枝は外向きに開き、星形ではなく樹枝状にする。
                    for i in range(6):
                        angle = i * pi / 3
                        tip = QPointF(cos(angle) * r, sin(angle) * r)
                        筆.drawLine(QPointF(), tip)
                        next_angle = angle + pi / 3
                        筆.drawLine(tip * .23, QPointF(cos(next_angle), sin(next_angle)) * (r * .23))
                        for fraction, length in ((.38, .26), (.61, .22), (.81, .13)):
                            root = tip * fraction
                            for side in (-1, 1):
                                a = angle + side * pi / 3
                                branch = QPointF(cos(a), sin(a)) * (r * length)
                                筆.drawLine(root, root + branch)
                                if r >= 10 and fraction == .38:
                                    joint = root + branch * .6
                                    筆.drawLine(joint, joint + tip * .10)
                    筆.restore()
                else:
                    筆.setPen(Qt.PenStyle.NoPen)
                    # 数段の柔らかな輪郭。ぼかし用の画像やエフェクトは生成しない。
                    for scale, opacity in ((1.5, .10), (1.2, .18), (.95, .30), (.7, .65)):
                        筆.setBrush(QColor(248, 253, 255, round(alpha * opacity)) if 暗い
                                    else QColor(170, 204, 230, round(alpha * opacity)))
                        radius = r * scale
                        筆.drawEllipse(QRectF(x - radius, y - radius, radius * 2, radius * 2))
            筆.setPen(QPen(QColor(166, 200, 222, 95 if 暗い else 115), .7))
            筆.setBrush(QColor(242, 250, 255, 225) if 暗い else QColor(231, 243, 252, 240))
            for 場所 in 管理.積もり.values():
                if 場所.量 > .01:
                    筆.drawPath(場所.パス())


class 季節エフェクト(QObject):
    """季節エフェクト(host).設定する('snow' | 'off', animated) で適用する。"""

    def __init__(self, host):
        super().__init__(host)
        self.ホスト = host
        self.終了中 = False
        self.テーマ = "off"
        self.アニメーション = True
        self.乱数 = Random()
        self.粒子 = []
        self.積もり = {}
        self.背景領域 = QRegion()
        self.前面演出 = False
        self.経過 = 0.0
        self.前回 = monotonic()
        self.ページ = WeakSet()
        self.レイヤー = 雪のレイヤー(self)
        self.タイマー = QTimer(self, interval=33)
        self.タイマー.setTimerType(Qt.TimerType.CoarseTimer)
        self.タイマー.timeout.connect(self.進める)
        self.再配置タイマー = QTimer(self, interval=25, singleShot=True)
        self.再配置タイマー.timeout.connect(self.配置を更新)
        QApplication.instance().installEventFilter(self)
        host.destroyed.connect(lambda: self.終了())
        self.再配置タイマー.start()

    def 終了(self, *_):
        # QWidgetの破棄中は子のイベントが先に届くことがある。
        self.終了中 = True
        for timer in (self.タイマー, self.再配置タイマー):
            if isValid(timer):
                timer.stop()
        app = QApplication.instance()
        if app is not None and isValid(self):
            app.removeEventFilter(self)

    def 設定する(self, theme, animated=True):
        theme = "snow" if theme == "snow" else "off"
        変更 = self.テーマ != theme
        self.テーマ, self.アニメーション = theme, bool(animated)
        if 変更:
            self.リセット()
        self.配置を更新()

    def リセット(self, *_):
        if self.終了中 or not isValid(self.ホスト):
            return
        self.積もり.clear()
        self.経過 = 0.0
        self.粒子 = []
        if self.テーマ == "snow":
            数 = min(粒子上限, max(24, self.ホスト.width() * self.ホスト.height() // 13500))
            self.粒子 = [self.粒を作る(True) for _ in range(数)]
        self.前回 = monotonic()
        if self.テーマ == "snow":
            self.再配置タイマー.start()
        self.レイヤー.update()

    def 粒を作る(self, 初期=False):
        r = self.乱数
        大きさ = r.uniform(2.2, 4.5)
        結晶 = r.random() < .11
        return 雪粒(r.random(), r.random() if 初期 else r.uniform(-.08, -.01),
                    (r.uniform(8, 13) if 結晶 else 大きさ), 14 + 大きさ * 7 + r.uniform(0, 9),
                    r.uniform(3, 13), r.uniform(0, 2 * pi), r.uniform(.7, 1), 結晶)

    def 範囲(self, widget):
        point = widget.mapTo(self.ホスト, QPoint())
        rect = QRect(point, widget.size()).intersected(self.ホスト.rect())
        parent = widget.parentWidget()
        while parent is not None and parent is not self.ホスト and not rect.isEmpty():
            rect = rect.intersected(QRect(parent.mapTo(self.ホスト, QPoint()), parent.size()))
            parent = parent.parentWidget()
        return rect

    def 場所を作る(self, key, rect, 上限):
        old = self.積もり.get(key)
        if old is not None:
            old.x, old.y, old.幅 = rect.x(), rect.y(), rect.width()
            return old
        count = min(480, max(25, rect.width() // 2))
        if key == "floor":
            # 長さの違う緩やかな起伏を重ね、小刻みなギザギザを作らない。
            位相 = [self.乱数.uniform(0, 2 * pi) for _ in range(3)]
            輪郭 = [.7 + .15 * sin(i / (count - 1) * 9 + 位相[0])
                    + .08 * sin(i / (count - 1) * 22 + 位相[1])
                    + .025 * sin(i / (count - 1) * 47 + 位相[2]) for i in range(count)]
        else:
            # 楕円の上半分を大小重ね、尖った山ではなく丸い雪の塊を作る。
            塊 = []
            for _ in range(min(6, max(1, rect.width() // 110))):
                center = self.乱数.uniform(.12, .88)
                radius = min(.28, self.乱数.uniform(25, 55) / max(1, rect.width()))
                height = self.乱数.uniform(.6, 1)
                塊.append((center, radius, height))
                塊.append((center + radius * .65, radius * .65, height * .7))
            輪郭 = [max(height * max(0, 1 - ((i / (count - 1) - x) / width) ** 2) ** .5
                         for x, width, height in 塊) for i in range(count)]
        if key != "floor":
            輪郭[0] = 輪郭[-1] = 0
        # アニメーションOFFで初めて開いても、静止した冬の装飾が分かる程度の薄い雪。
        return 積雪(rect.x(), rect.y(), rect.width(), 上限, tuple(輪郭),
                  1.0 if key == "floor" else (0 if self.アニメーション else .4))

    def 配置を更新(self):
        if self.終了中 or not isValid(self.ホスト):
            return
        if self.テーマ != "snow":
            self.タイマー.stop()
            self.再配置タイマー.stop()
            self.レイヤー.hide()
            self.積もり.clear()
            self.背景領域 = QRegion()
            return
        self.レイヤー.setGeometry(self.ホスト.rect())
        領域 = QRegion(self.ホスト.rect())
        遮蔽 = QRegion()
        場所 = {}
        self.前面演出 = False
        底 = self.ホスト.height() - 1
        入力系 = (QAbstractButton, QComboBox, QLineEdit, QAbstractSpinBox, QAbstractSlider,
                 QProgressBar, QLabel, QTabBar, QMenuBar, QStatusBar)
        枠名 = {"card", "drop", "diffToolbar", "gitToolbar", "notificationGroup"}
        前面名 = {"notificationDrawer", "toast", "helpBubble"}
        サイド端 = 0
        for widget in self.ホスト.findChildren(QWidget):
            if widget is self.レイヤー or widget.window() is not self.ホスト.window():
                continue
            if isinstance(widget, (QTabWidget, QStackedWidget)) and widget not in self.ページ:
                self.ページ.add(widget)
                widget.currentChanged.connect(self.ページ切替)
            if not widget.isVisibleTo(self.ホスト):
                continue
            name = widget.objectName()
            if name == "sidebar":
                sidebar = self.範囲(widget)
                サイド端 = max(サイド端, sidebar.right() + 1)
                遮蔽 |= QRegion(QRect(0, 0, サイド端, self.ホスト.height()))
            if name == "executionConfirmation" or widget.__class__.__name__ == "ThemeReveal":
                self.前面演出 = True
            rect = self.範囲(widget)
            if rect.isEmpty():
                continue
            枠だけ = name in 枠名 or (isinstance(widget, QFrame)
                                     and widget.frameShape() != QFrame.Shape.NoFrame)
            全面 = (isinstance(widget, 入力系)
                    or isinstance(widget, QAbstractScrollArea) and not isinstance(widget, QScrollArea)
                    or name in 前面名 or name in ("confirmationCard", "executionConfirmation")
                    or widget.__class__.__name__ == "ツールロゴ"
                    or bool(widget.property("seasonalBlock")))
            if isinstance(widget, QStatusBar):
                底 = min(底, rect.top() - 2)
            if 全面 or 枠だけ:
                遮蔽 |= QRegion(rect.adjusted(-1, -1, 1, 1))
            parent = widget.parentWidget()
            内部 = False
            while parent is not None and parent is not self.ホスト:
                if parent.objectName() in 枠名 | {"sidebar"}:
                    内部 = True
                    break
                parent = parent.parentWidget()
            積雪対象 = (枠だけ or isinstance(widget, (QAbstractButton, QComboBox, QLineEdit, QAbstractScrollArea)))
            if isinstance(widget, QScrollArea) or widget.__class__.__name__ == "丸アイコンボタン":
                積雪対象 = False
            if 積雪対象 and not 内部 and name not in 前面名 and rect.width() >= 30 and rect.top() >= 8:
                if len(場所) < 積雪箇所上限 - 1:
                    key = id(widget)
                    top = QRect(rect.left() + 4, rect.top() - 1, max(1, rect.width() - 8), 1)
                    height = 2.6 if isinstance(widget, QLabel) else 部品積雪上限
                    if isinstance(widget, QLabel):
                        幅 = min(top.width(), 110, widget.fontMetrics().horizontalAdvance(widget.text()) + 6)
                        if widget.alignment() & Qt.AlignmentFlag.AlignHCenter:
                            top.setLeft(rect.center().x() - 幅 // 2)
                        elif widget.alignment() & Qt.AlignmentFlag.AlignRight:
                            top.setLeft(rect.right() - 幅 - 3)
                        top.setWidth(max(1, 幅))
                    場所[key] = self.場所を作る(key, top, height)
        if self.テーマ == "snow":
            場所["floor"] = self.場所を作る("floor", QRect(サイド端, 底, self.ホスト.width() - サイド端, 1), 下端積雪上限)
        self.積もり = 場所
        self.背景領域 = 領域.subtracted(遮蔽)
        self.再生状態を更新()
        self.レイヤー.update()

    def ページ切替(self, *_):
        if self.終了中 or not isValid(self.ホスト):
            return
        widget = self.sender()
        if widget is not None and isValid(widget) and widget.isVisibleTo(self.ホスト):
            self.リセット()

    def 再生状態を更新(self):
        if self.終了中 or not isValid(self.ホスト):
            return
        visible = self.テーマ == "snow" and self.ホスト.isVisible() and not self.ホスト.isMinimized()
        visible = visible and not self.前面演出
        self.レイヤー.setVisible(visible)
        if visible:
            self.レイヤー.raise_()
        if visible and self.アニメーション:
            if not self.タイマー.isActive():
                self.前回 = monotonic()
                self.タイマー.start()
        else:
            self.タイマー.stop()

    def 進める(self):
        now = monotonic()
        dt, self.前回 = min(.08, max(0, now - self.前回)), now
        self.更新(dt)

    def 更新(self, dt):
        """1フレーム進める。停止中の状態を変えず、復帰時の時間飛びを避ける。"""
        if (self.終了中 or not isValid(self.ホスト)
                or self.テーマ != "snow" or not self.アニメーション or self.前面演出
                or not self.ホスト.isVisible() or self.ホスト.isMinimized()):
            return
        dt = min(.08, max(0, dt))
        self.経過 += dt
        w, h = max(1, self.ホスト.width()), max(1, self.ホスト.height())
        風 = sin(self.経過 * .19) * 4.5 + sin(self.経過 * .53) * 2
        棚 = sorted(self.積もり.values(), key=lambda a: a.y)
        変更領域 = QRegion()
        for i, 粒 in enumerate(self.粒子):
            前y = 粒.y * h
            前x = 粒.x * w
            r = int(粒.半径 * 1.5 + 3)
            変更領域 |= QRegion(QRect(round(前x) - r, round(前y) - r, r * 2 + 1, r * 2 + 1))
            粒.x = (粒.x + (風 + sin(self.経過 * .7 + 粒.位相) * 粒.揺れ) * dt / w) % 1
            粒.y += 粒.速度 * dt / h
            x, y = 粒.x * w, 粒.y * h
            変更領域 |= QRegion(QRect(round(x) - r, round(y) - r, r * 2 + 1, r * 2 + 1))
            着地 = next((s for s in 棚 if 前y <= s.y <= y and s.雪がある(x)
                         and (s.上限 == 下端積雪上限 or 粒.濃さ > .7)
                         and self.背景領域.contains(QPoint(round(x), round(s.y - 1)))), None)
            if 着地:
                着地.増やす(.22)
                変更領域 |= QRegion(QRect(int(着地.x) - 1, int(着地.y - 着地.上限) - 1,
                                          int(着地.幅) + 3, int(着地.上限) + 3))
            if 着地 or 粒.y > 1.02:
                self.粒子[i] = self.粒を作る()
        # 表に見えない奥行きの雪も含め、約4秒で部品の上に積もる。
        for bank in self.積もり.values():
            if bank.量 < 1:
                bank.増やす(dt / 4)
                変更領域 |= QRegion(QRect(int(bank.x), int(bank.y - bank.上限) - 1,
                                           int(bank.幅) + 2, int(bank.上限) + 3))
        self.レイヤー.update(変更領域.intersected(self.背景領域))

    def eventFilter(self, widget, event):
        if getattr(self, "終了中", True) or not isValid(self.ホスト) or self.テーマ != "snow":
            return False
        kind = event.type()
        if kind not in (QEvent.Type.Show, QEvent.Type.Hide, QEvent.Type.Resize, QEvent.Type.Move,
                        QEvent.Type.LayoutRequest, QEvent.Type.ChildAdded, QEvent.Type.ChildRemoved,
                        QEvent.Type.FontChange, QEvent.Type.StyleChange, QEvent.Type.PaletteChange,
                        QEvent.Type.WindowStateChange, QEvent.Type.Wheel):
            return False
        if not isinstance(widget, QWidget) or widget is self.レイヤー:
            return False
        if widget is self.ホスト:
            if kind in (QEvent.Type.Hide, QEvent.Type.WindowStateChange):
                self.再生状態を更新()
        elif widget.window() is not self.ホスト.window():
            return False
        if not self.再配置タイマー.isActive():
            self.再配置タイマー.start()
        return False
