"""GUIの起動時だけQtを読み込む。"""


def GUIを起動(ページ="extract", パス一覧=(), 比較フォルダ=None, モード="自動", 実行=False):
    from pathlib import Path

    from PySide6.QtCore import QStandardPaths, Qt
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .. import __version__
    from .instance import 起動受付, 起動要求
    from .style import 基本スタイル

    アプリ = QApplication([])
    アプリ.setApplicationName("VBA2SRC")
    基本スタイル(アプリ)
    アイコン = QIcon(str(Path(__file__).resolve().parents[1] / "assets/fontawesome/app.ico"))
    アプリ.setWindowIcon(アイコン)
    要求 = 起動要求(ページ, tuple(str(Path(パス).absolute()) for パス in パス一覧),
               str(Path(比較フォルダ).absolute()) if 比較フォルダ else None, モード, 実行)
    保存先 = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    段階 = "起動受付用フォルダの準備"
    対象 = 保存先
    try:
        受付 = 起動受付(保存先, アプリ)
        段階 = "起動ロックの取得と起動受付"
        対象 = 受付.ロックパス
        if not 受付.起動する(要求):
            return 0
    except (OSError, RuntimeError) as 例外:
        番号 = getattr(例外, "winerror", None) or getattr(例外, "errno", None)
        詳細 = (
            f"VBA2SRC {__version__}\n処理: {段階}\n"
            f"対象: {getattr(例外, 'filename', None) or 対象}\n"
            f"エラー番号: {番号 if 番号 is not None else '取得できませんでした'}\n"
            f"詳細: {例外}"
        )
        案内 = QMessageBox(QMessageBox.Icon.Critical, "VBA2SRCの起動", 詳細, QMessageBox.StandardButton.Close)
        案内.setTextFormat(Qt.TextFormat.PlainText)
        コピー = 案内.addButton("詳細をコピー", QMessageBox.ButtonRole.ActionRole)
        while True:
            案内.exec()
            if 案内.clickedButton() != コピー:
                break
            アプリ.clipboard().setText(詳細)
        return 1

    try:
        return _主画面を実行(アプリ, 受付, アイコン, 要求)
    finally:
        受付.閉じる()


def _主画面を実行(アプリ, 受付, アイコン, 要求):
    from collections import deque

    from PySide6.QtCore import QTimer

    from .window import メイン画面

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
    起動内容を反映(画面, 要求)
    if 画面.設定の問題:
        QTimer.singleShot(0, 画面.設定の復旧を案内)
    return アプリ.exec()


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
