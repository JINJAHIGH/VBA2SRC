"""GUIの起動時だけQtを読み込む。"""


def GUIを起動(ページ="extract", パス一覧=(), 比較フォルダ=None, モード="自動", 実行=False):
    from PySide6.QtWidgets import QApplication

    from .style import 基本スタイル
    from .window import メイン画面

    アプリ = QApplication([])
    アプリ.setApplicationName("VBA2SRC")
    基本スタイル(アプリ)
    画面 = メイン画面()
    画面.show()
    if ページ == "extract":
        if パス一覧:
            画面.対象.setText(パス一覧[0])
    else:
        番号 = 1 if ページ == "compare" else 2
        画面.ナビボタン.button(番号).click()
        対象 = 画面.一括[番号 - 1]
        if ページ == "compare":
            対象.比較モード.setCurrentText(モード)
        if 比較フォルダ:
            対象.比較結果を開く(str(比較フォルダ))
        elif パス一覧:
            if ページ == "search":
                対象.入力方式.setCurrentIndex(1)
            対象.ファイル一覧.setPlainText("\n".join(パス一覧))
        if 実行:
            対象.開始()
    return アプリ.exec()
