"""抽出画面とナビゲーションを作り、処理結果をGUIスレッドに戻す。"""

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
    QComboBox,
    QFileDialog,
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
from ..paths import HTML出力名, 結果フォルダ名
from ..preferences import 設定を保存, 設定を読む
from .animated_widgets import タブウィジェット, 進行ラベル
from .icon_button import 丸アイコンボタン
from .log_view import ログの別窓, 実行ログ
from .motion import 画面の動き
from .output_dialog import OutputButton, run_export
from .path_click import PathClick
from .seasonal import 季節エフェクト
from .sidebar import ThemeReveal, サイドバー
from .style import ダーク判定, 外観を適用
from .toast import 画面通知
from .update import 更新確認
from .widgets import (
    スクロール欄,
    ドロップ枠,
    パスを開く,
    パス入力値,
    パネル,
    ページ見出し,
    ボタン,
    ラベル,
    全形式,
    実行キー,
    対応形式,
    横並び,
    結果入力,
    読み込み欄,
)


class メイン画面(QMainWindow):
    def __init__(self):
        super().__init__()
        self.設定, self.設定の問題 = preferences.設定を診断()
        外観を適用(self.設定)
        QApplication.styleHints().colorSchemeChanged.connect(self.端末配色変更, Qt.ConnectionType.QueuedConnection)
        self.setWindowTitle(f"VBA2SRC  |  {__version__}")
        # 高DPIのモニターでは、OSが返す論理座標で作業領域に収まる初期サイズを選ぶ。
        作業領域 = self.screen().availableGeometry()
        幅, 高さ = 作業領域.width() - 32, 作業領域.height() - 48
        self.setMinimumSize(min(760, 幅), min(530, 高さ))
        self.resize(min(1190, 幅), min(770, 高さ))

        self.ページ = QStackedWidget()
        本体 = サイドバー(self.ページ, self.外観を切り替える)
        self.サイドバー = 本体
        本体.logo.setProperty("seasonalBlock", True)
        本体.apply_pin(self.設定.サイドバー固定)
        本体.pinChanged.connect(self.save_pin)
        本体.外観を表示(ダーク判定(self.設定), theme=self.設定.外観)
        self.setCentralWidget(本体)
        self.theme_reveal = ThemeReveal(self)
        ナビ = 本体.ナビ
        self.一括 = [None, None]
        self.Git = None
        self.Note = None
        self.SQL = self.SQL比較 = None
        self.ページ.addWidget(self.抽出画面())
        for _ in range(5):
            self.ページ.addWidget(QWidget())
        self.ナビボタン = QButtonGroup(self)
        pages = (("ファイル抽出", "file-lines"), ("比較", "clone"),
                 ("検索", "magnifying-glass"), ("Git", "code-branch"), ("SQL", "database"),
                 ("Note", "file-lines"))
        for 番号 in (0, 4, 1, 2, 5, 3):
            名前, symbol = pages[番号]
            選択 = 本体.追加(名前, symbol, lambda _, i=番号: self.画面を切り替える(i), beta=番号 >= 2)
            選択.setCheckable(True)
            選択.setChecked(番号 == 0)
            self.ナビボタン.addButton(選択, 番号)
        本体.ナビ選択を表示(self.ナビボタン.checkedButton())
        ナビ.addStretch()
        本体.区切り()
        self.設定ボタン = 本体.追加("設定", "gear", self.設定を開く)
        ナビ.addWidget(本体.外観)
        本体.追加("使い方・CLI", "circle-question", self.使い方を開く)
        ナビ.addWidget(本体.バージョン)

        self.進捗 = QProgressBar()
        self.進捗.setRange(0, 0)
        self.進捗.setFixedWidth(96)
        self.進捗.setAccessibleName("処理の進捗")
        self.処理案内 = 進行ラベル()
        self.処理案内.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.path_click = PathClick(self.statusBar())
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
        from .navigation import 画面履歴
        self.画面履歴 = 画面履歴(self)
        self.季節 = 季節エフェクト(self)
        self.季節.設定する(self.設定.季節テーマ, self.設定.アニメーション)

    def 画面を切り替える(self, 番号):
        self.ページ準備タイマー.stop()
        self.ページを準備(番号)
        self.ページ.setCurrentIndex(番号)
        self.ページ準備を予約()
        self.画面履歴.記録()
        選択 = self.ナビボタン.button(番号)
        if 選択 is not None and 選択 is not self.サイドバー.選択中:
            選択.setChecked(True)
            self.サイドバー.ナビ選択を表示(選択)

    def showEvent(self, イベント):
        super().showEvent(イベント)
        self.ページ準備を予約()

    def ページ準備を予約(self):
        if any(画面 is None for 画面 in self.一括):
            self.ページ準備タイマー.start(450)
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
        if 番号 == 5 and self.Note is None:
            from .note import NotePage

            self.Note = NotePage()
            self.空欄を置き換える(番号, self.Note)
        elif 番号 == 4 and self.SQL is None:
            from .sql_window import SQL画面

            self.SQL = SQL画面(self)
            self.空欄を置き換える(番号, self.SQL.画面)
        elif 番号 == 3 and self.Git is None:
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
        配置.addWidget(ページ見出し("Officeファイル抽出", "file-lines"))
        タブ = self.抽出タブ = タブウィジェット(先頭を即時表示=True)
        配置.addWidget(タブ, 1)

        抽出, 内容 = パネル(余白=18)
        ドロップ = ドロップ枠()
        ドロップ.ドロップ.connect(self.対象をドロップ)
        入力欄 = QVBoxLayout(ドロップ)
        ドロップ.setObjectName("card")
        内容.setSpacing(20)
        入力欄.setContentsMargins(22, 20, 22, 20)
        入力欄.setSpacing(14)
        self.対象 = 結果入力("")
        self.対象.viewport().setAcceptDrops(False)
        self.対象.setAccessibleName("対象ファイル・フォルダ")
        self.対象.setAcceptDrops(False)
        self.対象.setPlaceholderText("Officeファイルまたはフォルダを入力またはドロップ")
        実行キー(self.対象, self.抽出を開始)

        def browse(folder):
            if folder:
                path = QFileDialog.getExistingDirectory(self, "対象フォルダを選択")
            else:
                path, _ = QFileDialog.getOpenFileName(self, "対象ファイルを選択", "", f"{対応形式};;{全形式}")
            if path:
                self.対象.setText(path)

        横並び(入力欄, ラベル("対象ファイル・フォルダ", "extractHeading"), None,
            ボタン("ファイルを追加…", lambda: browse(False)), ボタン("フォルダを追加…", lambda: browse(True)))
        入力欄.addWidget(self.対象)
        from .recent import RestoredOptions
        self.restored = RestoredOptions(入力欄)
        from .extensions import 対応形式欄
        formats = self.対応形式欄 = 対応形式欄(self.対象)
        row = 横並び(入力欄, formats,
                  ボタン("抽出を実行", self.抽出を開始, 強調=True))
        row.setStretch(0, 1)
        for index in range(1, row.count()):
            row.setAlignment(row.itemAt(index).widget(), Qt.AlignmentFlag.AlignBottom)
        内容.addWidget(ドロップ)
        self.結果パス = 読み込み欄(内容, "抽出HTMLまたは抽出結果フォルダ", self.結果を読む,
                            初期値=self.設定.保存先, title="過去に抽出した結果を読み込む", heading="extractHeading")
        内容.addStretch()
        タブ.addTab(スクロール欄(抽出), "抽出設定")

        結果, 結果配置 = パネル()
        self.結果ビュー = None
        self.結果配置 = 結果配置
        self.結果案内 = ラベル("「抽出設定」で抽出するか、保存済みのフォルダまたはHTMLを読み込んで表示してください。", "muted")
        self.結果操作 = QWidget()
        操作 = QVBoxLayout(self.結果操作)
        操作.setContentsMargins(0, 0, 0, 0)
        self.items = []
        self.file_text = ラベル("")
        self.file_text.setWordWrap(True)
        self.file_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.project_text = ラベル("")
        self.project_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.sources = QComboBox()
        self.sources.setMinimumContentsLength(24)
        self.sources.setAccessibleName("抽出対象ファイル")
        self.sources.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.next_source = 丸アイコンボタン("arrow-down", "次のファイルへ", self.next_file)
        self.sources.currentIndexChanged.connect(self.show_source)
        self.全出力 = OutputButton("全ファイル出力", lambda folder: self.export(False, folder))
        self.HTML出力 = OutputButton("HTML出力", lambda folder: self.export(True, folder))
        self.HTML出力.setObjectName("accent")
        files = 横並び(操作, self.file_text, self.sources, self.next_source, self.全出力, self.HTML出力,
                      ボタン("クリア", self.結果をクリア))
        files.setStretch(0, 1)
        files.setStretch(1, 1)
        self.project_title = ラベル("プロジェクト", "muted")
        self.プロジェクト配置 = 横並び(操作, self.project_title, self.project_text, None)
        self.update_labels()
        self.結果操作.setEnabled(False)
        結果配置.addWidget(self.結果案内)
        結果配置.addWidget(self.結果操作)
        結果配置.addStretch()
        タブ.addTab(結果, "結果")
        from .recent import Recent
        self.recent = Recent("extract", self.replay_extract, self.設定)
        タブ.addTab(self.recent, "履歴")
        タブ.currentChanged.connect(self.prepare_view)
        return 画面

    def 対象をドロップ(self, 一覧):
        if len(一覧) != 1 or not Path(一覧[0]).exists():
            self.状態を表示("ファイルかフォルダを1件だけドロップしてください。")
            return
        self.対象.setText(一覧[0])
        self.状態を表示("抽出する準備ができました。")

    def confirm(self, message, first, second):
        from .confirmation import 画面内確認

        return 画面内確認(self, "抽出の確認", message,
                       選択肢=[("キャンセル", 0, False), (first, 2, False), (second, 1, True)]).exec()

    def 抽出を開始(self):
        from .extraction import scan

        value = パス入力値(self.対象)
        if not value:
            self.状態を表示("対象ファイルまたはフォルダを指定してください。")
            return
        root = Path(value)
        if root.is_dir():
            self.処理を開始("対象ファイルを数えています…", lambda: scan(root),
                        lambda result: self.choose_files(root, *result))
        else:
            self.start_files(root, [root])

    def choose_files(self, root, direct, nested):
        recursive = self.restored.value("recursive", None)
        if recursive:
            direct = direct + nested
        if nested and recursive is None:
            answer = self.confirm(
                "サブフォルダにもOfficeファイルが含まれています。\n\n抽出対象にサブフォルダも含みますか？\n\n"
                f"直下のみ：{len(direct)}ファイル\n\nサブフォルダ含む：{len(direct) + len(nested)}ファイル",
                "はい", "いいえ")
            if not answer:
                self.状態を表示("抽出をキャンセルしました。")
                return
            if answer == 2:
                direct = direct + nested
        self.start_files(root, direct)

    def replay_extract(self, opts, execute=True):
        from .extraction import scan

        root = Path(opts["paths"])
        self.対象.setText(str(root))
        self.抽出タブ.setCurrentIndex(0)
        self.restored.hide()
        if not execute:
            self.restored.restore(opts)
            return
        if opts["folder"]:
            def selected(result):
                direct, nested = result
                self.start_files(root, direct + nested if opts["recursive"] else direct, opts)
            self.処理を開始("対象ファイルを数えています…", lambda: scan(root), selected)
        else:
            self.start_files(root, [root], opts)

    def start_files(self, root, paths, opts=None):
        from .extraction import extract

        if not paths:
            self.状態を表示("対象のOfficeファイルがありません。", 水準="WARNING")
            return
        if len(paths) >= 5 and self.confirm(
                f"{len(paths)}ファイルを抽出しようとしています。\n続行しますか？", "キャンセル", "続行") != 1:
            self.状態を表示("抽出をキャンセルしました。")
            return
        if opts is None:
            opts = dict(paths=str(root.absolute()), folder=root != paths[0],
                        recursive=root != paths[0] and self.restored.value("recursive", any(p.parent != root for p in paths)),
                        sheets=self.restored.value("sheets", self.設定.シートを含む))
        sheets = opts["sheets"]

        def done(result):
            items, warnings = result
            if items:
                self.show_items(items, root)
            message = f"抽出結果：{len(items)}ファイル"
            if len(items) == 1:
                message += "　" + items[0].view.入力.get("取得状態", "")
            if warnings:
                message += f"　要確認 {len(warnings)}件\n" + "\n".join(warnings)
            self.状態を表示(message, 水準="WARNING" if warnings else "INFO")

        def summary(result):
            items, warnings = result
            failed = not items or all(item.view.入力.get("取得状態") == "失敗" for item in items)
            return len(paths), "失敗" if failed else "一部成功" if len(items) < len(paths) else "要確認" if warnings else "成功"

        mode = "サブフォルダ含む" if opts["recursive"] else "直下のみ" if opts["folder"] else "ファイル"
        self.recent.run(self, mode, opts, "VBAソースと設定を抽出しています…",
                        lambda: extract(paths, sheets, self.進捗を通知, root), done, summary)

    def 結果を読む(self, パス):
        from .extraction import load

        if not パス:
            self.状態を表示("抽出HTMLまたは結果フォルダを指定してください。")
            return

        def done(items):
            self.show_items(items, Path(パス))
            self.結果パス.setText(str(パス))
            self.状態を表示(f"{len(items)}ファイルを読み込みました。 {パス}")

        self.処理を開始("抽出結果を読み込んでいます…", lambda: load(パス), done)

    def show_items(self, items, source):
        self.items = items
        self.source = source
        self.結果パス.clear()
        self.sources.clear()
        self.sources.addItems([f"{index} / {len(items)}　{item.label or item.name}" for index, item in enumerate(items, 1)])
        self.sources.setToolTip("対象を切り替えて表示します。出力には全件を含めます。")

    def update_labels(self, result=None):
        multiple = len(self.items) > 1
        self.sources.setVisible(multiple)
        self.next_source.setVisible(multiple)
        self.file_text.setVisible(not multiple)
        self.file_text.setText(self.items[0].name if len(self.items) == 1 else "")
        projects = result.プロジェクト一覧 if result else []
        self.project_title.setVisible(bool(projects))
        self.project_text.setVisible(len(projects) == 1)
        self.project_text.setText((projects[0].情報.get("名前") or "VBAProject") if len(projects) == 1 else "")
        if self.結果ビュー:
            combo = self.結果ビュー.プロジェクト欄
            combo.setVisible(len(projects) > 1)
            if len(projects) > 1:
                width = max(combo.fontMetrics().horizontalAdvance(combo.itemText(i)) for i in range(combo.count()))
                combo.setMinimumWidth(width + 48)

    def next_file(self):
        if len(self.items) > 1:
            self.sources.setCurrentIndex((self.sources.currentIndex() + 1) % len(self.items))

    def show_source(self, index):
        self.next_source.setEnabled(index >= 0 and len(self.items) > 1)
        if index >= 0:
            self.結果を表示(self.items[index].view)

    def export(self, html, folder):
        from .extraction import export

        if self.処理中 or not self.items:
            return
        items, settings = self.items, self.設定
        source = items[0].name if len(items) == 1 else self.source.stem
        name = (HTML出力名(source, settings.抽出HTML名) if html else
                結果フォルダ名(source, settings.出力フォルダ名))
        initial = settings.保存先 or str(self.source.parent)

        def write(root, modules, logs):
            return export(root, items, source, settings, html, modules, logs)

        run_export(self, html, folder, initial, name, bool(items[0].log), write)

    def prepare_view(self, index):
        if index == 1 and self.結果ビュー is None:
            from .viewer import 結果ビュー

            self.結果ビュー = 結果ビュー(self.設定, self.処理を開始)
            self.プロジェクト配置.insertWidget(1, self.結果ビュー.プロジェクト欄)
            検索を開く = self.結果ビュー.検索を開く
            self.検索ボタン = 丸アイコンボタン("magnifying-glass", "抽出結果を検索 (Ctrl+F)", 検索を開く)
            self.プロジェクト配置.addWidget(self.検索ボタン)
            キー = QShortcut(QKeySequence.StandardKey.Find, self.抽出タブ.widget(1))
            キー.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            キー.activated.connect(検索を開く)
            self.結果配置.takeAt(self.結果配置.count() - 1)
            self.結果配置.addWidget(self.結果ビュー, 1)
            self.結果ビュー.ナビ.setCurrentRow(0)
            self.update_labels()

    def 結果を表示(self, 結果):
        self.prepare_view(1)
        self.結果ビュー.結果を表示(結果)
        self.update_labels(結果)
        self.検索ボタン.setEnabled(bool(結果.保存ファイル))
        self.結果案内.hide()
        self.結果操作.setEnabled(True)
        self.抽出タブ.setCurrentIndex(1)

    def 結果をクリア(self):
        self.items = []
        self.sources.clear()
        self.結果ビュー.クリア()
        self.update_labels()
        self.結果操作.setEnabled(False)
        self.結果案内.show()
        self.結果パス.clear()
        self.状態を表示("表示をクリアしました。")

    def フォルダを表示(self, フォルダ):
        if フォルダ and not パスを開く(フォルダ):
            self.状態を表示(f"フォルダを表示できませんでした。{フォルダ}")

    def 現在の処理分類(self):
        番号 = self.ナビボタン.checkedId()
        return ("抽出", "比較", "検索", "Git", "SQL", "Note")[番号] if 0 <= 番号 < 6 else "アプリ"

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
                self.完了通知 = (本文, 水準, 分類)
        elif 通知 or 水準 in ("ERROR", "WARNING"):
            self.画面通知.表示(本文, 水準, 分類=分類)

    def 処理を開始(self, メッセージ, 処理, 完了処理, *, 分類=None, on_error=None):
        if self.処理中:
            return False
        開始 = monotonic()
        分類 = 分類 or self.現在の処理分類()
        self.実行分類 = 分類
        self.更新.中断する()
        self.処理中 = True
        self.on_error = on_error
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
                    if self.on_error:
                        self.on_error()
                    raise 値
                self.完了処理(値)
            except Exception as 例外:
                self.実行ログ.例外(分類, 例外)
                self.状態を表示(f"処理を完了できませんでした。\n{type(例外).__name__}: {例外}", 水準="ERROR")
            finally:
                if not self.処理中 and self.完了通知 is None and not self.statusBar().currentMessage():
                    self.状態を表示("処理が完了しました。")
                if self.完了通知 is not None:
                    本文, 水準, 通知分類 = self.完了通知
                    self.画面通知.表示(本文, 水準, 分類=通知分類)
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
        メニュー.addSeparator()
        メニュー.addAction("Officeファイルを抽出", lambda: self.open_page(0))
        メニュー.addAction("ファイル・フォルダを比較", lambda: self.open_page(1))
        メニュー.addSeparator()
        メニュー.addAction("終了", self.終了する)
        self.トレイ.setContextMenu(メニュー)
        self.トレイ.messageClicked.connect(self.ウィンドウを表示)
        self.トレイ.activated.connect(self.トレイを押す)
        self.トレイ.show()
        QApplication.instance().setQuitOnLastWindowClosed(False)

    def open_page(self, index):
        self.ウィンドウを表示()
        self.画面を切り替える(index)
        tabs = self.抽出タブ if index == 0 else self.一括[0].タブ
        tabs.setCurrentIndex(0)
        if index == 1:
            self.一括[0].ファイルページ.setCurrentIndex(0)

    def トレイを押す(self, 種類):
        if 種類 in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.ウィンドウを表示()

    def ウィンドウを表示(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def 終了する(self):
        if self.Note is not None and not self.Note.confirm_discard():
            self.更新先 = None
            self.終了予約 = False
            return
        if self.SQL比較 and self.SQL比較.処理中:
            self.SQL比較.終了時 = self.終了する
            self.SQL比較.中止する()
            return
        if self.SQL and self.SQL.処理中:
            self.SQL.終了時 = self.終了する
            self.SQL.中止する()
            return
        self.更新.中断する()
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
        if self.SQL比較 and self.SQL比較.処理中:
            self.SQL比較.終了時 = self.close
            self.SQL比較.中止する()
            イベント.ignore()
            return
        if self.SQL and self.SQL.処理中:
            self.SQL.中止する()
            イベント.ignore()
            self.SQL.終了時 = self.close
            return
        page = self.一括[0]
        if page is not None:
            if page.差分 is not None:
                page.関連窓を閉じる()
            if hasattr(page, "テキスト比較"):
                page.テキスト比較.差分.別窓.close()
                page.テキスト比較.コメント別窓.close()
        if self.トレイ is not None and (not self.終了予約 or self.処理中):
            self.hide()
            イベント.ignore()
        elif self.処理中:
            self.状態を表示("処理が完了してからウィンドウを閉じてください。")
            イベント.ignore()
        else:
            if self.Note is not None and not self.Note.confirm_discard():
                イベント.ignore()
                return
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

    def save_pin(self, pinned):
        if pinned == self.設定.サイドバー固定:
            return
        settings = replace(self.設定, サイドバー固定=pinned)
        try:
            設定を保存(settings)
        except OSError as error:
            self.サイドバー.apply_pin(self.設定.サイドバー固定)
            self.状態を表示(f"固定状態を保存できませんでした。{error}", 分類="設定", 水準="ERROR")
            return
        self.設定 = settings

    def 端末配色変更(self, scheme):
        if self.設定.外観 == "auto" and not self.終了予約:
            外観を適用(self.設定)
            self.各画面の配色を更新(self.設定)

    def 外観を切り替える(self):
        設定 = replace(self.設定, 外観="light" if ダーク判定(self.設定) else "dark")
        try:
            設定を保存(設定)
        except OSError as 例外:
            self.状態を表示(f"外観を保存できませんでした。\n{例外}", 分類="設定", 水準="ERROR")
            return
        self.設定を反映(設定, 通知=False, reveal=True)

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

    def histories(self):
        yield self.recent
        if self.SQL and hasattr(self.SQL, "recent"):
            yield self.SQL.recent
        for page in self.一括:
            if page is not None:
                yield page.recent

    def clear_history(self):
        from .recent import PAGES

        for page in PAGES:
            path = preferences.設定パス.with_name(f"recent-{page}.json")
            path.unlink(missing_ok=True)
            for history in self.histories():
                if history.path == path:
                    history.records = []
                    history.refresh()

    def 設定を反映(self, 設定, *, 通知=True, reveal=False):
        self.theme_reveal.clear()
        snapshot = self.grab() if reveal and 設定.アニメーション and self.isVisible() else None
        for 欄 in (画面.出力先 for 画面 in self.一括 if 画面 is not None and 画面.検索):
            if パス入力値(欄) == self.設定.保存先:
                欄.setText(設定.保存先)
        解析設定変更 = (
            self.設定.シートを含む != 設定.シートを含む
            or self.設定.VBA保存差分を無視 != 設定.VBA保存差分を無視
        )
        前の設定 = self.設定
        self.設定 = 設定
        self.更新.設定を反映(設定)
        if self.SQL and 前の設定.SQL接続 != 設定.SQL接続:
            self.SQL.接続を更新()
        if self.SQL比較 and 前の設定.SQL接続 != 設定.SQL接続:
            self.SQL比較.接続を更新()
        if self.サイドバー.固定 != 設定.サイドバー固定:
            self.サイドバー.apply_pin(設定.サイドバー固定)
        for history in self.histories():
            history.settings = 設定
            history.refresh()
        if any(getattr(前の設定, 項目) != getattr(設定, 項目) for 項目 in (
            "外観", "アクセントカラー", "画面フォント", "画面サイズ", "コードフォント", "コードサイズ",
        )):
            外観を適用(設定)
        else:
            画面の動き().設定する(設定.アニメーション)
        self.各画面の配色を更新(設定, reveal)
        if self.Git is not None and 解析設定変更 and not self.処理中:
            self.Git.タブを切り替える(self.Git.タブ.currentIndex())
        self.状態を表示("設定を保存しました。", 分類="設定", 通知=通知)
        if snapshot is not None:
            self.theme_reveal.start(snapshot, self.サイドバー.外観)

    def 各画面の配色を更新(self, 設定, reveal=False):
        self.季節.設定する(設定.季節テーマ, 設定.アニメーション)
        self.サイドバー.外観を表示(ダーク判定(設定), animate=reveal, theme=設定.外観)
        self.サイドバー.外観.setAccessibleDescription("現在は" + preferences.テーマ一覧[設定.外観])
        self.進捗.setVisible(self.処理中 and 設定.アニメーション)
        for sql in (self.SQL,self.SQL比較):
            if sql and hasattr(sql, "専用"):
                from .git_controls import 絞り込みアイコン

                sql.専用.差分.配色を反映(ダーク判定(設定))
                sql.専用.絞る.setIcon(絞り込みアイコン(ダーク判定(設定)))
        if self.一括[0] is not None and hasattr(self.一括[0], "テキスト比較"):
            self.一括[0].テキスト比較.差分.配色を反映(ダーク判定(設定))
        if self.一括[0] is not None and self.一括[0].差分 is not None:
            from .git_controls import 絞り込みアイコン

            self.一括[0].差分.配色を反映(ダーク判定(設定))
            for win in self.一括[0].個別窓.values():
                win.差分.配色を反映(ダーク判定(設定))
            self.一括[0].絞り込みボタン.setIcon(絞り込みアイコン(ダーク判定(設定)))
        if self.Git is not None:
            from .git_controls import 絞り込みアイコン

            self.Git.差分.配色を反映(ダーク判定(設定))
            self.Git.同期概要を表示()
            self.Git.状態アイコンを更新(ダーク判定(設定))
            self.Git.絞り込み.setIcon(絞り込みアイコン(ダーク判定(設定)))
