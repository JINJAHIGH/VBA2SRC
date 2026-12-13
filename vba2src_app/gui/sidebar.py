"""固定表示と左端からの一時表示を、同じサイドバーで切り替える。"""

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QWidget

from .. import __version__
from .icon_button import 丸アイコンボタン
from .motion import 動きを開始
from .widgets import パネル, ラベル, 横並び


class サイドバー(QWidget):
    幅 = 188
    折りたたみ幅 = 36

    def __init__(self, ページ, 外観切替):
        super().__init__()
        self.固定 = True
        self.一時表示 = False
        配置 = QHBoxLayout(self)
        配置.setContentsMargins(0, 0, 0, 0)
        配置.setSpacing(0)
        self.余白 = QWidget()
        配置.addWidget(self.余白)
        配置.addWidget(ページ, 1)

        self.欄, self.ナビ = パネル(余白=12, 種類="sidebar")
        self.欄.setParent(self)
        self.選択中 = None
        self.選択背景 = QFrame(self.欄)
        self.選択背景.setObjectName("navigationIndicator")
        self.選択背景.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.選択背景.hide()
        self.選択移動 = QPropertyAnimation(self.選択背景, b"geometry", self, duration=240)
        self.選択移動.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.外観 = 丸アイコンボタン(
            "sun", "ダークモードに切り替える", 外観切替, アイコンサイズ=16, ボタンサイズ=30,
        )
        self.閉じる = 丸アイコンボタン(
            "angles-left", "サイドバーを折りたたむ", self.固定を切り替える,
            アイコンサイズ=13, ボタンサイズ=24,
        )
        横並び(self.ナビ, None, self.閉じる)
        アイコン = ラベル("")
        アイコン.setPixmap(QApplication.windowIcon().pixmap(30, 30))
        self.ナビ.addWidget(アイコン, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.ナビ.addWidget(ラベル("VBA2SRC", "brand"), alignment=Qt.AlignmentFlag.AlignHCenter)
        self.バージョン = ラベル(f"v{__version__}", "sidebarVersion")

        self.開く = 丸アイコンボタン(
            "table-columns", "サイドバーを表示する", self.ボタンから表示する,
            アイコンサイズ=13, ボタンサイズ=24,
        )
        self.開く.setParent(self.余白)
        self.開く.move(6, 9)
        self.端 = QWidget(self)
        self.幅ハンドル = QWidget(self.欄)
        self.幅ハンドル.setCursor(Qt.CursorShape.SplitHCursor)
        self.幅ハンドル.setToolTip("ドラッグしてサイドバーの幅を調整")
        self.幅ハンドル.installEventFilter(self)
        self.ドラッグ開始 = None
        self.動き = QVariantAnimation(self)
        self.動き.setDuration(250)
        self.動き.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.動き.setStartValue(0.0)
        self.動き.setEndValue(1.0)
        self.動き.valueChanged.connect(self.途中の位置を表示)
        self.動き.finished.connect(self.配置を確定)
        self.待機 = QTimer(self)
        self.待機.setSingleShot(True)
        self.待機.setInterval(160)
        self.待機.timeout.connect(self.一時表示を閉じる)
        self.欄.installEventFilter(self)
        self.端.installEventFilter(self)
        self.余白.installEventFilter(self)
        self.寸法を更新()
        self.配置を更新()

    def 配置を更新(self):
        self.動き.stop()
        表示 = self.固定 or self.一時表示
        self.開始位置 = (self.欄.x(), self.余白.minimumWidth())
        # 一時表示中は余白を保ち、本文の上でサイドバーだけを動かす。
        self.終了位置 = (0 if 表示 else -self.幅, self.幅 if self.固定 else self.折りたたみ幅)
        self.開く.setVisible(not 表示)
        if not self.isVisible() or self.開始位置 == self.終了位置:
            self.配置を確定()
            return
        self.端.hide()
        self.欄.show()
        self.欄.raise_()
        動きを開始(self.動き)

    def 外観を表示(self, ダーク, *, アニメーション=True):
        アイコン, 名前 = ("moon", "ライトモードに切り替える") if ダーク else ("sun", "ダークモードに切り替える")
        self.外観.表示を設定(アイコン, 名前, 交換時間=300 if アニメーション else 0, 回転=90)

    def ナビ選択を表示(self, ボタン):
        if self.選択中 is not None:
            self.選択中.removeEventFilter(self)
        self.選択中 = ボタン
        ボタン.installEventFilter(self)
        self.選択移動.stop()
        位置 = ボタン.geometry()
        if self.選択背景.isVisible():
            start = self.選択背景.geometry()
            self.選択移動.setStartValue(start)
            mid = 位置.translated(0, (start.y() - 位置.y()) // 2)
            stretch = min(7, abs(start.y() - 位置.y()) // 7)
            self.選択移動.setKeyValueAt(0.5, mid.adjusted(2, -stretch, -2, stretch))
            self.選択移動.setEndValue(位置)
            動きを開始(self.選択移動)
        else:
            self.選択背景.setGeometry(位置)
            self.選択背景.show()
            self.選択背景.lower()

    def 途中の位置を表示(self, 進み具合):
        開始X, 開始幅 = self.開始位置
        終了X, 終了幅 = self.終了位置
        self.欄.move(round(開始X + (終了X - 開始X) * 進み具合), 0)
        self.余白.setFixedWidth(round(開始幅 + (終了幅 - 開始幅) * 進み具合))

    def 配置を確定(self):
        self.途中の位置を表示(1.0)
        表示 = self.固定 or self.一時表示
        self.欄.setVisible(表示)
        self.端.setVisible(not 表示)
        self.端.raise_()

    def 寸法を更新(self):
        self.欄.resize(self.幅, self.height())
        self.幅ハンドル.setGeometry(self.幅 - 6, 0, 6, self.height())
        self.幅ハンドル.raise_()
        self.端.setGeometry(0, 0, 5, self.height())

    def 固定を切り替える(self):
        self.固定 = not self.固定
        self.一時表示 = False
        self.待機.stop()
        アイコン, 名前 = (
            ("angles-left", "サイドバーを折りたたむ") if self.固定 else ("thumbtack", "サイドバーを固定")
        )
        self.閉じる.表示を設定(アイコン, 名前, 傾き=0 if self.固定 else 32)
        self.配置を更新()
        if not self.固定:
            self.開く.setFocus()

    def 一時表示する(self):
        self.待機.stop()
        if self.固定 or self.一時表示:
            return
        self.一時表示 = True
        self.配置を更新()

    def ボタンから表示する(self):
        self.一時表示する()
        self.閉じる.setFocus()

    def 一時表示を閉じる(self):
        if not self.固定 and not self.欄.underMouse():
            フォーカスを戻す = self.欄.isAncestorOf(self.focusWidget())
            self.一時表示 = False
            self.配置を更新()
            if フォーカスを戻す:
                self.開く.setFocus()

    def resizeEvent(self, イベント):
        super().resizeEvent(イベント)
        self.寸法を更新()

    def showEvent(self, イベント):
        super().showEvent(イベント)
        self.window().installEventFilter(self)

    def eventFilter(self, 部品, イベント):
        種類 = イベント.type()
        if 部品 is self.幅ハンドル:
            if 種類 == QEvent.Type.MouseButtonPress and イベント.button() == Qt.MouseButton.LeftButton:
                self.動き.stop()
                self.ドラッグ開始 = イベント.globalPosition().x(), self.幅
                return True
            if 種類 == QEvent.Type.MouseMove and self.ドラッグ開始 is not None:
                位置, 幅 = self.ドラッグ開始
                self.幅 = max(165, min(360, round(幅 + イベント.globalPosition().x() - 位置)))
                self.寸法を更新()
                self.余白.setFixedWidth(self.幅 if self.固定 else self.折りたたみ幅)
                return True
            if 種類 in (QEvent.Type.MouseButtonRelease, QEvent.Type.UngrabMouse):
                self.ドラッグ開始 = None
        if 部品 is self.選択中 and 種類 in (QEvent.Type.Move, QEvent.Type.Resize):
            if self.選択移動.state() == QPropertyAnimation.State.Running:
                self.選択移動.setEndValue(部品.geometry())
            else:
                self.選択背景.setGeometry(部品.geometry())
        if (種類 == QEvent.Type.MouseButtonDblClick and 部品 in (self.欄, self.余白, self.端)
                and イベント.button() == Qt.MouseButton.LeftButton
                and 部品.childAt(イベント.position().toPoint()) is None):
            self.固定を切り替える()
            return True
        if 部品 is self.端 and 種類 == QEvent.Type.Enter and not self.固定:
            self.一時表示する()
        elif self.一時表示 and 部品 is self.window() and 種類 == QEvent.Type.Leave:
            self.待機.start(500)
        elif 部品 is self.欄 and self.一時表示:
            if 種類 == QEvent.Type.Leave:
                画面 = self.window()
                画面内 = 画面.rect().contains(画面.mapFromGlobal(QCursor.pos()))
                self.待機.start(160 if 画面内 else 500)
            elif 種類 == QEvent.Type.Enter:
                self.待機.stop()
        return super().eventFilter(部品, イベント)
