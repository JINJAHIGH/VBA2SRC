"""共有フォルダをバックグラウンドで確認し、更新を案内する。"""

import os
import subprocess
from threading import Thread

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from ..release import リリース設定を読む, 配布状況


class 更新確認(QObject):
    完了 = Signal(object, object, str)
    リリース日時を取得 = Signal(object)

    def __init__(自身, 画面):
        super().__init__(画面)
        自身.画面 = 画面
        自身.確認中 = False
        自身.手動 = False
        自身.通知済み = None
        自身.現在版 = None
        自身.完了.connect(自身.結果を表示)
        自身.タイマー = QTimer(自身, interval=3600000)
        自身.タイマー.timeout.connect(自身.確認する)
        自身.タイマー.start()

    def 確認する(自身, *, 手動=False):
        自身.手動 |= 手動
        if 自身.確認中:
            return
        自身.確認中 = True

        def 読む():
            try:
                フォルダ, _ = リリース設定を読む()
                現在版, 最新版 = 配布状況(フォルダ)
                案内 = "リリース先フォルダが設定されていません。" if フォルダ is None else ""
            except (ValueError, OSError) as 例外:
                現在版, 最新版, 案内 = None, None, f"アップデートを確認できませんでした。{例外}"
            自身.完了.emit(現在版, 最新版, 案内)

        Thread(target=読む, daemon=True).start()

    def 結果を表示(自身, 現在版, 最新版, 案内):
        手動 = 自身.手動
        自身.手動 = 自身.確認中 = False
        自身.現在版 = 現在版
        自身.リリース日時を取得.emit(現在版)
        通知 = 自身.通知先()
        if 最新版 and (手動 or 最新版.バージョン != 自身.通知済み):
            自身.通知済み = 最新版.バージョン
            通知.表示(f"VBA2SRC {最新版.バージョン} を利用できます。", "UPDATE",
                     操作=("再起動", lambda: 自身.再起動する(最新版)))
        elif 手動:
            通知.表示(案内 or "現在のバージョンは最新です。", "INFO")

    def 通知先(自身):
        設定 = QApplication.activeModalWidget()
        return getattr(設定, "情報通知", 自身.画面.画面通知)

    def 再起動する(自身, 版):
        自身.画面.更新先 = 版.パス
        自身.画面.終了する()

    def 最新版を起動(自身, パス):
        try:
            subprocess.Popen([str(パス), "--after-update"],
                             env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
        except OSError as 例外:
            自身.通知先().表示(f"新版を起動できませんでした。{例外}", "ERROR")
            return False
        return True
