"""既定の保存先、外観、書体と既存の利用者設定を編集する。"""

import os
from dataclasses import replace
from datetime import datetime
from subprocess import SubprocessError

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QFont, QFontInfo
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFontComboBox,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
)

from .. import __version__
from ..paths import 日本時間
from ..preferences import GUI設定, 設定を保存
from .animated_widgets import タブウィジェット, チェックボックス
from .log_view import ログ画面
from .password_settings import 候補設定
from .startup import 自動起動の登録を書き込む, 自動起動の登録を読む
from .style import コード書体, 標準画面書体
from .taskbar import 通知領域設定を開く
from .toast import 画面通知
from .widgets import パス入力値, パス欄, パネル, ボタン, ラベル, 横並び


class 設定画面(QDialog):
    def __init__(自身, 親, 設定, 確定):
        super().__init__(親)
        自身.setWindowTitle("VBA2SRC | 設定")
        自身.resize(535, 430)
        自身.確定 = 確定
        自身.保存済み = 設定
        配置 = QVBoxLayout(自身)
        タブ = 自身.タブ = タブウィジェット()
        配置.addWidget(タブ, 1)
        基本, 内容 = パネル(余白=18)
        タブ.addTab(基本, "基本")
        解析, 解析内容 = パネル(余白=18)
        タブ.addTab(解析, "ファイル解析")
        自身.保護設定 = 候補設定(設定.VBA候補)
        タブ.addTab(自身.保護設定, "定型パスワード")
        自身.ログ = ログ画面(親.実行ログ, 別窓を開く=親.ログを開く)
        タブ.addTab(自身.ログ, "ログ")
        自身.保存先 = パス欄(解析内容, "既定の出力先フォルダ")
        解析内容.addWidget(ラベル("空欄の場合は対象ファイルと同じフォルダ", "hint"))
        自身.シートを含む = チェックボックス("Excelシートの内容を取得する")
        解析内容.addWidget(自身.シートを含む)
        自身.VBA保存差分を無視 = チェックボックス("ビルド毎に変わるVBA項目を無視する")
        解析内容.addWidget(自身.VBA保存差分を無視)
        解析内容.addStretch()
        自身.外観 = チェックボックス("ダークモード", 青=True)
        横並び(内容, ラベル("外観"), 自身.外観, None)
        自身.アニメーション = チェックボックス("アニメーションを有効にする", 青=True)
        内容.addWidget(自身.アニメーション)
        自身.書体欄 = []
        for 名前, 最小, 最大 in (("画面", 9, 14), ("コード", 8, 24)):
            書体 = QFontComboBox()
            書体.setMinimumWidth(215)
            サイズ = QSpinBox()
            サイズ.setRange(最小, 最大)
            サイズ.setSuffix(" pt")
            横並び(内容, ラベル(名前), 書体, サイズ, None)
            自身.書体欄.append((書体, サイズ))
        横並び(内容, ボタン("フォントを既定値に戻す", 自身.フォントを初期化), None)
        自身.自動起動 = None
        if os.name == "nt":
            自身.自動起動 = チェックボックス("PC立ち上げ時に起動")
            自身.自動起動.setToolTip("現在のユーザーがWindowsにサインインするとVBA2SRCを起動します。")
            内容.addWidget(自身.自動起動)
            try:
                自身.自動起動.setChecked(自動起動の登録を読む())
            except OSError:
                自身.自動起動.setEnabled(False)
                自身.自動起動.setToolTip("Windowsの自動起動設定を読み込めません。")
            横並び(内容, ボタン("通知領域の表示設定", 自身.通知領域の設定を開く), None)
            横並び(内容, ボタン("タスクバーに追加（開発中）", 自身.タスクバーへ追加), None)
        内容.addStretch()

        自身.案内 = ラベル("", "muted")
        自身.案内.setWordWrap(True)
        配置.addWidget(自身.案内)
        初期化ボタン = ボタン("すべて既定値に戻す", 自身.初期化)
        初期化ボタン.setObjectName("resetDefaults")
        横並び(配置, 初期化ボタン, None,
             ボタン("キャンセル", 自身.reject), ボタン("保存", 自身.保存, 強調=True))
        自身.設定を表示(設定)
        自身.外観.toggled.connect(自身.外観を変更)
        自身.通知 = 画面通知(自身, 自身.ログを選ぶ)
        自身.情報通知 = 自身.通知
        情報, 情報欄 = パネル(余白=26)
        情報欄.setAlignment(Qt.AlignmentFlag.AlignCenter)
        アイコン = ラベル("")
        アイコン.setPixmap(QApplication.windowIcon().pixmap(68, 68))
        中央 = Qt.AlignmentFlag.AlignHCenter
        情報欄.addWidget(アイコン, alignment=中央)
        情報欄.addWidget(ラベル("VBA2SRC", "heading"), alignment=中央)
        情報欄.addWidget(ラベル(f"バージョン {__version__}", "muted"), alignment=中央)
        自身.リリース日時 = ラベル("")
        情報欄.addWidget(自身.リリース日時, alignment=中央)
        確認 = ボタン("アップデートを確認", lambda: 親.更新.確認する(手動=True), 強調=True)
        情報欄.addWidget(確認, alignment=中央)
        タブ.addTab(情報, "情報")
        自身.リリース日時を表示(親.更新.現在版)
        親.更新.リリース日時を取得.connect(自身.リリース日時を表示)
        タブ.currentChanged.connect(lambda _: 親.更新.確認する() if タブ.currentWidget() is 情報 else None)

    def リリース日時を表示(自身, 版):
        日時 = datetime.fromtimestamp(版.作成時刻, 日本時間).strftime("%Y/%m/%d %H:%M") if 版 else "取得できません"
        自身.リリース日時.setText(f"リリース日時  {日時}")

    def ログを選ぶ(自身):
        自身.タブ.setCurrentWidget(自身.ログ)

    def エラーを表示(自身, 本文):
        自身.案内.setText(本文)
        自身.parent().状態を表示(本文, 分類="設定", 水準="ERROR", 通知=False)
        自身.通知.表示(本文, "ERROR")

    def 設定を表示(自身, 設定):
        自身.シートを含む.setChecked(設定.シートを含む)
        自身.VBA保存差分を無視.setChecked(設定.VBA保存差分を無視)
        自身.アニメーション.setChecked(設定.アニメーション)
        自身.保存先.setText(設定.保存先)
        自身.出力フォルダ名 = 設定.出力フォルダ名
        with QSignalBlocker(自身.外観):
            自身.外観.setChecked(設定.外観 == "dark")
        自身.フォントを表示(設定)

    def 外観を変更(自身, ダーク):
        設定 = replace(自身.保存済み, 外観="dark" if ダーク else "light")
        if 設定 == 自身.保存済み:
            return
        try:
            設定を保存(設定)
        except OSError as 例外:
            with QSignalBlocker(自身.外観):
                自身.外観.setChecked(自身.保存済み.外観 == "dark")
            自身.エラーを表示(f"外観を保存できませんでした。{例外}")
            return
        自身.保存済み = 設定
        自身.案内.clear()
        自身.確定(設定)

    def フォントを初期化(自身):
        自身.フォントを表示(GUI設定())

    def フォントを表示(自身, 設定):
        初期画面 = 標準画面書体()
        初期コード = QFontInfo(コード書体(GUI設定())).family()
        for (書体, サイズ), (名前, 値) in zip(自身.書体欄, (
            (設定.画面フォント or 初期画面, 設定.画面サイズ),
            (設定.コードフォント or 初期コード, 設定.コードサイズ),
        ), strict=True):
            書体.setCurrentFont(QFont(名前))
            サイズ.setValue(値)
        # 設定画面を開くだけで既定指定を保存済みの個別指定に置き換えない。
        自身.既定書体 = tuple(
            QFontInfo(QFont(名前)).family() for 名前 in (初期画面, 初期コード)
        )

    def 初期化(自身):
        if not 自身.確認("既定値に戻す", "すべての項目を既定値に戻しますか？ 外観はすぐに反映されます。"):
            return
        自身.設定を表示(GUI設定())
        自身.保護設定.初期化()
        if 自身.自動起動 is not None and 自身.自動起動.isEnabled():
            自身.自動起動.setChecked(False)
        自身.案内.clear()
        自身.外観を変更(False)

    def 確認(自身, 題名, 本文):
        ボタン = QMessageBox.StandardButton
        return QMessageBox.question(自身, 題名, 本文, ボタン.Yes | ボタン.No, ボタン.No) == ボタン.Yes

    def 入力値(自身):
        (画面書体, 画面サイズ), (コード書体, コードサイズ) = (
            (名前 if 名前 != 既定 else "", サイズ.value())
            for (書体, サイズ), 既定 in zip(自身.書体欄, 自身.既定書体, strict=True)
            for 名前 in (書体.currentFont().family(),)
        )
        return GUI設定(
            保存先=パス入力値(自身.保存先), 外観="dark" if 自身.外観.isChecked() else "light",
            画面フォント=画面書体, 画面サイズ=画面サイズ,
            コードフォント=コード書体, コードサイズ=コードサイズ,
            VBA候補=自身.保護設定.設定値(),
            シートを含む=自身.シートを含む.isChecked(),
            VBA保存差分を無視=自身.VBA保存差分を無視.isChecked(),
            アニメーション=自身.アニメーション.isChecked(),
            出力フォルダ名=自身.出力フォルダ名,
        )

    def 保存(自身):
        設定 = 自身.入力値()
        try:
            設定を保存(設定)
        except OSError as 例外:
            自身.エラーを表示(f"設定を保存できませんでした。{例外}")
            return
        try:
            if 自身.自動起動 is not None and 自身.自動起動.isEnabled():
                自動起動の登録を書き込む(自身.自動起動.isChecked())
        except (OSError, SubprocessError, ValueError) as 例外:
            注意 = ""
            try:
                設定を保存(自身.保存済み)
            except OSError:
                注意 = " その他の設定は保存されています。"
            自身.エラーを表示(f"Windowsの自動起動設定を保存できませんでした。{例外}{注意}")
            return
        自身.accept()
        自身.確定(設定)

    def 通知領域の設定を開く(自身):
        try:
            通知領域設定を開く()
        except OSError:
            自身.エラーを表示("Windowsのタスクバー設定を開けませんでした。")

    def タスクバーへ追加(自身):
        from .taskbar import ショートカットを用意

        try:
            ショートカットを用意()
        except (OSError, SubprocessError) as 例外:
            自身.エラーを表示(f"ショートカットを用意できませんでした。{type(例外).__name__}")
            return
        QMessageBox.information(
            自身, "タスクバーに追加",
            "タスクバーの VBA2SRC アイコンを右クリックし、「タスク バーにピン留めする」を選んでください。",
        )
