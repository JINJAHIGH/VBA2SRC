"""共有フォルダをバックグラウンドで確認し、更新を案内する。"""

import os
import subprocess
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from threading import Event, Thread

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from ..paths import 日本時間
from ..preferences import 設定を保存
from ..release import ランチャー名, リリース設定を読む, 現在版の日時, 配布状況


class 更新確認(QObject):
    日時変更 = Signal(str)
    日時取得完了 = Signal(str)
    完了 = Signal(object, str)
    手動結果 = Signal(str, str, object)

    def __init__(self, 画面):
        super().__init__(画面)
        self.画面 = 画面
        self.確認中 = False
        self.手動 = False
        self.通知済み = None
        self.完了.connect(self.結果を表示)
        self.タイマー = QTimer(self)
        self.タイマー.timeout.connect(self.確認する)
        self.設定を反映(画面.設定)
        self.日時表示 = "リリース日時  確認中…"
        self.日時中断 = Event()
        self.日時取得完了.connect(self.日時を記録)

    def 設定を反映(self, 設定):
        間隔 = 60 * 60_000
        if not 設定.自動更新確認:
            self.タイマー.stop()
            if self.通知済み is not None:
                self.画面.画面通知.更新通知を消す()
                self.通知済み = None
            if self.確認中 and not self.手動:
                self.中断.set()
        elif not self.タイマー.isActive() or self.タイマー.interval() != 間隔:
            self.タイマー.start(間隔)

    def 日時を記録(self, 表示):
        if self.日時中断.is_set():
            if not self.画面.終了予約:
                QTimer.singleShot(2000, self.リリース日時を取得)
            return
        self.日時表示 = 表示
        self.日時変更.emit(表示)

    def リリース日時を取得(self):
        if self.画面.終了予約:
            return
        if self.他の処理中():
            QTimer.singleShot(2000, self.リリース日時を取得)
            return
        self.日時中断.clear()

        def 読む():
            日時 = "未確認"
            try:
                フォルダ, _ = リリース設定を読む()
                秒 = 現在版の日時(フォルダ, self.日時中断)
                if 秒:
                    日時 = datetime.fromtimestamp(int(秒), 日本時間).strftime("%Y/%m/%d %H:%M")
            except (OSError, ValueError, OverflowError) as error:
                self.画面.実行ログ.例外("設定", error)
            self.日時取得完了.emit(f"リリース日時  {日時}")

        Thread(target=読む, daemon=True).start()

    def 中断する(self):
        self.日時中断.set()
        if self.確認中:
            self.中断.set()

    def 他の処理中(self):
        return self.画面.処理中 or self.画面.終了予約 or (
            self.画面.Git is not None and self.画面.Git.プレビュー処理中()
        )

    def 確認する(self, *, 手動=False):
        if self.他の処理中():
            if 手動:
                self.手動結果.emit("circle-exclamation", "処理が完了してからアップデートを確認してください。", None)
            return
        if 手動:
            self.手動結果.emit("magnifying-glass", "確認中…", None)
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
                self.画面.実行ログ.例外("設定", 例外)
                最新版, 案内 = None, f"アップデートを確認できませんでした。{例外}"
            self.完了.emit(最新版, 案内)

        Thread(target=読む, daemon=True).start()

    def 結果を表示(self, 最新版, 案内):
        手動 = self.手動
        self.手動 = self.確認中 = False
        if self.中断.is_set() or self.他の処理中():
            if 手動:
                self.手動結果.emit("circle-exclamation", "確認を中断しました。もう一度お試しください。", None)
            return
        if 手動:
            if 最新版:
                self.手動結果.emit("arrow-up", f"VBA2SRC {最新版.バージョン} を利用できます。", 最新版)
            else:
                self.手動結果.emit("circle-exclamation" if 案内 else "circle-check",
                                 案内 or "現在のバージョンは最新です。", None)
            return
        通知 = self.通知先()
        if 最新版 and 最新版.バージョン != self.通知済み:
            self.通知済み = 最新版.バージョン
            self.画面.画面通知.更新通知を消す()
            message = f"VBA2SRC {最新版.バージョン} を利用できます。"
            if not self.画面.isVisible() and self.画面.トレイ:
                self.画面.トレイ.showMessage("VBA2SRC", message)
            通知.表示(message, "UPDATE", 操作=[
                ("再起動", lambda: self.再起動する(最新版)),
                ("無視", self.無視),
                ("今後表示しない", self.停止),
            ])

    def 無視(self):
        self.通知済み = None

    def 停止(self):
        設定 = replace(self.画面.設定, 自動更新確認=False)
        try:
            設定を保存(設定)
        except OSError as error:
            self.画面.実行ログ.例外("設定", error)
            self.通知先().表示(f"設定を保存できませんでした。{error}", "ERROR")
            return
        self.画面.設定を反映(設定, 通知=False)
        dialog = QApplication.activeModalWidget()
        if hasattr(dialog, "自動更新確認"):
            dialog.自動更新確認.setChecked(False)
            dialog.保存済み = 設定
        self.通知済み = None

    def 通知先(self):
        設定 = QApplication.activeModalWidget()
        return getattr(設定, "情報通知", self.画面.画面通知)

    def 再起動する(self, 版):
        self.画面.更新先 = 版.パス
        self.画面.終了する()

    def 最新版を起動(self, パス):
        try:
            _, 配布先 = リリース設定を読む()
            ランチャー = (配布先 if 配布先 is not None else Path(パス).parent) / ランチャー名
            if not ランチャー.is_file():
                raise OSError(f"起動用ランチャーが見つかりません。配布フォルダを確認してください。{ランチャー}")
            # CMDの引用文字列へパスを埋め込まない。遅延展開も無効にして共有パスを保持する。
            コマンド = str(Path(os.environ["SystemRoot"]) / "System32/cmd.exe")
            subprocess.Popen(
                f'"{コマンド}" /d /v:off /s /c ""%VBA2SRC_UPDATE_LAUNCHER%" --after-update"',
                env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1",
                     "VBA2SRC_UPDATE_LAUNCHER": str(ランチャー)},
                creationflags=subprocess.CREATE_NEW_CONSOLE,
                close_fds=True,
            )
        except (OSError, ValueError) as 例外:
            self.画面.実行ログ.例外("設定", 例外)
            self.通知先().表示(f"新版を起動できませんでした。{例外}", "ERROR")
            return False
        return True
