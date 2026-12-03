"""GUIの起動時だけQtを読み込む。"""


def GUIを起動(ページ="extract", パス一覧=(), 比較フォルダ=None, モード="自動", 実行=False):
    from collections import deque
    from pathlib import Path

    from PySide6.QtCore import QStandardPaths, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .instance import 起動受付, 起動要求
    from .style import 基本スタイル
    from .window import メイン画面

    アプリ = QApplication([])
    アプリ.setApplicationName("VBA2SRC")
    基本スタイル(アプリ)
    アイコン = QIcon(str(Path(__file__).resolve().parents[1] / "assets/fontawesome/app.ico"))
    アプリ.setWindowIcon(アイコン)
    要求 = 起動要求(ページ, tuple(str(Path(パス).absolute()) for パス in パス一覧),
               str(Path(比較フォルダ).absolute()) if 比較フォルダ else None, モード, 実行)
    try:
        受付 = 起動受付(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation), アプリ)
        if not 受付.起動する(要求):
            return 0
    except (OSError, RuntimeError) as 例外:
        QMessageBox.critical(None, "VBA2SRCの起動", str(例外))
        return 1

    画面 = メイン画面()
    画面.常駐を開始(アイコン)
    待ち一覧 = deque()
    待機 = QTimer(画面, interval=80)

    def 次を開く():
        if 画面.処理中 or 画面.終了予約:
            return
        if 待ち一覧:
            起動内容を反映(画面, 待ち一覧.popleft())
        if not 待ち一覧:
            待機.stop()

    def 受信(新しい要求):
        画面.ウィンドウを表示()
        if 新しい要求.ページ != "extract" or 新しい要求.パス一覧:
            待ち一覧.append(新しい要求)
            待機.start()
            次を開く()

    待機.timeout.connect(次を開く)
    受付.要求受信.connect(受信)
    画面.show()
    try:
        起動内容を反映(画面, 要求)
        return アプリ.exec()
    finally:
        受付.閉じる()


def 起動内容を反映(画面, 要求):
    番号 = {"extract": 0, "compare": 1, "search": 2}[要求.ページ]
    画面.ナビボタン.button(番号).click()
    if 番号 == 0:
        if 要求.パス一覧:
            画面.対象.setText(要求.パス一覧[0])
        return
    対象 = 画面.一括[番号 - 1]
    if 番号 == 1:
        対象.比較モード.setCurrentText(要求.モード)
    if 要求.比較フォルダ:
        対象.比較結果を開く(要求.比較フォルダ)
    elif 要求.パス一覧:
        if 番号 == 2:
            対象.入力方式.setCurrentIndex(1)
        対象.ファイル一覧.setPlainText("\n".join(要求.パス一覧))
    if 要求.実行:
        対象.開始()
