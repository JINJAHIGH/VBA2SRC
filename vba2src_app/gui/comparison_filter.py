"""比較行を元ファイルに対応付け、一覧の並び順と絞り込みを管理する。"""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QSignalBlocker,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..file_content import 通常ファイル情報
from ..formats import 対応拡張子
from .animated_widgets import チェックボックス
from .icon_button import icon
from .motion import 動きを開始

分類一覧 = ("通常ファイル", "Officeファイル")
並び順一覧 = ("名前（昇順）", "名前（降順）", "変更日時（新しい順）", "変更日時（古い順）",
          "サイズ（大きい順）", "サイズ（小さい順）")


def 名前順(パス):
    return パス.name.casefold(), パス.as_posix().casefold()


def 元ファイルの一覧(比較ファイル, 基準, 対象, モード):
    対応表 = []
    for 結果 in (基準, 対象):
        親 = 結果.パス
        元パス一覧 = set(結果.元ファイル情報)
        元パス一覧.update(明細[0].relative_to(親) for 明細 in 結果.処理明細 if 明細[0].is_relative_to(親))
        接頭辞 = {
            Path("Office抽出" if パス.suffix.lower() in 対応拡張子 else "通常ファイル") / パス: パス
            for パス in 元パス一覧
        } if モード == "自動" else {}
        対応表.append((結果, 接頭辞))
    一覧 = {}
    for パス, 差分 in 比較ファイル.items():
        結果, 接頭辞 = 対応表[int(差分.右 is not None or 差分.左 is None and 差分.状態 != "削除")]
        if 結果.処理明細:
            元パス = パス
            if 接頭辞:
                元パス = next((接頭辞[候補] for 候補 in (パス, *パス.parents) if 候補 in 接頭辞), パス)
            日時, サイズ = 結果.元ファイル情報.get(元パス, (None, None))
        else:
            元パス = Path(対象.パス.name if 差分.左 is not None and 差分.右 is not None else 結果.パス.name)
            日時, サイズ = 結果.元ファイル情報.get(Path(結果.パス.name), (結果.更新日時, None))
        内容 = 差分.右 if 差分.右 is not None else 差分.左
        if サイズ is None and isinstance(内容, 通常ファイル情報):
            サイズ = 内容.バイト数
        分類 = int(元パス.suffix.lower() in 対応拡張子)
        一覧[パス] = ((分類, 元パス), datetime.fromisoformat(日時) if 日時 else None, サイズ)
    return 一覧


def ファイル順(パス, 情報, 並び順):
    (_, 元パス), 日時, サイズ = 情報[パス]
    名前 = (*名前順(元パス), パス.as_posix().casefold(), パス.as_posix())
    if 並び順 < 2:
        return 名前
    値 = 日時.timestamp() if 並び順 < 4 and 日時 else サイズ if 並び順 >= 4 else None
    return 値 is None, (値 or 0) * (-1 if 並び順 in (2, 4) else 1), 名前


class 分類チェック(チェックボックス):
    def nextCheckState(self):
        self.setChecked(self.checkState() != Qt.CheckState.Checked)


class ファイル絞り込み(QFrame):
    変更 = Signal()

    def __init__(self, 親):
        super().__init__(親, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setObjectName("comparisonFileFilter")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.highlight = QFrame(self)
        self.highlight.setObjectName("filterHighlight")
        self.highlight.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.highlight.hide()
        self.slide = QPropertyAnimation(self.highlight, b"geometry", self, duration=140)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.分類 = [set(), set()]
        self.選択 = set()
        self.親チェック = []
        self.矢印 = []
        self.行 = []
        self.子チェック = {}
        self.展開中 = None
        self.待機中 = None
        self.待機 = QTimer(self, interval=260, singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        self.待機.timeout.connect(self.ホバーで展開)
        配置 = QHBoxLayout(self)
        配置.setContentsMargins(12, 12, 12, 12)
        配置.setSpacing(15)
        配置.setAlignment(Qt.AlignmentFlag.AlignTop)
        親欄 = QVBoxLayout()
        親欄.setSpacing(3)
        配置.addLayout(親欄)
        for 番号, 名前 in enumerate(分類一覧):
            行 = QWidget()
            行.setObjectName("comparisonFilterRow")
            行.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            行.installEventFilter(self)
            行配置 = QHBoxLayout(行)
            行配置.setContentsMargins(7, 1, 3, 1)
            チェック = 分類チェック(名前, 青=True)
            チェック.setTristate(True)
            チェック.checkStateChanged.connect(lambda 状態, 分類=番号: self.分類を選択(分類, 状態))
            矢印 = QToolButton()
            矢印.setObjectName("filterArrow")
            矢印.setAccessibleName(f"{名前}の一覧")
            矢印.setIcon(icon("chevron-right", "#868a98"))
            矢印.setFixedSize(26, 32)
            矢印.clicked.connect(lambda _, i=番号: self.切替(i))
            行配置.addWidget(チェック, 1)
            行配置.addWidget(矢印)
            親欄.addWidget(行)
            self.行.append(行)
            self.親チェック.append(チェック)
            self.矢印.append(矢印)
        親欄.addStretch()
        self.子欄 = QScrollArea()
        self.子欄.setObjectName("comparisonFilterChildren")
        self.子の透明度 = QGraphicsOpacityEffect(self.子欄, opacity=1.0)
        self.子欄.setGraphicsEffect(self.子の透明度)
        self.子欄.setWidgetResizable(True)
        self.子欄.setMaximumHeight(248)
        self.子欄.hide()
        配置.addWidget(self.子欄)
        self.幅の動き = QVariantAnimation(self, duration=155)
        self.幅の動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.幅の動き.valueChanged.connect(self.幅を更新)
        self.幅の動き.finished.connect(self.幅を確定)
        self.透明度 = QPropertyAnimation(self, b"windowOpacity", self, duration=170)
        self.透明度.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.透明度.valueChanged.connect(self.位置を更新)
        self.透明度.finished.connect(self.表示を確定)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        panel = self.rect().adjusted(5, 4, -5, -7)
        panel.setRight(self.行[0].geometry().right() + 6)
        for rect in (panel, self.子欄.geometry().adjusted(-3, -4, 3, 4) if self.子欄.isVisible() else None):
            if not rect:
                continue
            painter.setPen(Qt.PenStyle.NoPen)
            for size, alpha in ((4, 5), (2, 9), (1, 16)):
                painter.setBrush(QColor(0, 0, 0, alpha))
                painter.drawRoundedRect(rect.adjusted(-size, 1-size, size, size+1), 12, 12)
            painter.setPen(palette.color(QPalette.ColorRole.Mid))
            painter.setBrush(palette.base())
            painter.drawRoundedRect(rect, 11, 11)
        painter.end()

    def 対象を設定(self, 一覧):
        self.hide()
        self.分類 = [set(), set()]
        for 識別, _, _ in 一覧.values():
            self.分類[識別[0]].add(識別)
        self.選択 = self.分類[0] | self.分類[1]
        for 番号, 候補 in enumerate(self.分類):
            self.親チェック[番号].setEnabled(bool(候補))
            self.矢印[番号].setEnabled(bool(候補))
            self.分類を更新(番号)

    def 分類を更新(self, 番号):
        候補 = self.分類[番号]
        選択数 = len(候補 & self.選択)
        状態 = (Qt.CheckState.Unchecked if not 選択数 else
              Qt.CheckState.Checked if 選択数 == len(候補) else Qt.CheckState.PartiallyChecked)
        チェック = self.親チェック[番号]
        if チェック.checkState() != 状態:
            with QSignalBlocker(チェック):
                チェック.setCheckState(状態)
            チェック.チェックを描く(状態)

    def 分類を選択(self, 番号, 状態):
        候補 = self.分類[番号]
        if 状態 == Qt.CheckState.Checked:
            self.選択.update(候補)
        else:
            self.選択.difference_update(候補)
        if self.展開中 == 番号:
            for 識別, チェック in self.子チェック.items():
                with QSignalBlocker(チェック):
                    チェック.setChecked(識別 in self.選択)
                チェック.チェックを描く(チェック.checkState())
        self.変更.emit()

    def 個別に選択(self, 識別, 選択済み):
        if 選択済み:
            self.選択.add(識別)
        else:
            self.選択.discard(識別)
        self.分類を更新(識別[0])
        self.変更.emit()

    def 開閉(self):
        self.透明度.stop()
        if self.isVisible():
            開始, 終了 = self.windowOpacity(), 0.0
        else:
            開始, 終了 = 0.0, 1.0
            self.parentWidget().setChecked(True)
            self.setWindowOpacity(開始)
            self.adjustSize()
            self.大きさを更新()
            self.show()
            for チェック in self.親チェック:
                if チェック.isEnabled():
                    チェック.setFocus()
                    break
        self.透明度.setStartValue(開始)
        self.透明度.setEndValue(終了)
        動きを開始(self.透明度)

    def 表示を確定(self):
        if self.windowOpacity() == 0:
            self.hide()

    def hideEvent(self, イベント):
        self.待機.stop()
        self.透明度.stop()
        self.幅の動き.stop()
        self.展開中 = None
        self.子欄.hide()
        self.子チェック.clear()
        self.slide.stop()
        self.highlight.hide()
        self.parentWidget().setChecked(False)
        super().hideEvent(イベント)

    def mousePressEvent(self, イベント):
        ボタン = self.parentWidget()
        if ボタン.rect().contains(ボタン.mapFromGlobal(イベント.globalPosition().toPoint())):
            self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
            self.開閉()
            return
        super().mousePressEvent(イベント)

    def eventFilter(self, 対象, イベント):
        if 対象 in self.行:
            if イベント.type() == QEvent.Type.Enter:
                self.slide.stop()
                if self.highlight.isVisible():
                    self.slide.setStartValue(self.highlight.geometry())
                    self.slide.setEndValue(対象.geometry())
                    動きを開始(self.slide)
                else:
                    self.highlight.setGeometry(対象.geometry())
                    self.highlight.show()
                    self.highlight.lower()
                self.待機中 = self.行.index(対象)
                self.待機.start()
            elif イベント.type() == QEvent.Type.Leave:
                self.待機.stop()
        return super().eventFilter(対象, イベント)

    def ホバーで展開(self):
        if self.待機中 != self.展開中:
            self.切替(self.待機中)

    def 切替(self, 番号):
        self.待機.stop()
        if not self.分類[番号]:
            return
        開始 = self.子欄.width() if self.子欄.isVisible() else 0
        self.幅の動き.stop()
        if self.展開中 == 番号:
            self.展開中 = None
            終了 = 0
        else:
            self.展開中 = 番号
            中身 = QWidget()
            配置 = QVBoxLayout(中身)
            配置.setContentsMargins(6, 4, 6, 4)
            self.子チェック.clear()
            for 識別 in sorted(self.分類[番号], key=lambda 項目: 名前順(項目[1])):
                名前 = 識別[1].as_posix()
                チェック = チェックボックス(名前, 青=True)
                チェック.setToolTip(名前)
                チェック.setChecked(識別 in self.選択)
                チェック.toggled.connect(lambda 選択, 項目=識別: self.個別に選択(項目, 選択))
                配置.addWidget(チェック)
                self.子チェック[識別] = チェック
            配置.addStretch()
            self.子欄.setWidget(中身)
            self.子欄.setFixedHeight(min(248, 中身.sizeHint().height() + 22))
            終了 = max(180, min(380, 中身.sizeHint().width() + 22))
            self.子の透明度.setOpacity(0.0)
            self.子欄.setFixedWidth(開始)
            self.子欄.show()
        self.子欄の目標幅 = 終了 or 開始
        self.幅の動き.setStartValue(開始)
        self.幅の動き.setEndValue(終了)
        動きを開始(self.幅の動き)

    def 幅を更新(self, 幅):
        self.子欄.setFixedWidth(幅)
        self.子の透明度.setOpacity(min(1.0, 幅 / max(1, self.子欄の目標幅)))
        self.大きさを更新()

    def 大きさを更新(self):
        self.resize(self.layout().sizeHint().expandedTo(self.minimumSizeHint()))
        self.位置を更新(self.windowOpacity())
        self.update()

    def 位置を更新(self, 透明度):
        範囲 = self.parentWidget().screen().availableGeometry()
        基点 = self.parentWidget().mapToGlobal(QPoint(0, self.parentWidget().height() + 4))
        下に表示 = 基点.y() + self.height() <= 範囲.bottom() + 1
        上端 = 基点.y() if 下に表示 else 基点.y() - self.parentWidget().height() - self.height() - 8
        上端 += round((1.0 - 透明度) * (-10 if 下に表示 else 10))
        self.move(max(範囲.left(), min(基点.x(), 範囲.right() - self.width() + 1)),
                max(範囲.top(), min(上端, 範囲.bottom() - self.height() + 1)))

    def 幅を確定(self):
        if self.展開中 is None:
            self.子欄.hide()
        else:
            self.子の透明度.setOpacity(1.0)
        self.大きさを更新()
