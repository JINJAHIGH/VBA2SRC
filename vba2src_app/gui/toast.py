"""作業を続けながら読める、ウィンドウ内の完了・エラー通知。"""

from html import escape

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, Qt, QTimer, QVariantAnimation
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QVBoxLayout

from .icon_button import icon, アイコンラベル
from .motion import 動きを開始, 画面の動き
from .path_click import PathClick
from .widgets import ボタン, ラベル


class 通知カード(QFrame):
    def __init__(self, 一覧, 本文, 水準, 操作):
        super().__init__(一覧.画面)
        self.一覧 = 一覧
        self.水準 = 水準
        self.退場中 = False
        self.setObjectName("toast")
        self.setProperty("level", 水準)
        見出し, 印 = {"ERROR": ("エラー", "circle-exclamation"), "WARNING": ("要確認", "circle-exclamation"), "INFO": ("完了", "circle-check"),
                  "UPDATE": ("アップデート", "arrow-up")}[水準]
        self.setAccessibleName(f"{見出し}。{本文}")
        self.setToolTip(f"<p>{escape(本文).replace(chr(10), '<br>')}</p>")
        配置 = QHBoxLayout(self)
        配置.setContentsMargins(12, 9, 9, 10)
        配置.setSpacing(8)
        マーク = アイコンラベル(印)
        マーク.setObjectName("toastMark")
        マーク.setProperty("level", 水準)
        マーク.setFixedSize(21, 21)
        マーク.setAlignment(Qt.AlignmentFlag.AlignCenter)
        配置.addWidget(マーク, alignment=Qt.AlignmentFlag.AlignTop)
        内容 = QVBoxLayout()
        内容.setSpacing(3)
        内容.addWidget(ラベル(見出し, "toastTitle"))
        概要 = " ".join(本文.split())
        説明 = ラベル(概要 if len(概要) <= 155 else 概要[:154] + "…", "toastBody")
        self.path_click = PathClick(説明, 本文)
        説明.setWordWrap(True)
        説明.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        内容.addWidget(説明)
        配置.addLayout(内容, 1)
        if 操作:
            actions = 操作 if isinstance(操作, list) else [操作]
            row = QHBoxLayout()
            row.setSpacing(5)
            for name, callback in actions:
                if name == "再起動":
                    row.addStretch()
                b = ボタン(name, lambda checked=False, fn=callback: self.実行(fn))
                if 水準 == "UPDATE":
                    b.setObjectName("updateRestart" if name == "再起動" else "updateDismiss")
                row.addWidget(b)
            if 水準 != "UPDATE":
                row.addStretch()
            内容.addLayout(row)
        elif 水準 in ("ERROR", "WARNING"):
            配置.addWidget(ボタン("ログ", self.ログを開く), alignment=Qt.AlignmentFlag.AlignTop)
        閉じる = ボタン("", self.閉じる)
        閉じる.setIcon(icon("xmark"))
        閉じる.setObjectName("toastClose")
        閉じる.setAccessibleName("通知を閉じる")
        配置.addWidget(閉じる, alignment=Qt.AlignmentFlag.AlignTop)
        self.寿命 = QTimer(self, singleShot=True, interval=6500 if 水準 == "WARNING" else 4500)
        self.寿命.timeout.connect(self.閉じる)
        self.動き = QVariantAnimation(self, duration=215)
        self.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.動き.valueChanged.connect(self.途中を表示)
        self.動き.finished.connect(self.動きを完了)
        self.表示率 = 1.0

    def 実行(self, callback):
        self.一覧.取り除く(self)
        QTimer.singleShot(0, callback)

    def ログを開く(self):
        self.閉じる()
        self.一覧.ログへ()

    def 表示する(self):
        self.show()
        self.raise_()
        self.再生(0.0, 1.0)
        self.寿命を再開()

    def 閉じる(self):
        if not self.退場中:
            self.退場中 = True
            self.寿命.stop()
            self.再生(self.表示率, 0.0)

    def 再生(self, 開始, 終了):
        self.動き.stop()
        if not self.isVisible() or not 画面の動き().有効:
            self.動きを完了()
            return
        if self.graphicsEffect() is None:
            self.setGraphicsEffect(QGraphicsOpacityEffect(self))
        self.途中を表示(開始)
        self.動き.setStartValue(開始)
        self.動き.setEndValue(終了)
        動きを開始(self.動き)

    def 途中を表示(self, 進み):
        self.表示率 = 進み
        self.graphicsEffect().setOpacity(進み)
        self.move(self.基準 + QPoint(0, round(16 * (1 - 進み))))

    def 動きを完了(self):
        self.setGraphicsEffect(None)
        if self.退場中:
            self.一覧.取り除く(self)
        else:
            self.表示率 = 1.0
            self.move(self.基準)

    def 寿命を再開(self):
        if self.水準 not in ("ERROR", "UPDATE") and not self.退場中 and self.isVisible() and not self.underMouse():
            self.寿命.start()

    def enterEvent(self, イベント):
        self.寿命.stop()
        super().enterEvent(イベント)

    def leaveEvent(self, イベント):
        self.寿命を再開()
        super().leaveEvent(イベント)


class 画面通知(QObject):
    def __init__(self, 画面, ログへ, *, ステータスバー=None):
        super().__init__(画面)
        self.画面 = 画面
        self.ログへ = ログへ
        self.ステータスバー = ステータスバー
        self.カード = []
        画面.installEventFilter(self)

    def 表示(self, 本文, 水準, *, 操作=None, 秒=None):
        if 水準 not in ("ERROR", "WARNING", "UPDATE"):
            水準 = "INFO"
        if 水準 == "UPDATE":
            self.更新通知を消す()
        if len(self.カード) == 3:
            最古 = next((カード for カード in self.カード if カード.水準 != "ERROR"), self.カード[0])
            self.取り除く(最古)
        カード = 通知カード(self, 本文, 水準, 操作)
        if 秒:
            カード.寿命.setInterval(秒 * 1000)
        self.カード.append(カード)
        self.配置する()
        カード.表示する()

    def 更新通知を消す(self):
        for card in tuple(self.カード):
            if card.水準 == "UPDATE":
                self.取り除く(card)

    def 取り除く(self, カード):
        self.カード.remove(カード)
        カード.動き.stop()
        カード.寿命.stop()
        カード.hide()
        カード.deleteLater()
        self.配置する()

    def 配置する(self):
        画面 = self.画面
        幅 = min(465 if any(c.水準 == "UPDATE" for c in self.カード) else 385, max(160, 画面.width() - 32))
        下端 = (self.ステータスバー.geometry().top() if self.ステータスバー is not None
              else 画面.contentsRect().bottom() - 42) - 12
        for カード in reversed(self.カード):
            高さ = カード.layout().totalHeightForWidth(幅)
            カード.resize(幅, 高さ if 高さ >= 0 else カード.sizeHint().height())
            カード.基準 = QPoint(画面.width() - 幅 - 16, 下端 - カード.height())
            カード.move(カード.基準 + QPoint(0, round(16 * (1 - カード.表示率))))
            下端 = カード.基準.y() - 8

    def eventFilter(self, 部品, イベント):
        if イベント.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.配置する()
            for カード in self.カード:
                カード.raise_()
                if イベント.type() == QEvent.Type.Show:
                    カード.寿命を再開()
        elif イベント.type() == QEvent.Type.Hide:
            for カード in self.カード:
                カード.寿命.stop()
        return False
