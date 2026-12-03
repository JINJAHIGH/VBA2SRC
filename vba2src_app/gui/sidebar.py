"""固定表示と左端からの一時表示を、同じサイドバーで切り替える。"""

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .icon_button import 丸アイコンボタン
from .widgets import パネル, ラベル, 横並び


class サイドバー(QWidget):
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
        自身.端 = QWidget(自身)
        自身.待機 = QTimer(自身)
        自身.待機.setSingleShot(True)
        自身.待機.setInterval(160)
        自身.待機.timeout.connect(自身.一時表示を閉じる)
        自身.欄.installEventFilter(自身)
        自身.端.installEventFilter(自身)
        自身.配置を更新()

    def 配置を更新(自身):
        幅 = 188
        # 一時表示中も余白の幅は一定。本文をリフローさせず、サイドバーだけを重ねる。
        自身.余白.setFixedWidth(幅 if 自身.固定 else 36)
        自身.開く.move(6, 9)
        自身.開く.setVisible(not 自身.固定 and not 自身.一時表示)
        自身.欄.setGeometry(0, 0, 幅, 自身.height())
        自身.欄.setVisible(自身.固定 or 自身.一時表示)
        自身.欄.raise_()
        自身.端.setGeometry(0, 0, 5, 自身.height())
        自身.端.setVisible(not 自身.固定 and not 自身.一時表示)
        自身.端.raise_()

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
        自身.一時表示 = True
        自身.待機.stop()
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
        自身.配置を更新()

    def showEvent(自身, イベント):
        super().showEvent(イベント)
        自身.window().installEventFilter(自身)

    def eventFilter(自身, 部品, イベント):
        種類 = イベント.type()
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
