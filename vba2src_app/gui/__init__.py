"""GUIの起動時だけQtを読み込む。"""


def app_icon():
    from pathlib import Path

    from PySide6.QtGui import QIcon

    return QIcon(str(Path(__file__).resolve().parents[1] / "assets/fontawesome/app.ico"))


def GUIを起動(ページ="extract", パス一覧=(), 比較フォルダ=None, モード="自動", 実行=False, *, 再起動=False):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from .instance import 起動受付
    from .launcher import 起動完了を通知
    from .style import 基本スタイル
    from .window import メイン画面

    アプリ = QApplication([])
    アプリ.setApplicationName("VBA2SRC")
    受付 = None
    if not (パス一覧 or 比較フォルダ or ページ != "extract" or 実行):
        受付 = 起動受付(アプリ)
        if not 受付.開始(再起動=再起動):
            return 1 if 再起動 else 0
        アプリ.aboutToQuit.connect(受付.終了)
    基本スタイル(アプリ)
    アイコン = app_icon()
    アプリ.setWindowIcon(アイコン)
    画面 = メイン画面()
    if 受付 is not None:
        受付.表示要求を受ける(画面.ウィンドウを表示)
    画面.常駐を開始(アイコン)
    # 初回のページ構築がタブのアニメーションに割り込まないよう、表示前に済ませる。
    for 番号 in range(1, 5):  # Noteは初めて選択したときだけ生成する。
        画面.ページを準備(番号)
    画面.show()
    起動内容を反映(画面, ページ, パス一覧, 比較フォルダ, モード, 実行)
    QTimer.singleShot(0, 起動完了を通知)
    QTimer.singleShot(0, 画面.更新.リリース日時を取得)
    アプリ.aboutToQuit.connect(画面.更新.中断する)
    if 画面.設定の問題:
        QTimer.singleShot(0, 画面.設定の復旧を案内)
    return アプリ.exec()


def 起動内容を反映(画面, ページ, パス一覧, 比較フォルダ, モード, 実行):
    番号 = {"extract": 0, "compare": 1, "search": 2}[ページ]
    画面.ナビボタン.button(番号).click()
    if 番号 == 0:
        if パス一覧:
            画面.対象.setText(パス一覧[0])
        return
    対象 = 画面.一括[番号 - 1]
    if 番号 == 1:
        対象.比較モード.setCurrentText(モード)
    if 比較フォルダ:
        対象.比較結果を開く(比較フォルダ)
    elif パス一覧:
        if 番号 == 2:
            対象.入力方式.setCurrentIndex(1)
        対象.ファイル一覧.setPlainText("\n".join(パス一覧))
    if 実行:
        対象.開始()
