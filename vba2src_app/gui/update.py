"""共有フォルダをバックグラウンドで確認し、更新を案内する。"""

from threading import Event, Thread

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from ..release import リリース設定を読む, 更新用PowerShell, 配布状況


class 更新確認(QObject):
    確認間隔分 = 5
    完了 = Signal(object, str)

    def __init__(self, 画面):
        super().__init__(画面)
        self.画面 = 画面
        self.確認中 = False
        self.手動 = False
        self.通知済み = None
        self.完了.connect(self.結果を表示)
        self.タイマー = QTimer(self)
        self.タイマー.timeout.connect(self.確認する)
        self.タイマー.start(self.確認間隔分 * 60_000)

    def 中断する(self):
        if self.確認中:
            self.中断.set()

    def 他の処理中(self):
        return self.画面.処理中 or self.画面.終了予約 or (
            self.画面.Git is not None and self.画面.Git.プレビュー処理中()
        )

    def 確認する(self, *, 手動=False):
        if self.他の処理中():
            if 手動:
                self.通知先().表示("処理が完了してからアップデートを確認してください。", "INFO")
            return
        self.手動 |= 手動
        if self.確認中:
            return
        self.中断 = Event()
        self.確認中 = True

        def 読む():
            try:
                フォルダ, _ = リリース設定を読む()
                _, 最新版 = 配布状況(フォルダ, self.中断)
                案内 = "リリース先フォルダが設定されていません。" if フォルダ is None else ""
            except (ValueError, OSError) as 例外:
                最新版, 案内 = None, f"アップデートを確認できませんでした。{例外}"
            self.完了.emit(最新版, 案内)

        Thread(target=読む, daemon=True).start()

    def 結果を表示(self, 最新版, 案内):
        手動 = self.手動
        self.手動 = self.確認中 = False
        if self.中断.is_set() or self.他の処理中():
            return
        通知 = self.通知先()
        if 最新版 and (手動 or 最新版.バージョン != self.通知済み):
            self.通知済み = 最新版.バージョン
            通知.表示(f"VBA2SRC {最新版.バージョン} を利用できます。", "UPDATE",
                     操作=("再起動", lambda: self.再起動する(最新版)))
        elif 手動:
            通知.表示(案内 or "現在のバージョンは最新です。", "INFO")

    def 通知先(self):
        設定 = QApplication.activeModalWidget()
        return getattr(設定, "情報通知", self.画面.画面通知)

    def 再起動する(self, 版):
        self.画面.更新先 = 版.パス
        self.画面.終了する()

    def 最新版を起動(self, パス):
        try:
            更新用PowerShell(
                "Start-Process -FilePath $env:VBA2SRC_UPDATE -ArgumentList '--after-update' -ErrorAction Stop",
                {"VBA2SRC_UPDATE": str(パス), "PYINSTALLER_RESET_ENVIRONMENT": "1"},
            )
        except OSError as 例外:
            self.通知先().表示(f"新版を起動できませんでした。{例外}", "ERROR")
            return False
        return True
