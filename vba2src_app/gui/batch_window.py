"""比較と検索の入力を組み立て、共通処理の結果を画面に結びつける。"""

from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QSignalBlocker, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QHeaderView,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from ..console import 表示値
from ..formats import 対応拡張子, 比較モード一覧
from ..paths import 日本時間
from ..worksheet_compare import シート差分の種類
from .animated_widgets import タブウィジェット, チェックボックス
from .code_language import コードの言語
from .comparison_filter import ファイル絞り込み, ファイル順, 並び順一覧, 元ファイルの一覧
from .comparison_list import 差分状態役割, 比較パスの描画
from .git_controls import 絞り込みアイコン
from .icon_button import アイコンのヒント, 丸アイコンボタン
from .motion import 動きを開始
from .widgets import (
    比較HTML保存先を選ぶ,
    コメント印,
    スクロール欄,
    パスを開く,
    パス一覧入力,
    パス入力値,
    パス欄,
    パネル,
    ヘルプボタン,
    ボタン,
    ラベル,
    全形式,
    出力オプションを配置,
    対応形式,
    横並び,
    表,
    表を更新,
    読み取り欄,
    読み込み欄,
)


class 一括画面(QWidget):
    def __init__(自身, アプリ, 検索):
        super().__init__()
        自身.アプリ, 自身.検索 = アプリ, 検索
        自身.ルート, 自身.記録 = None, None
        自身.結果, 自身.一致 = [], []
        自身.比較ファイル = {}
        自身.表示パス = None
        画面, 配置 = パネル(余白=22)
        外枠 = QVBoxLayout(自身)
        外枠.setContentsMargins(0, 0, 0, 0)
        外枠.addWidget(画面)
        if 検索:
            横並び(配置, ラベル("検索", "heading"), ラベル("BETA", "beta"), None)
        else:
            配置.addWidget(ラベル("比較", "heading"))
        自身.タブ = タブウィジェット()
        配置.addWidget(自身.タブ, 1)
        自身.タブ.addTab(スクロール欄(自身.条件画面()), "条件" if 自身.検索 else "比較設定")
        自身.結果プレースホルダー = QWidget()
        自身.タブ.addTab(自身.結果プレースホルダー, "結果")
        自身.差分 = None
        自身.タブ.setTabEnabled(1, False)
        if not 検索:
            自身.読込パス = 読み込み欄(
                自身.タブ, "比較結果フォルダ", 自身.比較結果を開く,
                初期値=アプリ.設定.保存先,
                案内="保存済みの比較結果フォルダを指定してください。旧版の出力にも対応しています。",
            )

    def 条件画面(自身):
        画面, 配置 = パネル(余白=18)
        入力カード, 内容 = パネル(余白=16, 種類="card")
        配置.addWidget(入力カード)
        if 自身.検索:
            自身.入力方式 = QComboBox()
            自身.入力方式.addItems(("フォルダ指定", "フルパス指定"))
            横並び(内容, ラベル("入力方式", "section"), 自身.入力方式, None)
        else:
            自身.比較モード = QComboBox()
            自身.比較モード.addItems(比較モード一覧)
            自身.ファイル出力 = チェックボックス("ファイル出力", 青=True)
            モードヘルプ = ヘルプボタン("比較モード",
                "自動\nすべてのファイルを対象にし、OfficeファイルはVBAや設定を抽出して比較します。\n\n"
                "Officeファイル\n対応するOfficeファイルのVBAや設定を抽出して比較します。ほかの拡張子は対象外です。\n\n"
                "通常ファイル\nすべてのファイルを対象にし、Officeファイルはバイナリとして比較します。")
            横並び(内容, ラベル("比較モード", "section"), 自身.比較モード, モードヘルプ, 自身.ファイル出力, None)

        パス枠, パス配置 = パネル(余白=0)
        自身.ファイル一覧 = パス一覧入力()
        自身.ファイル一覧.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        自身.ファイル一覧.setMaximumHeight(115)
        自身.ファイル一覧.setPlaceholderText("フルパスを1行に1件入力、またはドロップ")
        自身.ファイル一覧.ドロップ.connect(自身.ファイルをドロップ)
        操作 = 横並び(パス配置, ラベル("対象ファイル" if 自身.検索 else "対象ファイル・フォルダ", "section"),
                     None, ボタン("ファイルを追加…", 自身.ファイルを選ぶ))
        if not 自身.検索:
            操作.addWidget(ボタン("フォルダを追加…", 自身.フォルダを追加))
        操作.addWidget(ボタン("クリア", 自身.ファイル一覧.clear))
        パス配置.addWidget(自身.ファイル一覧)
        内容.addWidget(パス枠)

        if 自身.検索:
            フォルダ枠, フォルダ配置 = パネル(余白=0)
            自身.入力フォルダ = パス欄(フォルダ配置, "検索フォルダ")
            自身.再帰 = チェックボックス("サブフォルダを含める")
            フォルダ配置.addWidget(自身.再帰)
            自身.除外 = []
            除外行 = 横並び(フォルダ配置)
            for 名前 in ("除外フォルダ名", "除外ファイル名"):
                枠, 欄 = パネル(余白=0)
                欄.addWidget(ラベル(名前))
                入力 = QPlainTextEdit()
                入力.setPlaceholderText("1行に1件")
                入力.setMaximumHeight(65)
                欄.addWidget(入力)
                除外行.addWidget(枠, 1)
                自身.除外.append(入力)
            内容.addWidget(フォルダ枠)
            パス枠.hide()

            def 入力切替(番号):
                フォルダ枠.setVisible(番号 == 0)
                パス枠.setVisible(番号 == 1)

            自身.入力方式.currentIndexChanged.connect(入力切替)
            自身.キーワード = QLineEdit()
            自身.キーワード.setPlaceholderText("大文字・小文字を区別しない部分一致")
            自身.種類 = QComboBox()
            自身.種類.addItems((
                "すべて", "VBAコード", "名前定義一覧", "参照設定", "条件付きコンパイル引数",
                "フォーム情報", "保護情報", "入力情報", "プロジェクト情報", "モジュール一覧", "SHA256", "実行ログ",
            ))
            横並び(内容, ラベル("キーワード"), 自身.キーワード, 自身.種類)
            自身.キーワード.returnPressed.connect(自身.開始)

        出力枠, 出力配置 = パネル(余白=16, 種類="card")
        配置.addWidget(出力枠)
        自身.出力先 = パス欄(出力配置, "出力先フォルダ", 自身.アプリ.設定.保存先)
        if not 自身.検索:
            出力配置.addWidget(ラベル("出力フォルダ名", "section"))
            自身.出力名 = QLineEdit()
            自身.出力名.setAccessibleName("出力フォルダ名")
            自身.出力名.setPlaceholderText("比較結果フォルダ名（空欄で日時を使用）")
            出力配置.addWidget(自身.出力名)
        オプション, オプション配置 = パネル(余白=0)
        出力配置.addWidget(オプション)
        自身.まとめ = チェックボックス("モジュール別テキストファイル生成")
        自身.ログ = チェックボックス("詳細ログを保存する")
        if 自身.検索:
            横並び(オプション配置, 自身.まとめ, 自身.ログ, None)
        else:
            出力オプションを配置(オプション配置, 自身.まとめ, 自身.ログ)
            出力枠.hide()
            自身.ファイル出力.toggled.connect(出力枠.setVisible)
            自身.比較モード.currentTextChanged.connect(lambda モード: オプション.setVisible(モード != "通常ファイル"))
        横並び(配置, None, ボタン("検索を実行" if 自身.検索 else "比較を実行", 自身.開始, 強調=True))
        配置.addStretch()
        return 画面

    def ファイルを選ぶ(自身):
        形式 = 対応形式 if 自身.検索 or 自身.比較モード.currentText() == "Officeファイル" else f"{全形式};;{対応形式}"
        選択, _ = QFileDialog.getOpenFileNames(自身, "対象ファイルを追加", "", 形式)
        if 選択:
            自身.ファイル一覧.追加(選択)

    def フォルダを追加(自身):
        選択 = QFileDialog.getExistingDirectory(自身, "比較対象のフォルダを選択")
        if 選択:
            自身.ファイル一覧.追加((選択,))

    def ファイルをドロップ(自身, 一覧):
        if all(
            (not 自身.検索 and パス.is_dir())
            or (パス.is_file() and (not 自身.検索 or パス.suffix.lower() in 対応拡張子))
            for パス in map(Path, 一覧)
        ):
            自身.ファイル一覧.追加(一覧)
        else:
            種類 = "対応するOfficeファイル" if 自身.検索 else "ファイルまたはフォルダ"
            自身.アプリ.状態を表示(f"{種類}をドロップしてください。")

    def 比較結果を開く(自身, パス):
        if パス:
            def 読む():
                from ..comparison_store import 比較記録を読む

                return 比較記録を読む(パス)

            自身.アプリ.処理を開始("比較結果を読み込んでいます…", 読む, 自身.完了)
        else:
            自身.アプリ.状態を表示("比較結果フォルダを指定してください。")

    def 開始(自身):
        保存 = 自身.検索 or 自身.ファイル出力.isChecked()
        出力先 = パス入力値(自身.出力先)
        if 保存 and not 出力先:
            自身.アプリ.状態を表示("出力先フォルダを指定してください。")
            return
        # ファイル探索、抽出、比較は既存の処理に渡す。入力値はGUIスレッドで確定する。
        本文 = 自身.ファイル一覧.toPlainText()
        まとめ, ログ = 自身.まとめ.isChecked(), 自身.ログ.isChecked()
        進捗 = 自身.アプリ.進捗を通知
        if 自身.検索:
            キーワード = 自身.キーワード.text()
            if not キーワード.strip():
                自身.アプリ.状態を表示("検索キーワードを入力してください。")
                return
            フォルダ方式 = 自身.入力方式.currentIndex() == 0
            入力フォルダ = パス入力値(自身.入力フォルダ)
            再帰 = 自身.再帰.isChecked()
            除外 = [欄.toPlainText().splitlines() for 欄 in 自身.除外]
            種類 = 自身.種類.currentText()

            def 処理():
                from ..batch import (
                    パス一覧を読む,
                    フォルダを検索,
                    一括抽出,
                    一致箇所を検索,
                    作業フォルダを作成,
                )

                if フォルダ方式 and not 入力フォルダ:
                    raise ValueError("検索フォルダを指定してください。")
                一覧 = list(フォルダを検索(Path(入力フォルダ), 再帰, *除外)) if フォルダ方式 else パス一覧を読む(本文)
                if not 一覧:
                    raise ValueError("検索対象のファイルがありません。")
                フォルダ = 作業フォルダを作成(Path(出力先).resolve(), "", "検索作業")
                結果 = 一括抽出(一覧, フォルダ, 進捗, まとめ=まとめ, 詳細ログ=ログ)
                return フォルダ, 結果, 一致箇所を検索(結果, キーワード, 種類, 進捗)
        else:
            シートを含む = 自身.アプリ.設定.シートを含む
            VBA保存差分を無視 = 自身.アプリ.設定.VBA保存差分を無視
            モード, 名前 = 自身.比較モード.currentText(), 自身.出力名.text().strip()

            def 処理():
                from ..file_compare import 比較を実行

                return 比較を実行(
                    本文, モード, Path(出力先).resolve() if 保存 else None, 名前, 進捗,
                    まとめ=まとめ and 保存, 詳細ログ=ログ and 保存, シートを含む=シートを含む,
                    VBA保存差分を無視=VBA保存差分を無視,
                )
        自身.アプリ.処理を開始("対象ファイルを確認しています…", 処理, 自身.完了)

    def 結果画面(自身):
        画面, 配置 = パネル()
        自身.案内 = ラベル("", "muted")
        自身.フォルダボタン = ボタン("出力フォルダを開く", lambda: 自身.アプリ.フォルダを表示(自身.ルート))
        操作 = 横並び(配置, 自身.案内, None, 自身.フォルダボタン)
        if not 自身.検索:
            自身.クリアボタン = ボタン("クリア", 自身.比較結果をクリア)
            操作.addWidget(自身.クリアボタン)
        自身.結果タブ = タブウィジェット()
        配置.addWidget(自身.結果タブ, 1)
        内容, 欄 = パネル()
        自身.結果タブ.addTab(内容, "一致箇所" if 自身.検索 else "差分")
        自身.処理一覧 = 表(("ファイル", "状態", "理由"))
        自身.処理一覧.setColumnWidth(0, 275)
        自身.結果タブ.addTab(自身.処理一覧, "ファイル別の処理結果")
        if 自身.検索:
            自身.一致表 = 表(("ファイル", "種類", "場所", "抜粋"))
            自身.一致表.currentCellChanged.connect(自身.一致詳細を表示)
            自身.詳細 = 読み取り欄(自身.アプリ.設定)
            自身.詳細言語 = コードの言語(自身.詳細)
            自身.詳細見出し = ラベル("", "muted")
            自身.詳細見出し.setTextFormat(Qt.TextFormat.PlainText)
            自身.詳細見出し.setWordWrap(True)
            自身.詳細見出し.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            詳細, 詳細配置 = パネル(余白=0)
            詳細配置.addWidget(自身.詳細見出し)
            詳細配置.addWidget(自身.詳細, 1)
            詳細配置.addWidget(自身.詳細言語, 0, Qt.AlignmentFlag.AlignRight)
            分割 = QSplitter()
            分割.setOrientation(Qt.Orientation.Vertical)
            分割.addWidget(自身.一致表)
            分割.addWidget(詳細)
            分割.setStretchFactor(0, 2)
            欄.addWidget(分割)
        else:
            自身.比較画面を作成(欄)
        return 画面

    def 比較画面を作成(自身, 配置):
        from .diff_view import 差分ビュー
        from .find_dialog import 比較検索
        from .worksheet_view import シート差分表

        自身.比較欄 = [QComboBox(), QComboBox()]
        自身.最終更新日 = []
        選択行 = 横並び(配置)
        for 名前, 選択 in zip(("基準", "比較対象"), 自身.比較欄, strict=True):
            選択.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            選択.setMinimumContentsLength(8)
            選択パネル, 選択配置 = パネル(余白=0)
            選択配置.setSpacing(3)
            横並び(選択配置, ラベル(名前), 選択).setStretch(1, 1)
            日付欄 = ラベル("最終更新日：—", "hint")
            選択配置.addWidget(日付欄)
            自身.最終更新日.append(日付欄)
            選択行.addWidget(選択パネル, 1)
            選択.currentIndexChanged.connect(自身.比較を表示)

        自身.入替ボタン = 丸アイコンボタン("right-left", "基準と比較対象を入れ替える", 自身.比較対象を入れ替える)
        自身.入替ボタン.setEnabled(False)
        選択行.insertWidget(1, 自身.入替ボタン, alignment=Qt.AlignmentFlag.AlignTop)

        自身.全件 = チェックボックス("すべてのファイルを表示")
        自身.全件.toggled.connect(自身.一覧を表示)
        コメント設定 = 自身.コメント設定ボタン = ボタン("コメント設定", lambda: None)
        メニュー = QMenu(コメント設定)
        メニュー.addAction(コメント印(), "全てのコメントを表示", lambda: 自身.全固定(True))
        メニュー.addAction("全てのコメントを非表示", lambda: 自身.全固定(False))
        非表示 = メニュー.addAction("コメントアイコンを非表示")
        非表示.setCheckable(True)
        非表示.toggled.connect(自身.印を切替)
        コメント設定.setMenu(メニュー)
        自身.HTMLボタン = ボタン("HTML出力", 自身.HTMLを出力, 強調=True)
        自身.コメント一覧ボタン = ボタン("コメント一覧", 自身.コメント欄を切替)
        自身.コメント一覧ボタン.hide()
        コメント設定.hide()
        自身.検索ボタン = 丸アイコンボタン("magnifying-glass", "比較内を検索 (Ctrl+F)", 自身.検索を開く, 白背景=True)
        横並び(配置, 自身.全件, None, 自身.検索ボタン, 自身.コメント一覧ボタン, コメント設定, 自身.HTMLボタン)
        自身.元ファイル = {}
        自身.並び順 = QComboBox()
        自身.並び順.setAccessibleName("ファイルの並び順")
        自身.並び順.setToolTip("元ファイルの並び順を変更します")
        for 番号, 名前 in enumerate(並び順一覧):
            上下 = QStyle.StandardPixmap.SP_ArrowUp if 番号 in (0, 3, 5) else QStyle.StandardPixmap.SP_ArrowDown
            自身.並び順.addItem(自身.style().standardIcon(上下), 名前)
        自身.並び順.currentIndexChanged.connect(自身.一覧を表示)
        絞り込みボタン = 自身.絞り込みボタン = ボタン("絞り込み", lambda: 自身.ファイル絞り込み.開閉())
        絞り込みボタン.setObjectName("gitCompact")
        絞り込みボタン.setCheckable(True)
        絞り込みボタン.setIconSize(QSize(12, 12))
        絞り込みボタン.setIcon(絞り込みアイコン(自身.アプリ.設定.外観 == "dark"))
        絞り込みボタン.setToolTip("種類や元ファイル名で絞り込みます")
        自身.ファイル絞り込み = ファイル絞り込み(絞り込みボタン)
        自身.ファイル絞り込み.変更.connect(自身.ファイル条件を変更)
        横並び(配置, 自身.並び順, 絞り込みボタン, None)
        自身.差分領域 = QSplitter()
        自身.差分領域.setChildrenCollapsible(False)
        配置.addWidget(自身.差分領域, 1)
        自身.差分一覧 = 表(("ファイル",))
        自身.差分一覧.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        自身.差分一覧.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        見出し = 自身.差分一覧.horizontalHeader()
        見出し.setStretchLastSection(False)
        見出し.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        自身.差分一覧.setItemDelegate(比較パスの描画(自身.差分一覧))
        自身.差分一覧.setMinimumWidth(120)
        自身.差分一覧.currentCellChanged.connect(自身.差分を表示)
        自身.差分領域.addWidget(自身.差分一覧)
        自身.差分 = 差分ビュー(自身.アプリ.設定, 自身.行コメントを開く, 絞り込み=True)
        自身.差分.巡回を設定(lambda: 自身.表示パス, 自身.次のファイルを選ぶ)
        自身.検索表示パス = None
        自身.検索結果 = []
        自身.検索強調 = {}
        自身.検索窓 = 比較検索(自身, 自身.差分を検索)
        ショートカット = QShortcut(QKeySequence.StandardKey.Find, 自身.結果タブ.widget(0))
        ショートカット.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        ショートカット.activated.connect(自身.検索を開く)
        QApplication.instance().installEventFilter(自身)
        自身.差分ページ = QStackedWidget()
        テキスト画面, テキスト配置 = パネル(余白=0)
        自身.シート差分に戻る = ボタン("シート差分の表へ", lambda: 自身.差分ページ.setCurrentIndex(1))
        横並び(テキスト配置, 自身.シート差分に戻る, None)
        自身.シート差分に戻る.hide()
        テキスト配置.addWidget(自身.差分, 1)
        自身.差分ページ.addWidget(テキスト画面)
        自身.シート差分 = シート差分表(自身.アプリ.設定, lambda: 自身.差分ページ.setCurrentIndex(0))
        自身.差分.差分のみ.toggled.connect(自身.シート差分.差分のみ.setChecked)
        自身.シート差分.差分のみ.toggled.connect(自身.差分.差分のみ.setChecked)
        自身.差分ページ.addWidget(自身.シート差分)
        自身.差分領域.addWidget(自身.差分ページ)
        自身.コメント欄, 内容 = パネル(余白=6, 種類="card")
        自身.コメント欄.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        横並び(内容, ラベル("コメント一覧", "section"), None, ボタン("閉じる", 自身.コメント欄を切替))
        一覧, 自身.コメント一覧 = パネル(余白=0)
        自身.コメント一覧.setSpacing(0)
        自身.コメント一覧.addStretch()
        内容.addWidget(スクロール欄(一覧), 1)
        自身.差分領域.addWidget(自身.コメント欄)
        自身.差分領域.setCollapsible(2, True)
        自身.コメント欄.hide()
        自身.コメント欄を開く = False
        自身.コメント欄の幅 = 285
        自身.コメント動作 = QVariantAnimation(自身)
        自身.コメント動作.setDuration(210)
        自身.コメント動作.setEasingCurve(QEasingCurve.Type.OutCubic)
        自身.コメント動作.valueChanged.connect(自身.コメント欄を広げる)
        自身.コメント動作.finished.connect(自身.コメント動作の完了)
        自身.差分領域.setStretchFactor(1, 1)
        自身.差分領域.setSizes((174, 700, 260))
        案内 = ラベル("行番号をクリック、または文字を選択して右クリックするとコメントを付けられます。", "muted")
        案内.setWordWrap(True)
        配置.addWidget(案内)

    def 完了(自身, 応答):
        if 自身.結果プレースホルダー is not None:
            # 結果が利用できる時点まで、一覧・差分エディター・検索窓の生成を遅らせる。
            自身.タブ.removeTab(1)
            自身.結果プレースホルダー.deleteLater()
            自身.結果プレースホルダー = None
            自身.タブ.insertTab(1, 自身.結果画面(), "結果")

        if 自身.検索:
            自身.ルート, 自身.結果, 自身.一致 = 応答
        else:
            if 自身.記録 is None or 自身.記録.識別子 != 応答.識別子:
                for コード in (自身.差分.コード, *自身.差分.左右コード):
                    コード.プレビューを片付ける()
                    コード.固定.clear()
            自身.記録 = 応答
            自身.ルート, 自身.結果 = 応答.フォルダ, 応答.結果
            if 自身.ルート is not None:
                自身.読込パス.setText(str(自身.ルート))
        自身.フォルダボタン.setVisible(自身.ルート is not None)
        表を更新(自身.処理一覧, (
            (パス, 状態, 診断) for 項目 in 自身.結果
            for パス, 状態, 診断 in 項目.処理明細 or ((項目.パス, 項目.状態, 項目.診断),)
        ))
        自身.タブ.setTabEnabled(1, True)
        自身.タブ.setCurrentIndex(1)
        自身.結果タブ.setCurrentIndex(0)
        if 自身.検索:
            自身.案内.setText(f"{len(自身.一致)} 件一致")
            with QSignalBlocker(自身.一致表):
                表を更新(自身.一致表, (
                    (Path(パス).name, 種類, 場所, 表示値(値[:240])) for パス, 種類, 場所, 値 in 自身.一致
                ))
            自身.詳細.clear()
        else:
            自身.クリアボタン.setEnabled(True)
            件数 = Counter(項目.パス.name for 項目 in 自身.結果)
            選択肢 = [
                f"{番号}. {項目.パス if 件数[項目.パス.name] > 1 else 項目.パス.name}"
                for 番号, 項目 in enumerate(自身.結果, 1)
            ]
            旧版 = 自身.記録.旧版差分 is not None
            for 番号, 欄 in enumerate(自身.比較欄):
                with QSignalBlocker(欄):
                    欄.clear()
                    候補 = (選択肢[:1], 選択肢[1:])[番号] if 旧版 else 選択肢
                    欄.addItems(候補)
                    欄.setCurrentIndex(min(0 if 旧版 else 番号, len(候補) - 1))
                    欄.setEnabled(bool(候補) and (not 旧版 or 番号 == 1))
            自身.比較を表示()
        失敗 = sum(項目.状態 != "成功" for 項目 in 自身.結果)
        自身.アプリ.状態を表示(f"処理完了  {len(自身.結果)} 件  ・  確認が必要な対象 {失敗} 件",
                       水準="WARNING" if 失敗 else "INFO")

    def 比較結果をクリア(自身):
        if 自身.アプリ.処理中:
            return
        自身.記録 = 自身.ルート = None
        自身.結果 = []
        自身.検索結果 = []
        自身.検索強調 = {}
        自身.検索窓.close()
        自身.差分.別窓.close()
        自身.差分.コード.固定.clear()
        with QSignalBlocker(自身.全件):
            自身.全件.setChecked(False)
        自身.差分.差分のみ.setChecked(False)
        for 欄 in 自身.比較欄:
            with QSignalBlocker(欄):
                欄.clear()
                欄.setEnabled(False)
        表を更新(自身.処理一覧, ())
        自身.フォルダボタン.hide()
        自身.クリアボタン.setEnabled(False)
        自身.結果タブ.setCurrentIndex(0)
        自身.比較を表示()
        自身.アプリ.状態を表示("比較結果をクリアしました。")

    def 一致詳細を表示(自身, 行, *_):
        if 行 < 0:
            自身.詳細見出し.clear()
            自身.詳細言語.対象を設定(None)
            自身.詳細.clear()
            return
        ファイル, 種類, 場所, 抜粋 = 自身.一致[行]
        パス = 場所.partition(" / ")[0]
        自身.詳細見出し.setText(f"{ファイル}\n{種類}  ·  {場所}")
        自身.詳細言語.対象を設定(パス, 抜粋, 識別子=ファイル, 既定="VBA" if 種類 == "VBAコード" else None)
        自身.詳細.setPlainText(抜粋)

    def 比較対象を入れ替える(自身):
        if not 自身.入替ボタン.isEnabled():
            return
        基準, 対象 = 自身.比較欄
        旧基準, 旧対象 = 基準.currentIndex(), 対象.currentIndex()
        # 中間の比較組を表示しないよう、両方の選択を更新してから再比較する。
        with QSignalBlocker(基準), QSignalBlocker(対象):
            基準.setCurrentIndex(旧対象)
            対象.setCurrentIndex(旧基準)
        自身.比較を表示()

    def 比較を表示(自身, *_):
        from ..diff_rows import 差分一覧を取得

        自身.検索窓.条件変更()
        自身.検索表示パス = None
        基準, 対象 = (欄.currentIndex() for 欄 in 自身.比較欄)
        旧版 = 自身.記録 is not None and 自身.記録.旧版差分 is not None
        for 欄, 番号 in zip(自身.最終更新日, (基準, 対象 + int(旧版) if 対象 >= 0 else -1), strict=True):
            値 = 自身.結果[番号].更新日時 if 0 <= 番号 < len(自身.結果) else None
            日時 = datetime.fromisoformat(値).astimezone(日本時間).strftime("%Y/%m/%d %H:%M") if 値 else "—"
            欄.setText(f"最終更新日：{日時}")
        自身.比較ファイル = {}
        自身.元ファイル = {}
        自身.表示パス = None
        自身.HTMLボタン.setEnabled(基準 >= 0 and 対象 >= 0)
        自身.入替ボタン.setEnabled(基準 >= 0 and 対象 >= 0 and 基準 != 対象
                              and 自身.記録 is not None and 自身.記録.旧版差分 is None)
        アイコンのヒント(
            自身.入替ボタン, "基準と比較対象を入れ替える",
            "旧版の保存済み差分では入れ替えられません。"
            if 自身.記録 is not None and 自身.記録.旧版差分 is not None else "変更前と変更後の向きを反転します。",
        )
        if 基準 < 0 or 対象 < 0:
            自身.案内.setText("比較対象がありません。")
        else:
            自身.比較組 = 基準, 対象 + int(旧版)
            if any(自身.結果[番号].状態 == "失敗" for 番号 in 自身.比較組):
                自身.案内.setText("比較できません。「ファイル別の処理結果」を確認してください。")
            else:
                自身.比較ファイル = 差分一覧を取得(自身.記録, *自身.比較組)
                左, 右 = (自身.結果[番号] for 番号 in 自身.比較組)
                自身.元ファイル = 元ファイルの一覧(自身.比較ファイル, 左, 右, 自身.記録.モード)
                件数 = sum(項目.状態 != "同一" for 項目 in 自身.比較ファイル.values())
                案内 = "旧版の保存済み差分  ・  " if 旧版 else "閲覧のみ  ・  " if 自身.ルート is None else ""
                自身.案内.setText(f"{案内}差分のあるファイル {件数} 件 / 全 {len(自身.比較ファイル)} 件")
        自身.検索ボタン.setEnabled(bool(自身.比較ファイル))
        自身.並び順.setEnabled(bool(自身.元ファイル))
        自身.絞り込みボタン.setEnabled(bool(自身.元ファイル))
        自身.ファイル絞り込み.対象を設定(自身.元ファイル)
        自身.一覧を表示()

    def ファイル条件を変更(自身):
        自身.検索表示パス = None
        自身.検索窓.条件変更()
        自身.一覧を表示()

    def 一覧を表示(自身, *_):
        自身.差分.巡回をリセット()
        自身.表示ファイル = []
        行一覧 = []
        並び順 = 自身.並び順.currentIndex()
        順序 = sorted(自身.比較ファイル, key=lambda パス: ファイル順(パス, 自身.元ファイル, 並び順),
                    reverse=並び順 == 1)
        for パス in 順序:
            if 自身.元ファイル[パス][0] not in 自身.ファイル絞り込み.選択 and パス != 自身.検索表示パス:
                continue
            項目 = 自身.比較ファイル[パス]
            コメントあり = bool(自身.ファイルのコメント(パス))
            if 自身.全件.isChecked() or 項目.状態 != "同一" or コメントあり or パス == 自身.検索表示パス:
                自身.表示ファイル.append(パス)
                表示名 = パス.as_posix()
                if 項目.種類 == シート差分の種類:
                    左, 右 = 項目.左 or {}, 項目.右 or {}
                    変更数 = sum(左.get(キー) != 右.get(キー) for キー in 左.keys() | 右.keys())
                    名前 = 右.get("シート / シート名") or 左.get("シート / シート名")
                    if 名前:
                        表示名 = f"{パス.parent.as_posix()} / {名前}  {変更数}件"
                    if 項目.注記:
                        表示名 += "  比較不可あり" if 左 or 右 else "  比較不可"
                行一覧.append((表示名,))
        with QSignalBlocker(自身.差分一覧):
            計測 = 自身.差分一覧.fontMetrics()
            幅 = max((計測.horizontalAdvance(名前) for 名前, in 行一覧), default=0)
            # パスの左右余白と変更状態のアイコンの分も確保する。
            自身.差分一覧.horizontalHeader().setMinimumSectionSize(max(80, 幅 + 42))
            表を更新(自身.差分一覧, 行一覧)
            印 = コメント印()
            for 番号, パス in enumerate(自身.表示ファイル):
                項目 = 自身.差分一覧.item(番号, 0)
                状態 = 自身.比較ファイル[パス].状態
                項目.setData(差分状態役割, 状態)
                項目.setToolTip(f"{パス.as_posix()}\n{状態}")
                if not 自身.差分.コード.印を隠す and 自身.ファイルのコメント(パス):
                    項目.setIcon(印)
        if 自身.表示ファイル:
            行 = 自身.表示ファイル.index(自身.表示パス) if 自身.表示パス in 自身.表示ファイル else 0
            自身.差分一覧.setCurrentCell(行, 0)
        else:
            自身.表示パス = None
            自身.シート差分に戻る.hide()
            自身.差分ページ.setCurrentIndex(0)
            自身.差分.案内を表示("表示する差分はありません。")
        自身.コメント一覧を更新()

    def ファイルのコメント(自身, パス):
        return 自身.記録.ファイルのコメント(*自身.比較組, パス)

    def 差分を表示(自身, 行, *_):
        from ..file_compare import ファイル内容

        if 行 >= 0:
            パス = 自身.表示ファイル[行]
            if パス != 自身.表示パス:
                自身.差分.巡回をリセット()
                自身.表示パス = パス
                項目 = 自身.比較ファイル[パス]
                シート = 項目.種類 == シート差分の種類
                自身.シート差分に戻る.setVisible(シート)
                if シート:
                    自身.シート差分.設定(項目)
                言語パス = パス
                if パス == ファイル内容:
                    版 = 自身.比較組[1 if 項目.右 is not None else 0]
                    言語パス = 自身.記録.結果[版].パス
                自身.差分.表示(項目, 自身.ファイルのコメント(パス),
                           識別子=(自身.記録.識別子, 自身.比較組), 言語パス=言語パス)
                自身.差分.検索結果を表示(自身.検索強調.get(パス, {}))
                自身.差分ページ.setCurrentIndex(int(シート and not 自身.差分.巡回による選択))

    def 次のファイルを選ぶ(自身):
        if len(自身.表示ファイル) < 2:
            return False
        現在行 = 自身.表示ファイル.index(自身.表示パス)
        自身.差分一覧.setCurrentCell((現在行 + 1) % len(自身.表示ファイル), 0)
        return True

    def 印を切替(自身, 非表示):
        for コード in (自身.差分.コード, *自身.差分.左右コード):
            コード.印を隠す = 非表示
            コード.番号欄.update()
        自身.一覧を表示()

    def 全固定(自身, 固定):
        for コード in (自身.差分.コード, *自身.差分.左右コード):
            コード.全固定 = 固定
            コード.固定.clear()
            コード.表示位置を更新()

    def コメント欄を切替(自身):
        開く = not 自身.コメント欄を開く
        自身.コメント欄を開く = 開く
        現在幅 = 自身.差分領域.sizes()[2]
        if not 開く and 現在幅 >= 160:
            自身.コメント欄の幅 = 現在幅
        自身.コメント動作.stop()
        自身.コメント欄.show()
        自身.コメント動作.setStartValue(現在幅)
        自身.コメント動作.setEndValue(自身.コメント欄の幅 if 開く else 0)
        動きを開始(自身.コメント動作)

    def コメント欄を広げる(自身, 幅):
        # ファイル一覧の幅を維持し、コード欄とコメント欄の境界だけを動かす。
        左, 中央, 右 = 自身.差分領域.sizes()
        自身.差分領域.setSizes([左, max(1, 中央 + 右 - 幅), 幅])

    def コメント動作の完了(自身):
        if not 自身.コメント欄を開く:
            自身.コメント欄.hide()

    def コメント一覧を更新(自身):
        from ..comparison_store import 日本日時を表示
        from .line_comment import コメント一覧行

        位置一覧 = sorted(
            (位置 for パス in 自身.比較ファイル for 位置 in 自身.ファイルのコメント(パス)),
            key=lambda 位置: (位置.path, 位置.line, 位置.start_column or 0, 位置.side),
        )
        自身.コメント一覧ボタン.setVisible(bool(位置一覧))
        自身.コメント設定ボタン.setVisible(bool(位置一覧))
        if not 位置一覧 and 自身.コメント欄を開く:
            自身.コメント欄を切替()
        欄 = 自身.コメント一覧
        while 欄.count() > 1:
            部品 = 欄.takeAt(0).widget()
            部品.hide()
            部品.deleteLater()
        for 位置 in 位置一覧:
            コメント = 自身.記録.コメント[位置]
            日時 = 日本日時を表示(コメント.created_at)
            本文 = " ".join(コメント.text.split())
            欄.insertWidget(欄.count() - 1, コメント一覧行(
                本文, Path(位置.path).name, コメント.user_id, 日時,
                lambda _, 位置=位置: 自身.コメントへ移動(位置)
            ))
        if not 位置一覧:
            欄.insertWidget(0, ラベル("コメントはありません。", "muted"))

    def コメントへ移動(自身, 位置):
        パス = Path(位置.path)
        if パス in 自身.表示ファイル:
            自身.差分一覧.setCurrentCell(自身.表示ファイル.index(パス), 0)
            自身.差分ページ.setCurrentIndex(0)
            for コード in 自身.差分.表示中のコード():
                if 範囲 := コード.範囲.get(位置):
                    コード.行へ移動(範囲[0][0])
                    コード.一時プレビュー(位置)
                    break

    def eventFilter(自身, 対象, イベント):
        if イベント.type() == QEvent.Type.MouseButtonPress:
            for コード in 自身.差分.表示中のコード():
                コード.一時プレビュー(None)
        return super().eventFilter(対象, イベント)

    def 検索を開く(自身):
        if not 自身.比較ファイル:
            return
        自身.検索窓.show()
        自身.検索窓.raise_()
        自身.検索窓.activateWindow()
        自身.検索窓.語句.setFocus()
        自身.検索窓.語句.selectAll()

    def 差分を検索(自身, 条件, 位置):
        from .find_dialog import 一致範囲

        if 位置 < 0:
            自身.検索結果 = []
            自身.検索強調 = {}
            自身.差分.検索結果を表示({})
            return 0
        if 条件 is not None:
            パターン, 全件, 対象 = 条件
            自身.検索結果.clear()
            自身.検索強調.clear()
            パス一覧 = (パス for パス in 自身.比較ファイル
                      if 自身.元ファイル[パス][0] in 自身.ファイル絞り込み.選択) if 全件 else (自身.表示パス,)
            for パス in パス一覧:
                if パス not in 自身.比較ファイル:
                    continue
                行一覧 = (自身.差分.元の行 if パス == 自身.表示パス
                        else 自身.比較ファイル[パス].行を列挙())
                範囲 = defaultdict(list)
                for 行, 左, 右 in 一致範囲(行一覧, パターン, 対象):
                    自身.検索結果.append((パス, 行, 左))
                    範囲[行].append((左, 右))
                自身.検索強調[パス] = 範囲
        if not 自身.検索結果:
            return 0
        パス, 行, 左 = 自身.検索結果[位置]
        if パス not in 自身.表示ファイル:
            自身.検索表示パス = パス
            自身.一覧を表示()
        自身.差分一覧.setCurrentCell(自身.表示ファイル.index(パス), 0)
        自身.差分ページ.setCurrentIndex(0)
        自身.差分.検索結果を表示(自身.検索強調[パス])
        自身.差分.検索位置へ移動(行, 左)
        return len(自身.検索結果)

    def 行コメントを開く(自身, 側, 番号, 開始列=None, 終了行=None, 終了列=None):
        from ..comparison_store import コメントを更新, 行参照
        from .line_comment import コメント画面

        if 自身.アプリ.処理中 or 自身.表示パス is None:
            return
        記録, パス = 自身.記録, 自身.表示パス
        位置 = 行参照(*自身.比較組, パス.as_posix(), 側, 番号, 開始列, 終了行, 終了列)
        if 側 in ("old", "new") and 位置 not in 記録.コメント and 開始列 == 0 and 終了行 == 番号:
            旧位置 = 行参照(*自身.比較組, パス.as_posix(), 側, 番号)
            if 旧位置 in 記録.コメント:
                列 = 1 if 側 == "old" else 2
                行 = next(行 for 行 in 自身.差分.元の行 if 行[列] == 番号)
                if 終了列 == len(行[3]):
                    位置 = 旧位置
        既存 = 記録.コメント.get(位置)

        def 確定(コメント):
            try:
                コメントを更新(記録, 位置, コメント, 既存)
            finally:
                一覧 = 自身.ファイルのコメント(パス)
                自身.差分.コメントを表示(一覧)
                自身.差分.集計を設定(自身.比較ファイル[パス], 自身.差分.元の行, 一覧)
                自身.一覧を表示()
            自身.アプリ.状態を表示("コメントを削除しました。" if コメント is None else "コメントを更新しました。", 通知=True)

        親 = 自身.差分.別窓 if 自身.差分.別窓.isVisible() else 自身
        コメント画面(親, 位置, 既存, 確定).exec()

    def HTMLを出力(自身):
        from ..comparison_html import 現在の比較をHTML保存

        if 自身.記録 is None or 自身.アプリ.処理中:
            return
        パス = 比較HTML保存先を選ぶ(自身, Path(自身.ルート or パス入力値(自身.出力先) or "."))
        if パス is None:
            return
        記録, 比較組, 全件, 表示パス = 自身.記録, 自身.比較組, 自身.全件.isChecked(), 自身.表示パス

        def 完了(_):
            案内 = "HTMLを保存しました。" if パスを開く(パス) else "HTMLを保存しました。ブラウザーで開けませんでした。"
            自身.アプリ.状態を表示(f"{案内}{パス}", 通知=True)

        自身.アプリ.処理を開始(
            "現在の比較をHTMLに出力しています…",
            lambda: 現在の比較をHTML保存(パス, 記録, *比較組, 全件=全件, 選択=表示パス),
            完了,
        )
