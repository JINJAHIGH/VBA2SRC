"""抽出画面とナビゲーションを作り、処理結果をGUIスレッドに戻す。"""

import os
from dataclasses import replace
from pathlib import Path
from queue import SimpleQueue
from threading import Thread
from time import monotonic

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QSizePolicy,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, preferences
from ..paths import 既定の結果フォルダ名, 結果フォルダ名
from ..preferences import 設定を保存, 設定を読む
from .animated_widgets import タブウィジェット, チェックボックス, 進行ラベル
from .icon_button import 丸アイコンボタン
from .log_view import ログの別窓, 実行ログ
from .motion import 画面の動き
from .sidebar import サイドバー
from .style import 外観を適用
from .toast import 画面通知
from .update import 更新確認
from .widgets import (
    ドロップ枠,
    パスを開く,
    パス入力値,
    パス欄,
    パネル,
    ボタン,
    ラベル,
    全形式,
    出力オプションを配置,
    対応形式,
    横並び,
    読み込み欄,
)


class メイン画面(QMainWindow):
    def __init__(self):
        super().__init__()
        self.設定, self.設定の問題 = preferences.設定を診断()
        外観を適用(self.設定)
        self.setWindowTitle(f"VBA2SRC  |  {__version__}")
        # 高DPIのモニターでは、OSが返す論理座標で作業領域に収まる初期サイズを選ぶ。
        作業領域 = self.screen().availableGeometry()
        幅, 高さ = 作業領域.width() - 32, 作業領域.height() - 48
        self.setMinimumSize(min(760, 幅), min(530, 高さ))
        self.resize(min(1190, 幅), min(770, 高さ))

        self.ページ = QStackedWidget()
        本体 = サイドバー(self.ページ, self.外観を切り替える)
        self.サイドバー = 本体
        本体.外観を表示(self.設定.外観 == "dark", アニメーション=False)
        self.setCentralWidget(本体)
        ナビ = 本体.ナビ
        self.一括 = [None, None]
        self.Git = None
        self.ページ.addWidget(self.抽出画面())
        for _ in range(3):
            self.ページ.addWidget(QWidget())
        self.ナビボタン = QButtonGroup(self)
        for 番号, 名前 in enumerate(("ファイル抽出", "比較", "検索", "Git")):
            選択 = ボタン(名前, lambda _, 番号=番号: self.画面を切り替える(番号))
            選択.setObjectName("navigation")
            選択.setCheckable(True)
            選択.setChecked(番号 == 0)
            if 番号 in (2, 3):
                選択.setAccessibleName(f"{名前}（BETA）")
                バッジ = ラベル("BETA", "sidebarBeta")
                バッジ.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                バッジ配置 = QHBoxLayout(選択)
                バッジ配置.setContentsMargins(0, 0, 12, 0)
                バッジ配置.addStretch()
                バッジ配置.addWidget(バッジ, alignment=Qt.AlignmentFlag.AlignVCenter)
            self.ナビボタン.addButton(選択, 番号)
            ナビ.addWidget(選択)
        本体.ナビ選択を表示(self.ナビボタン.checkedButton())
        ナビ.addStretch()
        self.設定ボタン = ボタン("設定", self.設定を開く)
        設定行 = QHBoxLayout()
        設定行.addWidget(self.設定ボタン, 1)
        設定行.addWidget(本体.外観)
        ナビ.addLayout(設定行)
        ナビ.addWidget(ボタン("使い方・CLI", self.使い方を開く))
        ナビ.addWidget(本体.バージョン, alignment=Qt.AlignmentFlag.AlignLeft)

        self.進捗 = QProgressBar()
        self.進捗.setRange(0, 0)
        self.進捗.setFixedWidth(96)
        self.進捗.setAccessibleName("処理の進捗")
        self.処理案内 = 進行ラベル()
        self.処理案内.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.statusBar().addWidget(self.進捗)
        self.statusBar().addWidget(self.処理案内, 1)
        self.進捗.hide()
        self.処理案内.hide()
        self.処理中 = False
        self.実行ログ = 実行ログ(self)
        self.ログの窓 = None
        self.実行分類 = None
        self.完了情報 = None
        self.完了通知 = None
        self.画面通知 = 画面通知(self, lambda: self.設定を開く(ログ=True), ステータスバー=self.statusBar())
        self.状態を表示("ファイルを選択してください。", 分類="アプリ")
        self.トレイ = None
        self.終了予約 = False
        self.更新先 = None
        self.更新 = 更新確認(self)
        self.通知 = SimpleQueue()
        self.タイマー = QTimer(self)
        self.タイマー.setInterval(50)
        self.タイマー.timeout.connect(self.通知を処理)
        self.ページ準備タイマー = QTimer(self, singleShot=True)
        self.ページ準備タイマー.timeout.connect(self.次のページを準備)

    def 画面を切り替える(self, 番号):
        self.ページを準備(番号)
        self.ページ.setCurrentIndex(番号)
        選択 = self.ナビボタン.button(番号)
        if 選択 is not None and 選択 is not self.サイドバー.選択中:
            選択.setChecked(True)
            self.サイドバー.ナビ選択を表示(選択)

    def showEvent(self, イベント):
        super().showEvent(イベント)
        self.ページ準備を予約()

    def ページ準備を予約(self):
        if any(画面 is None for 画面 in self.一括):
            self.ページ準備タイマー.start(120)
        elif self.Git is None:
            self.ページ準備タイマー.start(900)

    def 次のページを準備(self):
        if not self.isVisible():
            return
        if not (self.処理中 or self.isMinimized() or QApplication.activeModalWidget()):
            番号 = next((番号 for 番号, 画面 in enumerate(self.一括, 1) if 画面 is None), 3)
            self.ページを準備(番号)
        self.ページ準備を予約()

    def ページを準備(self, 番号):
        if 番号 == 3 and self.Git is None:
            from .git_window import Git画面

            self.Git = Git画面(self)
            self.空欄を置き換える(番号, self.Git.画面)
        elif 番号 in (1, 2) and self.一括[番号 - 1] is None:
            from .batch_window import 一括画面

            画面 = 一括画面(self, 番号 == 2)
            self.一括[番号 - 1] = 画面
            self.空欄を置き換える(番号, 画面)

    def 空欄を置き換える(self, 番号, 画面):
        空欄 = self.ページ.widget(番号)
        self.ページ.removeWidget(空欄)
        空欄.deleteLater()
        self.ページ.insertWidget(番号, 画面)

    def 使い方を開く(self):
        from .help_dialog import 使い方画面

        使い方画面(self).exec()

    def 抽出画面(self):
        画面, 配置 = パネル(余白=22)
        配置.addWidget(ラベル("Officeファイル抽出", "heading"))
        タブ = self.抽出タブ = タブウィジェット()
        配置.addWidget(タブ, 1)

        抽出, 内容 = パネル(余白=18)
        ドロップ = ドロップ枠()
        ドロップ.ドロップ.connect(self.対象をドロップ)
        入力欄 = QVBoxLayout(ドロップ)
        入力欄.setContentsMargins(24, 28, 24, 22)
        入力欄.addWidget(ラベル("Officeファイルをドロップ", "dropTitle"))
        入力欄.addWidget(ラベル("Excel・Word・Access", "muted"))
        入力欄.addSpacing(6)
        self.対象 = パス欄(
            入力欄, "対象のOfficeファイル", ファイル=True, 選択形式=f"{対応形式};;{全形式}", 見出し=False,
        )
        self.対象.setAcceptDrops(False)
        self.対象.setPlaceholderText("ファイルのパスを入力")
        self.対象.returnPressed.connect(self.抽出を開始)
        内容.addWidget(ドロップ)

        オプション, 設定配置 = パネル(余白=18, 種類="card")
        self.ファイル出力 = チェックボックス("ファイル出力", 青=True)
        設定配置.addWidget(self.ファイル出力)
        保存欄, 保存配置 = パネル(余白=0)
        self.保存先 = パス欄(保存配置, "出力先フォルダ", self.設定.保存先)
        self.保存先.setPlaceholderText("空欄の場合は対象ファイルと同じフォルダ")
        self.出力フォルダ名 = QLineEdit(self.設定.出力フォルダ名)
        self.出力フォルダ名.setAccessibleName("出力フォルダ名の書式")
        self.出力フォルダ名.setPlaceholderText(既定の結果フォルダ名)
        横並び(保存配置, ラベル("出力フォルダ名"), self.出力フォルダ名)
        タグ = ラベル(
            "{filename} ファイル名（拡張子付き）  ／  {stem} 拡張子なし  ／  {ext} 拡張子\n"
            "{YYYYMMDD} 日付  ／  {HHmmss} 時刻  ／  {YYYY} 年  {MM} 月  {DD} 日  {HH} 時  {mm} 分  {ss} 秒",
            "hint",
        )
        タグ.setWordWrap(True)
        保存配置.addWidget(タグ)
        self.出力名プレビュー = ラベル("", "muted")
        self.出力名プレビュー.setWordWrap(True)
        保存配置.addWidget(self.出力名プレビュー)
        self.出力フォルダ名.textChanged.connect(self.出力名を更新)
        self.対象.textChanged.connect(self.出力名を更新)
        self.出力名を更新()
        self.まとめ = チェックボックス("モジュール別テキストファイル生成")
        self.ログ = チェックボックス("詳細ログを保存する")
        出力オプションを配置(保存配置, self.まとめ, self.ログ)
        設定配置.addWidget(保存欄)
        保存欄.hide()
        内容.addWidget(オプション)
        実行 = ボタン("抽出して表示", self.抽出を開始, 強調=True)
        self.ファイル出力.toggled.connect(lambda 保存: (
            保存欄.setVisible(保存), 実行.setText("出力を実行" if 保存 else "抽出して表示")
        ))
        横並び(内容, None, 実行)
        内容.addStretch()
        タブ.addTab(抽出, "抽出設定")

        結果, 結果配置 = パネル()
        self.結果ビュー = None
        self.結果配置 = 結果配置
        self.結果案内 = ラベル("「抽出設定」で抽出するか、「読み込み」で保存済みの結果を選択してください。", "muted")
        self.結果操作 = QWidget()
        操作 = QVBoxLayout(self.結果操作)
        操作.setContentsMargins(0, 0, 0, 0)
        self.結果フォルダ = ボタン("出力フォルダを開く", lambda: self.フォルダを表示(self.結果ビュー.結果.フォルダ))
        self.プロジェクト配置 = 横並び(操作, ラベル("プロジェクト"), None,
             self.結果フォルダ, ボタン("クリア", self.結果をクリア))
        self.結果操作.hide()
        結果配置.addWidget(self.結果案内)
        結果配置.addWidget(self.結果操作)
        結果配置.addStretch()
        タブ.addTab(結果, "結果")
        self.結果パス = 読み込み欄(
            タブ, "抽出結果フォルダ", self.結果を読む, 初期値=self.設定.保存先,
            概要="過去に保存した抽出結果フォルダを読み込み、画面に表示します。",
            案内="「入力情報.json」があるフォルダを指定するか、入力欄へドロップしてください。",
            フォルダドロップ=True,
        )
        return 画面

    def 対象をドロップ(self, 一覧):
        if len(一覧) != 1 or not Path(一覧[0]).is_file():
            self.状態を表示("対象ファイルを1件だけドロップしてください。")
            return
        self.対象.setText(一覧[0])
        self.状態を表示("抽出する準備ができました。")

    def 出力名を更新(self):
        try:
            名前 = 結果フォルダ名(Path(パス入力値(self.対象)).name or "ツール名.xlsm", self.出力フォルダ名.text().strip())
            self.出力名プレビュー.setText("フォルダ名の例  " + 名前)
        except ValueError:
            self.出力名プレビュー.setText("フォルダ名のタグと波括弧を確認してください。")

    def 抽出を開始(self):
        対象 = パス入力値(self.対象)
        if not 対象:
            self.状態を表示("対象ファイルを指定してください。")
            self.対象.setFocus()
            return
        保存 = self.ファイル出力.isChecked()
        保存先 = パス入力値(self.保存先) or None
        ログ, まとめ = self.ログ.isChecked(), self.まとめ.isChecked()
        シートを含む = self.設定.シートを含む
        出力名 = self.出力フォルダ名.text().strip() or 既定の結果フォルダ名
        if 保存:
            try:
                結果フォルダ名(Path(対象).name, 出力名)
            except ValueError:
                self.状態を表示("出力フォルダ名のタグと波括弧を確認してください。")
                self.出力フォルダ名.setFocus()
                return
            if 出力名 != self.設定.出力フォルダ名:
                try:
                    設定を保存(replace(設定を読む(), 出力フォルダ名=出力名))
                    self.設定 = replace(self.設定, 出力フォルダ名=出力名)
                except OSError:
                    self.状態を表示("出力フォルダ名の設定を保存できませんでした。")

        def 処理():
            from ..run import 抽出を実行
            from .results import 結果を読む, 閲覧結果を作成

            実行 = 抽出を実行(
                対象, 保存先, 詳細ログ=ログ, 種類別出力=まとめ, 保存=保存,
                出力名=出力名, シートを含む=シートを含む,
            )
            結果 = None
            if 実行.フォルダ and (実行.フォルダ / "入力情報.json").is_file():
                結果 = 結果を読む(実行.フォルダ)
            elif not 保存 and 実行.結果 is not None:
                結果 = 閲覧結果を作成(実行.結果)
            return 実行, 結果

        self.処理を開始("VBAソースと設定を抽出しています…", 処理, self.抽出を完了)

    def 抽出を完了(self, 応答):
        実行, 結果 = 応答
        if 結果:
            self.結果を表示(結果)
        if 実行.メッセージ:
            案内 = 実行.メッセージ + (f"  保存先：{実行.フォルダ}" if 実行.フォルダ else "")
        else:
            案内 = f"抽出結果：{実行.結果.状態}"
            if 結果 and 結果.フォルダ is None:
                案内 += "  ・  閲覧のみ"
            if 実行.終了コード == 3:
                案内 += "  ・  概要の「事象の詳細」を確認してください。"
        水準 = "ERROR" if 実行.メッセージ or 実行.結果.状態 == "失敗" else "WARNING" if 実行.終了コード == 3 else "INFO"
        self.状態を表示(案内 + (f"  ・  {実行.設定の注意}" if 実行.設定の注意 else ""), 水準=水準)

    def 結果を読む(self, パス):
        from .results import 結果を読む

        if パス:
            self.処理を開始("結果フォルダを読み込んでいます…", lambda: 結果を読む(パス), self.読込を完了)
        else:
            self.状態を表示("結果フォルダを指定してください。")

    def 読込を完了(self, 結果):
        self.結果を表示(結果)
        self.状態を表示(f"{結果.入力.get('元ファイル名', 結果.フォルダ.name)} の結果を表示しています。")

    def 結果を表示(self, 結果):
        if self.結果ビュー is None:
            from .viewer import 結果ビュー

            self.結果ビュー = 結果ビュー(self.設定, self.処理を開始)
            self.プロジェクト配置.insertWidget(1, self.結果ビュー.プロジェクト欄)
            検索を開く = self.結果ビュー.検索を開く
            self.検索ボタン = 丸アイコンボタン("magnifying-glass", "抽出結果を検索 (Ctrl+F)", 検索を開く)
            self.プロジェクト配置.insertWidget(3, self.検索ボタン)
            キー = QShortcut(QKeySequence.StandardKey.Find, self.抽出タブ.widget(1))
            キー.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            キー.activated.connect(検索を開く)
            self.結果配置.takeAt(self.結果配置.count() - 1)
            self.結果配置.addWidget(self.結果ビュー, 1)
        self.結果ビュー.結果を表示(結果)
        self.結果パス.setText(str(結果.フォルダ) if 結果.フォルダ else "")
        self.結果フォルダ.setEnabled(結果.フォルダ is not None)
        self.検索ボタン.setEnabled(bool(結果.保存ファイル))
        self.結果案内.hide()
        self.結果操作.show()
        self.結果ビュー.show()
        self.抽出タブ.setCurrentIndex(1)

    def 結果をクリア(self):
        self.結果ビュー.クリア()
        self.結果ビュー.hide()
        self.結果操作.hide()
        self.結果案内.show()
        self.結果パス.clear()
        self.状態を表示("表示をクリアしました。")

    def フォルダを表示(self, フォルダ):
        if フォルダ and not パスを開く(フォルダ):
            self.状態を表示(f"フォルダを表示できませんでした。{フォルダ}")

    def 現在の処理分類(self):
        番号 = self.ナビボタン.checkedId()
        return ("抽出", "比較", "検索", "Git")[番号] if 0 <= 番号 < 4 else "アプリ"

    def 状態を表示(self, メッセージ, *, 分類=None, 水準=None, 通知=None):
        概要, 改行, 詳細 = メッセージ.partition("\n")
        水準 = 水準 or ("ERROR" if any(語 in 概要 for 語 in ("失敗", "できません", "読み込めません")) else "INFO")
        if self.完了情報 is not None and not self.処理中:
            処理分類, 経過 = self.完了情報
            分, 秒 = divmod(int(経過), 60)
            時間 = (f"{分}分" if 分 else "") + f"{秒}秒"
            概要 += f"（{時間}）"
            分類 = 分類 or 処理分類
        if self.処理中:
            if 水準 == "INFO" and not 通知:
                self.処理案内.setText(概要)
        else:
            self.statusBar().showMessage(概要)
        self.statusBar().setToolTip(概要 + 改行 + 詳細)
        分類 = 分類 or (self.実行分類 if self.処理中 else self.現在の処理分類())
        本文 = 概要 + 改行 + 詳細
        self.実行ログ.書く(分類, 本文, 水準)
        if 通知 is False:
            return
        if self.完了情報 is not None and not self.処理中:
            優先度 = {"INFO": 0, "WARNING": 1, "ERROR": 2}
            if self.完了通知 is None or 優先度.get(水準, 0) >= 優先度.get(self.完了通知[1], 0):
                self.完了通知 = (本文, 水準)
        elif 通知 or 水準 in ("ERROR", "WARNING"):
            self.画面通知.表示(本文, 水準)

    def 処理を開始(self, メッセージ, 処理, 完了処理, *, 分類=None):
        if self.処理中:
            return False
        開始 = monotonic()
        分類 = 分類 or self.現在の処理分類()
        self.実行分類 = 分類
        self.処理中 = True
        self.完了処理 = 完了処理
        self.statusBar().clearMessage()
        self.状態を表示(メッセージ, 水準="INFO", 通知=False)
        self.進捗.setVisible(self.設定.アニメーション)
        self.処理案内.進行を設定(True)
        self.処理案内.show()
        self.ページ.setEnabled(False)
        self.設定ボタン.setEnabled(False)

        # ワーカーが触るのは入力値とデータだけ。ウィジェットの変更はタイマー経由で行う。
        def 実行():
            try:
                with self.実行ログ.収集(分類):
                    応答 = 処理()
            except Exception as 例外:
                self.通知.put(("失敗", (例外, monotonic() - 開始, 分類)))
            else:
                self.通知.put(("完了", (応答, monotonic() - 開始, 分類)))

        Thread(target=実行, daemon=True).start()
        self.タイマー.start()
        return True

    def 進捗を通知(self, メッセージ):
        self.通知.put(("進捗", メッセージ))

    def 通知を処理(self):
        while not self.通知.empty():
            種類, 値 = self.通知.get_nowait()
            if 種類 == "進捗":
                self.状態を表示(値, 水準="INFO", 通知=False)
                continue
            self.処理中 = False
            self.タイマー.stop()
            self.進捗.hide()
            self.処理案内.進行を設定(False)
            self.処理案内.hide()
            self.ページ.setEnabled(True)
            self.設定ボタン.setEnabled(True)
            値, 経過, 分類 = 値
            self.完了情報 = 分類, 経過
            self.完了通知 = None
            try:
                if 種類 == "失敗":
                    raise 値
                self.完了処理(値)
            except Exception as 例外:
                self.状態を表示(f"処理を完了できませんでした。\n{type(例外).__name__}: {例外}", 水準="ERROR")
            finally:
                if not self.処理中 and self.完了通知 is None and not self.statusBar().currentMessage():
                    self.状態を表示("処理が完了しました。")
                if self.完了通知 is not None:
                    self.画面通知.表示(*self.完了通知)
                self.完了通知 = None
                self.完了情報 = None
            if self.終了予約 and not self.処理中:
                self.終了する()
            break

    def 常駐を開始(self, アイコン):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.トレイ = QSystemTrayIcon(アイコン, self)
        self.トレイ.setToolTip("VBA2SRC")
        メニュー = QMenu(self)
        メニュー.addAction("VBA2SRCを表示", self.ウィンドウを表示)
        if os.name == "nt":
            メニュー.addAction("通知領域の表示設定", self.通知領域の設定を開く)
        メニュー.addSeparator()
        メニュー.addAction("終了", self.終了する)
        self.トレイ.setContextMenu(メニュー)
        self.トレイ.activated.connect(self.トレイを押す)
        self.トレイ.show()
        QApplication.instance().setQuitOnLastWindowClosed(False)

    def 通知領域の設定を開く(self):
        from .taskbar import 通知領域設定を開く

        try:
            通知領域設定を開く()
        except OSError:
            self.ウィンドウを表示()
            self.状態を表示("Windowsのタスクバー設定を開けませんでした。")

    def トレイを押す(self, 種類):
        if 種類 in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.ウィンドウを表示()

    def ウィンドウを表示(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def 終了する(self):
        self.終了予約 = True
        if self.処理中:
            案内 = "処理が終わり次第、VBA2SRCを終了します。"
            self.状態を表示(案内)
            if self.トレイ is not None and not self.isVisible():
                self.トレイ.showMessage("VBA2SRC", 案内)
            return
        if self.更新先 is not None:
            パス, self.更新先 = self.更新先, None
            if not self.更新.最新版を起動(パス):
                self.終了予約 = False
                return
        if self.トレイ is not None:
            self.トレイ.hide()
        QApplication.instance().quit()

    def closeEvent(self, イベント):
        if self.トレイ is not None and (not self.終了予約 or self.処理中):
            self.hide()
            イベント.ignore()
        elif self.処理中:
            self.状態を表示("処理が完了してからウィンドウを閉じてください。")
            イベント.ignore()
        else:
            super().closeEvent(イベント)

    def 設定を開く(self, *, ログ=False):
        from .settings_dialog import 設定画面

        _, 問題 = preferences.設定を診断()
        if not ログ and (self.設定の問題 or 問題) and not self.設定の復旧を案内():
            return
        ダイアログ = 設定画面(self, self.設定, self.設定を反映)
        if ログ:
            ダイアログ.ログを選ぶ()
        ダイアログ.exec()
        ダイアログ.deleteLater()

    def 外観を切り替える(self):
        設定 = replace(self.設定, 外観="light" if self.設定.外観 == "dark" else "dark")
        try:
            設定を保存(設定)
        except OSError as 例外:
            self.状態を表示(f"外観を保存できませんでした。\n{例外}", 分類="設定", 水準="ERROR")
            return
        self.設定を反映(設定, 通知=False)

    def ログを開く(self):
        if self.ログの窓 is None:
            self.ログの窓 = ログの別窓(self, self.実行ログ)
            self.ログの窓.finished.connect(lambda *_: setattr(self, "ログの窓", None))
        else:
            self.ログの窓.showNormal()
            self.ログの窓.raise_()
        return self.ログの窓

    def 設定の復旧を案内(self):
        _, 問題 = preferences.設定を診断()
        if not 問題:
            self.設定の問題 = ""
            self.設定を反映(設定を読む())
            return True
        確認 = QMessageBox(
            QMessageBox.Icon.Warning, "利用者設定の復旧",
            f"{問題}\n{preferences.設定パス}\n\n元のファイルを退避して設定を復旧できます。",
            QMessageBox.StandardButton.Cancel, self,
        )
        確認.setTextFormat(Qt.TextFormat.PlainText)
        確認.button(QMessageBox.StandardButton.Cancel).setText("後で")
        確認.setDefaultButton(QMessageBox.StandardButton.Cancel)
        退避 = 確認.addButton("元のファイルを退避", QMessageBox.ButtonRole.ActionRole)
        再作成 = 確認.addButton("退避して既定値で再作成", QMessageBox.ButtonRole.ActionRole)
        確認.exec()
        選択 = 確認.clickedButton()
        if 選択 not in (退避, 再作成):
            return False
        try:
            保存先 = preferences.設定を復旧(再作成=選択 == 再作成)
        except OSError as 例外:
            self.設定の問題 = preferences.設定を診断()[1]
            self.状態を表示(f"設定を復旧できませんでした。{例外}")
            return False
        self.設定の問題 = ""
        self.設定を反映(設定を読む())
        self.状態を表示(f"元の設定を退避しました。{保存先}", 分類="設定", 通知=True)
        return True

    def 設定を反映(self, 設定, *, 通知=True):
        for 欄 in (self.保存先, *(画面.出力先 for 画面 in self.一括 if 画面 is not None and 画面.検索)):
            if パス入力値(欄) == self.設定.保存先:
                欄.setText(設定.保存先)
        if self.出力フォルダ名.text() == self.設定.出力フォルダ名:
            self.出力フォルダ名.setText(設定.出力フォルダ名)
        解析設定変更 = (
            self.設定.シートを含む != 設定.シートを含む
            or self.設定.VBA保存差分を無視 != 設定.VBA保存差分を無視
        )
        前の設定 = self.設定
        self.設定 = 設定
        if any(getattr(前の設定, 項目) != getattr(設定, 項目) for 項目 in (
            "外観", "画面フォント", "画面サイズ", "コードフォント", "コードサイズ",
        )):
            外観を適用(設定)
        else:
            画面の動き().設定する(設定.アニメーション)
        self.サイドバー.外観を表示(設定.外観 == "dark")
        self.進捗.setVisible(self.処理中 and 設定.アニメーション)
        if self.一括[0] is not None and self.一括[0].差分 is not None:
            from .git_controls import 絞り込みアイコン

            self.一括[0].差分.配色を反映(設定.外観 == "dark")
            self.一括[0].絞り込みボタン.setIcon(絞り込みアイコン(設定.外観 == "dark"))
        if self.Git is not None:
            from .git_controls import 絞り込みアイコン

            self.Git.差分.配色を反映(設定.外観 == "dark")
            self.Git.同期概要を表示()
            self.Git.状態アイコンを更新(設定.外観 == "dark")
            self.Git.絞り込み.setIcon(絞り込みアイコン(設定.外観 == "dark"))
            if 解析設定変更 and not self.処理中:
                self.Git.タブを切り替える(self.Git.タブ.currentIndex())
        self.状態を表示("設定を保存しました。", 分類="設定", 通知=通知)
