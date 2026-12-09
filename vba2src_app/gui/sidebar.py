"""固定表示と左端からの一時表示を、同じサイドバーで切り替える。"""

from PySide6.QtCore import QEasingCurve, QEvent, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .icon_button import 丸アイコンボタン
from .widgets import パネル, ラベル, 横並び


class サイドバー(QWidget):
    幅 = 188
    折りたたみ幅 = 36

    def __init__(自身, ページ):
        super().__init__()
        自身.固定 = True
        自身.一時表示 = False
        配置 = QHBoxLayout(自身)
        配置.setContentsMargins(0, 0, 0, 0)
        配置.setSpacing(0)
        自身.余白 = QWidget()
        配置.addWidget(自身.余白)
        配置.addWidget(ページ, 1)

        自身.欄, 自身.ナビ = パネル(余白=12, 種類="sidebar")
        自身.欄.setParent(自身)
        自身.閉じる = 丸アイコンボタン(
            "angles-left", "サイドバーを折りたたむ", 自身.固定を切り替える,
            白背景=True, アイコンサイズ=13, ボタンサイズ=24,
        )
        横並び(自身.ナビ, ラベル("VBA2SRC", "brand"), None, 自身.閉じる)

        自身.開く = 丸アイコンボタン(
            "table-columns", "サイドバーを表示する", 自身.ボタンから表示する,
            白背景=True, アイコンサイズ=13, ボタンサイズ=24,
        )
        自身.開く.setParent(自身.余白)
        自身.開く.move(6, 9)
        自身.端 = QWidget(自身)
        自身.動き = QVariantAnimation(自身)
        自身.動き.setDuration(180)
        自身.動き.setEasingCurve(QEasingCurve.Type.InOutCubic)
        自身.動き.setStartValue(0.0)
        自身.動き.setEndValue(1.0)
        自身.動き.valueChanged.connect(自身.途中の位置を表示)
        自身.動き.finished.connect(自身.配置を確定)
        自身.待機 = QTimer(自身)
        自身.待機.setSingleShot(True)
        自身.待機.setInterval(160)
        自身.待機.timeout.connect(自身.一時表示を閉じる)
        自身.欄.installEventFilter(自身)
        自身.端.installEventFilter(自身)
        自身.余白.installEventFilter(自身)
        自身.寸法を更新()
        自身.配置を更新()

    def 配置を更新(自身):
        自身.動き.stop()
        表示 = 自身.固定 or 自身.一時表示
        自身.開始位置 = (自身.欄.x(), 自身.余白.minimumWidth())
        # 一時表示中は余白を保ち、本文の上でサイドバーだけを動かす。
        自身.終了位置 = (0 if 表示 else -自身.幅, 自身.幅 if 自身.固定 else 自身.折りたたみ幅)
        自身.開く.setVisible(not 表示)
        if not 自身.isVisible() or 自身.開始位置 == 自身.終了位置:
            自身.配置を確定()
            return
        自身.端.hide()
        自身.欄.show()
        自身.欄.raise_()
        自身.動き.start()

    def 途中の位置を表示(自身, 進み具合):
        開始X, 開始幅 = 自身.開始位置
        終了X, 終了幅 = 自身.終了位置
        自身.欄.move(round(開始X + (終了X - 開始X) * 進み具合), 0)
        自身.余白.setFixedWidth(round(開始幅 + (終了幅 - 開始幅) * 進み具合))

    def 配置を確定(自身):
        自身.途中の位置を表示(1.0)
        表示 = 自身.固定 or 自身.一時表示
        自身.欄.setVisible(表示)
        自身.端.setVisible(not 表示)
        自身.端.raise_()

    def 寸法を更新(自身):
        自身.欄.resize(自身.幅, 自身.height())
        自身.端.setGeometry(0, 0, 5, 自身.height())

    def 固定を切り替える(自身):
        自身.固定 = not 自身.固定
        自身.一時表示 = False
        自身.待機.stop()
        アイコン, 名前 = (
            ("angles-left", "サイドバーを折りたたむ") if 自身.固定 else ("thumbtack", "サイドバーを固定")
        )
        自身.閉じる.表示を設定(アイコン, 名前, 傾き=0 if 自身.固定 else 32)
        自身.配置を更新()
        if not 自身.固定:
            自身.開く.setFocus()

    def 一時表示する(自身):
        自身.待機.stop()
        if 自身.固定 or 自身.一時表示:
            return
        自身.一時表示 = True
        自身.配置を更新()

    def ボタンから表示する(自身):
        自身.一時表示する()
        自身.閉じる.setFocus()

    def 一時表示を閉じる(自身):
        if not 自身.固定 and not 自身.欄.underMouse():
            フォーカスを戻す = 自身.欄.isAncestorOf(自身.focusWidget())
            自身.一時表示 = False
            自身.配置を更新()
            if フォーカスを戻す:
                自身.開く.setFocus()

    def resizeEvent(自身, イベント):
        super().resizeEvent(イベント)
        自身.寸法を更新()

    def showEvent(自身, イベント):
        super().showEvent(イベント)
        自身.window().installEventFilter(自身)

    def eventFilter(自身, 部品, イベント):
        種類 = イベント.type()
        if (種類 == QEvent.Type.MouseButtonDblClick and 部品 in (自身.欄, 自身.余白, 自身.端)
                and イベント.button() == Qt.MouseButton.LeftButton
                and 部品.childAt(イベント.position().toPoint()) is None):
            自身.固定を切り替える()
            return True
        if 部品 is 自身.端 and 種類 == QEvent.Type.Enter and not 自身.固定:
            自身.一時表示する()
        elif 自身.一時表示 and 部品 is 自身.window() and 種類 == QEvent.Type.Leave:
            自身.待機.start(500)
        elif 部品 is 自身.欄 and 自身.一時表示:
            if 種類 == QEvent.Type.Leave:
                画面 = 自身.window()
                画面内 = 画面.rect().contains(画面.mapFromGlobal(QCursor.pos()))
                自身.待機.start(160 if 画面内 else 500)
            elif 種類 == QEvent.Type.Enter:
                自身.待機.stop()
        return super().eventFilter(部品, イベント)
