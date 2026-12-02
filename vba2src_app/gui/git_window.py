"""Gitリポジトリを選び、変更、履歴、ファイル差分を確認する。"""

from pathlib import Path

from PySide6.QtCore import QSettings, QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPlainTextEdit,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
)

from ..git_preview import 変更の差分, 状態名, 表示用の行
from ..git_repository import Gitエラー, Gitリポジトリ
from .diff_view import 差分ビュー
from .widgets import パネル, ボタン, ラベル, 横並び

データ役割 = Qt.ItemDataRole.UserRole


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


def 変更の表示名(変更):
    if 変更.前 and 変更.後 and 変更.前.パス != 変更.後.パス:
        return f"{変更.前.パス} → {変更.後.パス}"
    return 変更.パス


class Git画面:
    def __init__(自身, アプリ):
        自身.アプリ = アプリ
        自身.リポジトリ = 自身.状態 = None
        自身.最近 = QSettings("VBA2SRC", "Git")
        自身.画面, 配置 = パネル(余白=18)
        自身.画面.setObjectName("gitPage")
        横並び(配置, ラベル("Git", "heading"), ラベル("BETA", "beta"), None)

        ツールバー, 上部 = パネル(余白=10, 種類="gitToolbar")
        自身.リポジトリ欄 = 一覧入力("リポジトリ", 7)
        自身.リポジトリ欄.activated.connect(自身.最近を開く)
        自身.最近を表示()
        開く, リポジトリメニュー = メニューボタン("開く")
        リポジトリメニュー.addAction("ローカルリポジトリを開く…", 自身.リポジトリを選ぶ)
        リポジトリメニュー.addAction("リポジトリをクローン…", 自身.クローン)
        自身.ブランチ欄 = 一覧入力("現在のブランチ", 5)
        自身.ブランチ欄.activated.connect(自身.切り替える)
        自身.新規 = ボタン("新規", 自身.ブランチを作る)
        自身.新規.setToolTip("ブランチを作成して切り替える")
        自身.同期ボタン, 同期メニュー = メニューボタン("同期")
        自身.同期操作 = {名前: 同期メニュー.addAction(名前) for 名前 in ("Fetch", "Pull", "Push")}
        for 名前, 操作 in 自身.同期操作.items():
            操作.triggered.connect(lambda _, 名前=名前: 自身.同期する(名前))
        自身.更新 = ボタン("更新", 自身.更新する)
        上段 = 横並び(上部, 自身.リポジトリ欄, 開く, 自身.ブランチ欄, 自身.新規)
        上段.setStretch(0, 3)
        上段.setStretch(2, 2)
        自身.同期状態 = ラベル("リポジトリを開いてください。", "muted")
        自身.同期状態.setWordWrap(True)
        自身.同期状態.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        下段 = 横並び(上部, 自身.同期状態, 自身.同期ボタン, 自身.更新)
        下段.setStretch(0, 1)
        配置.addWidget(ツールバー)

        自身.通知欄 = ラベル("", "muted")
        自身.通知欄.setWordWrap(True)
        自身.通知欄.hide()
        配置.addWidget(自身.通知欄)
        自身.タブ = QTabWidget()
        自身.タブ.currentChanged.connect(自身.タブを切り替える)
        自身.変更タブを作成()
        自身.履歴タブを作成()

        右側, 右配置 = パネル(余白=0)
        自身.表示名 = ラベル("", "section")
        自身.表示名.setWordWrap(True)
        自身.表示名.hide()
        右配置.addWidget(自身.表示名)
        自身.モジュール欄 = 一覧入力("比較するVBAモジュールまたは設定", 10)
        自身.モジュール欄.activated.connect(自身.モジュールを表示)
        自身.モジュール欄.hide()
        右配置.addWidget(自身.モジュール欄)
        自身.差分 = 差分ビュー(アプリ.設定, None)
        自身.差分.名前.hide()
        自身.差分.集計.setWordWrap(True)
        自身.差分.案内を表示("リポジトリを開くと変更と履歴を確認できます。")
        右配置.addWidget(自身.差分, 1)
        分割 = QSplitter(Qt.Orientation.Horizontal)
        分割.setChildrenCollapsible(False)
        分割.addWidget(自身.タブ)
        分割.addWidget(右側)
        分割.setSizes([280, 600])
        分割.setStretchFactor(1, 1)
        配置.addWidget(分割, 1)
        自身.操作を更新()

    def 変更タブを作成(自身):
        欄, 配置 = パネル(余白=6)
        自身.変更一覧 = QTreeWidget()
        自身.変更一覧.setAccessibleName("変更ファイル")
        自身.変更一覧.setHeaderHidden(True)
        自身.変更一覧.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        自身.変更一覧.currentItemChanged.connect(自身.作業差分を開く)
        自身.変更一覧.itemSelectionChanged.connect(自身.操作を更新)
        配置.addWidget(自身.変更一覧, 1)
        自身.追加 = ボタン("ステージ", lambda: 自身.ステージ操作(False))
        自身.解除 = ボタン("解除", lambda: 自身.ステージ操作(True))
        自身.解除.setToolTip("選択したファイルをステージから外す")
        横並び(配置, 自身.追加, 自身.解除, None)
        自身.件名 = QLineEdit()
        自身.件名.setAccessibleName("コミットの件名")
        自身.件名.setPlaceholderText("コミットの件名")
        自身.件名.textChanged.connect(自身.操作を更新)
        自身.件名.returnPressed.connect(自身.コミットする)
        配置.addWidget(自身.件名)
        自身.本文 = QPlainTextEdit()
        自身.本文.setAccessibleName("コミットの説明")
        自身.本文.setPlaceholderText("説明（任意）")
        自身.本文.setFixedHeight(48)
        配置.addWidget(自身.本文)
        自身.コミット = ボタン("コミット", 自身.コミットする, 強調=True)
        配置.addWidget(自身.コミット)
        自身.タブ.addTab(欄, "変更")

    def 履歴タブを作成(自身):
        欄, 配置 = パネル(余白=6)
        自身.履歴一覧 = QListWidget()
        自身.履歴一覧.setAccessibleName("コミット履歴")
        自身.履歴一覧.currentItemChanged.connect(自身.コミットを選ぶ)
        配置.addWidget(自身.履歴一覧, 2)
        配置.addWidget(ラベル("コミット内のファイル", "muted"))
        自身.履歴ファイル = QListWidget()
        自身.履歴ファイル.setAccessibleName("コミット内の変更ファイル")
        自身.履歴ファイル.currentItemChanged.connect(自身.履歴差分を開く)
        配置.addWidget(自身.履歴ファイル, 1)
        自身.タブ.addTab(欄, "履歴")

    def 最近を表示(自身, 追加=None):
        一覧 = 自身.最近.value("repositories", [], type=list)
        if 追加:
            一覧 = [str(追加), *(パス for パス in 一覧 if パス != str(追加))][:10]
            自身.最近.setValue("repositories", 一覧)
        with QSignalBlocker(自身.リポジトリ欄):
            自身.リポジトリ欄.clear()
            if 自身.リポジトリ is None:
                自身.リポジトリ欄.addItem("リポジトリ")
            for パス in 一覧:
                自身.リポジトリ欄.addItem(Path(パス).name or パス, パス)
                自身.リポジトリ欄.setItemData(自身.リポジトリ欄.count() - 1, パス, Qt.ItemDataRole.ToolTipRole)
        自身.リポジトリ欄.setToolTip(str(追加 or "最近開いたリポジトリ"))

    def 最近を開く(自身, 番号):
        パス = 自身.リポジトリ欄.itemData(番号)
        if 自身.リポジトリ:
            自身.リポジトリ欄.setCurrentIndex(自身.リポジトリ欄.findData(str(自身.リポジトリ.パス)))
        else:
            自身.リポジトリ欄.setCurrentIndex(0)
        if パス:
            自身.開く(lambda: Gitリポジトリ(パス))

    def リポジトリを選ぶ(自身):
        パス = QFileDialog.getExistingDirectory(自身.画面, "ローカルリポジトリを開く")
        if パス:
            自身.開く(lambda: Gitリポジトリ(パス))

    def クローン(自身):
        接続先, OK = QInputDialog.getText(自身.画面, "クローン", "接続先（GitのURLまたはローカルのフルパス）")
        if not OK or not 接続先.strip():
            return
        保存先 = QFileDialog.getSaveFileName(
            自身.画面, "クローン先の新しいフォルダ名を入力", options=QFileDialog.Option.DontConfirmOverwrite,
        )[0]
        if 保存先:
            自身.開く(lambda: Gitリポジトリ.クローン(接続先.strip(), Path(保存先)), "クローンしています…")

    def 開く(自身, 開く処理, メッセージ="リポジトリを開いています…"):
        def 処理():
            リポジトリ = 開く処理()
            return リポジトリ, *自身.現状を読む(リポジトリ)

        def 完了(応答):
            自身.リポジトリ, 状態, 履歴 = 応答
            自身.最近を表示(自身.リポジトリ.パス)
            自身.件名.clear()
            自身.本文.clear()
            自身.状態を表示(状態, 履歴)
            自身.通知する(f"{自身.リポジトリ.パス.name} を開きました。")

        自身.処理する(メッセージ, 処理, 完了)

    @staticmethod
    def 現状を読む(リポジトリ):
        状態 = リポジトリ.状態()
        return 状態, リポジトリ.履歴(状態.HEAD)

    def 処理する(自身, メッセージ, 処理, 完了):
        def 実行():
            try:
                return 処理(), ""
            except (RuntimeError, OSError, ValueError) as 例外:
                return None, str(例外)

        def 応答(結果):
            値, エラー = 結果
            if エラー:
                自身.通知する(エラー)
            else:
                完了(値)

        自身.アプリ.処理を開始(メッセージ, 実行, 応答)

    def リポジトリを操作(自身, メッセージ, 操作=None, 成功時=None):
        リポジトリ = 自身.リポジトリ

        def 処理():
            エラー = ""
            try:
                if 操作:
                    操作(リポジトリ)
            except Gitエラー as 例外:
                エラー = str(例外)
            return *自身.現状を読む(リポジトリ), エラー

        def 完了(応答):
            状態, 履歴, エラー = 応答
            if not エラー and 成功時:
                成功時()
            自身.状態を表示(状態, 履歴)
            自身.通知する(エラー or "リポジトリの状態を更新しました。")

        自身.処理する(メッセージ, 処理, 完了)

    def 更新する(自身):
        自身.リポジトリを操作("リポジトリの状態を更新しています…")

    def 状態を表示(自身, 状態, 履歴):
        自身.状態 = 状態
        with QSignalBlocker(自身.ブランチ欄):
            自身.ブランチ欄.clear()
            if not 状態.ブランチ:
                自身.ブランチ欄.addItem(f"{状態.HEAD[:8]} (detached)")
            elif 状態.ブランチ not in 状態.ブランチ一覧:
                自身.ブランチ欄.addItem(状態.ブランチ)
            for 名前 in 状態.ブランチ一覧:
                自身.ブランチ欄.addItem(名前, 名前)
            自身.ブランチ欄.setCurrentIndex(max(0, 自身.ブランチ欄.findData(状態.ブランチ)))
        同期 = (f"{状態.追跡先}　↑ {状態.送信待ち}　↓ {状態.取得待ち}" if 状態.追跡先
              else "追跡先なし" if 状態.リモート一覧 else "ローカルリポジトリ")
        if 状態.競合:
            同期 += f"　・　競合 {len(状態.競合)} 件"
        自身.同期状態.setText(同期)
        自身.同期状態.setToolTip(同期)
        自身.変更を表示(状態)
        with QSignalBlocker(自身.履歴一覧):
            自身.履歴一覧.clear()
            for コミット in 履歴:
                表示 = QListWidgetItem(
                    f"{コミット.件名 or '（件名なし）'}\n{コミット.ID[:8]}  ·  {コミット.作成者}  ·  {コミット.日時[:10]}"
                )
                表示.setToolTip(f"{コミット.日時}\n{コミット.ID}")
                表示.setData(データ役割, コミット)
                自身.履歴一覧.addItem(表示)
            自身.履歴一覧.setCurrentRow(0)
        自身.操作を更新()
        自身.タブを切り替える(自身.タブ.currentIndex())

    def 変更を表示(自身, 状態):
        以前 = 自身.変更一覧.currentItem()
        選択 = 以前.data(0, データ役割) if 以前 else None
        with QSignalBlocker(自身.変更一覧):
            自身.変更一覧.clear()
            最初, 選択先 = None, None
            for 分類, 一覧 in (("未ステージ", 状態.未ステージ), ("ステージ済み", 状態.ステージ済み), ("競合", 状態.競合)):
                if not 一覧 and 分類 == "競合":
                    continue
                親 = QTreeWidgetItem(自身.変更一覧, [f"{分類}  ({len(一覧)})"])
                親.setFlags(親.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                for 変更 in 一覧:
                    種別 = "競合" if 分類 == "競合" else 状態名.get(変更.種別, "変更")
                    名前 = 変更 if 分類 == "競合" else 変更の表示名(変更)
                    項目 = QTreeWidgetItem(親, [f"{種別}  {名前}"])
                    項目.setData(0, データ役割, (分類, 変更))
                    項目.setToolTip(0, 名前)
                    最初 = 最初 or 項目
                    if 選択 == (分類, 変更):
                        選択先 = 項目
                親.setExpanded(True)
            自身.変更一覧.setCurrentItem(選択先 or 最初)

    def 選択した変更(自身):
        return [項目.data(0, データ役割) for 項目 in 自身.変更一覧.selectedItems() if 項目.data(0, データ役割)]

    def 操作を更新(自身):
        状態 = 自身.状態
        選択 = 自身.選択した変更()
        自身.追加.setEnabled(any(分類 != "ステージ済み" for 分類, _ in 選択))
        自身.解除.setEnabled(any(分類 == "ステージ済み" for 分類, _ in 選択))
        自身.更新.setEnabled(状態 is not None)
        自身.ブランチ欄.setEnabled(状態 is not None)
        自身.新規.setEnabled(bool(状態 and 状態.HEAD and not 状態.競合))
        自身.同期ボタン.setEnabled(bool(状態 and 状態.リモート一覧))
        自身.同期操作["Fetch"].setEnabled(bool(状態 and 状態.リモート一覧))
        自身.同期操作["Pull"].setEnabled(bool(状態 and 状態.ブランチ and 状態.追跡先 and not 状態.競合))
        自身.同期操作["Push"].setEnabled(bool(状態 and 状態.ブランチ and 状態.HEAD and not 状態.競合))
        件数 = len(状態.ステージ済み) if 状態 else 0
        自身.コミット.setText(f"{件数} 件をコミット" if 件数 else "コミット")
        自身.コミット.setEnabled(bool(件数 and not 状態.競合 and 自身.件名.text().strip()))

    def ステージ操作(自身, 解除):
        パス一覧 = {}
        for 分類, 値 in 自身.選択した変更():
            if 解除 == (分類 == "ステージ済み"):
                パス一覧.update(dict.fromkeys((値,) if 分類 == "競合" else 値.操作パス))
        if not パス一覧:
            return
        HEAD = 自身.状態.HEAD
        if 解除:
            自身.リポジトリを操作("ステージを解除しています…", lambda リポジトリ: リポジトリ.ステージを解除(パス一覧, HEAD))
        else:
            自身.リポジトリを操作("選択したファイルをステージしています…", lambda リポジトリ: リポジトリ.ステージ(パス一覧))

    def コミットする(自身):
        if not 自身.コミット.isEnabled():
            return
        状態 = 自身.状態
        件名, 本文 = 自身.件名.text().strip(), 自身.本文.toPlainText().strip()
        メッセージ = f"{件名}\n\n{本文}\n" if 本文 else f"{件名}\n"

        def 完了():
            自身.件名.clear()
            自身.本文.clear()

        自身.リポジトリを操作("コミットしています…", lambda リポジトリ: リポジトリ.コミット(状態, メッセージ), 完了)

    def 切り替える(自身, 番号):
        名前 = 自身.ブランチ欄.itemData(番号)
        自身.ブランチ欄.setCurrentIndex(max(0, 自身.ブランチ欄.findData(自身.状態.ブランチ)))
        if 名前 and 名前 != 自身.状態.ブランチ:
            自身.リポジトリを操作("ブランチを切り替えています…", lambda リポジトリ: リポジトリ.ブランチに切替(名前))

    def ブランチを作る(自身):
        名前, OK = QInputDialog.getText(自身.画面, "ブランチの作成", "新しいブランチ名")
        if OK and 名前.strip():
            自身.リポジトリを操作("ブランチを作成しています…", lambda リポジトリ: リポジトリ.ブランチを作成(名前.strip()))

    def 同期する(自身, 名前):
        状態 = 自身.状態
        if 名前 == "Pull":
            自身.リポジトリを操作("Pullしています…", lambda リポジトリ: リポジトリ.Pull(状態))
            return
        リモート = ""
        if 名前 == "Fetch" or not 状態.追跡先:
            if len(状態.リモート一覧) == 1:
                リモート = 状態.リモート一覧[0]
            else:
                リモート, OK = QInputDialog.getItem(自身.画面, 名前, "リモート", 状態.リモート一覧, editable=False)
                if not OK:
                    return
        if 名前 == "Fetch":
            自身.リポジトリを操作("Fetchしています…", lambda リポジトリ: リポジトリ.Fetch(リモート))
        else:
            自身.リポジトリを操作("Pushしています…", lambda リポジトリ: リポジトリ.Push(状態, リモート))

    def タブを切り替える(自身, 番号):
        if 自身.状態 is None:
            return
        if 番号 == 0:
            自身.作業差分を開く(自身.変更一覧.currentItem())
        else:
            自身.コミットを選ぶ(自身.履歴一覧.currentItem())

    def 作業差分を開く(自身, 項目, *_):
        データ = 項目.data(0, データ役割) if 項目 else None
        if not データ:
            自身.差分をクリア("ファイルの変更はありません。" if not 項目 else "確認するファイルを選択してください。")
        elif データ[0] == "競合":
            自身.差分をクリア("競合を解消したファイルは、「ステージ」で解決済みとして登録してください。", データ[1])
        else:
            自身.差分を開く(データ[1], データ[0])

    def コミットを選ぶ(自身, 項目, *_):
        with QSignalBlocker(自身.履歴ファイル):
            自身.履歴ファイル.clear()
        if not 項目:
            自身.差分をクリア("コミット履歴はありません。")
            return
        コミット = 項目.data(データ役割)
        リポジトリ = 自身.リポジトリ
        自身.差分をクリア("コミットの変更を読み込んでいます…", f"{コミット.ID[:8]}  ·  {コミット.件名}")

        def 完了(一覧):
            with QSignalBlocker(自身.履歴ファイル):
                for 変更 in 一覧:
                    名前 = 変更の表示名(変更)
                    表示 = QListWidgetItem(f"{状態名.get(変更.種別, '変更')}  {名前}")
                    表示.setData(データ役割, 変更)
                    表示.setToolTip(名前)
                    自身.履歴ファイル.addItem(表示)
                自身.履歴ファイル.setCurrentRow(0)
            自身.履歴差分を開く(自身.履歴ファイル.currentItem())

        自身.処理する("コミットの変更を読み込んでいます…", lambda: リポジトリ.コミットの変更(コミット), 完了)

    def 履歴差分を開く(自身, 項目, *_):
        if 項目:
            自身.差分を開く(項目.data(データ役割), "コミット")
        else:
            自身.差分をクリア("このコミットにファイルの変更はありません。")

    def 差分をクリア(自身, 案内, 名前=""):
        自身.表示名.setText(名前)
        自身.表示名.setVisible(bool(名前))
        自身.モジュール欄.clear()
        自身.モジュール欄.hide()
        自身.差分.案内を表示(案内)

    def 差分を開く(自身, 変更, 分類):
        リポジトリ = 自身.リポジトリ
        名前 = f"{変更の表示名(変更)}   ·   {分類}"
        自身.差分をクリア("差分を読み込んでいます…", 名前)

        def 処理():
            try:
                return 変更の差分(リポジトリ, 変更)
            except (Gitエラー, OSError) as 例外:
                return (), str(例外)

        def 完了(応答):
            項目, 注意 = 応答
            if not 項目:
                自身.差分.案内を表示(注意)
                自身.アプリ.状態を表示("差分の確認が完了しました。")
                return
            for 差分 in 項目:
                自身.モジュール欄.addItem(差分.パス.as_posix(), 差分)
            自身.モジュール欄.setVisible(len(項目) > 1 or 項目[0].パス != Path(変更.パス))
            自身.差分注意 = 注意
            自身.モジュールを表示(0)

        自身.処理する("ファイルの差分を読み込んでいます…", 処理, 完了)

    def モジュールを表示(自身, 番号):
        項目 = 自身.モジュール欄.itemData(番号)
        if 項目 is None:
            return
        注意 = 自身.差分注意
        自身.差分.案内を表示("差分を整形しています…")

        def 完了(応答):
            if 応答 is None:
                自身.差分.案内を表示("行差分の表示上限を超えています。")
            else:
                自身.差分.表示(応答, {})
            if 注意:
                自身.差分.集計.setText(f"{自身.差分.集計.text()}\n{注意}")
            自身.アプリ.状態を表示("差分の確認が完了しました。")

        自身.処理する("差分を整形しています…", lambda: 表示用の行(項目), 完了)

    def 通知する(自身, メッセージ):
        概要 = メッセージ.partition("\n")[0]
        自身.通知欄.setText(概要[:260])
        自身.通知欄.setToolTip(メッセージ)
        自身.通知欄.setVisible(bool(概要))
        自身.アプリ.状態を表示(概要)
