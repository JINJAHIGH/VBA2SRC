"""作業を続けながら読める、ウィンドウ内の完了・エラー通知。"""

from html import escape

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, Qt, QTimer, QVariantAnimation
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QVBoxLayout

from .motion import 動きを開始, 画面の動き
from .widgets import ボタン, ラベル


class 通知カード(QFrame):
    def __init__(自身, 一覧, 本文, 水準, 操作):
        super().__init__(一覧.画面)
        自身.一覧 = 一覧
        自身.水準 = 水準
        自身.退場中 = False
        自身.setObjectName("toast")
        自身.setProperty("level", 水準)
        見出し, 印 = {"ERROR": ("エラー", "!"), "WARNING": ("要確認", "!"), "INFO": ("完了", "✓"),
                  "UPDATE": ("アップデート", "↑")}[水準]
        自身.setAccessibleName(f"{見出し}。{本文}")
        自身.setToolTip(f"<p>{escape(本文).replace(chr(10), '<br>')}</p>")
        配置 = QHBoxLayout(自身)
        配置.setContentsMargins(12, 9, 9, 10)
        配置.setSpacing(8)
        マーク = ラベル(印, "toastMark")
        マーク.setProperty("level", 水準)
        マーク.setFixedSize(21, 21)
        マーク.setAlignment(Qt.AlignmentFlag.AlignCenter)
        配置.addWidget(マーク, alignment=Qt.AlignmentFlag.AlignTop)
        内容 = QVBoxLayout()
        内容.setSpacing(3)
        内容.addWidget(ラベル(見出し, "toastTitle"))
        概要 = " ".join(本文.split())
        説明 = ラベル(概要 if len(概要) <= 155 else 概要[:154] + "…", "toastBody")
        説明.setWordWrap(True)
        説明.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        内容.addWidget(説明)
        配置.addLayout(内容, 1)
        if 操作:
            名前, 処理 = 操作
            配置.addWidget(ボタン(名前, lambda: (自身.閉じる(), 処理()), 強調=True), alignment=Qt.AlignmentFlag.AlignTop)
        elif 水準 in ("ERROR", "WARNING"):
            配置.addWidget(ボタン("ログ", 自身.ログを開く), alignment=Qt.AlignmentFlag.AlignTop)
        閉じる = ボタン("×", 自身.閉じる)
        閉じる.setObjectName("toastClose")
        閉じる.setAccessibleName("通知を閉じる")
        配置.addWidget(閉じる, alignment=Qt.AlignmentFlag.AlignTop)
        自身.寿命 = QTimer(自身, singleShot=True, interval={"UPDATE": 12000, "WARNING": 6500}.get(水準, 4500))
        自身.寿命.timeout.connect(自身.閉じる)
        自身.動き = QVariantAnimation(自身, duration=215)
        自身.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        自身.動き.valueChanged.connect(自身.途中を表示)
        自身.動き.finished.connect(自身.動きを完了)
        自身.表示率 = 1.0

    def ログを開く(自身):
        自身.閉じる()
        自身.一覧.ログへ()

    def 表示する(自身):
        自身.show()
        自身.raise_()
        自身.再生(0.0, 1.0)
        自身.寿命を再開()

    def 閉じる(自身):
        if not 自身.退場中:
            自身.退場中 = True
            自身.寿命.stop()
            自身.再生(自身.表示率, 0.0)

    def 再生(自身, 開始, 終了):
        自身.動き.stop()
        if not 自身.isVisible() or not 画面の動き().有効:
            自身.動きを完了()
            return
        if 自身.graphicsEffect() is None:
            自身.setGraphicsEffect(QGraphicsOpacityEffect(自身))
        自身.途中を表示(開始)
        自身.動き.setStartValue(開始)
        自身.動き.setEndValue(終了)
        動きを開始(自身.動き)

    def 途中を表示(自身, 進み):
        自身.表示率 = 進み
        自身.graphicsEffect().setOpacity(進み)
        自身.move(自身.基準 + QPoint(0, round(16 * (1 - 進み))))

    def 動きを完了(自身):
        自身.setGraphicsEffect(None)
        if 自身.退場中:
            自身.一覧.取り除く(自身)
        else:
            自身.表示率 = 1.0
            自身.move(自身.基準)

    def 寿命を再開(自身):
        if 自身.水準 != "ERROR" and not 自身.退場中 and 自身.isVisible() and not 自身.underMouse():
            自身.寿命.start()

    def enterEvent(自身, イベント):
        自身.寿命.stop()
        super().enterEvent(イベント)

    def leaveEvent(自身, イベント):
        自身.寿命を再開()
        super().leaveEvent(イベント)


class 画面通知(QObject):
    def __init__(自身, 画面, ログへ, *, ステータスバー=None):
        super().__init__(画面)
        自身.画面 = 画面
        自身.ログへ = ログへ
        自身.ステータスバー = ステータスバー
        自身.カード = []
        画面.installEventFilter(自身)

    def 表示(自身, 本文, 水準, *, 操作=None):
        if 水準 not in ("ERROR", "WARNING", "UPDATE"):
            水準 = "INFO"
        if len(自身.カード) == 3:
            最古 = next((カード for カード in 自身.カード if カード.水準 != "ERROR"), 自身.カード[0])
            自身.取り除く(最古)
        カード = 通知カード(自身, 本文, 水準, 操作)
        自身.カード.append(カード)
        自身.配置する()
        カード.表示する()

    def 取り除く(自身, カード):
        自身.カード.remove(カード)
        カード.動き.stop()
        カード.寿命.stop()
        カード.hide()
        カード.deleteLater()
        自身.配置する()

    def 配置する(自身):
        画面 = 自身.画面
        幅 = min(385, max(160, 画面.width() - 32))
        下端 = (自身.ステータスバー.geometry().top() if 自身.ステータスバー is not None
              else 画面.contentsRect().bottom() - 42) - 12
        for カード in reversed(自身.カード):
            高さ = カード.layout().totalHeightForWidth(幅)
            カード.resize(幅, 高さ if 高さ >= 0 else カード.sizeHint().height())
            カード.基準 = QPoint(画面.width() - 幅 - 16, 下端 - カード.height())
            カード.move(カード.基準 + QPoint(0, round(16 * (1 - カード.表示率))))
            下端 = カード.基準.y() - 8

    def eventFilter(自身, 部品, イベント):
        if イベント.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            自身.配置する()
            for カード in 自身.カード:
                カード.raise_()
                if イベント.type() == QEvent.Type.Show:
                    カード.寿命を再開()
        elif イベント.type() == QEvent.Type.Hide:
            for カード in 自身.カード:
                カード.寿命.stop()
        return False
