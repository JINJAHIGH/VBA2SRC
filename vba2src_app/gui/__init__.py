"""引数なしの場合にだけQtを読み込む。"""


def GUIを起動():
    from PySide6.QtWidgets import QApplication

    from .style import 基本スタイル
    from .window import メイン画面

    アプリ = QApplication([])
    アプリ.setApplicationName("VBA2SRC")
    基本スタイル(アプリ)
    画面 = メイン画面()
    画面.show()
    return アプリ.exec()
