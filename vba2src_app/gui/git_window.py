"""変更、履歴、ブランチの比較・マージ、作業の退避を操作する。"""

import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime
from html import escape
from pathlib import Path
from time import time
from weakref import WeakSet

from PySide6.QtCore import (
    QEasingCurve,
    QProcess,
    QProcessEnvironment,
    QPropertyAnimation,
    QSignalBlocker,
    QSize,
    QStandardPaths,
    Qt,
    QTimer,
)
from PySide6.QtGui import QIcon, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QSizePolicy,
    QStackedLayout,
    QToolButton,
    QTreeWidgetItem,
    QWidget,
    QWidgetAction,
)

from .. import git_operations as Git
from .. import git_upload
from ..formats import 対応拡張子
from ..git_preview import Git差分表示, Office変更か, 変更の差分, 変更の表示名, 状態名, 表示用の行
from ..git_report import Git比較をHTML保存, Git比較範囲
from ..git_repository import Gitエラー, Gitリポジトリ, Git変更, Git状態, 競合情報
from ..paths import 日本時間
from .animated_widgets import タブウィジェット, チェックボックス, 進行ラベル
from .diff_view import 差分ビュー
from .git_actions import Git追加操作
from .git_clone import クローン画面
from .git_commit_detail import コミット詳細画面
from .git_controls import (
    Gitドロップ,
    Git分割,
    Office内ファイル欄,
    コミットショートカット,
    ファイルアイコン,
    リモートを選ぶ,
    取得アイコン,
    取得時刻の表示,
    同期先,
    同期表示,
    変更ファイル一覧,
    履歴一覧,
    差分ファイル一覧,
    絞り込みアイコン,
)
from .git_history import Git履歴
from .motion import 動きを開始
from .style import 差分数を着色
from .widgets import ページ見出し, 比較HTML保存先を選ぶ, パスを開く, パネル, ボタン, ラベル, 全形式, 横並び

データ役割 = Qt.ItemDataRole.UserRole
Office状態 = {"追加": "A", "削除": "D", "変更": "M", "同一": "="}


@dataclass(frozen=True)
class 変更行:
    パス: str
    未ステージ: Git変更 | None
    ステージ済み: Git変更 | None
    競合: 競合情報 | None

    @property
    def 種別(self):
        return "U" if self.競合 else (self.ステージ済み or self.未ステージ).種別

    @property
    def 表示種別(self):
        混在 = self.未ステージ and self.ステージ済み and self.全体差分
        return 混在.種別 if 混在 else self.種別

    @property
    def 全体差分(self):
        前 = (self.ステージ済み or self.未ステージ).前
        後 = (self.未ステージ or self.ステージ済み).後
        if 前 is None and 後 is None:
            return None
        種別 = "D" if 後 is None else "A" if 前 is None else self.種別
        if 前 and 後 and 前.パス == 後.パス:
            種別 = "M" if 前.モード == 後.モード or not 後.モード else "T"
        return Git変更(種別, 前, 後)


@dataclass(frozen=True)
class 一覧の取得結果:
    一覧: tuple = ()
    エラー: str = ""


def 一覧を取得(処理):
    try:
        return 一覧の取得結果(処理())
    except (Gitエラー, OSError, ValueError) as 例外:
        return 一覧の取得結果(エラー=str(例外) or type(例外).__name__)


@dataclass(frozen=True)
class Git画面の更新:
    状態: Git状態
    履歴: 一覧の取得結果 | None
    退避: 一覧の取得結果 | None
    取得先: str
    取得エラー: str
    接続先: str | None

    @property
    def エラー(self):
        if self.取得エラー:
            return self.取得エラー
        for 名前, 結果 in (("コミット履歴", self.履歴), ("退避一覧", self.退避)):
            if 結果 and 結果.エラー:
                return f"{名前}を読み込めませんでした。\n{結果.エラー}"
        return ""


def 一覧入力(名前, 幅):
    入力 = QComboBox()
    入力.setAccessibleName(名前)
    入力.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    入力.setMinimumContentsLength(幅)
    return 入力


def メニューボタン(名前):
    選択 = QToolButton()
    選択.setText(名前)
    選択.setObjectName("gitMenuButton")
    選択.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    メニュー = QMenu(選択)
    選択.setMenu(メニュー)
    return 選択, メニュー


class Git画面:
    def __init__(self, アプリ):
        self.アプリ = アプリ
        self.リポジトリ = self.状態 = None
        self.比較結果 = None
        self.追加操作 = None
        self.全履歴 = None
        self.履歴比較名 = ""
        self.履歴比較ID = None
        self.履歴設定 = Git履歴()
        self.一覧の場所 = None
        self.同期中 = ""
        self.回転角 = 0
        self.プレビュー処理 = WeakSet()
        self.プレビュー実行器 = ThreadPoolExecutor(max_workers=1, thread_name_prefix="git-preview")
        self.プレビュー = None
        self.画面, 配置 = パネル(余白=18)
        self.画面.setObjectName("gitPage")
        横並び(配置, ページ見出し("Git", "code-branch"), ラベル("BETA", "beta"), None)

        ツールバー, 上部 = パネル(余白=10, 種類="gitToolbar")
        上部.setSpacing(5)
        self.リポジトリ欄 = 一覧入力("リポジトリ", 7)
        self.リポジトリ欄.activated.connect(self.最近を開く)
        self.最近を表示()
        追加, リポジトリメニュー = メニューボタン("追加")
        リポジトリメニュー.addAction("ローカルリポジトリを開く…", self.リポジトリを選ぶ)
        リポジトリメニュー.addAction("リポジトリをクローン…", self.クローン)
        self.ブランチ欄 = 一覧入力("現在のブランチ", 5)
        self.ブランチ欄.activated.connect(self.切り替える)
        self.新規 = ボタン("新規", self.ブランチを作る)
        self.新規.setToolTip("ブランチを作成して切り替える")
        同期欄, 同期配置 = パネル(余白=0)
        同期配置.setSpacing(2)
        self.同期ボタン = QToolButton()
        self.同期ボタン.setObjectName("gitMenuButton")
        self.同期ボタン.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.同期ボタン.clicked.connect(self.同期する)
        self.取得時刻 = 進行ラベル("gitFetchTime")
        同期配置.addWidget(self.同期ボタン)
        同期配置.addWidget(self.取得時刻)
        self.同期タイマー = QTimer(self.画面, interval=85)
        self.同期タイマー.timeout.connect(self.同期を描画)
        self.時刻タイマー = QTimer(self.画面, interval=1000)
        self.時刻タイマー.timeout.connect(self.同期時刻を表示)
        self.時刻タイマー.start()
        self.更新 = ボタン("更新", self.更新する)
        self.更新.setToolTip("リポジトリの状態を再読み込み")
        self.管理, 管理メニュー = メニューボタン("操作")
        self.上段の分割 = Git分割()
        for 見出し, 一覧, 操作 in (("現在のリポジトリ", self.リポジトリ欄, 追加),
                                 ("現在のブランチ", self.ブランチ欄, self.新規)):
            欄, 欄配置 = パネル(余白=0)
            欄配置.setSpacing(5)
            欄配置.addWidget(ラベル(見出し, "section"))
            横並び(欄配置, 一覧, 操作).setStretch(0, 1)
            self.上段の分割.addWidget(欄)
        self.上段の分割.setSizes((560, 380))
        self.上段の分割.取っ手を設定("左右にドラッグしてリポジトリ欄とブランチ欄の幅を調整")
        上部.addWidget(self.上段の分割)
        self.同期状態 = ラベル("リポジトリを開いてください。", "muted")
        self.同期状態.setWordWrap(True)
        self.同期状態.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        下段 = 横並び(上部, self.同期状態, self.管理, 同期欄, self.更新)
        for 部品 in (self.同期状態, self.管理, 同期欄, self.更新):
            下段.setAlignment(部品, Qt.AlignmentFlag.AlignTop)
        下段.setStretch(0, 1)
        配置.addWidget(ツールバー)

        self.タブ = タブウィジェット()
        self.Office欄一覧 = []
        self.表示中の差分項目 = None
        self.タブ.currentChanged.connect(self.タブを切り替える)
        self.変更タブを作成()
        self.履歴タブを作成()
        self.ブランチ比較タブを作成()
        self.退避タブを作成()

        右側, 右配置 = パネル(余白=0)
        self.作業差分欄 = 一覧入力("表示する差分", 13)
        self.作業差分欄.addItem("全体の差分", "全体")
        self.作業差分欄.addItem("ステージ済みの差分", "ステージ済み")
        self.作業差分欄.addItem("未選択の差分", "未ステージ")
        self.作業差分欄.activated.connect(self.作業差分を切り替える)
        self.作業差分欄.hide()
        self.HTML範囲 = None
        self.HTMLボタン = ボタン("HTML出力", self.HTMLを出力, 強調=True)
        self.HTMLボタン.setToolTip("表示中の比較範囲をHTMLレポートに保存する")
        self.HTMLボタン.setEnabled(False)
        self.アップロード, 取込メニュー = メニューボタン("アップロード")
        取込メニュー.addAction("ファイルをアップロード…", self.アップロード元を選ぶ)
        取込メニュー.addAction("フォルダをアップロード…", lambda: self.アップロード元を選ぶ(フォルダ=True))
        self.Explorer = ボタン("Explorerで開く", lambda: self.外部で開く(False))
        self.VSCode = ボタン("VS Codeで開く", lambda: self.外部で開く(True))
        右上 = 横並び(右配置, None, self.アップロード, self.Explorer, self.VSCode, self.HTMLボタン)
        右上.setSpacing(5)
        右配置.addWidget(self.作業差分欄, 0, Qt.AlignmentFlag.AlignLeft)
        self.プレビュータイマー = QTimer(self.画面, interval=30)
        self.プレビュータイマー.timeout.connect(self.プレビューを確認)
        self.表示名 = ラベル("", "section")
        self.表示名.setWordWrap(True)
        self.表示名.hide()
        右配置.addWidget(self.表示名)
        self.競合操作欄, 競合配置 = パネル(余白=0)
        self.エディター = ボタン("編集", self.競合を編集)
        self.エディター.setToolTip("作業中のテキストファイルをメモ帳で開く")
        self.現在の版 = ボタン("現在を採用", lambda: self.競合を採用(False))
        self.相手の版 = ボタン("相手を採用", lambda: self.競合を採用(True))
        self.編集版 = ボタン("編集内容で解決", self.競合を解決)
        横並び(競合配置, self.現在の版, self.相手の版, self.エディター, self.編集版, None)
        右配置.addWidget(self.競合操作欄)
        self.競合操作欄.hide()
        self.コード分割 = Git分割()
        self.差分 = 差分ビュー(アプリ.設定, None, ミニマップ分割=self.コード分割, 絞り込み=True)
        for 欄 in self.Office欄一覧:
            self.差分.差分のみ.toggled.connect(欄.差分のみ.setChecked)
            欄.差分のみ.toggled.connect(self.差分.差分のみ.setChecked)
        self.差分.巡回を設定(self.巡回中のファイル, self.次のファイルを選ぶ)
        self.コード分割.取っ手を設定("左右にドラッグしてコードとミニマップの幅を調整")
        self.差分.名前.hide()
        self.差分.集計.setWordWrap(True)
        self.差分.案内を表示("リポジトリを開くと変更と履歴を確認できます。")
        右配置.addWidget(self.差分, 1)
        self.作業領域分割 = 分割 = Git分割()
        分割.addWidget(self.タブ)
        分割.addWidget(右側)
        分割.setSizes([312, 600])
        分割.setStretchFactor(1, 1)
        分割.取っ手を設定("左右にドラッグして一覧とコードの幅を調整")
        配置.addWidget(分割, 1)
        self.追加操作 = Git追加操作(self, 管理メニュー)
        self.操作を更新()

    def 変更タブを作成(self):
        欄, 配置 = パネル(余白=6)
        self.全選択 = ボタン("全て選択", lambda: self.一括で選ぶ(True))
        self.全解除 = ボタン("全て解除", lambda: self.一括で選ぶ(False))
        self.絞り込み = ボタン("絞り込み", self.絞り込みを切り替える)
        self.絞り込み.setCheckable(True)
        self.絞り込み.setIconSize(QSize(12, 12))
        self.絞り込み.setIcon(絞り込みアイコン(self.アプリ.設定.外観 == "dark"))
        for ボタン部品 in (self.全選択, self.全解除, self.絞り込み):
            ボタン部品.setObjectName("gitCompact")
        横並び(配置, self.全選択, self.全解除, self.絞り込み, None)
        self.絞り込み欄, 絞り込み配置 = パネル(余白=0)
        self.絞り込み欄.hide()
        self.絞り込み欄.setMaximumHeight(0)
        self.絞り込みアニメ = QPropertyAnimation(self.絞り込み欄, b"maximumHeight", self.絞り込み欄)
        self.絞り込みアニメ.setDuration(170)
        self.絞り込みアニメ.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.絞り込みアニメ.finished.connect(self.絞り込みアニメを終了)
        self.検索欄 = QLineEdit()
        self.検索欄.setPlaceholderText("ファイル名・パスで絞り込み")
        self.検索欄.setAccessibleName("変更ファイルのフィルター")
        self.検索欄.setAcceptDrops(False)
        self.検索欄.setClearButtonEnabled(True)
        self.検索欄.textChanged.connect(self.絞り込む)
        絞込, メニュー = メニューボタン("条件")
        メニュー.setObjectName("gitFilterMenu")
        絞込.setObjectName("gitCompact")
        self.絞込条件 = {}
        for 条件 in ("コミット対象", "コミット対象外", "新規ファイル", "変更ファイル", "削除ファイル"):
            操作 = チェックボックス(条件)
            操作.setContentsMargins(5, 2, 6, 2)
            操作.toggled.connect(self.絞り込む)
            行 = QWidgetAction(メニュー)
            行.setDefaultWidget(操作)
            メニュー.addAction(行)
            self.絞込条件[条件] = 操作
        メニュー.addSeparator()
        メニュー.addAction("フィルターを解除", self.絞り込みを解除)
        横並び(絞り込み配置, 絞込, self.検索欄)
        配置.addWidget(self.絞り込み欄)
        self.変更一覧 = 変更ファイル一覧()
        self.変更一覧.setAccessibleName("変更ファイル")
        self.変更一覧.setToolTip("チェックを入れたファイルをコミットに含めます。")
        self.変更一覧.setRootIsDecorated(False)
        self.変更一覧.setHeaderHidden(True)
        self.変更一覧.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.変更一覧.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.変更一覧.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.変更一覧.currentItemChanged.connect(self.作業差分を開く)
        self.変更一覧.itemSelectionChanged.connect(self.操作を更新)
        self.変更一覧.itemChanged.connect(self.コミット対象を切り替える)
        self.変更一覧.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.変更一覧.customContextMenuRequested.connect(self.変更メニューを表示)
        self.変更一覧.setAcceptDrops(False)
        self.変更一覧.viewport().setAcceptDrops(False)
        一覧枠 = QWidget()
        重ねる = QStackedLayout(一覧枠)
        重ねる.setStackingMode(QStackedLayout.StackingMode.StackAll)
        重ねる.addWidget(self.変更一覧)
        self.ドロップ表示 = ラベル("", "gitUploadDrop")
        self.ドロップ表示.setTextFormat(Qt.TextFormat.RichText)
        self.ドロップ表示.setText('<span style="font-size: 29pt">⇩</span><br>ファイルまたはフォルダをドロップ')
        self.ドロップ表示.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ドロップ表示.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.ドロップ表示.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        重ねる.addWidget(self.ドロップ表示)
        self.ドロップ表示.hide()
        self.ファイル欄を配置(配置, 一覧枠)
        self.ドロップ = Gitドロップ(self.アプリ, self.画面, self.変更一覧, self.ドロップ表示,
                                   self.ドロップを受信, lambda: self.リポジトリ is not None
                                   and self.タブ.currentIndex() == 0 and not self.アプリ.処理中)
        self.中止 = ボタン("マージを中止…", self.マージを中止)
        self.中止.hide()
        配置.addWidget(self.中止)
        self.続行欄, 続行配置 = パネル(余白=0)
        self.続行 = ボタン("続行", lambda: self.続きの操作("--continue"), 強調=True)
        self.スキップ = ボタン("スキップ…", lambda: self.続きの操作("--skip"))
        self.取消 = ボタン("中止…", lambda: self.続きの操作("--abort"))
        横並び(続行配置, self.続行, self.スキップ, self.取消)
        self.続行欄.hide()
        配置.addWidget(self.続行欄)
        self.件名 = QLineEdit()
        self.件名.setAcceptDrops(False)
        self.件名.setAccessibleName("コミットの件名")
        self.件名.setPlaceholderText("コミットの件名")
        self.件名.textChanged.connect(self.操作を更新)
        self.件名.returnPressed.connect(self.コミットする)
        配置.addWidget(self.件名)
        self.本文 = QPlainTextEdit()
        self.本文.setAcceptDrops(False)
        self.本文.setAccessibleName("コミットの説明")
        self.本文.setPlaceholderText("説明（任意）")
        self.本文.setFixedHeight(48)
        配置.addWidget(self.本文)
        self.コミット = ボタン("コミット", self.コミットする, 強調=True)
        self.コミットキー = コミットショートカット(self.画面, self.コミット,
                                        lambda: self.タブ.currentIndex() == 0 and not self.アプリ.処理中)
        配置.addWidget(self.コミット)
        self.タブ.addTab(欄, "変更")

    def 履歴タブを作成(self):
        欄, 配置 = パネル(余白=6)
        self.履歴モード = ラベル("", "muted")
        self.履歴モード.setWordWrap(True)
        self.履歴モード.hide()
        配置.addWidget(self.履歴モード)
        self.履歴に戻る = ボタン("ブランチ履歴に戻る", self.通常履歴に戻る)
        self.履歴に戻る.hide()
        配置.addWidget(self.履歴に戻る)
        self.履歴一覧 = 履歴一覧()
        self.履歴一覧.setAccessibleName("コミット履歴")
        self.履歴一覧.currentItemChanged.connect(self.コミットを選ぶ)
        self.履歴一覧.itemDoubleClicked.connect(self.コミット詳細を開く)
        ファイル欄, ファイル配置 = パネル(余白=0)
        ファイル配置.addWidget(ラベル("コミット内のファイル", "muted"))
        self.履歴ファイル = 差分ファイル一覧()
        self.履歴ファイル.setAccessibleName("コミット内の変更ファイル")
        self.履歴ファイル.currentItemChanged.connect(self.履歴差分を開く)
        self.ファイル欄を配置(ファイル配置, self.履歴ファイル)
        self.履歴分割 = Git分割(Qt.Orientation.Vertical)
        self.履歴分割.addWidget(self.履歴一覧)
        self.履歴分割.addWidget(ファイル欄)
        self.履歴分割.setSizes([340, 180])
        self.履歴分割.取っ手を設定("上下にドラッグしてコミット履歴とファイル一覧の高さを調整")
        配置.addWidget(self.履歴分割, 1)
        self.タブ.addTab(欄, "履歴")

    def ブランチ比較タブを作成(self):
        欄, 配置 = パネル(余白=6)
        self.比較先 = 一覧入力("比較先のブランチ", 8)
        self.比較先.activated.connect(self.比較先を読む)
        配置.addWidget(self.比較先)
        self.比較集計 = ラベル("", "muted")
        self.比較集計.setWordWrap(True)
        配置.addWidget(self.比較集計)
        self.比較ファイル = 差分ファイル一覧()
        self.比較ファイル.setAccessibleName("ブランチ間の変更ファイル")
        self.比較ファイル.currentItemChanged.connect(self.比較差分を開く)
        self.ファイル欄を配置(配置, self.比較ファイル)
        self.マージ = ボタン("現在のブランチにマージ…", self.マージする, 強調=True)
        配置.addWidget(self.マージ)
        self.比較タブ = self.タブ.addTab(欄, "ブランチ比較")

    def 退避タブを作成(self):
        欄, 配置 = パネル(余白=6)
        self.退避一覧 = QListWidget()
        self.退避一覧.setAccessibleName("退避一覧")
        self.退避一覧.currentItemChanged.connect(self.退避を表示)
        ファイル欄, ファイル配置 = パネル(余白=0)
        ファイル配置.addWidget(ラベル("退避内のファイル", "muted"))
        self.退避ファイル = 差分ファイル一覧()
        self.退避ファイル.setAccessibleName("退避内のファイル")
        self.退避ファイル.currentItemChanged.connect(self.退避差分を表示)
        self.ファイル欄を配置(ファイル配置, self.退避ファイル)
        self.退避分割 = Git分割(Qt.Orientation.Vertical)
        self.退避分割.addWidget(self.退避一覧)
        self.退避分割.addWidget(ファイル欄)
        self.退避分割.setSizes([240, 145])
        self.退避分割.取っ手を設定("上下にドラッグして退避一覧とファイル一覧の高さを調整")
        配置.addWidget(self.退避分割, 1)
        self.復元 = ボタン("復元", self.退避を復元)
        self.復元.setToolTip("選択した退避を現在のブランチに復元する")
        self.退避削除 = ボタン("削除…", self.退避を削除)
        横並び(配置, self.復元, self.退避削除, None)
        self.ステージも復元 = チェックボックス("ステージ状態も復元")
        self.ステージも復元.setChecked(True)
        配置.addWidget(self.ステージも復元)
        配置.addSpacing(12)
        self.退避名 = QLineEdit()
        self.退避名.setPlaceholderText("退避の名前（任意）")
        self.退避名.setAccessibleName("退避の名前")
        配置.addWidget(self.退避名)
        self.未追跡も退避 = チェックボックス("未追跡ファイルも含める")
        self.未追跡も退避.toggled.connect(self.操作を更新)
        配置.addWidget(self.未追跡も退避)
        self.退避 = ボタン("変更を退避", self.変更を退避, 強調=True)
        配置.addWidget(self.退避)
        self.退避タブ = self.タブ.addTab(欄, "退避")

    def ファイル欄を配置(self, 配置, 一覧):
        欄 = Office内ファイル欄(一覧, self.モジュールを選ぶ)
        self.Office欄一覧.append(欄)
        配置.addWidget(欄, 1)

    def 最近を表示(self):
        一覧 = self.履歴設定.一覧()
        with QSignalBlocker(self.リポジトリ欄):
            self.リポジトリ欄.clear()
            if self.リポジトリ is None:
                self.リポジトリ欄.addItem("リポジトリ")
            for パス in 一覧:
                self.リポジトリ欄.addItem(Path(パス).name or パス, パス)
                self.リポジトリ欄.setItemData(self.リポジトリ欄.count() - 1, パス, Qt.ItemDataRole.ToolTipRole)
            if self.リポジトリ:
                self.リポジトリ欄.setCurrentIndex(self.リポジトリ欄.findData(str(self.リポジトリ.パス)))
        self.リポジトリ欄.setToolTip(str(self.リポジトリ.パス) if self.リポジトリ else "最近開いたリポジトリ")

    def 最近を開く(self, 番号):
        パス = self.リポジトリ欄.itemData(番号)
        if self.リポジトリ:
            self.リポジトリ欄.setCurrentIndex(self.リポジトリ欄.findData(str(self.リポジトリ.パス)))
        else:
            self.リポジトリ欄.setCurrentIndex(0)
        if パス:
            self.ローカルを開く(Path(パス))

    def ローカルを開く(self, パス, *, 置換=None):
        if not パス.is_dir():
            self.リポジトリの場所を確認(パス)
        else:
            self.開く(lambda: Gitリポジトリ(パス), 置換=置換)

    def リポジトリの場所を確認(self, パス):
        確認 = QMessageBox(QMessageBox.Icon.Warning, "ローカルリポジトリが見つかりません",
                         f"次のフォルダが見つかりません。\n{パス}\n\n保存場所の変更、再クローン、設定の削除を選べます。",
                         QMessageBox.StandardButton.Cancel, self.画面)
        確認.setTextFormat(Qt.TextFormat.PlainText)
        再設定 = 確認.addButton("場所を再設定", QMessageBox.ButtonRole.ActionRole)
        クローン = 確認.addButton("新しくクローン", QMessageBox.ButtonRole.ActionRole)
        削除 = 確認.addButton("設定を削除", QMessageBox.ButtonRole.DestructiveRole)
        削除.setToolTip("このアプリの最近のリポジトリ一覧から削除します。")
        確認.setDefaultButton(QMessageBox.StandardButton.Cancel)
        確認.exec()
        if 確認.clickedButton() == 再設定:
            self.リポジトリを選ぶ(置換=パス)
        elif 確認.clickedButton() == クローン:
            self.クローン(置換=パス)
        elif 確認.clickedButton() == 削除:
            self.リポジトリ設定を削除(パス)

    def リポジトリ設定を削除(self, パス):
        if self.リポジトリ and self.リポジトリ.パス == パス:
            self.リポジトリ = self.状態 = self.比較結果 = self.一覧の場所 = None
            self.全履歴 = None
            self.履歴比較名 = ""
            for 一覧 in (self.変更一覧, self.履歴一覧, self.履歴ファイル, self.比較先, self.比較ファイル,
                       self.退避一覧, self.退避ファイル, self.ブランチ欄):
                with QSignalBlocker(一覧):
                    一覧.clear()
            for 欄 in (self.中止, self.履歴モード, self.履歴に戻る, self.作業差分欄):
                欄.hide()
            self.比較集計.clear()
            self.同期状態.setTextFormat(Qt.TextFormat.PlainText)
            self.同期状態.setText("リポジトリを開いてください。")
            self.同期状態.setToolTip("")
            self.差分をクリア("リポジトリを開くと変更と履歴を確認できます。")
            self.操作を更新()
        self.履歴設定.削除(パス)
        self.最近を表示()
        self.通知する("最近のリポジトリから設定を削除しました。", 通知=True)

    def リポジトリを選ぶ(self, *, 置換=None):
        パス = QFileDialog.getExistingDirectory(self.画面, "ローカルリポジトリを開く")
        if パス:
            self.ローカルを開く(Path(パス), 置換=置換)

    def クローン(self, *, 置換=None):
        既定 = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or Path.home())
        親 = Path(self.履歴設定.クローン先(既定))
        if 置換 and 置換.parent.is_dir():
            親 = 置換.parent
        if not 親.is_dir():
            親 = 既定 if 既定.is_dir() else Path.home()
        画面 = クローン画面(self.画面, 親, self.履歴設定.接続先(置換) if 置換 else "")
        if not 画面.exec():
            return
        接続先, 保存先 = 画面.接続先.text().strip(), Path(画面.保存先.text().strip())
        self.開く(lambda: Gitリポジトリ.クローン(接続先, 保存先), "クローンしています…", 置換=置換, クローン先=保存先.parent)

    def 開く(self, 開く処理, メッセージ="リポジトリを開いています…", *, 置換=None, クローン先=None):
        タブ = self.タブ.currentIndex()
        退避を含む = タブ == self.退避タブ

        def 処理():
            リポジトリ = 開く処理()
            return リポジトリ, self.更新を読む(リポジトリ, 取得する=True, 履歴を含む=タブ == 1,
                                         退避を含む=退避を含む)

        def 完了(応答):
            self.リポジトリ, 更新 = 応答
            self.履歴設定.開いた場所を記録(
                self.リポジトリ.パス, 旧パス=置換, クローン先=クローン先, 接続先=更新.接続先, 取得先=更新.取得先,
            )
            self.最近を表示()
            self.件名.clear()
            self.本文.clear()
            self.退避名.clear()
            self.比較先.clear()
            self.退避一覧を表示(())
            self.状態を表示(更新)
            完了案内 = "をクローンしました。" if クローン先 else "を開きました。"
            self.通知する(更新.エラー or f"{self.リポジトリ.パス.name} {完了案内}",
                      水準="ERROR" if 更新.エラー else None)

        self.処理する(メッセージ, 処理, 完了, 同期見出し="リポジトリを更新中…",
                    失敗案内="クローンに失敗しました。" if クローン先 else "")

    @staticmethod
    def 更新を読む(リポジトリ, 取得する, *, 履歴を含む=False, 退避を含む=False):
        取得先, エラー, 接続先 = "", "", None
        リモート一覧 = None
        リモート = ""
        if 取得する:
            リモート一覧, 追跡先 = リポジトリ.取得候補を読む()
            リモート = リモートを選ぶ(リモート一覧, 追跡先)
        if リモート:
            try:
                リポジトリ.Fetch(リモート)
                取得先 = リモート
            except Gitエラー as 例外:
                エラー = f"Fetchに失敗しました。\n{例外}"
        状態 = リポジトリ.状態(リモート一覧=リモート一覧, 退避を含む=False)
        if リモート:
            try:
                元 = "origin" if "origin" in 状態.リモート一覧 else リモート
                接続先 = リポジトリ.実行("remote", "get-url", "--", 元).decode("utf-8").rstrip("\r\n")
            except (Gitエラー, UnicodeError):
                pass
            else:
                # HTTP認証情報は設定に複製しない。ローカル相対パスは移動前の位置で解決する。
                接続先 = re.sub(r"^(https?://)[^/]*@", r"\1", 接続先, flags=re.IGNORECASE)
                if 接続先 and not Path(接続先).is_absolute() and ":" not in 接続先:
                    接続先 = os.path.abspath(リポジトリ.パス / 接続先)
        elif 取得する:
            接続先 = ""
        履歴 = 一覧を取得(lambda: リポジトリ.履歴(状態.HEAD)) if 履歴を含む else None
        退避 = 一覧を取得(リポジトリ.退避一覧を読む) if 退避を含む else None
        return Git画面の更新(状態, 履歴, 退避, 取得先, エラー, 接続先)

    def 処理する(self, メッセージ, 処理, 完了, *, 同期見出し="", 失敗案内="", 失敗時=None):
        def 実行():
            try:
                return 処理(), ""
            except (RuntimeError, OSError, ValueError) as 例外:
                return None, str(例外)

        def 応答(結果):
            if 同期見出し:
                self.同期中 = ""
                self.同期タイマー.stop()
                self.同期を描画()
            値, エラー = 結果
            if エラー:
                if 失敗時:
                    失敗時(エラー)
                self.アプリ.状態を表示(f"{失敗案内}\n{エラー}" if 失敗案内 else エラー, 分類="Git", 水準="ERROR")
            else:
                完了(値)

        if self.アプリ.処理を開始(メッセージ, 実行, 応答, 分類="Git") and 同期見出し:
            self.同期中 = 同期見出し
            self.同期タイマー.start()
            self.同期を描画()

    def リポジトリを操作(self, メッセージ, 操作=None, 成功時=None, *, 変更タブへ=False, 成功案内="", 失敗案内="",
                   取得する=False, 退避を更新=False, 同期見出し="リポジトリを更新中…"):
        if not self.リポジトリの場所が有効():
            return
        リポジトリ = self.リポジトリ
        タブ = 0 if 変更タブへ else self.タブ.currentIndex()
        退避を含む = 退避を更新 or タブ == self.退避タブ

        def 処理():
            結果, 例外 = None, None
            try:
                if 操作:
                    結果 = 操作(リポジトリ)
            except (Gitエラー, OSError) as エラー:
                例外 = エラー
            更新 = self.更新を読む(リポジトリ, 取得する and 例外 is None, 履歴を含む=タブ == 1, 退避を含む=退避を含む)
            return 更新, 例外, 結果 if isinstance(結果, str) else ""

        def 完了(応答):
            更新, 例外, 結果案内 = 応答
            if self.リポジトリ is not リポジトリ:
                return
            状態 = 更新.状態
            エラー = str(例外) if 例外 is not None else ""
            self.履歴設定.同期を記録(リポジトリ.パス, 接続先=更新.接続先, 取得先=更新.取得先)
            if not エラー and 成功時:
                成功時()
            if 変更タブへ:
                with QSignalBlocker(self.タブ):
                    self.タブ.setCurrentIndex(0)
            self.状態を表示(更新)
            if エラー and 状態.競合 and 変更タブへ:
                エラー = f"競合が {len(状態.競合)} 件あります。「変更」で確認できます。\n{エラー}"
            if エラー and 失敗案内:
                エラー = f"{失敗案内}\n{エラー}"
            self.通知する(エラー or 更新.エラー or 成功案内 or 結果案内 or "リポジトリの状態を更新しました。",
                      水準="ERROR" if エラー or 更新.エラー else None)

        self.処理する(メッセージ, 処理, 完了, 同期見出し=同期見出し, 失敗案内=失敗案内)

    def 更新する(self):
        self.リポジトリを操作("リポジトリの状態を更新しています…", 取得する=True)

    def リポジトリの場所が有効(self):
        if self.リポジトリ is None:
            return False
        パス = self.リポジトリ.パス
        if not パス.is_dir():
            self.リポジトリの場所を確認(パス)
            return False
        return True

    def 状態を表示(self, 更新):
        履歴, 退避 = 更新.履歴, 更新.退避
        状態 = self.状態 = replace(更新.状態, 退避一覧=退避.一覧) if 退避 is not None else 更新.状態
        with QSignalBlocker(self.ブランチ欄):
            self.ブランチ欄.clear()
            if not 状態.ブランチ:
                self.ブランチ欄.addItem(f"{状態.HEAD[:8]} (detached)")
            elif 状態.ブランチ not in 状態.ブランチ一覧:
                self.ブランチ欄.addItem(状態.ブランチ)
            for 名前 in 状態.ブランチ一覧:
                self.ブランチ欄.addItem(名前, 名前)
            self.ブランチ欄.setCurrentIndex(max(0, self.ブランチ欄.findData(状態.ブランチ)))
        self.同期概要を表示()
        self.中止.setVisible(bool(状態.マージ中))
        self.変更を表示(状態)
        self.全履歴 = 履歴.一覧 if 履歴 is not None and not 履歴.エラー else None
        self.履歴比較名 = ""
        self.履歴一覧を表示(self.全履歴 or ())
        with QSignalBlocker(self.履歴ファイル):
            self.履歴ファイル.clear()
        self.比較の選択肢を表示(状態)
        if 退避 is not None:
            self.退避一覧を表示(退避.一覧)
        self.操作を更新()
        タブ = self.タブ.currentIndex()
        if タブ == 1 and 履歴 is not None and 履歴.エラー:
            self.履歴の取得失敗(履歴.エラー)
        elif タブ == self.退避タブ and 退避 is not None:
            if 退避.エラー:
                self.差分をクリア(f"退避一覧を読み込めませんでした。\n{退避.エラー}")
            else:
                self.退避を表示()
        else:
            self.タブを切り替える(タブ)

    def 同期概要を表示(self):
        状態 = self.状態
        if 状態 is None:
            return
        同期 = (f"{状態.追跡先}　↑ {状態.送信待ち}　↓ {状態.取得待ち}" if 状態.追跡先
              else "追跡先なし" if 状態.リモート一覧 else "ローカルリポジトリ")
        if 状態.競合:
            同期 += f"　・　競合 {len(状態.競合)} 件"
        elif 状態.マージ中:
            同期 += "　・　マージを確定できます"
        if 状態.継続操作:
            同期 += f"　・　{Git.継続できる操作.get(状態.継続操作, 状態.継続操作)} 進行中"
        ヒント = (f"送信待ちコミット：{状態.送信待ち}件\n取得待ちコミット：{状態.取得待ち}件"
               if 状態.追跡先 else 同期)
        self.同期状態.setToolTip(ヒント)
        表示 = escape(同期)
        if 状態.追跡先:
            ダーク = self.アプリ.設定.外観 == "dark"
            # ハイライトする文字列は、追跡先名より後ろにある同期件数だけ。
            左 = escape(状態.追跡先)
            記号 = f"　↑ {状態.送信待ち}　↓ {状態.取得待ち}"
            送信 = 差分数を着色(状態.送信待ち, "↑ ", ダーク, 追加=True)
            取得 = 差分数を着色(状態.取得待ち, "↓ ", ダーク, 追加=False)
            表示 = f"{左}　{送信}　{取得}{escape(同期[len(状態.追跡先) + len(記号):])}"
        self.同期状態.setTextFormat(Qt.TextFormat.RichText)
        self.同期状態.setText(表示)

    def 変更を表示(self, 状態):
        選択 = self.現在の変更行()
        場所 = (self.リポジトリ.パス, 状態.ブランチ or 状態.HEAD)
        以前 = {行.パス: (項目.checkState(0), 行) for 項目, 行 in self.変更項目()} if 場所 == self.一覧の場所 else {}
        self.一覧の場所 = 場所
        未ステージ = {変更.パス: 変更 for 変更 in 状態.未ステージ}
        ステージ済み = {変更.パス: 変更 for 変更 in 状態.ステージ済み}
        競合 = {変更.パス: 変更 for 変更 in 状態.競合}
        パス一覧 = 未ステージ.keys() | ステージ済み.keys() | 競合.keys()
        with QSignalBlocker(self.変更一覧):
            self.変更一覧.clear()
            選択先 = None
            for パス in sorted(パス一覧, key=lambda 値: (値 not in 競合, 値.casefold(), 値)):
                行 = 変更行(パス, 未ステージ.get(パス), ステージ済み.get(パス), 競合.get(パス))
                変更 = 行.ステージ済み or 行.未ステージ
                名前 = パス if 行.競合 else 変更の表示名(変更)
                種別 = "競合" if 行.競合 else 状態名.get(行.表示種別, "変更")
                項目 = QTreeWidgetItem(self.変更一覧, [名前, ""])
                項目.setData(0, データ役割, 行)
                初期 = Qt.CheckState.PartiallyChecked if 行.未ステージ and 行.ステージ済み and 行.全体差分 else Qt.CheckState.Checked
                選択状態, 旧行 = 以前.get(パス, (初期, 行))
                if 選択状態 != Qt.CheckState.Unchecked and (
                    選択状態 == Qt.CheckState.PartiallyChecked or 旧行.ステージ済み != 行.ステージ済み
                ):
                    選択状態 = 初期
                項目.setCheckState(0, 選択状態)
                項目.setToolTip(0, 名前)
                項目.setToolTip(1, 種別)
                項目.setData(1, Qt.ItemDataRole.AccessibleTextRole, 種別)
                項目.setIcon(1, ファイルアイコン(行.表示種別, self.アプリ.設定.外観 == "dark"))
                self.変更一覧.チェックを取り付ける(項目)
                if 選択 and 選択.パス == パス:
                    選択先 = 項目
            self.変更一覧.setCurrentItem(選択先 or self.変更一覧.topLevelItem(0))
            self.絞り込む()

    def 変更項目(self):
        木 = self.変更一覧
        for 番号 in range(木.topLevelItemCount()):
            項目 = 木.topLevelItem(番号)
            yield 項目, 項目.data(0, データ役割)

    def 一括で選ぶ(self, 選択):
        with QSignalBlocker(self.変更一覧):
            for 項目, _ in self.変更項目():
                項目.setCheckState(0, Qt.CheckState.Checked if 選択 else Qt.CheckState.Unchecked)
                self.変更一覧.チェックを反映(項目, 0)
        self.絞り込む()
        self.操作を更新()

    def 絞り込みを解除(self):
        for 操作 in self.絞込条件.values():
            with QSignalBlocker(操作):
                操作.setChecked(False)
        self.検索欄.clear()
        self.絞り込む()

    def 絞り込みを切り替える(self, オン):
        欄, 動き = self.絞り込み欄, self.絞り込みアニメ
        動き.stop()
        高さ = 欄.height() if 欄.isVisible() else 0
        欄.setMaximumHeight(高さ)
        欄.show()
        動き.setStartValue(高さ)
        動き.setEndValue(欄.sizeHint().height() if オン else 0)
        動きを開始(動き)
        self.絞り込む()

    def 絞り込みアニメを終了(self):
        if self.絞り込み.isChecked():
            self.絞り込み欄.setMaximumHeight(16777215)
        else:
            self.絞り込み欄.hide()

    def 絞り込む(self, *_):
        self.差分.巡回をリセット()
        有効 = self.絞り込み.isChecked()
        語句 = self.検索欄.text().casefold().strip() if 有効 else ""
        条件一覧 = self.絞込条件
        指定 = {名前 for 名前, 操作 in 条件一覧.items() if 有効 and 操作.isChecked()}
        チェック条件 = {"コミット対象", "コミット対象外"}
        種類条件 = {"新規ファイル", "変更ファイル", "削除ファイル"}
        件数 = dict.fromkeys(条件一覧, 0)
        最初 = None
        for 項目, 行 in self.変更項目():
            チェック = "コミット対象外" if 項目.checkState(0) == Qt.CheckState.Unchecked else "コミット対象"
            種別 = 行.表示種別
            種類 = "新規ファイル" if 種別 in ("A", "?") else "削除ファイル" if 種別 == "D" else "変更ファイル"
            件数[チェック] += 1
            件数[種類] += 1
            表示 = (語句 in 項目.text(0).casefold() and (not 指定 & チェック条件 or チェック in 指定)
                   and (not 指定 & 種類条件 or 種類 in 指定))
            項目.setHidden(not 表示)
            if 表示 and 最初 is None:
                最初 = 項目
        for 名前, 操作 in 条件一覧.items():
            操作.setText(f"{名前} ({件数[名前]})")
        現在 = self.変更一覧.currentItem()
        if 現在 is None or 現在.isHidden():
            self.変更一覧.setCurrentItem(最初)

    def 変更メニューを表示(self, 位置):
        項目 = self.変更一覧.itemAt(位置)
        if not 項目:
            return
        行 = 項目.data(0, データ役割)
        選択肢 = QMenu(self.変更一覧)
        選択肢.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        if 行.種別 == "?" and 行.パス != ".gitignore":
            選択肢.addAction("このファイルを無視（.gitignoreに追加）", lambda: self.無視する(行.パス, False))
            親一覧 = tuple(親.as_posix() for 親 in Path(行.パス).parents if 親 != Path("."))
            if 親一覧:
                フォルダ = 選択肢.addMenu("フォルダを無視（.gitignoreに追加）")
                for 親 in 親一覧:
                    フォルダ.addAction(親 + "/", lambda checked=False, 親=親: self.無視する(親, True))
            選択肢.addSeparator()
        選択肢.addAction("ファイルのパスをコピー", lambda: QApplication.clipboard().setText(str(self.リポジトリ.パス / 行.パス)))
        選択肢.addAction("相対パスをコピー", lambda: QApplication.clipboard().setText(行.パス))
        選択肢.popup(self.変更一覧.viewport().mapToGlobal(位置))

    def 無視する(self, パス, フォルダ):
        状態 = self.状態
        対象 = パス + "/" if フォルダ else パス
        if self.確認する("無視ルールを追加", f"{対象}\nをリポジトリの .gitignore に追加しますか？"):
            self.リポジトリを操作("無視ルールを追加しています…", lambda r: r.無視ルールを追加(状態, パス, フォルダ),
                           成功案内=".gitignore に追加しました。")

    def 現在の変更行(self):
        項目 = self.変更一覧.currentItem()
        return 項目.data(0, データ役割) if 項目 else None

    def 選択したファイル(self):
        return [項目.data(0, データ役割) for 項目 in self.変更一覧.selectedItems()]

    def 選択した変更(self):
        return [
            (分類, 変更)
            for 行 in self.選択したファイル()
            for 分類, 変更 in (("競合", 行.競合), ("未ステージ", 行.未ステージ), ("ステージ済み", 行.ステージ済み))
            if 変更 is not None
        ]

    def 操作を更新(self):
        状態 = self.状態
        self.更新.setEnabled(状態 is not None)
        操作可能 = bool(状態 and 状態.HEAD and not 状態.継続操作 and not 状態.マージ中 and not 状態.競合)
        self.ブランチ欄.setEnabled(bool(状態 and not 状態.継続操作 and not 状態.マージ中 and not 状態.競合))
        self.新規.setEnabled(操作可能)
        self.同期を描画()
        self.Explorer.setEnabled(状態 is not None)
        self.VSCode.setEnabled(状態 is not None)
        self.アップロード.setEnabled(状態 is not None)
        件数 = len(状態.ステージ済み) if 状態 else 0
        マージ中 = bool(状態 and 状態.マージ中)
        選択数 = sum(チェック != Qt.CheckState.Unchecked and not 行.競合 and 行.全体差分 is not None
                  for チェック, 行 in self.チェックを読む())
        必須を除外 = マージ中 and any(行.ステージ済み and チェック == Qt.CheckState.Unchecked
                               for チェック, 行 in self.チェックを読む())
        self.全選択.setEnabled(bool(self.変更一覧.topLevelItemCount()))
        self.全解除.setEnabled(self.全選択.isEnabled())
        self.HTML可否を更新(選択数)
        self.コミット.setText("マージを確定" if マージ中 else f"{選択数} 件をコミット" if 選択数 else "コミット")
        self.コミット.setObjectName("gitAttention" if マージ中 else "accent")
        self.コミット.setToolTip("マージを確定するには、ステージ済みの全ファイルを選択してください。"
                            if 必須を除外 else "コミット (Ctrl+Enter)")
        self.件名.setPlaceholderText("マージの件名（任意）" if マージ中 else "コミットの件名")
        self.コミット.setEnabled(bool(状態 and not 状態.継続操作 and not 状態.競合
                                  and not 必須を除外 and (マージ中 or 選択数 and self.件名.text().strip())))
        続行可能 = bool(状態 and 状態.継続操作 in Git.継続できる操作)
        self.続行欄.setVisible(続行可能)
        self.続行.setEnabled(続行可能 and not 状態.競合)
        退避対象あり = bool(操作可能 and (件数 or any(
            self.未追跡も退避.isChecked() or 変更.種別 != "?" for 変更 in 状態.未ステージ
        )))
        追跡済みの変更 = bool(状態 and (件数 or any(変更.種別 != "?" for 変更 in 状態.未ステージ)))
        退避選択 = self.退避一覧.currentItem() is not None
        self.退避.setEnabled(退避対象あり)
        self.復元.setEnabled(退避選択 and 操作可能 and not 追跡済みの変更)
        self.退避削除.setEnabled(退避選択 and 操作可能)
        self.マージ.setEnabled(bool(操作可能 and 状態.ブランチ and not 追跡済みの変更
                                and self.比較結果 and self.比較結果.比較先のみ))
        self.マージ.setToolTip("マージの前に変更をコミットするか退避してください。" if 追跡済みの変更 else "")
        self.管理.setEnabled(状態 is not None)
        if self.追加操作 is not None:
            self.追加操作.利用状態を反映()

    def コミット対象を切り替える(self, 項目, 列):
        if 列 == 0 and 項目.data(0, データ役割):
            self.絞り込む()
            self.操作を更新()

    def チェックを読む(self):
        return [(項目.checkState(0), 行) for 項目, 行 in self.変更項目()]

    def コミットする(self):
        if not self.コミット.isEnabled() or self.アプリ.処理中:
            return
        状態 = self.状態
        件名, 本文 = self.件名.text().strip(), self.本文.toPlainText().strip()
        メッセージ = "\n\n".join(項目 for 項目 in (件名, 本文) if 項目)
        全体パス, 選択パス = set(), {}
        for チェック, 行 in self.チェックを読む():
            if 行.競合:
                continue
            for 変更 in (行.ステージ済み, 行.未ステージ):
                if 変更:
                    全体パス.update(変更.操作パス)
            if チェック != Qt.CheckState.Unchecked and 行.全体差分 is not None:
                if 行.ステージ済み:
                    for パス in 行.ステージ済み.操作パス:
                        選択パス.setdefault(パス, False)
                if 行.未ステージ and チェック == Qt.CheckState.Checked:
                    選択パス.update(dict.fromkeys(行.未ステージ.操作パス, True))

        def 完了():
            self.件名.clear()
            self.本文.clear()

        self.リポジトリを操作("コミットしています…", lambda r: r.選択をコミット(状態, メッセージ, 全体パス, 選択パス), 完了,
                       成功案内="マージを確定しました。" if 状態.マージ中 else "コミットしました。")

    def 切り替える(self, 番号):
        名前 = self.ブランチ欄.itemData(番号)
        self.ブランチ欄.setCurrentIndex(max(0, self.ブランチ欄.findData(self.状態.ブランチ)))
        if 名前 and 名前 != self.状態.ブランチ:
            self.リポジトリを操作("ブランチを切り替えています…", lambda r: r.ブランチに切替(名前), 取得する=True)

    def ブランチを作る(self):
        名前, OK = QInputDialog.getText(self.画面, "ブランチの作成", "新しいブランチ名")
        if OK and 名前.strip():
            self.リポジトリを操作("ブランチを作成しています…", lambda r: r.ブランチを作成(名前.strip()), 取得する=True)

    def 同期を描画(self):
        操作, 名前, 有効 = 同期表示(self.状態)
        状態 = self.状態
        注意 = 状態 and (状態.競合 or 状態.マージ中 or 状態.継続操作 or (状態.送信待ち and 状態.取得待ち))
        強調 = "attention" if 注意 else "pending" if 操作 in ("Pull", "Push") else ""
        if self.同期ボタン.property("syncState") != 強調:
            self.同期ボタン.setProperty("syncState", 強調)
            self.同期ボタン.style().unpolish(self.同期ボタン)
            self.同期ボタン.style().polish(self.同期ボタン)
        self.同期ボタン.setText(self.同期中 or 名前)
        self.同期ボタン.setEnabled(有効 and not self.同期中)
        if self.同期中:
            色 = self.同期ボタン.palette().color(QPalette.ColorRole.ButtonText).name()
            self.同期ボタン.setIcon(取得アイコン(self.回転角, 色))
            self.回転角 = (self.回転角 - 30) % 360
        else:
            self.同期ボタン.setIcon(QIcon())
        self.同期時刻を表示()

    def 同期時刻を表示(self):
        リモート = 同期先(self.状態)
        表示 = "リモート未設定" if self.状態 else "リポジトリ未選択"
        if リモート:
            時刻 = self.履歴設定.最終取得(self.リポジトリ.パス, リモート)
            表示 = "最終取得：" + 取得時刻の表示(time() - 時刻 if 時刻 else None)
        if self.同期中:
            表示 = "処理中…"
        self.取得時刻.setText(表示)
        self.取得時刻.進行を設定(self.同期中)

    def 同期する(self):
        状態 = self.状態
        名前, 表示, 有効 = 同期表示(状態)
        if not 有効:
            return
        リモート = 同期先(状態)
        if 名前 == "Pull":
            if 状態.送信待ち:
                self.通知する("ローカルとリモートの履歴が分岐しています。「ブランチ比較」で取り込むか、操作メニューからRebaseしてください。")
                return
            self.リポジトリを操作("Pullしています…", lambda r: r.Pull(状態), lambda: self.履歴設定.同期を記録(self.リポジトリ.パス, 取得先=リモート),
                           同期見出し=f"Pull {リモート}…", 成功案内="Pullが完了しました。", 失敗案内="Pullに失敗しました。")
        elif 名前 == "Fetch":
            self.リポジトリを操作("Fetchしています…", 取得する=True, 同期見出し=f"Fetch {リモート}…")
        else:
            self.リポジトリを操作("Pushしています…", lambda r: r.Push(状態, リモート), 同期見出し=表示 + "…",
                           成功案内="Pushが完了しました。", 失敗案内="Pushに失敗しました。")

    def 外部で開く(self, コード):
        if not self.リポジトリの場所が有効():
            return
        パス = self.リポジトリ.パス
        if not コード:
            if not パスを開く(パス):
                self.通知する("Explorerでリポジトリを開けませんでした。")
            return
        候補 = [Path(os.environ[名前]) / 先 for 名前, 先 in (
            ("LOCALAPPDATA", "Programs/Microsoft VS Code/Code.exe"), ("ProgramFiles", "Microsoft VS Code/Code.exe"),
            ("ProgramFiles(x86)", "Microsoft VS Code/Code.exe"),
        ) if os.environ.get(名前)]
        PATH = os.pathsep.join(値 for 値 in os.get_exec_path() if Path(値).is_absolute())
        実行ファイル = next((str(候補先) for 候補先 in 候補 if 候補先.is_file()), None) or shutil.which("Code.exe", path=PATH)
        if not 実行ファイル or not self.VSCodeを起動(実行ファイル, パス):
            self.通知する("VS Codeを開けませんでした。Visual Studio Codeのインストール先を確認してください。")

    @staticmethod
    def VSCodeを起動(実行ファイル, パス):
        環境 = QProcessEnvironment.systemEnvironment()
        for 名前 in ("ELECTRON_RUN_AS_NODE", "VSCODE_IPC_HOOK_CLI"):
            環境.remove(名前)
        プロセス = QProcess()
        プロセス.setProcessEnvironment(環境)
        プロセス.setProgram(実行ファイル)
        プロセス.setArguments(["--new-window", str(パス)])
        return プロセス.startDetached()

    def アップロード元を選ぶ(self, *, フォルダ=False):
        if not self.リポジトリの場所が有効():
            return
        if フォルダ:
            選択 = QFileDialog.getExistingDirectory(self.画面, "アップロードするフォルダ")
        else:
            選択, _ = QFileDialog.getOpenFileName(self.画面, "アップロードするファイル", "", 全形式)
        if 選択:
            self.ドロップを受信([選択])

    def ドロップを受信(self, 一覧):
        if len(一覧) != 1:
            self.通知する("アップロードするファイルまたはフォルダを1件指定してください。")
            return
        if self.アプリ.処理中 or not self.リポジトリの場所が有効():
            return
        元 = Path(一覧[0])
        リポジトリ, 状態 = self.リポジトリ, self.状態
        親 = QFileDialog.getExistingDirectory(self.画面, "保存先の親フォルダを選択", str(リポジトリ.パス))
        if not 親:
            return

        def 検証():
            指定 = git_upload.保存先を決める(リポジトリ.パス, 元, 親)
            return git_upload.差分を調べる(指定)

        def 完了(計画):
            if not 計画.差分あり:
                self.通知する("差分がありませんでした。")
                return
            if (計画.更新 or 計画.削除 or 計画.削除フォルダ) and not self.取り込みを確認(計画):
                self.通知する("アップロードをキャンセルしました。")
                return

            def 保存(対象):
                return git_upload.取り込む(計画.指定, 計画=計画, 削除を許可=True,
                                       書込みを確認=lambda: 対象.作業位置を確認(対象.状態(), 状態))

            self.リポジトリを操作("変更分を反映しています…", 保存, 変更タブへ=True, 同期見出し="アップロード中…")

        self.処理する("アップロード前に差分を調べています…", 検証, 完了)

    def 取り込みを確認(self, 計画):
        保存先 = 計画.指定.保存先
        文 = f"{保存先}\n\n{計画.件数を表示()}\n\n差分をローカルリポジトリに反映しますか？"
        確認 = QMessageBox(QMessageBox.Icon.Warning, "アップロードの差分を確認", 文,
                         QMessageBox.StandardButton.Cancel, self.画面)
        確認.setTextFormat(Qt.TextFormat.PlainText)
        確認.setDetailedText("\n".join(
            f"{状態}  {パス.as_posix() if パス.parts else 保存先.name}{末尾}"
            for 状態, 一覧, 末尾 in (("追加", 計画.追加, ""), ("変更", 計画.更新, ""), ("削除", 計画.削除, ""),
                               ("追加", 計画.作成フォルダ, "/"), ("削除", 計画.削除フォルダ, "/"))
            for パス in 一覧
        ))
        反映 = 確認.addButton("反映する", QMessageBox.ButtonRole.AcceptRole)
        確認.setDefaultButton(QMessageBox.StandardButton.Cancel)
        確認.exec()
        return 確認.clickedButton() == 反映

    def タブを切り替える(self, 番号):
        self.ドロップ表示.hide()
        if self.状態 is None:
            return
        self.操作を更新()
        if 番号 == 0:
            self.作業差分を開く(self.変更一覧.currentItem())
        elif 番号 == 1:
            if self.履歴比較名:
                self.履歴差分を開く(self.履歴ファイル.currentItem())
            elif self.全履歴 is None and self.履歴に戻る.isHidden():
                self.通常履歴を読む()
            else:
                self.コミットを選ぶ(self.履歴一覧.currentItem())
        elif 番号 == self.比較タブ:
            self.比較先を読む()
        elif 番号 == self.退避タブ:
            self.退避を読み込む()

    def 作業差分を開く(self, 項目, *_):
        行 = 項目.data(0, データ役割) if 項目 else None
        self.作業差分欄.setVisible(bool(行 and 行.未ステージ and 行.ステージ済み))
        self.作業差分欄.setCurrentIndex(0 if 行 and not 行.競合 and 行.全体差分 else 1)
        if 行 is None:
            案内 = "条件に一致するファイルがありません。" if self.変更一覧.topLevelItemCount() else "ファイルの変更はありません。"
            self.差分をクリア(案内)
        elif 行.競合:
            self.競合を表示(行.競合)
        else:
            self.作業差分を表示(行, "全体" if 行.全体差分 else "ステージ済み")

    def 作業差分を切り替える(self, 番号):
        行 = self.現在の変更行()
        if 行 and not 行.競合:
            self.作業差分を表示(行, self.作業差分欄.itemData(番号))

    def 作業差分を表示(self, 行, 分類):
        状態 = self.状態
        if 分類 == "全体" and 行.全体差分 is None:
            self.差分をクリア("コミット済みの内容と作業ファイルに差分はありません。")
            return
        if 分類 == "全体":
            変更, 表示名, 範囲 = 行.全体差分, "作業ファイルの差分", None
        elif 分類 == "ステージ済み":
            変更 = 行.ステージ済み
            表示名 = "ステージ済みの差分"
            範囲 = Git比較範囲(分類, "HEAD" if 状態.HEAD else "初回コミット前", "ステージ（インデックス）",
                          状態.ステージ済み, 基準ID=状態.HEAD, 作業状態=状態)
        else:
            変更 = 行.未ステージ
            表示名 = "未選択の差分"
            範囲 = Git比較範囲(分類, "ステージ（インデックス）", "作業ツリー", 状態.未ステージ, 作業状態=状態)
        self.差分を開く(変更, 表示名, 範囲=範囲, プレビュー=True)

    def 確認する(self, タイトル, 本文):
        確認 = QMessageBox(QMessageBox.Icon.Question, タイトル, 本文,
                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self.画面)
        確認.setTextFormat(Qt.TextFormat.PlainText)
        確認.setDefaultButton(QMessageBox.StandardButton.No)
        return 確認.exec() == QMessageBox.StandardButton.Yes

    def 比較の選択肢を表示(self, 状態):
        選択 = self.比較先.currentData()
        with QSignalBlocker(self.比較先):
            self.比較先.clear()
            self.比較先.addItem("比較するブランチを選択")
            for 枝 in 状態.参照一覧:
                if 枝.参照 == f"refs/heads/{状態.ブランチ}":
                    continue
                self.比較先.addItem(枝.表示名, 枝)
                if 選択 and 選択.参照 == 枝.参照:
                    self.比較先.setCurrentIndex(self.比較先.count() - 1)
        self.比較先.setEnabled(bool(状態.HEAD and self.比較先.count() > 1))
        self.比較結果 = None

    def 比較先を読む(self, *_):
        比較先 = self.比較先.currentData()
        状態, リポジトリ = self.状態, self.リポジトリ
        self.比較結果 = None
        self.比較集計.clear()
        with QSignalBlocker(self.比較ファイル):
            self.比較ファイル.clear()
        self.操作を更新()
        if not 比較先 or not 状態.HEAD:
            self.差分をクリア("ローカルまたはリモート追跡ブランチを選んでください。")
            return
        現在 = 状態.ブランチ or 状態.HEAD[:8]
        表題 = f"{現在} → {比較先.表示名}"
        self.差分をクリア("ブランチ間の差分を読み込んでいます…", 表題)

        def 完了(結果):
            self.比較結果 = 結果
            ダーク = self.アプリ.設定.外観 == "dark"
            現在のみ = 差分数を着色(結果.現在のみ, "+", ダーク, 追加=True)
            比較先のみ = 差分数を着色(結果.比較先のみ, "−", ダーク, 追加=False)
            self.比較集計.setTextFormat(Qt.TextFormat.RichText)
            self.比較集計.setText(f"現在のみ {現在のみ} 件  ·  比較先のみ {比較先のみ} 件")
            self.比較集計.setToolTip(f"現在にだけあるコミット：{結果.現在のみ}件\n比較先にだけあるコミット：{結果.比較先のみ}件")
            self.変更ファイルを表示(self.比較ファイル, 結果.変更)
            self.操作を更新()
            self.比較差分を開く(self.比較ファイル.currentItem())

        self.処理する("ブランチ間の差分を読み込んでいます…", lambda: リポジトリ.ブランチを比較(状態, 比較先), 完了)

    def 比較差分を開く(self, 項目, *_):
        比較先 = self.比較先.currentData()
        if 比較先 is None or self.比較結果 is None:
            self.差分をクリア("比較するブランチを選んでください。")
            return
        現在 = self.状態.ブランチ or self.状態.HEAD[:8]
        範囲 = Git比較範囲("ブランチ比較", 現在, 比較先.表示名, self.比較結果.変更, self.状態.HEAD, 比較先.ID)
        if 項目:
            self.差分を開く(項目.data(データ役割), f"{現在} → {比較先.表示名}", 範囲=範囲)
        else:
            self.差分をクリア("ブランチ間にファイルの差分はありません。")
            self.HTML出力対象を設定(範囲)

    def マージする(self):
        if not self.マージ.isEnabled():
            return
        状態, 比較先 = self.状態, self.比較先.currentData()
        if self.確認する("ブランチをマージ", f"{比較先.表示名} を現在のブランチ「{状態.ブランチ}」へ取り込みますか？"):
            self.リポジトリを操作("ブランチをマージしています…", lambda リポジトリ: リポジトリ.マージ(状態, 比較先),
                           変更タブへ=True, 成功案内="マージが完了しました。")

    def マージを中止(self):
        状態 = self.状態
        if self.確認する("マージの中止", "マージを中止しますか？ マージ開始後の競合解消の編集も取り消されます。"):
            self.リポジトリを操作("マージを中止しています…", lambda リポジトリ: リポジトリ.マージを中止(状態),
                           変更タブへ=True, 成功案内="マージを中止しました。")

    def 続きの操作(self, 手順):
        状態 = self.状態
        選択 = {"--continue": "続行", "--abort": "中止", "--skip": "スキップ"}[手順]
        if 手順 != "--continue" and not self.確認する(選択, f"進行中の操作を{選択}しますか？ 競合解消の編集も取り消されます。"):
            return
        self.リポジトリを操作(f"{選択}しています…", lambda r: Git.進行中の操作を処理(r, 状態, 手順), 変更タブへ=True)

    def 競合を表示(self, 競合):
        名前 = 競合.パス
        マージ中 = bool(self.状態.マージ中 or self.状態.継続操作)
        案内 = ("左の行番号は現在の版、右の行番号は相手の版です。保存したら「編集内容で解決」を押します。"
              if マージ中 else "Gitの競合ステージ2と3を表示しています。保存したら「編集内容で解決」を押します。")
        if self.状態.継続操作 == "rebase":
            案内 = "左は積み直し先、右は適用中のコミットです。「編集内容で解決」を押してRebaseを続行します。"
        if 競合.現在 or 競合.相手:
            変更一覧 = tuple(Git変更("U", 項目.現在, 項目.相手) for 項目 in self.状態.競合 if 項目.現在 or 項目.相手)
            状態 = self.状態
            基準名, 対象名 = ("積み直し先", "適用中のコミット") if 状態.継続操作 == "rebase" else (
                "現在側（ステージ2）", "相手側（ステージ3）",
            )
            範囲 = Git比較範囲("競合", 基準名, 対象名, 変更一覧, 状態.HEAD,
                          状態.マージ中[0] if len(状態.マージ中) == 1 else "")
            self.差分を開く(Git変更("U", 競合.現在, 競合.相手), "競合", 案内, 範囲=範囲, プレビュー=True)
        else:
            self.差分をクリア("双方で削除されています。", 名前)
        self.現在の版.setVisible(マージ中)
        self.相手の版.setVisible(マージ中)
        self.現在の版.setText("現在を採用" if 競合.現在 else "現在の削除を採用")
        self.相手の版.setText("相手を採用" if 競合.相手 else "相手の削除を採用")
        エディターを開ける = self.競合の編集先(競合) is not None
        self.エディター.setVisible(エディターを開ける)
        self.競合操作欄.show()

    def 競合を解決(self):
        競合, 状態 = self.表示中の競合(), self.状態
        if 競合 is None or not self.確認する("競合を解決", f"{競合.パス}\n作業ファイルの内容で解決済みにしますか？"):
            return

        def 解決(リポジトリ):
            現在 = リポジトリ.状態()
            リポジトリ.作業位置を確認(現在, 状態)
            if 競合 not in 現在.競合:
                raise Gitエラー("競合の状態が変わりました。")
            リポジトリ.ステージ((競合.パス,))

        self.リポジトリを操作("競合を解決しています…", 解決)

    def 表示中の競合(self):
        行 = self.現在の変更行()
        return 行.競合 if 行 else None

    def 競合の編集先(self, 競合):
        ルート = self.リポジトリ.パス
        パス = ルート / 競合.パス
        if (パス.suffix.lower() not in 対応拡張子 and not パス.is_symlink() and パス.is_file()
                and パス.resolve().is_relative_to(ルート.resolve())):
            return パス
        return None

    def 競合を編集(self):
        競合 = self.表示中の競合()
        パス = self.競合の編集先(競合) if 競合 else None
        if パス is None:
            return
        メモ帳 = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "notepad.exe")
        起動, _ = QProcess.startDetached(str(メモ帳), [str(パス)])
        if not 起動:
            self.通知する("メモ帳を開けませんでした。")

    def 競合を採用(self, 相手を採用):
        状態 = self.状態
        競合 = self.表示中の競合()
        if not (状態.マージ中 or 状態.継続操作) or not 競合:
            return
        版 = "相手の版" if 相手を採用 else "現在の版"
        if self.確認する("競合を解消", f"{競合.パス}\n{版}を採用してステージしますか？ 作業ツリーの内容は選んだ版に置き換わります。"):
            self.リポジトリを操作("選んだ版をステージしています…",
                           lambda リポジトリ: リポジトリ.競合の版を採用(状態, 競合, 相手を採用))

    def 退避一覧を表示(self, 一覧):
        以前 = self.退避一覧.currentItem()
        ID = 以前.data(データ役割).ID if 以前 else ""
        with QSignalBlocker(self.退避一覧):
            self.退避一覧.clear()
            行 = 0
            for 番号, 退避 in enumerate(一覧):
                表示 = QListWidgetItem(f"{退避.件名}\n{退避.日時[:16]}")
                表示.setToolTip(f"{退避.参照}\n{退避.ID}")
                表示.setData(データ役割, 退避)
                self.退避一覧.addItem(表示)
                if 退避.ID == ID:
                    行 = 番号
            self.退避一覧.setCurrentRow(行)

    def 退避を読み込む(self):
        if self.アプリ.処理中:
            return
        リポジトリ, 状態 = self.リポジトリ, self.状態
        self.差分をクリア("退避一覧を読み込んでいます…", 読み込み中=True)

        def 完了(結果):
            if (self.リポジトリ is not リポジトリ or self.状態 is not 状態
                    or self.タブ.currentIndex() != self.退避タブ):
                return
            self.状態 = replace(状態, 退避一覧=結果.一覧)
            self.退避一覧を表示(結果.一覧)
            if 結果.エラー:
                案内 = f"退避一覧を読み込めませんでした。\n{結果.エラー}"
                self.操作を更新()
                self.差分をクリア(案内)
                self.通知する(案内)
            else:
                self.退避を表示()

        self.処理する("退避一覧を読み込んでいます…", lambda: 一覧を取得(リポジトリ.退避一覧を読む), 完了)

    def 退避を表示(self, *_):
        self.操作を更新()
        with QSignalBlocker(self.退避ファイル):
            self.退避ファイル.clear()
        項目 = self.退避一覧.currentItem()
        if 項目:
            退避 = 項目.data(データ役割)
            リポジトリ = self.リポジトリ
            self.差分をクリア("退避内容を読み込んでいます…", 退避.件名)

            def 完了(一覧):
                self.変更ファイルを表示(self.退避ファイル, 一覧)
                self.退避差分を表示(self.退避ファイル.currentItem())

            self.処理する("退避内容を読み込んでいます…", lambda: Git.退避の変更(リポジトリ, 退避), 完了)
        else:
            self.差分をクリア("退避はありません。作業中の変更を退避してから、別のブランチに切り替えられます。")

    def 退避差分を表示(self, 項目, *_):
        if 項目:
            退避 = self.退避一覧.currentItem().data(データ役割)
            範囲 = Git比較範囲("退避", "退避時点のHEAD", f"{退避.参照} · {退避.件名}", self.一覧内の変更(self.退避ファイル), 対象ID=退避.ID)
            self.差分を開く(項目.data(データ役割), "退避", "復元先は現在のブランチです。復元後も退避一覧に残ります。", 範囲=範囲)
        else:
            self.差分をクリア("この退避にファイルの差分はありません。")

    def 変更を退避(self):
        状態, 未追跡 = self.状態, self.未追跡も退避.isChecked()
        件名 = self.退避名.text().strip() or "VBA2SRCで退避"
        self.リポジトリを操作("変更を退避しています…", lambda リポジトリ: リポジトリ.変更を退避(状態, 件名, 未追跡),
                       self.退避名.clear, 成功案内="変更を退避しました。", 退避を更新=True)

    def 退避を復元(self):
        if not self.復元.isEnabled():
            return
        状態 = self.状態
        退避 = self.退避一覧.currentItem().data(データ役割)
        ステージ = self.ステージも復元.isChecked()
        self.リポジトリを操作("退避から復元しています…", lambda リポジトリ: リポジトリ.退避を復元(状態, 退避, ステージ),
                       変更タブへ=True, 成功案内="退避した変更を復元しました。", 退避を更新=True)

    def 退避を削除(self):
        if not self.退避削除.isEnabled():
            return
        退避 = self.退避一覧.currentItem().data(データ役割)
        if self.確認する("退避の削除", f"{退避.件名}\nこの退避を削除しますか？"):
            self.リポジトリを操作("退避を削除しています…", lambda リポジトリ: リポジトリ.退避を削除(退避),
                           成功案内="退避を削除しました。", 退避を更新=True)

    def 変更ファイルを表示(self, 欄, 一覧):
        with QSignalBlocker(欄):
            欄.clear()
            for 変更 in 一覧:
                名前 = 変更の表示名(変更)
                種別 = 状態名.get(変更.種別, "変更")
                表示 = QListWidgetItem(ファイルアイコン(変更.種別, self.アプリ.設定.外観 == "dark"), 名前)
                表示.setData(データ役割, 変更)
                表示.setData(Qt.ItemDataRole.AccessibleTextRole, f"{名前}、{種別}")
                表示.setToolTip(f"{名前}\n{種別}")
                欄.addItem(表示)
            欄.setCurrentRow(0)

    def 状態アイコンを更新(self, ダーク):
        for 項目, 行 in self.変更項目():
            項目.setIcon(1, ファイルアイコン(行.表示種別, ダーク))
        for 欄 in (self.履歴ファイル, self.比較ファイル, self.退避ファイル):
            for 番号 in range(欄.count()):
                項目 = 欄.item(番号)
                項目.setIcon(ファイルアイコン(項目.data(データ役割).種別, ダーク))
        for 欄 in self.Office欄一覧:
            for 番号 in range(欄.一覧.count()):
                項目 = 欄.一覧.item(番号)
                項目.setIcon(ファイルアイコン(Office状態.get(項目.data(データ役割).状態, "M"), ダーク))

    @staticmethod
    def 一覧内の変更(欄):
        return tuple(欄.item(番号).data(データ役割) for 番号 in range(欄.count()))

    def コミットを選ぶ(self, 項目, *_):
        if self.履歴比較名:
            self.履歴比較名 = ""
            self.履歴モード.hide()
            self.履歴に戻る.hide()
        with QSignalBlocker(self.履歴ファイル):
            self.履歴ファイル.clear()
        if not 項目:
            self.差分をクリア("コミット履歴はありません。")
            return
        コミット = 項目.data(データ役割)
        リポジトリ = self.リポジトリ
        self.差分をクリア("コミットの変更を読み込んでいます…", f"{コミット.ID[:8]}  ·  {コミット.件名}")

        def 完了(一覧):
            if コミット.対象パス:
                一覧 = tuple(変更 for 変更 in 一覧 if コミット.対象パス in 変更.操作パス)
            self.変更ファイルを表示(self.履歴ファイル, 一覧)
            self.履歴差分を開く(self.履歴ファイル.currentItem())

        self.プレビューを実行(lambda: リポジトリ.コミットの変更(コミット), 完了)

    def 履歴差分を開く(self, 項目, *_):
        一覧 = self.一覧内の変更(self.履歴ファイル)
        if self.履歴比較名:
            左, 右 = self.履歴比較ID
            範囲 = Git比較範囲("コミット間比較", 左[:8], 右[:8], 一覧, 左, 右)
        else:
            選択コミット = self.履歴一覧.currentItem()
            if 選択コミット is None:
                self.差分をクリア("コミット履歴はありません。")
                return
            コミット = 選択コミット.data(データ役割)
            範囲 = Git比較範囲("コミット", "第1親" if コミット.親 else "初回コミット前",
                          コミット.件名 or "コミット", 一覧, コミット.親, コミット.ID)
        if 項目:
            self.差分を開く(項目.data(データ役割), self.履歴比較名 or "コミット", 範囲=範囲, プレビュー=True)
        else:
            self.差分をクリア("表示するファイルの差分はありません。")
            self.HTML出力対象を設定(範囲)

    def コミット詳細を開く(self, 項目):
        if self.リポジトリ is None:
            return
        コミット = 項目.data(データ役割)
        リポジトリ = self.リポジトリ
        待機 = self.プレビューを開始(Git.コミット詳細を読む, リポジトリ, コミット)
        窓 = コミット詳細画面(self.アプリ, リポジトリ, コミット, 待機,
                       lambda 名前: self.詳細から操作(リポジトリ, コミット.ID, 名前))
        窓.show()

    def 詳細から操作(self, リポジトリ, ID, 名前):
        if self.アプリ.処理中:
            return "現在の処理が完了してから実行してください。"
        if self.リポジトリ is None or self.リポジトリ.パス != リポジトリ.パス:
            return "このコミットのリポジトリをGitページで開いてください。"
        if 名前 == "HEADと比較":
            if not self.状態 or not self.状態.HEAD:
                return "比較先のHEADがありません。"
            現在 = self.状態.HEAD
            self.アプリ.ナビボタン.button(3).click()
            self.処理する("2コミットを比較しています…", lambda: Git.コミットを比較(リポジトリ, ID, 現在),
                         lambda 値: self.任意の比較を表示(*値))
            return None
        if not self.追加操作.操作[名前].isEnabled():
            return "現在のブランチの状態では実行できません。"
        if 名前 == "タグを作成…":
            self.追加操作.タグを作成(ID)
        elif 名前 == "Reset…":
            self.追加操作.Reset(ID)
        else:
            操作 = {"Revert…": "revert", "Cherry-pick…": "cherry-pick"}[名前]
            self.追加操作.コミットを適用(操作, ID)
        return None

    def 履歴一覧を表示(self, 履歴, 見出し=""):
        self.履歴モード.setText(見出し)
        self.履歴モード.setVisible(bool(見出し))
        self.履歴に戻る.setVisible(bool(見出し))
        with QSignalBlocker(self.履歴一覧):
            self.履歴一覧.clear()
            for コミット in 履歴:
                日時 = datetime.fromisoformat(コミット.日時).astimezone(日本時間).strftime("%Y-%m-%d %H:%M:%S")
                項目 = QListWidgetItem(
                    f"{コミット.件名 or '（件名なし）'}\n{コミット.ID[:8]}  ·  {コミット.作成者}\n{日時}"
                )
                項目.setToolTip(f"{コミット.日時}\n{コミット.ID}")
                項目.setData(データ役割, コミット)
                self.履歴一覧.項目を追加(項目)
            self.履歴一覧.setCurrentRow(0)

    def 通常履歴に戻る(self):
        self.履歴比較名 = ""
        if self.全履歴 is None:
            self.通常履歴を読む()
        else:
            self.履歴一覧を表示(self.全履歴)
            self.コミットを選ぶ(self.履歴一覧.currentItem())

    def 通常履歴を読む(self):
        if self.アプリ.処理中:
            return
        リポジトリ, 状態 = self.リポジトリ, self.状態
        if not 状態.HEAD:
            self.全履歴 = ()
            self.通常履歴に戻る()
            return
        self.履歴一覧を表示(())
        with QSignalBlocker(self.履歴ファイル):
            self.履歴ファイル.clear()
        self.履歴モード.setText("コミット履歴を読み込んでいます…")
        self.履歴モード.show()
        self.差分をクリア("コミット履歴を読み込んでいます…", 読み込み中=True)

        def 完了(結果):
            if self.リポジトリ is not リポジトリ or self.状態 is not 状態 or self.タブ.currentIndex() != 1:
                return
            if 結果.エラー:
                self.履歴の取得失敗(結果.エラー)
                self.通知する(f"コミット履歴を読み込めませんでした。\n{結果.エラー}")
            else:
                self.全履歴 = 結果.一覧
                self.通常履歴に戻る()

        self.処理する("コミット履歴を読み込んでいます…", lambda: 一覧を取得(lambda: リポジトリ.履歴(状態.HEAD)), 完了)

    def 履歴の取得失敗(self, エラー):
        self.履歴モード.setText("コミット履歴を読み込めませんでした。")
        self.履歴モード.show()
        self.差分をクリア(f"コミット履歴を読み込めませんでした。\n{エラー}")

    def 検索履歴を表示(self, 履歴, 見出し):
        with QSignalBlocker(self.タブ):
            self.タブ.setCurrentIndex(1)
        self.履歴比較名 = ""
        self.履歴一覧を表示(履歴, 見出し)
        self.操作を更新()
        self.コミットを選ぶ(self.履歴一覧.currentItem())

    def 任意の比較を表示(self, 左, 右, 変更):
        with QSignalBlocker(self.タブ), QSignalBlocker(self.履歴一覧):
            self.タブ.setCurrentIndex(1)
            self.履歴一覧.clear()
        self.履歴比較名 = f"{左[:8]} → {右[:8]}"
        self.履歴比較ID = (左, 右)
        self.履歴モード.setText(self.履歴比較名)
        self.履歴モード.show()
        self.履歴に戻る.show()
        self.変更ファイルを表示(self.履歴ファイル, 変更)
        self.操作を更新()
        self.履歴差分を開く(self.履歴ファイル.currentItem())

    def 巡回中のファイル(self):
        番号 = self.タブ.currentIndex()
        一覧 = self.巡回ファイル一覧()
        選択 = 一覧.currentItem()
        if 選択 is None or 選択.isHidden():
            return None
        ファイル = 選択.data(0, データ役割) if 番号 == 0 else 選択.data(データ役割)
        内部 = self.Office欄一覧[番号].一覧.currentItem()
        return 番号, ファイル.パス, 内部.data(データ役割).パス if 内部 else None

    def 巡回ファイル一覧(self):
        return (self.変更一覧, self.履歴ファイル, self.比較ファイル, self.退避ファイル)[self.タブ.currentIndex()]

    def 次のファイルを選ぶ(self):
        一覧 = self.巡回ファイル一覧()
        Office欄 = self.Office欄一覧[self.タブ.currentIndex()]
        内部一覧 = Office欄.表示行()
        現在 = Office欄.一覧.currentItem()
        内部行 = 内部一覧.index(現在) + 1 if 現在 in 内部一覧 else 0
        if 内部行 < len(内部一覧):
            Office欄.一覧.setCurrentItem(内部一覧[内部行])
            return True
        if 一覧 is self.変更一覧:
            項目一覧 = [項目 for 項目, _ in self.変更項目() if not 項目.isHidden()]
        else:
            項目一覧 = [一覧.item(番号) for 番号 in range(一覧.count()) if not 一覧.item(番号).isHidden()]
        if len(項目一覧) > 1:
            次 = (項目一覧.index(一覧.currentItem()) + 1) % len(項目一覧)
            一覧.setCurrentItem(項目一覧[次])
            return True
        if len(内部一覧) > 1:
            Office欄.一覧.setCurrentItem(内部一覧[0])
            return True
        return False

    def 差分をクリア(self, 案内, 名前="", *, Officeを保持=False, 読み込み中=False):
        self.差分.巡回をリセット()
        if self.プレビュー is not None:
            self.プレビュー[0].cancel()
            self.プレビュー = None
        self.プレビュータイマー.stop()
        self.HTML出力対象を設定(None)
        if self.タブ.currentIndex() != 0:
            self.作業差分欄.hide()
        self.競合操作欄.hide()
        self.表示名.setText(名前)
        self.表示名.setVisible(bool(名前))
        self.表示中の差分項目 = None
        for 番号, 欄 in enumerate(self.Office欄一覧):
            if Officeを保持 and 番号 == self.タブ.currentIndex() and 欄.展開:
                with QSignalBlocker(欄.一覧):
                    欄.一覧.clear()
            else:
                欄.一覧を表示(())
        self.差分.案内を表示(案内, 読み込み中=読み込み中)

    def HTML出力対象を設定(self, 範囲, 変更=None, 表示内容=None):
        self.HTML範囲 = 範囲
        self.HTML選択 = 変更
        self.HTML表示内容 = 表示内容
        self.HTML可否を更新()

    def HTML可否を更新(self, 選択数=None):
        if self.タブ.currentIndex() != 0 or (self.HTML範囲 and self.HTML範囲.種類 == "競合"):
            有効 = self.HTML範囲 is not None
        else:
            有効 = bool(self.HTML対象を読む()) if 選択数 is None else bool(選択数)
        self.HTMLボタン.setEnabled(有効)

    def プレビュー処理中(self):
        return any(not 処理.done() for 処理 in self.プレビュー処理)

    def プレビューを開始(self, 処理, *引数):
        self.アプリ.更新.中断する()
        待機 = self.プレビュー実行器.submit(処理, *引数)
        self.プレビュー処理.add(待機)
        return 待機

    def プレビューを実行(self, 処理, 完了):
        if self.プレビュー is not None:
            self.プレビュー[0].cancel()
        self.プレビュー = self.プレビューを開始(処理), 完了
        self.プレビュータイマー.start()

    def プレビューを確認(self):
        待機, 完了 = self.プレビュー
        if not 待機.done() or self.アプリ.処理中:
            return
        self.プレビュー = None
        self.プレビュータイマー.stop()
        try:
            完了(待機.result())
        except (RuntimeError, OSError, ValueError) as 例外:
            self.Office欄一覧[self.タブ.currentIndex()].一覧を表示(())
            self.差分.案内を表示(str(例外))
            self.通知する(str(例外), 水準="ERROR")

    def 差分を開く(self, 変更, 分類, 追加案内="", *, 範囲=None, プレビュー=False):
        リポジトリ = self.リポジトリ
        名前 = f"{変更の表示名(変更)}   ·   {分類}"
        Office = Office変更か(変更)
        シートを含む = self.アプリ.設定.シートを含む
        VBA保存差分を無視 = self.アプリ.設定.VBA保存差分を無視
        欄 = self.Office欄一覧[self.タブ.currentIndex()]
        self.差分をクリア("差分を読み込んでいます…", 名前, Officeを保持=Office, 読み込み中=True)

        def 処理():
            try:
                return 変更の差分(リポジトリ, 変更, シートを含む=シートを含む, VBA保存差分を無視=VBA保存差分を無視,
                              同一を含む=True)
            except (Gitエラー, OSError) as 例外:
                return Git差分表示(注意=str(例外))

        def 完了(応答):
            項目, 注意 = 応答.項目, 応答.注意
            # Office欄で表示する同一項目は、出力時の差分照合には含めない。
            出力内容 = replace(応答, 項目=tuple(差分 for 差分 in 項目 if 差分.状態 != "同一")) if Office else 応答
            self.HTML出力対象を設定(範囲, 変更, 出力内容)
            注意 = "\n".join(文 for 文 in (注意, 追加案内) if 文)
            if not 項目:
                欄.一覧を表示(())
                self.差分.案内を表示(注意)
                if not プレビュー:
                    self.通知する(注意 or "差分の確認が完了しました。")
                return
            self.差分注意 = 注意
            if Office:
                ダーク = self.アプリ.設定.外観 == "dark"
                選択 = 欄.一覧を表示(tuple((差分, 差分.状態, ファイルアイコン(Office状態.get(差分.状態, "M"), ダーク))
                                      for 差分 in 項目), 応答.Office形式)
                self.モジュールを表示(選択.data(データ役割) if 選択 else None)
            else:
                self.モジュールを表示(項目[0])

        if プレビュー:
            self.プレビューを実行(処理, 完了)
        else:
            self.処理する("ファイルの差分を読み込んでいます…", 処理, 完了, 失敗時=self.差分.案内を表示)

    def HTML対象を読む(self):
        return tuple(
            変更 for チェック, 行 in self.チェックを読む()
            if チェック != Qt.CheckState.Unchecked and not 行.競合
            and (変更 := 行.ステージ済み if チェック == Qt.CheckState.PartiallyChecked else 行.全体差分)
        )

    def HTMLを出力(self):
        範囲 = self.HTML範囲
        変更タブ = self.タブ.currentIndex() == 0 and (範囲 is None or 範囲.種類 != "競合")
        if 変更タブ:
            ファイル = self.HTML対象を読む()
            if not ファイル:
                return
            状態 = self.状態
            範囲 = Git比較範囲("コミット対象", "HEAD" if 状態.HEAD else "初回コミット前",
                          "選択した変更", ファイル, 基準ID=状態.HEAD, 作業状態=状態)
        if 範囲 is None or self.アプリ.処理中:
            return
        既定 = self.アプリ.設定.保存先 or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        from ..paths import HTML出力名

        name = HTML出力名(self.リポジトリ.パス.name, self.アプリ.設定.GitHTML名)
        パス = 比較HTML保存先を選ぶ(self.画面, Path(既定 or "."), "Gitの比較をHTMLに保存", name)
        if パス is None:
            return
        リポジトリ, 選択, 表示 = self.リポジトリ, self.HTML選択, self.HTML表示内容
        項目 = self.表示中の差分項目
        モジュール = 項目.パス if 項目 else None
        if 変更タブ and 選択 not in 範囲.ファイル:
            選択, 表示, モジュール = None, None, None
        ブランチ = self.状態.ブランチ or "ブランチ未選択"
        シートを含む = self.アプリ.設定.シートを含む
        VBA保存差分を無視 = self.アプリ.設定.VBA保存差分を無視

        def 完了(_):
            案内 = "HTMLを保存しました。" if パスを開く(パス) else "HTMLを保存しました。ブラウザーで開けませんでした。"
            self.通知する(f"{案内}{パス}")

        self.処理する("Gitの比較をHTMLに出力しています…",
                   lambda: Git比較をHTML保存(パス, リポジトリ, 範囲, ブランチ, 選択=選択,
                                       モジュール=モジュール, 表示内容=表示, シートを含む=シートを含む,
                                       VBA保存差分を無視=VBA保存差分を無視),
                   完了)

    def モジュールを選ぶ(self, 行, *_):
        self.差分.巡回をリセット()
        self.モジュールを表示(行.data(データ役割) if 行 else None)

    def モジュールを表示(self, 項目):
        self.表示中の差分項目 = 項目
        if 項目 is None:
            if self.プレビュー is not None:
                self.プレビュー[0].cancel()
                self.プレビュー = None
                self.プレビュータイマー.stop()
            self.差分.案内を表示(self.差分注意 or "差分のあるOffice内ファイルはありません。")
            return
        注意 = self.差分注意
        self.差分.案内を表示("差分を整形しています…", 読み込み中=True)

        def 完了(応答):
            if self.表示中の差分項目 is not 項目:
                return
            if 応答 is None:
                self.差分.案内を表示("行差分の表示上限を超えています。")
            else:
                選択 = self.巡回中のファイル()
                self.差分.表示(応答, {}, 識別子=(self.リポジトリ.パス, 選択[1] if 選択 else None))
            if 注意:
                self.差分.集計に追記(注意)
            if self.タブ.currentIndex() not in (0, 1):
                self.アプリ.状態を表示("差分の確認が完了しました。")

        if self.タブ.currentIndex() in (0, 1):
            self.プレビューを実行(lambda: 表示用の行(項目), 完了)
        else:
            self.処理する("差分を整形しています…", lambda: 表示用の行(項目), 完了,
                       失敗時=self.差分.案内を表示)

    def 通知する(self, メッセージ, *, 水準=None, 通知=None):
        self.アプリ.状態を表示(メッセージ, 分類="Git", 水準=水準, 通知=通知)
