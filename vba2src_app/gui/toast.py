"""作業を続けながら読める、ウィンドウ内の完了・エラー通知。"""

from collections import deque
from datetime import datetime
from html import escape

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QVBoxLayout

from .icon_button import icon, アイコンラベル
from .motion import 動きを開始, 画面の動き
from .path_click import PathClick
from .widgets import スクロール欄, パネル, ボタン, ラベル, 横並び

通知種別 = {"ERROR": ("エラー", "circle-exclamation"), "WARNING": ("要確認", "circle-exclamation"), "INFO": ("完了", "circle-check"),
                  "UPDATE": ("アップデート", "arrow-up")}


class 通知履歴(QObject):
    変更 = Signal()

    def __init__(self, 親):
        super().__init__(親)
        self.記録 = deque(maxlen=10)

    def 追加(self, 本文, 水準):
        self.記録.appendleft((datetime.now().strftime("%H:%M:%S"), 水準, 本文))
        self.変更.emit()


class 通知一覧(QFrame):
    def __init__(self, 親, 履歴):
        super().__init__(親)
        self.setObjectName("notificationDrawer")
        self.履歴 = 履歴
        枠 = QVBoxLayout(self)
        枠.setContentsMargins(15, 14, 15, 14)
        横並び(枠, ラベル("通知履歴", "section"), None, ボタン("閉じる", self.hide))
        内容, self.一覧 = パネル(余白=0)
        self.欄 = スクロール欄(内容)
        枠.addWidget(self.欄)
        self.動き = QPropertyAnimation(self, b"pos", self)
        self.動き.setDuration(210)
        self.動き.setEasingCurve(QEasingCurve.OutCubic)
        self.hide()
        履歴.変更.connect(self.再描画)

    def 再描画(self):
        if self.isHidden():
            return
        while self.一覧.count():
            item = self.一覧.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        if not self.履歴.記録:
            self.一覧.addWidget(ラベル("通知はありません。", "muted"))
        for 時刻, 水準, 本文 in self.履歴.記録:
            見出し, 印 = 通知種別[水準]
            枠, 行 = パネル(余白=12, 種類="toast")
            マーク = アイコンラベル(印)
            マーク.setFixedSize(18, 18)
            マーク.setObjectName("toastMark")
            マーク.setProperty("level", 水準)
            横並び(行, マーク, ラベル(見出し, "toastTitle"), None, ラベル(時刻, "muted"))
            内容 = ラベル(本文, "toastBody")
            内容.setWordWrap(True)
            内容.setTextInteractionFlags(Qt.TextSelectableByMouse)
            行.addWidget(内容)
            self.一覧.addWidget(枠)
        self.一覧.addStretch()
        self.欄.verticalScrollBar().setValue(0)
        self.raise_()

    def 配置(self):
        親 = self.parentWidget()
        幅 = min(404, 親.width())
        self.動き.stop()
        self.setGeometry(親.width() - 幅, 56, 幅, max(0, 親.height() - 56))
        self.raise_()

    def 切替(self):
        if not self.isHidden():
            self.hide()
            return
        self.配置()
        self.show()
        self.再描画()
        self.動き.setEndValue(self.pos())
        self.動き.setStartValue(self.pos() + QPoint(self.width(), 0))
        動きを開始(self.動き)


class 通知カード(QFrame):
    def __init__(self, 一覧, 本文, 水準, 操作):
        super().__init__(一覧.画面)
        self.一覧 = 一覧
        self.水準 = 水準
        self.退場中 = False
        self.setObjectName("toast")
        self.setProperty("level", 水準)
        見出し, 印 = 通知種別[水準]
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
            row.setSpacing(8)
            if 水準 == "UPDATE":
                内容.setSpacing(8)
                配置.setContentsMargins(16, 14, 12, 14)
            for name, callback in actions:
                b = ボタン(name, lambda checked=False, fn=callback: self.実行(fn))
                if 水準 == "UPDATE":
                    b.setObjectName("updateRestart" if name == "再起動" else "updateDismiss")
                row.addWidget(b)
                if name == "再起動":
                    row.addSpacing(16)
                    row.addStretch()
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
    def __init__(self, 画面, ログへ, *, ステータスバー=None, 履歴=None):
        super().__init__(画面)
        self.画面 = 画面
        self.ログへ = ログへ
        self.ステータスバー = ステータスバー
        self.カード = []
        self.履歴 = 履歴 if 履歴 is not None else 通知履歴(self)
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
        self.履歴.追加(本文, 水準)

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
        下端 = (self.ステータスバー.geometry().top() if self.ステータスバー is not None
              else 画面.contentsRect().bottom() - 42) - 12
        for カード in reversed(self.カード):
            希望幅 = max(425, カード.minimumSizeHint().width() + 20) if カード.水準 == "UPDATE" else 385
            幅 = min(希望幅, max(160, 画面.width() - 32))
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
