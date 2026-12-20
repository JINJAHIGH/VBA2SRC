"""実行前の確認を、画面全体をぼかしたウィンドウ内のカードで表示する。"""

from html import escape

from PySide6.QtCore import QEasingCurve, QEvent, QEventLoop, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsBlurEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from .motion import 動きを開始


class 暗幕(QWidget):
    def __init__(self, 親):
        super().__init__(親)
        self.濃さ = 0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        with QPainter(self) as 筆:
            筆.fillRect(self.rect(), QColor(10, 14, 24, round(105 * self.濃さ)))


class 画面内確認(QWidget):
    """トップレベル窓を作らず、親画面への入力を遮断して結果を返す。"""

    def __init__(self, 親, タイトル, 本文, *, 選択肢=None, 照合=None, 注意=""):
        self.ホスト = 親.window()
        self.元のフォーカス = QApplication.focusWidget()
        背景 = self.ホスト.grab()
        super().__init__(self.ホスト)
        self.setObjectName("executionConfirmation")
        self.setAccessibleName(タイトル)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.結果 = 0
        self.終了中 = False
        self.進み = 0.0
        self.ループ = None
        self.背景 = QLabel(self)
        self.背景.setPixmap(背景)
        self.背景.setScaledContents(True)
        self.背景.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.ぼかし = QGraphicsBlurEffect(self.背景)
        self.ぼかし.setBlurHints(QGraphicsBlurEffect.BlurHint.AnimationHint)
        self.背景.setGraphicsEffect(self.ぼかし)
        self.暗幕 = 暗幕(self)
        self.カード = QFrame(self)
        self.カード.setObjectName("confirmationCard")
        色 = self.ホスト.palette()
        面 = 色.color(QPalette.ColorRole.Base).name()
        文字 = 色.color(QPalette.ColorRole.Text).name()
        枠色 = 色.color(QPalette.ColorRole.Mid).name()
        self.カード.setStyleSheet(
            f"QFrame#confirmationCard {{ background: {面}; color: {文字}; border: 1px solid {枠色}; border-radius: 16px; }}"
        )
        配置 = QVBoxLayout(self.カード)
        配置.setContentsMargins(28, 24, 28, 24)
        配置.setSpacing(18)
        見出し = QLabel(タイトル)
        見出し.setTextFormat(Qt.TextFormat.PlainText)
        書体 = 見出し.font()
        書体.setPointSizeF(max(16, 書体.pointSizeF() + 4))
        書体.setBold(True)
        見出し.setFont(書体)
        見出し.setWordWrap(True)
        配置.addWidget(見出し)
        if 注意:
            注意欄 = QLabel(注意)
            注意欄.setWordWrap(True)
            注意欄.setTextFormat(Qt.TextFormat.PlainText)
            注意欄.setStyleSheet("background: #fff2cf; color: #704800; padding: 12px; border-radius: 8px;")
            配置.addWidget(注意欄)
        # Escape supplied paths/SQL before using rich text for readable line spacing.
        self.本文 = QLabel("<div>" + "".join(
            f'<p style="margin: 0 0 6px 0;">{escape(line) or "&nbsp;"}</p>' for line in 本文.splitlines()
        ) + "</div>")
        self.本文.setTextFormat(Qt.TextFormat.RichText)
        self.本文.setMargin(12)
        self.本文.setWordWrap(True)
        self.本文.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.本文.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        本文枠 = QScrollArea()
        本文枠.setFrameShape(QFrame.Shape.NoFrame)
        本文枠.setWidgetResizable(True)
        本文枠.setWidget(self.本文)
        本文枠.setMinimumHeight(min(340, max(90, len(本文.splitlines()) * 22)))
        配置.addWidget(本文枠, 1)
        self.照合 = 照合
        self.入力 = None
        if 照合 is not None:
            説明 = QLabel("実行するには、接続先のサーバーアドレスを入力してください。")
            説明.setWordWrap(True)
            配置.addWidget(説明)
            self.入力 = QLineEdit()
            self.入力.setObjectName("confirmationMatch")
            self.入力.setPlaceholderText(照合)
            self.入力.setAccessibleName("確認用サーバーアドレス")
            配置.addWidget(self.入力)
        操作 = QHBoxLayout()
        操作.setSpacing(12)
        操作.addStretch()
        self.ボタン一覧 = []
        for 文, 値, 強調 in (選択肢 or [("キャンセル", 0, False), ("実行する", 1, True)]):
            ボタン = QPushButton(文)
            ボタン.setAutoDefault(False)
            ボタン.setMinimumHeight(40)
            ボタン.setMinimumWidth(108)
            ボタン.setProperty("confirmationResult", 値)
            if 強調:
                ボタン.setObjectName("accent")
            if 照合 is not None and 値:
                ボタン.setEnabled(False)
                self.入力.textChanged.connect(lambda text, b=ボタン: b.setEnabled(text == self.照合))
            ボタン.clicked.connect(lambda checked=False, n=値: self.done(n))
            操作.addWidget(ボタン)
            self.ボタン一覧.append(ボタン)
        配置.addLayout(操作)
        self.動き = QVariantAnimation(self, duration=190)
        self.動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.動き.valueChanged.connect(self.進行)
        self.動き.finished.connect(self.動き終了)
        self.setGeometry(self.ホスト.rect())
        self.配置()

    def 配置(self):
        self.背景.setGeometry(self.rect())
        self.暗幕.setGeometry(self.rect())
        幅 = min(620, max(180, self.width() - 40))
        高さ = min(max(320, self.カード.sizeHint().height() + 40), max(120, self.height() - 40))
        self.カード.setGeometry((self.width() - 幅) // 2, (self.height() - 高さ) // 2 + round((1 - self.進み) * 18), 幅, 高さ)

    def 進行(self, 値):
        self.進み = 値
        self.ぼかし.setBlurRadius(10 * 値)
        self.暗幕.濃さ = 値
        self.暗幕.update()
        self.配置()

    def exec(self):
        アプリ = QApplication.instance()
        self.ループ = QEventLoop()
        ループ = self.ループ
        self.ホスト.destroyed.connect(ループ.quit)
        アプリ.installEventFilter(self)
        self.show()
        self.raise_()
        (self.入力 or self.ボタン一覧[0]).setFocus(Qt.FocusReason.OtherFocusReason)
        self.動き.setStartValue(0.0)
        self.動き.setEndValue(1.0)
        動きを開始(self.動き)
        try:
            ループ.exec()
            return self.結果 if isValid(self) else 0
        finally:
            if isValid(self):
                アプリ.removeEventFilter(self)
                self.動き.stop()
                self.hide()
                self.ホスト.destroyed.disconnect(ループ.quit)
                if self.元のフォーカス is not None and isValid(self.元のフォーカス):
                    self.元のフォーカス.setFocus(Qt.FocusReason.OtherFocusReason)
                # Detach after hiding so closing the owner cannot destroy a widget
                # which already has a deferred deletion queued by this nested loop.
                self.setParent(None)
                self.deleteLater()

    def done(self, 結果):
        if self.終了中 or (結果 and self.入力 is not None and self.入力.text() != self.照合):
            return
        self.結果 = 結果
        self.終了中 = True
        self.動き.stop()
        self.動き.setStartValue(self.進み)
        self.動き.setEndValue(0.0)
        self.動き.setDuration(140)
        動きを開始(self.動き)

    def 動き終了(self):
        if self.終了中 and self.ループ is not None:
            self.ループ.quit()

    def eventFilter(self, 部品, イベント):
        種類 = イベント.type()
        if 部品 is self.ホスト:
            if 種類 == QEvent.Type.Resize:
                self.setGeometry(self.ホスト.rect())
                self.配置()
            elif 種類 in (QEvent.Type.Close, QEvent.Type.Hide):
                self.結果 = 0
                self.ループ.quit()
        同じ窓 = isinstance(部品, QWidget) and 部品.window() is self.ホスト
        if not 同じ窓:
            return False
        内側 = 部品 is self or self.isAncestorOf(部品)
        if 種類 == QEvent.Type.KeyPress:
            if イベント.key() == Qt.Key.Key_Escape:
                self.done(0)
                return True
            if イベント.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                候補 = [x for x in ([self.入力] if self.入力 is not None else []) + self.ボタン一覧 if x.isEnabled()]
                if 候補:
                    現在 = QApplication.focusWidget()
                    番号 = 候補.index(現在) if 現在 in 候補 else -1
                    方向 = -1 if イベント.key() == Qt.Key.Key_Backtab or イベント.modifiers() & Qt.ShiftModifier else 1
                    候補[(番号 + 方向) % len(候補)].setFocus()
                return True
            # Enterで危険な操作を意図せず確定しない。Spaceはフォーカス中のボタンに任せる。
            if イベント.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                return True
        if 種類 in (QEvent.Type.Shortcut, QEvent.Type.ShortcutOverride):
            イベント.accept()
            return True
        if not 内側 and 種類 in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.MouseButtonPress,
                               QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel):
            return True
        return False


def 実行確認(親, タイトル, 本文, *, 実行名="実行する", 照合=None, 注意=""):
    return 画面内確認(親, タイトル, 本文, 選択肢=[("キャンセル", 0, False), (実行名, 1, True)],
                    照合=照合, 注意=注意).exec() == 1
