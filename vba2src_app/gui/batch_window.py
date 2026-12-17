"""比較と検索の入力を組み立て、共通処理の結果を画面に結びつける。"""

from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QSignalBlocker, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..comparison_sources import 一覧の表示名
from ..console import 表示値
from ..formats import 対応拡張子, 比較モード一覧
from ..paths import 日本時間
from ..worksheet_compare import シート差分の種類
from .animated_widgets import タブウィジェット, チェックボックス
from .code_language import コードの言語
from .comparison_filter import ファイル絞り込み, ファイル順, 並び順一覧, 元ファイルの一覧
from .comparison_list import 比較ツリー
from .git_controls import 絞り込みアイコン
from .icon_button import icon, アイコンのヒント, 丸アイコンボタン
from .motion import 動きを開始
from .output_dialog import OutputButton, run_export
from .style import ダーク判定
from .widgets import (
    コメント印,
    スクロール欄,
    パス一覧入力,
    パス入力値,
    パス欄,
    パネル,
    ヘルプボタン,
    ページ見出し,
    ボタン,
    ラベル,
    全形式,
    実行キー,
    対応形式,
    横並び,
    表,
    表を更新,
    読み取り欄,
    読み込み欄,
)


class 一括画面(QWidget):
    def __init__(self, アプリ, 検索):
        super().__init__()
        self.アプリ, self.検索 = アプリ, 検索
        self.ルート, self.記録 = None, None
        self.結果, self.一致 = [], []
        self.比較ファイル = {}
        self.表示パス = None
        画面, 配置 = パネル(余白=22)
        外枠 = QVBoxLayout(self)
        外枠.setContentsMargins(0, 0, 0, 0)
        外枠.addWidget(画面)
        if 検索:
            横並び(配置, ページ見出し("検索", "magnifying-glass"), ラベル("BETA", "beta"), None)
        else:
            配置.addWidget(ページ見出し("比較", "clone"))
        self.タブ = タブウィジェット(先頭を即時表示=not self.検索)
        配置.addWidget(self.タブ, 1)
        条件 = スクロール欄(self.条件画面())
        if not 検索:
            from .sql_window import SQL画面
            self.方式 = タブウィジェット()
            self.方式.setDocumentMode(True)
            self.方式.tabBar().setExpanding(True)
            self.方式.addTab(条件, "ファイル・フォルダ比較")
            self.SQL結果枠, self.SQL結果配置 = パネル(余白=0)
            self.SQL比較 = アプリ.SQL比較 = SQL画面(アプリ, self)
            self.方式.addTab(スクロール欄(self.SQL比較.画面), "SQLオブジェクト比較")
            self.方式.currentChanged.connect(self.結果方式を更新)
            条件 = self.方式
        self.タブ.addTab(条件, "条件" if self.検索 else "比較設定")
        self.結果プレースホルダー = QWidget()
        self.タブ.addTab(self.結果プレースホルダー, "結果")
        if not 検索:
            self.テキスト欄 = QWidget()
            self.タブ.addTab(self.テキスト欄, "テキスト比較")
        from .recent import Recent
        self.recent = Recent("search" if self.検索 else "compare", self.replay, アプリ.設定)
        self.タブ.addTab(self.recent, "履歴")
        self.差分 = None
        self.タブ.setTabEnabled(1, not self.検索)
        self.タブ.currentChanged.connect(self.prepare_results)

    def 条件画面(self):
        画面, 配置 = パネル(余白=18)
        入力カード, 内容 = パネル(余白=16, 種類="card")
        配置.addWidget(入力カード)
        if self.検索:
            self.入力方式 = QComboBox()
            self.入力方式.addItems(("フォルダ指定", "フルパス指定"))
            横並び(内容, ラベル("入力方式", "section"), self.入力方式, None)
        else:
            self.比較モード = QComboBox()
            self.比較モード.addItems(比較モード一覧)
            モードヘルプ = ヘルプボタン("比較モード",
                "自動\nすべてのファイルを対象にし、OfficeファイルはVBAや設定を抽出して比較します。\n\n"
                "Officeファイル\n対応するOfficeファイルのVBAや設定を抽出して比較します。ほかの拡張子は対象外です。\n\n"
                "通常ファイル\nすべてのファイルを対象にし、Officeファイルはバイナリとして比較します。")
            横並び(内容, ラベル("比較モード", "section"), self.比較モード, モードヘルプ, None)

        パス枠, パス配置 = パネル(余白=0)
        self.ファイル一覧 = パス一覧入力()
        self.ファイル一覧.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.ファイル一覧.setMaximumHeight(115)
        self.ファイル一覧.setPlaceholderText("フルパスを1行に1件入力、またはドロップ")
        self.ファイル一覧.ドロップ.connect(self.ファイルをドロップ)
        操作 = 横並び(パス配置, ラベル("対象ファイル" if self.検索 else "対象ファイル・フォルダ", "section"),
                     None, ボタン("ファイルを追加…", self.ファイルを選ぶ))
        if not self.検索:
            self.部分一致 = チェックボックス("ファイル名の部分一致を許可")
            self.部分一致.setChecked(True)
            操作.insertWidget(操作.count() - 1, self.部分一致)
            操作.insertWidget(操作.count() - 1, ヘルプボタン("ファイル名の部分一致",
                "フォルダ比較では同じ階層の完全一致を優先します。拡張子が同じで、短い名前（拡張子を除き4文字以上）が"
                "長い名前に含まれる場合も比較します。例：売上集計.xlsm と 【開発】売上集計_bk.xlsm。Officeファイルの末尾の _bk は4文字未満でも許可します。候補が複数ある場合は確認します。"))
            操作.addWidget(ボタン("フォルダを追加…", self.フォルダを追加))
        操作.addWidget(ボタン("クリア", self.入力をクリア))
        パス配置.addWidget(self.ファイル一覧)
        if not self.検索:
            from .extensions import 対応形式欄
            self.対応形式欄 = 対応形式欄(self.ファイル一覧)
            パス配置.addWidget(self.対応形式欄)
        内容.addWidget(パス枠)

        if self.検索:
            フォルダ枠, フォルダ配置 = パネル(余白=0)
            self.入力フォルダ = パス欄(フォルダ配置, "検索フォルダ")
            self.再帰 = チェックボックス("サブフォルダを含める")
            フォルダ配置.addWidget(self.再帰)
            self.除外 = []
            除外行 = 横並び(フォルダ配置)
            for 名前 in ("除外フォルダ名", "除外ファイル名"):
                枠, 欄 = パネル(余白=0)
                欄.addWidget(ラベル(名前))
                入力 = QPlainTextEdit()
                入力.setPlaceholderText("1行に1件")
                入力.setMaximumHeight(65)
                欄.addWidget(入力)
                除外行.addWidget(枠, 1)
                self.除外.append(入力)
            内容.addWidget(フォルダ枠)
            パス枠.hide()

            def 入力切替(番号):
                フォルダ枠.setVisible(番号 == 0)
                パス枠.setVisible(番号 == 1)

            self.入力方式.currentIndexChanged.connect(入力切替)
            self.キーワード = QLineEdit()
            self.キーワード.setPlaceholderText("大文字・小文字を区別しない部分一致")
            self.種類 = QComboBox()
            self.種類.addItems((
                "すべて", "VBAコード", "名前定義一覧", "参照設定", "条件付きコンパイル引数",
                "フォーム情報", "保護情報", "入力情報", "プロジェクト情報", "モジュール一覧", "SHA256", "実行ログ",
            ))
            横並び(内容, ラベル("キーワード"), self.キーワード, self.種類)

        if self.検索:
            出力枠, 出力配置 = パネル(余白=16, 種類="card")
            配置.addWidget(出力枠)
            self.出力先 = パス欄(出力配置, "出力先フォルダ", self.アプリ.設定.保存先, 出力先=True)
            self.まとめ = チェックボックス("モジュール別テキストファイル生成")
            self.ログ = チェックボックス("詳細ログを保存する")
            横並び(出力配置, self.まとめ, self.ログ, None)
        from .recent import RestoredOptions
        self.restored = RestoredOptions(出力配置 if self.検索 else 内容)
        横並び(配置 if self.検索 else 内容, None, ボタン("検索を実行" if self.検索 else "比較を実行", self.開始, 強調=True))
        実行キー(self.ファイル一覧, self.開始)
        if self.検索:
            for 入力 in (self.キーワード, self.入力フォルダ, self.出力先, *self.除外):
                実行キー(入力, self.開始)
        else:
            self.読込パス = 読み込み欄(
                配置, "比較HTMLまたは比較結果フォルダ", self.比較結果を開く, 初期値=self.アプリ.設定.保存先,
            )
        配置.addStretch()
        return 画面

    def ファイルを選ぶ(self):
        形式 = 対応形式 if self.検索 or self.比較モード.currentText() == "Officeファイル" else f"{全形式};;{対応形式}"
        選択, _ = QFileDialog.getOpenFileNames(self, "対象ファイルを追加", "", 形式)
        if 選択:
            self.ファイル一覧.追加(選択)

    def フォルダを追加(self):
        選択 = QFileDialog.getExistingDirectory(self, "比較対象のフォルダを選択")
        if 選択:
            self.ファイル一覧.追加((選択,))

    def ファイルをドロップ(self, 一覧):
        if all(
            (not self.検索 and パス.is_dir())
            or (パス.is_file() and (not self.検索 or パス.suffix.lower() in 対応拡張子))
            for パス in map(Path, 一覧)
        ):
            self.ファイル一覧.追加(一覧)
        else:
            種類 = "対応するOfficeファイル" if self.検索 else "ファイルまたはフォルダ"
            self.アプリ.状態を表示(f"{種類}をドロップしてください。")

    def 比較結果を開く(self, パス):
        if パス:
            def 読む():
                from ..comparison_store import 比較記録を読む

                if Path(パス).is_file():
                    from ..comparison_import import 比較HTMLを読む

                    return 比較HTMLを読む(Path(パス))
                return 比較記録を読む(パス)

            self.アプリ.処理を開始("比較結果を読み込んでいます…", 読む, self.完了)
        else:
            self.アプリ.状態を表示("比較HTMLまたは比較結果フォルダを指定してください。")

    def 入力をクリア(self):
        self.ファイル一覧.clear()
        if not self.検索:
            self.restored.reset()
            self.部分一致.setChecked(True)
            self.比較モード.setCurrentIndex(0)

    def replay(self, opts, execute=True):
        if not self.検索:
            self.方式.setCurrentIndex(0)
        self.タブ.setCurrentIndex(0)
        if self.検索:
            self.入力方式.setCurrentIndex(0 if opts["folder"] else 1)
            if opts["folder"]:
                self.入力フォルダ.setText(opts["paths"])
                self.再帰.setChecked(opts["recursive"])
                for field, lines in zip(self.除外, opts["exclude"], strict=True):
                    field.setPlainText("\n".join(lines))
            else:
                self.ファイル一覧.setPlainText(opts["paths"])
            self.キーワード.setText(opts["keyword"])
            self.種類.setCurrentText(opts["kind"])
            self.出力先.setText(opts["output"])
            self.まとめ.setChecked(opts["split"])
            self.ログ.setChecked(opts["log"])
        else:
            self.部分一致.setChecked(opts.get("partial", True))
            self.比較モード.setCurrentText(opts["mode"])
            self.ファイル一覧.setPlainText(opts["paths"])
        self.restored.hide()
        if execute:
            self.開始(saved=opts)
        else:
            self.restored.restore(opts)

    def 開始(self, *, saved=None):
        if self.検索 and not (出力先 := パス入力値(self.出力先)):
            self.アプリ.状態を表示("出力先フォルダを指定してください。")
            return
        # ファイル探索、抽出、比較は既存の処理に渡す。入力値はGUIスレッドで確定する。
        本文 = self.ファイル一覧.toPlainText()
        進捗 = self.アプリ.進捗を通知
        if self.検索:
            まとめ, ログ = self.まとめ.isChecked(), self.ログ.isChecked()
            search_name = saved["name"] if saved else self.restored.value("name", self.アプリ.設定.検索フォルダ名)
            キーワード = self.キーワード.text()
            if not キーワード.strip():
                self.アプリ.状態を表示("検索キーワードを入力してください。")
                return
            フォルダ方式 = self.入力方式.currentIndex() == 0
            入力フォルダ = パス入力値(self.入力フォルダ)
            再帰 = self.再帰.isChecked()
            除外 = [欄.toPlainText().splitlines() for 欄 in self.除外]
            種類 = self.種類.currentText()
            mode = self.入力方式.currentText()
            opts = dict(paths=入力フォルダ if フォルダ方式 else 本文, folder=フォルダ方式,
                        keyword=キーワード, kind=種類, output=出力先, split=まとめ, log=ログ, name=search_name)
            if フォルダ方式:
                opts.update(recursive=再帰, exclude=除外)

            def 処理():
                from ..batch import (
                    パス一覧を読む,
                    フォルダを検索,
                    一括抽出,
                    一致箇所を検索,
                )

                if フォルダ方式 and not 入力フォルダ:
                    raise ValueError("検索フォルダを指定してください。")
                一覧 = list(フォルダを検索(Path(入力フォルダ), 再帰, *除外)) if フォルダ方式 else パス一覧を読む(本文)
                if not 一覧:
                    raise ValueError("検索対象のファイルがありません。")
                from ..paths import 結果フォルダを作成

                フォルダ = 結果フォルダを作成(Path(出力先).resolve(), 一覧[0].name, 書式=search_name)
                結果 = 一括抽出(一覧, フォルダ, 進捗, まとめ=まとめ, 詳細ログ=ログ)
                return フォルダ, 結果, 一致箇所を検索(結果, キーワード, 種類, 進捗)
        else:
            シートを含む = self.restored.value("sheets", self.アプリ.設定.シートを含む)
            VBA保存差分を無視 = self.restored.value("ignore", self.アプリ.設定.VBA保存差分を無視)
            mode = モード = self.比較モード.currentText()
            opts = saved or dict(paths=本文, mode=mode, partial=self.部分一致.isChecked(), sheets=シートを含む, ignore=VBA保存差分を無視)

            def 処理():
                from ..file_compare import 比較を実行

                return 比較を実行(
                    本文, モード, None, "", 進捗,
                    シートを含む=opts["sheets"],
                    VBA保存差分を無視=opts["ignore"],
                )

        def summary(result):
            items = result[1] if self.検索 else result.結果
            states = [state for item in items for _, state, _ in
                      item.処理明細 or ((item.パス, item.状態, item.診断),)]
            if not states or all(state == "失敗" for state in states):
                return len(states), "失敗"
            return len(states), "成功" if all(state == "成功" for state in states) else "一部成功"

        self.recent.run(self.アプリ, mode, opts, "対象ファイルを確認しています…", 処理, self.完了, summary)

    def 結果画面(self):
        画面, 配置 = パネル()
        self.案内 = ラベル("", "muted")
        self.フォルダボタン = ボタン("出力フォルダを開く", lambda: self.アプリ.フォルダを表示(self.ルート))
        操作 = 横並び(配置, self.案内, None, self.フォルダボタン)
        if not self.検索:
            self.クリアボタン = ボタン("クリア", self.比較結果をクリア)
            操作.addWidget(self.クリアボタン)
        self.結果内容, 欄 = パネル()
        self.処理一覧 = 表(("ファイル", "状態", "理由"))
        self.処理一覧.setColumnWidth(0, 275)
        if not self.検索:
            配置.addWidget(self.結果内容, 1)
            self.処理窓 = QDialog(self, Qt.WindowType.Window)
            self.処理窓.setWindowTitle("ファイル別の処理結果")
            self.処理窓.resize(850, 490)
            QVBoxLayout(self.処理窓).addWidget(self.処理一覧)
            self.処理ボタン = ボタン("ファイル別の処理結果", self.処理窓を開く)
            操作.insertWidget(操作.indexOf(self.クリアボタン), self.処理ボタン)
        if self.検索:
            self.結果タブ = タブウィジェット()
            配置.addWidget(self.結果タブ, 1)
            self.結果タブ.addTab(self.結果内容, "一致箇所")
            self.結果タブ.addTab(self.処理一覧, "ファイル別の処理結果")
            self.一致表 = 表(("ファイル", "種類", "場所", "抜粋"))
            self.一致表.currentCellChanged.connect(self.一致詳細を表示)
            self.詳細 = 読み取り欄(self.アプリ.設定)
            self.詳細言語 = コードの言語(self.詳細)
            self.詳細見出し = ラベル("", "muted")
            self.詳細見出し.setTextFormat(Qt.TextFormat.PlainText)
            self.詳細見出し.setWordWrap(True)
            self.詳細見出し.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            詳細, 詳細配置 = パネル(余白=0)
            詳細配置.addWidget(self.詳細見出し)
            詳細配置.addWidget(self.詳細, 1)
            詳細配置.addWidget(self.詳細言語, 0, Qt.AlignmentFlag.AlignRight)
            分割 = QSplitter()
            分割.setOrientation(Qt.Orientation.Vertical)
            分割.addWidget(self.一致表)
            分割.addWidget(詳細)
            分割.setStretchFactor(0, 2)
            欄.addWidget(分割)
        else:
            self.比較画面を作成(欄)
        return 画面

    def 処理窓を開く(self):
        self.処理窓.showNormal()
        self.処理窓.raise_()
        self.処理窓.activateWindow()

    def 比較画面を作成(self, 配置, *, 一時=False):
        self.個別窓 = {}
        self.表示設定 = {}
        from .diff_view import 差分ビュー
        from .find_dialog import 比較検索
        from .worksheet_view import シート差分表

        self.比較欄 = [QComboBox(), QComboBox()]
        self.最終更新日 = []
        選択行 = 横並び(配置)
        for 名前, 選択 in zip(("基準", "比較対象"), self.比較欄, strict=True):
            選択.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            選択.setMinimumContentsLength(8)
            選択パネル, 選択配置 = パネル(余白=0)
            選択配置.setSpacing(3)
            横並び(選択配置, ラベル(名前), 選択).setStretch(1, 1)
            日付欄 = ラベル("—", "hint")
            横並び(選択配置, ラベル("最終更新日：", "hint"), 日付欄, None).setSpacing(0)
            self.最終更新日.append(日付欄)
            選択行.addWidget(選択パネル, 1)
            選択パネル.setVisible(not 一時)
            選択.currentIndexChanged.connect(self.比較を表示)

        self.入替ボタン = 丸アイコンボタン("right-left", "基準と比較対象を入れ替える", self.比較対象を入れ替える)
        self.入替ボタン.setVisible(not 一時)
        self.入替ボタン.setEnabled(False)
        選択行.insertWidget(1, self.入替ボタン, alignment=Qt.AlignmentFlag.AlignTop)

        self.全件 = チェックボックス("すべてのファイルを表示")
        self.全件.toggled.connect(self.一覧を表示)
        コメント設定 = self.コメント設定ボタン = ボタン("コメント設定", lambda: None)
        メニュー = QMenu(コメント設定)
        メニュー.addAction(コメント印(), "全てのコメントを表示", lambda: self.全固定(True))
        メニュー.addAction("全てのコメントを非表示", lambda: self.全固定(False))
        非表示 = メニュー.addAction("コメントアイコンを非表示")
        非表示.setCheckable(True)
        非表示.toggled.connect(self.印を切替)
        コメント設定.setMenu(メニュー)
        self.HTMLボタン = OutputButton("HTML出力", self.HTMLを出力)
        self.HTMLボタン.setObjectName("accent")
        self.ファイル出力ボタン = OutputButton("全ファイル出力", lambda folder: self.export(False, folder))
        self.コメント一覧ボタン = ボタン("コメント一覧", self.コメント欄を切替)
        self.コメント一覧ボタン.setStyleSheet("QPushButton {background:#ffecaa;color:#402f00;border:1px solid #dfbf63;}")
        self.コメント一覧ボタン.hide()
        コメント設定.hide()
        self.検索ボタン = 丸アイコンボタン("magnifying-glass", "比較内を検索 (Ctrl+F)", self.検索を開く, 白背景=True)
        横並び(配置, None, self.コメント一覧ボタン, コメント設定, self.ファイル出力ボタン, self.HTMLボタン)
        self.元ファイル = {}
        self.並び順 = QComboBox()
        self.並び順.setAccessibleName("ファイルの並び順")
        self.並び順.setToolTip("元ファイルの並び順を変更します")
        for 番号, 名前 in enumerate(並び順一覧):
            上下 = "arrow-up" if 番号 in (0, 3, 5) else "arrow-down"
            self.並び順.addItem(icon(上下, "#818894"), 名前)
        self.並び順.currentIndexChanged.connect(self.一覧を表示)
        絞り込みボタン = self.絞り込みボタン = ボタン("絞り込み", lambda: self.ファイル絞り込み.開閉())
        絞り込みボタン.setObjectName("gitCompact")
        絞り込みボタン.setCheckable(True)
        絞り込みボタン.setIconSize(QSize(12, 12))
        絞り込みボタン.setIcon(絞り込みアイコン(ダーク判定(self.アプリ.設定)))
        絞り込みボタン.setToolTip("種類や元ファイル名で絞り込みます")
        self.ファイル絞り込み = ファイル絞り込み(絞り込みボタン)
        self.ファイル絞り込み.変更.connect(self.ファイル条件を変更)
        横並び(配置, self.並び順, 絞り込みボタン, self.全件, None)
        if 一時:
            for 部品 in (self.全件, self.並び順, 絞り込みボタン, self.ファイル出力ボタン):
                部品.hide()
        self.差分領域 = QSplitter()
        self.差分領域.setChildrenCollapsible(False)
        配置.addWidget(self.差分領域, 1)
        self.差分一覧 = 比較ツリー()
        self.差分一覧.setMinimumWidth(120)
        self.差分一覧.setToolTip("フォルダをクリックして開閉します。ファイルを右クリックするとコメントを編集できます。")
        self.差分一覧.ファイル選択.connect(self.差分を表示)
        self.差分領域.addWidget(self.差分一覧)
        self.差分 = 差分ビュー(self.アプリ.設定, self.行コメントを開く, 絞り込み=True, 操作を集約=True)
        from .line_comment import ファイル吹き出し
        self.ファイル吹き出し = ファイル吹き出し(self)
        self.差分.巡回を設定(lambda: self.表示パス, self.次のファイルを選ぶ)
        self.検索表示パス = None
        self.検索結果 = []
        self.検索強調 = {}
        self.検索窓 = 比較検索(self, self.差分を検索)
        ショートカット = QShortcut(QKeySequence.StandardKey.Find, self if 一時 else self.結果内容)
        ショートカット.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        ショートカット.activated.connect(self.検索を開く)
        QApplication.instance().installEventFilter(self)
        self.差分ページ = QStackedWidget()
        self.シート差分 = シート差分表(self.アプリ.設定, 差分のみ=self.差分.差分のみ,
                                コメントを開く=self.行コメントを開く)
        self.差分ページ.addWidget(self.差分)
        self.差分ページ.addWidget(self.シート差分)
        self.差分形式 = QWidget()
        形式配置 = QHBoxLayout(self.差分形式)
        形式配置.setContentsMargins(0, 0, 0, 0)
        形式配置.setSpacing(2)
        self.形式選択 = QButtonGroup(self.差分形式)
        for 番号, 名前, 説明 in ((1, "表形式", "セルや範囲ごとに変更前と変更後を並べます。"),
                              (0, "JSON形式", "同じシートの内容をJSONの行単位で比較します。")):
            切替 = ボタン(名前, lambda checked=False, i=番号: self.差分ページ.setCurrentIndex(i))
            切替.setObjectName("gitCompact")
            切替.setCheckable(True)
            切替.setToolTip(説明)
            self.形式選択.addButton(切替, 番号)
            形式配置.addWidget(切替)
        self.形式選択.button(0).setChecked(True)
        self.差分形式.hide()
        self.差分ページ.currentChanged.connect(self.操作バーを更新)
        バー = self.差分.操作バー.layout()
        バー.insertWidget(2, self.差分形式)
        バー.insertWidget(3, self.シート差分.絞り込み)
        self.シート差分.絞り込み.hide()
        self.表示区切り = ラベル("｜", "muted")
        self.言語区切り = ラベル("｜", "muted")
        self.表示区切り.setContentsMargins(5, 0, 5, 0)
        for 部品 in (self.差分.次ボタン, self.検索ボタン, self.表示区切り, self.差分.表示モードボタン,
                   self.差分.別窓ボタン, self.言語区切り, self.差分.言語):
            バー.addWidget(部品)
        self.差分.差分のみ.toggled.connect(self.表示条件を保存)
        if not 一時:
            self.差分.別窓ボタン.clicked.disconnect()
            self.差分.別窓ボタン.clicked.connect(self.個別に開く)
        self.シート差分.配置.setContentsMargins(0, 0, 0, 0)
        self.ファイルコメント = ラベル("")
        self.ファイルコメント.setPixmap(コメント印().pixmap(16, 16))
        self.ファイルコメント.hide()
        self.差分.名前.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.差分.名前.customContextMenuRequested.connect(self.名前メニュー)
        self.差分一覧.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.差分一覧.customContextMenuRequested.connect(self.ファイルメニュー)
        self.シート差分.詳細.コピーボタン.hide()
        self.表コピー = ボタン("全てコピー", self.表をコピー)
        self.表コピー.setToolTip("表示中の全行を、見出しと現在の並び順を含めてExcelに貼り付けられる形式でコピーします。")
        self.シート操作 = (self.シート差分.言語, self.表コピー)
        self.シート差分.絞り込み.setToolTip("値、数式、結合など、表示する項目を選びます。")
        self.差分.差分のみ.setToolTip("変更・追加・削除された行だけを表示します。")
        self.全件.setToolTip("差分のないファイルも一覧に含めます。")
        self.HTMLボタン.setToolTip("比較結果をHTMLに保存します。表示中のファイルだけを出力することもできます。")
        self.ファイル出力ボタン.setToolTip("比較結果とコメントをフォルダに保存します。")
        self.コメント一覧ボタン.setToolTip("コメント一覧を開閉します。")
        self.差分.言語.setToolTip("コードの言語と色分けを変更します。")
        self.シート差分.言語.setToolTip("選択した行の詳細欄の色分けを変更します。")
        self.コメント設定ボタン.setToolTip("コメントの固定表示とアイコンの表示を切り替えます。")
        self.クリアボタン.setToolTip("画面の比較結果をクリアします。保存済みのファイルは残ります。")
        for 欄, 説明 in zip(self.比較欄, ("変更前の基準を選びます。", "変更後の比較対象を選びます。")):
            欄.setToolTip(説明)
        バー.insertWidget(1, self.表コピー)
        バー.addWidget(self.シート差分.言語)
        for 部品 in self.シート操作:
            部品.hide()
        結果欄, 結果配置 = パネル(余白=0)
        横並び(結果配置, self.差分.名前, self.ファイルコメント, None)
        結果配置.addWidget(self.差分.集計)
        結果配置.addWidget(self.差分ページ, 1)
        self.差分領域.addWidget(結果欄)
        self.コメント欄, 内容 = パネル(余白=6, 種類="card")
        self.コメント欄.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        閉じる = ボタン("閉じる", self.コメント欄を切替)
        閉じる.setToolTip("コメント一覧を閉じます。")
        self.コメント別窓 = QDialog(self, Qt.WindowType.Window)
        self.コメント別窓.setWindowTitle("コメント一覧 — VBA2SRC")
        self.コメント別窓.resize(390, 540)
        QVBoxLayout(self.コメント別窓)
        self.コメント別窓.finished.connect(self.コメント欄を戻す)
        self.切離し = 丸アイコンボタン("window-restore", "コメント一覧を別ウィンドウで表示", self.コメント欄を切り離す)
        横並び(内容, ラベル("コメント一覧", "section"), None, self.切離し, 閉じる)
        一覧, self.コメント一覧 = パネル(余白=0)
        self.コメント一覧.setSpacing(0)
        self.コメント一覧.addStretch()
        内容.addWidget(スクロール欄(一覧), 1)
        self.差分領域.addWidget(self.コメント欄)
        self.差分領域.setCollapsible(2, True)
        self.コメント欄.hide()
        self.コメント欄を開く = False
        self.コメント欄の幅 = 285
        self.コメント動作 = QVariantAnimation(self)
        self.コメント動作.setDuration(210)
        self.コメント動作.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.コメント動作.valueChanged.connect(self.コメント欄を広げる)
        self.コメント動作.finished.connect(self.コメント動作の完了)
        self.差分領域.setStretchFactor(1, 1)
        self.差分領域.setSizes((256, 700, 260))
        案内 = ラベル("ファイル名・セル・選択したコードを右クリックしてコメントを追加できます。", "muted")
        案内.setWordWrap(True)
        if 一時 and not hasattr(self, "元画面"):
            案内.setText("入力内容・差分・コメントは履歴に保存されません。差分を右クリックしてコメントを追加できます。")
        配置.addWidget(案内)

    def SQL結果を開く(self):
        self.prepare_results(1)
        self.方式.setCurrentIndex(1)
        self.結果方式を更新()
        self.タブ.setCurrentIndex(1)

    def 結果方式を更新(self):
        if self.結果プレースホルダー is None:
            sql = self.方式.currentIndex() == 1
            self.result_panel.setVisible(not sql)
            self.SQL結果枠.setVisible(sql)
            if hasattr(self.SQL比較,"専用"):
                self.SQL比較.専用.setVisible(sql and bool(self.SQL比較.専用.結果))
                self.SQL案内.setVisible(sql and not self.SQL比較.専用.結果)

    def prepare_results(self, index):
        if index == 2 and not self.検索 and self.テキスト欄.layout() is None:
            from .text_compare import テキスト比較

            self.テキスト比較 = テキスト比較(self.アプリ)
            QVBoxLayout(self.テキスト欄).addWidget(self.テキスト比較)
        if index != 1 or self.結果プレースホルダー is None:
            return
        container = self.結果プレースホルダー
        self.結果プレースホルダー = None
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        self.result_panel = self.結果画面()
        layout.addWidget(self.result_panel)
        if not self.検索:
            self.フォルダボタン.hide()
            self.クリアボタン.setEnabled(False)
            self.比較を表示()
            self.result_panel.setEnabled(False)
            layout.addWidget(self.SQL結果枠)
            self.SQL案内 = ラベル("比較設定でSQLオブジェクトを指定して比較してください。","muted")
            self.SQL結果配置.addWidget(self.SQL案内)
            self.結果方式を更新()

    def 完了(self, 応答):
        if not self.検索:
            self.方式.setCurrentIndex(0)
        self.prepare_results(1)
        self.result_panel.setEnabled(True)
        if self.検索:
            self.ルート, self.結果, self.一致 = 応答
        else:
            if self.記録 is None or self.記録.識別子 != 応答.識別子:
                for コード in (self.差分.コード, *self.差分.左右コード):
                    コード.プレビューを片付ける()
                    コード.固定.clear()
            self.関連窓を閉じる()
            self.表示設定.clear()
            self.記録 = 応答
            self.ルート, self.結果 = 応答.フォルダ, 応答.結果
            if self.ルート is not None:
                self.読込パス.setText(str(self.ルート))
        self.フォルダボタン.setVisible(self.ルート is not None)
        表を更新(self.処理一覧, (
            (パス, 状態, 診断) for 項目 in self.結果
            for パス, 状態, 診断 in 項目.処理明細 or ((項目.パス, 項目.状態, 項目.診断),)
        ))
        self.タブ.setTabEnabled(1, True)
        self.タブ.setCurrentIndex(1)
        if self.検索:
            self.結果タブ.setCurrentIndex(0)
            self.案内.setText(f"{len(self.一致)} 件一致")
            with QSignalBlocker(self.一致表):
                表を更新(self.一致表, (
                    (Path(パス).name, 種類, 場所, 表示値(値[:240])) for パス, 種類, 場所, 値 in self.一致
                ))
            self.詳細.clear()
        else:
            self.クリアボタン.setEnabled(True)
            件数 = Counter(項目.パス.name for 項目 in self.結果)
            選択肢 = [
                f"{番号}. {項目.パス if 件数[項目.パス.name] > 1 else 項目.パス.name}"
                for 番号, 項目 in enumerate(self.結果, 1)
            ]
            旧版 = self.記録.旧版差分 is not None
            初期 = [0, 1]
            if not 旧版 and self.ルート is None:
                時刻 = [(datetime.fromisoformat(項目.更新日時).timestamp(), i)
                      for i, 項目 in enumerate(self.結果) if 項目.更新日時]
                if 時刻 and min(時刻)[0] != max(時刻)[0]:
                    初期 = [min(時刻)[1], max(時刻)[1]]
            self.差分一覧.閉じた階層.clear()
            for 番号, 欄 in enumerate(self.比較欄):
                with QSignalBlocker(欄):
                    欄.clear()
                    候補 = (選択肢[:1], 選択肢[1:])[番号] if 旧版 else 選択肢
                    欄.addItems(候補)
                    欄.setCurrentIndex(min(0 if 旧版 else 初期[番号], len(候補) - 1))
                    欄.setEnabled(bool(候補) and (not 旧版 or 番号 == 1))
            self.比較を表示()
        失敗 = sum(項目.状態 != "成功" for 項目 in self.結果)
        self.アプリ.状態を表示(f"処理完了  {len(self.結果)} 件  ・  確認が必要な対象 {失敗} 件",
                       水準="WARNING" if 失敗 else "INFO")

    def 比較結果をクリア(self):
        if self.アプリ.処理中:
            return
        self.記録 = self.ルート = None
        self.結果 = []
        self.検索結果 = []
        self.検索強調 = {}
        self.検索窓.close()
        self.差分.別窓.close()
        self.差分.コード.固定.clear()
        with QSignalBlocker(self.全件):
            self.全件.setChecked(False)
        self.表示パス = None
        self.表示設定.clear()
        self.差分.差分のみ.setChecked(False)
        for 欄 in self.比較欄:
            with QSignalBlocker(欄):
                欄.clear()
                欄.setEnabled(False)
        表を更新(self.処理一覧, ())
        self.フォルダボタン.hide()
        self.クリアボタン.setEnabled(False)
        self.関連窓を閉じる()
        self.比較を表示()
        self.result_panel.setEnabled(False)
        self.アプリ.状態を表示("比較結果をクリアしました。")

    def 一致詳細を表示(self, 行, *_):
        if 行 < 0:
            self.詳細見出し.clear()
            self.詳細言語.対象を設定(None)
            self.詳細.clear()
            return
        ファイル, 種類, 場所, 抜粋 = self.一致[行]
        パス = 場所.partition(" / ")[0]
        self.詳細見出し.setText(f"{ファイル}\n{種類}  ·  {場所}")
        self.詳細言語.対象を設定(パス, 抜粋, 識別子=ファイル, 既定="VBA" if 種類 == "VBAコード" else None)
        self.詳細.setPlainText(抜粋)

    def 比較対象を入れ替える(self):
        if not self.入替ボタン.isEnabled():
            return
        基準, 対象 = self.比較欄
        旧基準, 旧対象 = 基準.currentIndex(), 対象.currentIndex()
        # 中間の比較組を表示しないよう、両方の選択を更新してから再比較する。
        with QSignalBlocker(基準), QSignalBlocker(対象):
            基準.setCurrentIndex(旧対象)
            対象.setCurrentIndex(旧基準)
        self.比較を表示()

    def 候補を選ぶ(self, パス, 候補):
        from PySide6.QtWidgets import QInputDialog

        名前 = ["突合しない", *(p.as_posix() for p in 候補)]
        選択, ok = QInputDialog.getItem(self, "比較するファイルを選択",
                                      f"{パス.as_posix()} の候補が複数あります。", 名前, 0, False)
        if ok and 選択 != 名前[0]:
            return 候補[名前.index(選択) - 1]

    def 比較を表示(self, *_):
        from ..diff_rows import 差分一覧を取得

        self.検索窓.条件変更()
        self.検索表示パス = None
        基準, 対象 = (欄.currentIndex() for 欄 in self.比較欄)
        旧版 = self.記録 is not None and self.記録.旧版差分 is not None
        時刻 = []
        for 番号 in (基準, 対象 + int(旧版) if 対象 >= 0 else -1):
            値 = self.結果[番号].更新日時 if 0 <= 番号 < len(self.結果) else None
            時刻.append(datetime.fromisoformat(値).astimezone(日本時間) if 値 else None)
        for 欄, 自分, 相手 in zip(self.最終更新日, 時刻, reversed(時刻), strict=True):
            日時 = 自分.strftime("%Y/%m/%d %H:%M") if 自分 else "—"
            欄.setText(日時)
            新旧 = ""
            if 自分 and 相手 and 自分 != 相手:
                新旧 = "older" if 自分 < 相手 else "newer"
            欄.setProperty("age", 新旧)
            欄.style().unpolish(欄)
            欄.style().polish(欄)
        self.比較ファイル = {}
        self.元ファイル = {}
        self.表示パス = None
        self.HTMLボタン.setEnabled(基準 >= 0 and 対象 >= 0)
        self.ファイル出力ボタン.setEnabled(基準 >= 0 and 対象 >= 0)
        self.入替ボタン.setEnabled(基準 >= 0 and 対象 >= 0 and 基準 != 対象
                              and self.記録 is not None and self.記録.旧版差分 is None)
        アイコンのヒント(
            self.入替ボタン, "基準と比較対象を入れ替える",
            "保存済み差分では入れ替えられません。"
            if self.記録 is not None and self.記録.旧版差分 is not None else "変更前と変更後の向きを反転します。",
        )
        if 基準 < 0 or 対象 < 0:
            self.案内.setText("比較対象がありません。")
        else:
            self.比較組 = 基準, 対象 + int(旧版)
            if any(self.結果[番号].状態 == "失敗" for 番号 in self.比較組):
                self.案内.setText("比較できません。「ファイル別の処理結果」を確認してください。")
            else:
                if not 旧版 and self.記録.フォルダ is None and self.部分一致.isChecked():
                    from ..folder_match import 対応を設定

                    対応を設定(self.記録, *self.比較組, self.候補を選ぶ)
                self.比較ファイル = 差分一覧を取得(self.記録, *self.比較組)
                左, 右 = (self.結果[番号] for 番号 in self.比較組)
                self.元ファイル = 元ファイルの一覧(self.比較ファイル, 左, 右, self.記録.モード,
                                          self.記録.ファイル対応.get(self.比較組))
                件数 = sum(項目.状態 != "同一" for 項目 in self.比較ファイル.values())
                案内 = "保存済み差分  ・  " if 旧版 else "出力ボタンで保存  ・  " if self.ルート is None else ""
                self.案内.setText(f"{案内}差分のあるファイル {件数} 件 / 全 {len(self.比較ファイル)} 件")
                if (件数 == 0 and self.比較組[0] != self.比較組[1]
                        and 左.状態 == 右.状態 == "成功"
                        and not any(項目.注記 for 項目 in self.比較ファイル.values())):
                    通知 = QMessageBox(QMessageBox.Icon.Information, "比較結果", "差分はありませんでした。",
                                     QMessageBox.StandardButton.Ok, self)
                    通知.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
                    通知.open()
        self.検索ボタン.setEnabled(bool(self.比較ファイル))
        self.並び順.setEnabled(bool(self.元ファイル))
        self.絞り込みボタン.setEnabled(bool(self.元ファイル))
        self.ファイル絞り込み.対象を設定(self.元ファイル)
        self.一覧を表示()

    def ファイル条件を変更(self):
        self.検索表示パス = None
        self.検索窓.条件変更()
        self.一覧を表示()

    def 一覧を表示(self, *_):
        self.差分.巡回をリセット()
        行一覧 = []
        印 = コメント印()
        並び順 = self.並び順.currentIndex()
        順序 = sorted(self.比較ファイル, key=lambda パス: ファイル順(パス, self.元ファイル, 並び順),
                    reverse=並び順 == 1)
        for パス in 順序:
            if self.元ファイル[パス][0] not in self.ファイル絞り込み.選択 and パス != self.検索表示パス:
                continue
            項目 = self.比較ファイル[パス]
            コメントあり = bool(self.ファイルのコメント(パス))
            if self.全件.isChecked() or 項目.状態 != "同一" or コメントあり or パス == self.検索表示パス:
                表示名 = 一覧の表示名(項目)
                コメントあり = コメントあり and not self.差分.コード.印を隠す
                行一覧.append((パス, 表示名, 項目.状態, 印 if コメントあり else None))
        with QSignalBlocker(self.差分一覧):
            self.差分一覧.更新(行一覧)
            self.ファイル吹き出し.hide()
        self.表示ファイル = self.差分一覧.順序()
        self.ファイルコメント.hide()
        if self.表示ファイル:
            self.差分一覧.選ぶ(self.表示パス if self.表示パス in self.表示ファイル else self.表示ファイル[0])
        else:
            self.表示パス = None
            self.差分形式.hide()
            self.差分ページ.setCurrentIndex(0)
            self.差分.案内を表示("表示する差分はありません。")
        self.コメント一覧を更新()

    def ファイルメニュー(self, 点):
        項目 = self.差分一覧.itemAt(点)
        if not 項目 or 項目.childCount():
            return
        self.差分一覧.setCurrentItem(項目)
        self.名前メニューを表示(self.差分一覧.viewport().mapToGlobal(点), True)

    def 名前メニュー(self, 点):
        if self.表示パス and not self.差分.編集時更新:
            self.名前メニューを表示(self.差分.名前.mapToGlobal(点), False)

    def 名前メニューを表示(self, 点, 別窓):
        メニュー = QMenu(self)
        if 別窓:
            メニュー.addAction(icon("window-restore"), "別ウィンドウで開く", self.個別に開く)
        名前 = "ファイル自体のコメントを編集" if self.本体コメント(self.表示パス) else "ファイル自体へコメントを追加"
        メニュー.addAction(コメント印(), 名前, lambda: self.行コメントを開く("file", 1))
        メニュー.exec(点)
        メニュー.deleteLater()

    def 本体コメント(self, パス):
        from ..comparison_store import 行参照

        if パス is not None:
            return self.記録.コメント.get(行参照(*self.比較組, パス.as_posix(), "file", 1))

    def ファイルのコメント(self, パス):
        return self.記録.ファイルのコメント(*self.比較組, パス)

    def 表示条件を保存(self, value):
        if self.表示パス is None:
            return
        key = (self.比較組, self.表示パス)
        self.表示設定[key] = value
        owner = getattr(self, "元画面", self)
        for view in (owner, *owner.個別窓.values()):
            if view is not self and (view.比較組, view.表示パス) == key:
                view.差分.差分のみ.setChecked(value)

    def 関連窓を閉じる(self):
        for win in tuple(self.個別窓.values()):
            win.close()
        self.個別窓.clear()
        self.処理窓.close()
        self.コメント別窓.close()
        self.差分.別窓.close()

    def 個別に開く(self):
        if self.表示パス is None:
            return
        key = (self.比較組, self.表示パス)
        if key not in self.個別窓:
            self.個別窓[key] = 個別差分(self, self.表示パス)
        win = self.個別窓[key]
        win.showNormal()
        win.raise_()
        win.activateWindow()

    def 差分を表示(self, パス):
        from ..file_compare import ファイル内容

        self.ファイルコメント.setVisible(bool(self.本体コメント(パス)) and not self.差分.コード.印を隠す)
        if パス != self.表示パス:
            self.ファイル吹き出し.hide()
            self.差分.巡回をリセット()
            self.表示パス = パス
            項目 = self.比較ファイル[パス]
            シート = 項目.種類 == シート差分の種類 and (項目.既存行 is None or 項目.左 is not None or 項目.右 is not None)
            self.差分形式.setVisible(シート)
            if シート:
                self.シート差分.設定(項目)
            言語パス = パス
            if パス == ファイル内容:
                版 = self.比較組[1 if 項目.右 is not None else 0]
                言語パス = self.記録.結果[版].パス
            settings = self.アプリ.設定
            table = シート or isinstance(項目.左, dict) or isinstance(項目.右, dict) or 言語パス.suffix.lower() in {".json", ".csv", ".tsv"}
            key = self.比較組, パス
            default = settings.表の差分のみ if table else settings.コードの差分のみ
            if not self.差分.編集時更新:
                self.差分.差分のみ.setChecked(self.表示設定.setdefault(key, default))
            self.差分.表示(項目, self.ファイルのコメント(パス),
                       識別子=(self.記録.識別子, self.比較組), 言語パス=言語パス)
            if シート:
                self.シート差分.コメントを対応付ける(self.差分.元の行, self.ファイルのコメント(パス))
            self.差分.検索結果を表示(self.検索強調.get(パス, {}))
            self.差分ページ.setCurrentIndex(int(シート and not self.差分.巡回による選択))

    def 表をコピー(self):
        self.シート差分.表をコピー()
        データ = QApplication.clipboard().mimeData()
        if not データ or not データ.hasHtml() or not データ.text().startswith("番地・範囲\t"):
            self.アプリ.状態を表示("表をコピーできませんでした。クリップボードの使用状況を確認してください。", 水準="WARNING")
            return
        self.アプリ.状態を表示("表示中の表を見出し付きでコピーしました。")

    def 操作バーを更新(self, 番号):
        シート = 番号 == 1
        self.形式選択.button(番号).setChecked(True)
        配置 = self.シート差分.配置 if シート else self.差分.操作領域.layout()
        配置.insertWidget(0, self.差分.操作バー)
        self.シート差分.絞り込み.setVisible(シート)
        for 部品 in self.シート操作:
            部品.setVisible(シート)
        self.表示区切り.setVisible(not シート and not self.差分.編集時更新)
        self.差分.コード操作を表示(not シート)
        if not self.差分.編集時更新:
            self.差分.別窓ボタン.show()
        self.差分.操作バー.show()

    def 次のファイルを選ぶ(self):
        rows = self.表示ファイル
        current = self.表示パス
        if len(rows) < 2 or current not in rows:
            return False
        self.差分一覧.選ぶ(rows[(rows.index(current) + 1) % len(rows)])
        return True

    def 印を切替(self, 非表示):
        self.シート差分.モデル.印を隠す = 非表示
        self.シート差分.一覧.viewport().update()
        for コード in (self.差分.コード, *self.差分.左右コード):
            コード.印を隠す = 非表示
            コード.番号欄.update()
        self.一覧を表示()

    def 全固定(self, 固定):
        for コード in (self.差分.コード, *self.差分.左右コード):
            コード.全固定 = 固定
            コード.固定.clear()
            コード.表示位置を更新()

    def コメント欄を切り離す(self):
        if self.コメント別窓.isVisible():
            self.コメント別窓.close()
            return
        self.コメント動作.stop()
        self.コメント欄の幅 = max(200, self.差分領域.sizes()[2])
        self.コメント別窓.layout().addWidget(self.コメント欄)
        self.切離し.表示を設定("window-maximize", "コメント一覧を本体に戻す")
        self.コメント別窓.show()
        self.コメント欄.show()

    def コメント欄を戻す(self, *_):
        self.差分領域.addWidget(self.コメント欄)
        self.差分領域.setCollapsible(2, True)
        self.切離し.表示を設定("window-restore", "コメント一覧を別ウィンドウで表示")
        self.コメント欄.setVisible(self.コメント欄を開く)
        if self.コメント欄を開く:
            self.コメント欄を広げる(self.コメント欄の幅)

    def コメント欄を切替(self):
        if self.コメント別窓.isVisible():
            self.コメント欄を開く = False
            self.コメント別窓.close()
            return
        開く = not self.コメント欄を開く
        self.コメント欄を開く = 開く
        現在幅 = self.差分領域.sizes()[2]
        if not 開く and 現在幅 >= 160:
            self.コメント欄の幅 = 現在幅
        self.コメント動作.stop()
        self.コメント欄.show()
        self.コメント動作.setStartValue(現在幅)
        self.コメント動作.setEndValue(self.コメント欄の幅 if 開く else 0)
        動きを開始(self.コメント動作)

    def コメント欄を広げる(self, 幅):
        # ファイル一覧の幅を維持し、コード欄とコメント欄の境界だけを動かす。
        左, 中央, 右 = self.差分領域.sizes()
        self.差分領域.setSizes([左, max(1, 中央 + 右 - 幅), 幅])

    def コメント動作の完了(self):
        if not self.コメント欄を開く:
            self.コメント欄.hide()

    def コメント一覧を更新(self):
        from ..comparison_store import 日本日時を表示
        from .line_comment import コメント一覧行

        位置一覧 = sorted(
            (位置 for パス in self.比較ファイル for 位置 in self.ファイルのコメント(パス)),
            key=lambda 位置: (位置.path, 位置.line, 位置.start_column or 0, 位置.side),
        )
        self.コメント一覧ボタン.setVisible(bool(位置一覧))
        self.コメント設定ボタン.setVisible(bool(位置一覧))
        if not 位置一覧 and self.コメント欄を開く:
            self.コメント欄を切替()
        欄 = self.コメント一覧
        while 欄.count() > 1:
            部品 = 欄.takeAt(0).widget()
            部品.hide()
            部品.deleteLater()
        for 位置 in 位置一覧:
            コメント = self.記録.コメント[位置]
            日時 = 日本日時を表示(コメント.created_at)
            本文 = " ".join(コメント.text.split())
            欄.insertWidget(欄.count() - 1, コメント一覧行(
                本文, Path(位置.path).name + ("（ファイル全体）" if 位置.side == "file" else ""), コメント.user_id, 日時,
                lambda _, 位置=位置: self.コメントへ移動(位置),
                lambda 削除, 位置=位置: self.コメントを管理(位置, 削除)
            ))
        if not 位置一覧:
            欄.insertWidget(0, ラベル("コメントはありません。", "muted"))

    def コメントへ移動(self, 位置):
        パス = Path(位置.path)
        if パス not in self.表示ファイル and パス in self.比較ファイル:
            self.検索表示パス = パス
            self.一覧を表示()
        if パス in self.表示ファイル:
            self.差分一覧.選ぶ(パス)
            if 位置.side == "file":
                self.ファイル吹き出し.名前に表示()
                return
            self.差分ページ.setCurrentIndex(0)
            if self.差分.差分のみ.isChecked() and not any(
                位置 in 欄.範囲 and 欄.document().findBlockByNumber(欄.範囲[位置][0][0]).isVisible()
                for 欄 in self.差分.表示中のコード()
            ):
                self.差分.差分のみ.setChecked(False)
            for コード in self.差分.表示中のコード():
                if 範囲 := コード.範囲.get(位置):
                    コード.行へ移動(範囲[0][0])
                    コード.一時プレビュー(位置)
                    break

    def eventFilter(self, 対象, イベント):
        if イベント.type() == QEvent.Type.MouseButtonPress:
            self.ファイル吹き出し.hide()
            for コード in self.差分.表示中のコード():
                コード.一時プレビュー(None)
        return super().eventFilter(対象, イベント)

    def 検索を開く(self):
        if not self.比較ファイル:
            return
        self.検索窓.show()
        self.検索窓.raise_()
        self.検索窓.activateWindow()
        self.検索窓.語句.setFocus()
        self.検索窓.語句.selectAll()

    def 差分を検索(self, 条件, 位置):
        from .find_dialog import 一致範囲

        if 位置 < 0:
            self.検索結果 = []
            self.検索強調 = {}
            self.差分.検索結果を表示({})
            return 0
        if 条件 is not None:
            パターン, 全件, 対象 = 条件
            self.検索結果.clear()
            self.検索強調.clear()
            パス一覧 = (パス for パス in self.比較ファイル
                      if self.元ファイル[パス][0] in self.ファイル絞り込み.選択) if 全件 else (self.表示パス,)
            for パス in パス一覧:
                if パス not in self.比較ファイル:
                    continue
                行一覧 = (self.差分.元の行 if パス == self.表示パス
                        else self.比較ファイル[パス].行を列挙())
                範囲 = defaultdict(list)
                for 行, 左, 右 in 一致範囲(行一覧, パターン, 対象):
                    self.検索結果.append((パス, 行, 左))
                    範囲[行].append((左, 右))
                self.検索強調[パス] = 範囲
        if not self.検索結果:
            return 0
        パス, 行, 左 = self.検索結果[位置]
        if パス not in self.表示ファイル:
            self.検索表示パス = パス
            self.一覧を表示()
        self.差分一覧.選ぶ(パス)
        self.差分ページ.setCurrentIndex(0)
        self.差分.検索結果を表示(self.検索強調[パス])
        self.差分.検索位置へ移動(行, 左)
        return len(self.検索結果)

    def 行コメントを開く(self, 側, 番号, 開始列=None, 終了行=None, 終了列=None):
        from ..comparison_store import 行参照

        if self.アプリ.処理中 or self.表示パス is None:
            return
        記録, パス = self.記録, self.表示パス
        位置 = 行参照(*self.比較組, パス.as_posix(), 側, 番号, 開始列, 終了行, 終了列)
        if 側 in ("old", "new") and 位置 not in 記録.コメント and 開始列 == 0 and 終了行 == 番号:
            旧位置 = 行参照(*self.比較組, パス.as_posix(), 側, 番号)
            if 旧位置 in 記録.コメント:
                列 = 1 if 側 == "old" else 2
                行 = next(行 for 行 in self.差分.元の行 if 行[列] == 番号)
                if 終了列 == len(行[3]):
                    位置 = 旧位置
        self.コメントを管理(位置)

    def コメントを管理(self, 位置, 削除=False):
        from ..comparison_store import コメントを更新
        from .line_comment import コメント画面, 削除確認

        if self.アプリ.処理中 or self.記録 is None:
            return
        記録, パス = self.記録, Path(位置.path)
        既存 = 記録.コメント.get(位置)

        def 確定(コメント):
            try:
                コメントを更新(記録, 位置, コメント, 既存)
            finally:
                一覧 = self.ファイルのコメント(パス)
                owner = getattr(self, "元画面", self)
                for view in (owner, *owner.個別窓.values()):
                    if view.比較組 != self.比較組:
                        continue
                    if view.表示パス == パス:
                        view.差分.コメントを表示(一覧)
                        view.差分.集計を設定(view.比較ファイル[パス], view.差分.元の行, 一覧)
                        if not view.差分形式.isHidden():
                            view.シート差分.コメント更新(一覧)
                    if パス in view.比較ファイル:
                        view.一覧を表示()
            self.アプリ.状態を表示("コメントを削除しました。" if コメント is None else "コメントを更新しました。", 通知=True)

        親 = self.差分.別窓 if self.差分.別窓.isVisible() else self
        if self.コメント別窓.isVisible():
            親 = self.コメント別窓
        if 削除:
            if 既存 and 削除確認(親):
                try:
                    確定(None)
                except (OSError, ValueError) as error:
                    self.アプリ.実行ログ.例外("比較", error)
                    QMessageBox.warning(親, "削除できませんでした", str(error))
        else:
            コメント画面(親, 位置, 既存, 確定).exec()

    def HTMLを出力(self, folder=None):
        self.export(True, folder)

    def export(self, html, folder):
        from ..comparison_export import export_folder, export_html
        from ..paths import HTML出力名, 結果フォルダ名

        app = self.アプリ
        if app.処理中 or self.記録 is None:
            return
        settings = app.設定
        record = self.記録
        pair, show_all, selected = self.比較組, self.全件.isChecked(), self.表示パス
        source = record.結果[pair[0] if html else 0].パス
        name = (HTML出力名(source.name, settings.比較HTML名) if html else
                結果フォルダ名(source.name, settings.比較フォルダ名))
        initial = settings.保存先 or str(self.ルート or "")
        if not initial and record.旧版差分 is None:
            initial = str(source.parent)

        languages = {path: value for (key, path), value in self.差分.言語.選択済み.items()
                     if key == (record.識別子, pair)} if html else {}
        visible = {path: self.比較ファイル[path] for path in self.表示ファイル} if html else {}

        def write(root, modules, logs, *, filtered=False):
            if html:
                return export_html(root, settings, record, pair, show_all, selected, visible if filtered else None, languages=languages)
            return export_folder(root, settings, record, modules, logs)

        run_export(app, html, folder, initial, name, any(item.保存用抽出 for item in record.結果), write,
                   visible_count=len(visible) if html else None,
                   filter_active=html and any(key not in self.ファイル絞り込み.選択
                                              for key, _, _ in self.元ファイル.values()))


class 個別差分(一括画面):
    """個別窓は表示状態を独立させ、差分とコメントの記録を本体と共有する。"""

    def __init__(self, owner, path):
        QWidget.__init__(self, owner.window(), Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.元画面 = owner
        self.アプリ = owner.アプリ
        self.記録, self.結果 = owner.記録, owner.結果
        self.比較組 = owner.比較組
        self.比較ファイル = {path: owner.比較ファイル[path]}
        self.表示パス = None
        self.クリアボタン = ボタン("閉じる", self.close)
        layout = QVBoxLayout(self)
        layout.setSpacing(4)
        self.比較画面を作成(layout, 一時=True)
        self.表示設定 = owner.表示設定
        self.元ファイル = {path: owner.元ファイル[path]}
        self.ファイル絞り込み.対象を設定(self.元ファイル)
        self.全件.setChecked(True)
        self.差分一覧.hide()
        self.HTMLボタン.hide()
        self.差分.別窓ボタン.clicked.disconnect()
        self.差分.別窓ボタン.clicked.connect(self.close)
        self.差分.別窓ボタン.表示を設定("window-maximize", "別ウィンドウを閉じる")
        self.setWindowTitle(f"{path.name} — VBA2SRC")
        self.resize(1060, 680)
        self.一覧を表示()
        if owner.差分.コード領域.currentIndex():
            self.差分.表示を切り替える()
        if not self.差分形式.isHidden():
            self.差分ページ.setCurrentIndex(owner.差分ページ.currentIndex())

    def closeEvent(self, event):
        self.元画面.個別窓.pop((self.比較組, self.表示パス), None)
        self.コメント別窓.close()
        self.検索窓.close()
        super().closeEvent(event)
