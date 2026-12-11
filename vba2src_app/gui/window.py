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
    def __init__(自身):
        super().__init__()
        自身.設定, 自身.設定の問題 = preferences.設定を診断()
        外観を適用(自身.設定)
        自身.setWindowTitle(f"VBA2SRC  |  {__version__}")
        # 高DPIのモニターでは、OSが返す論理座標で作業領域に収まる初期サイズを選ぶ。
        作業領域 = 自身.screen().availableGeometry()
        幅, 高さ = 作業領域.width() - 32, 作業領域.height() - 48
        自身.setMinimumSize(min(760, 幅), min(530, 高さ))
        自身.resize(min(1190, 幅), min(770, 高さ))

        自身.ページ = QStackedWidget()
        本体 = サイドバー(自身.ページ, 自身.外観を切り替える)
        自身.サイドバー = 本体
        本体.外観を表示(自身.設定.外観 == "dark", アニメーション=False)
        自身.setCentralWidget(本体)
        ナビ = 本体.ナビ
        自身.一括 = [None, None]
        自身.Git = None
        自身.ページ.addWidget(自身.抽出画面())
        for _ in range(3):
            自身.ページ.addWidget(QWidget())
        自身.ナビボタン = QButtonGroup(自身)
        for 番号, 名前 in enumerate(("ファイル抽出", "比較", "検索", "Git")):
            選択 = ボタン(名前, lambda _, 番号=番号: 自身.画面を切り替える(番号))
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
            自身.ナビボタン.addButton(選択, 番号)
            ナビ.addWidget(選択)
        本体.ナビ選択を表示(自身.ナビボタン.checkedButton())
        ナビ.addStretch()
        自身.設定ボタン = ボタン("設定", 自身.設定を開く)
        設定行 = QHBoxLayout()
        設定行.addWidget(自身.設定ボタン, 1)
        設定行.addWidget(本体.外観)
        ナビ.addLayout(設定行)
        ナビ.addWidget(ボタン("使い方・CLI", 自身.使い方を開く))
        ナビ.addWidget(本体.バージョン, alignment=Qt.AlignmentFlag.AlignLeft)

        自身.進捗 = QProgressBar()
        自身.進捗.setRange(0, 0)
        自身.進捗.setFixedWidth(96)
        自身.進捗.setAccessibleName("処理の進捗")
        自身.処理案内 = 進行ラベル()
        自身.処理案内.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        自身.statusBar().addWidget(自身.進捗)
        自身.statusBar().addWidget(自身.処理案内, 1)
        自身.進捗.hide()
        自身.処理案内.hide()
        自身.処理中 = False
        自身.実行ログ = 実行ログ(自身)
        自身.ログの窓 = None
        自身.実行分類 = None
        自身.完了情報 = None
        自身.完了通知 = None
        自身.画面通知 = 画面通知(自身, lambda: 自身.設定を開く(ログ=True), ステータスバー=自身.statusBar())
        自身.状態を表示("ファイルを選択してください。", 分類="アプリ")
        自身.トレイ = None
        自身.終了予約 = False
        自身.更新先 = None
        自身.更新 = 更新確認(自身)
        自身.通知 = SimpleQueue()
        自身.タイマー = QTimer(自身)
        自身.タイマー.setInterval(50)
        自身.タイマー.timeout.connect(自身.通知を処理)
        自身.ページ準備タイマー = QTimer(自身, singleShot=True)
        自身.ページ準備タイマー.timeout.connect(自身.次のページを準備)

    def 画面を切り替える(自身, 番号):
        自身.ページを準備(番号)
        自身.ページ.setCurrentIndex(番号)
        選択 = 自身.ナビボタン.button(番号)
        if 選択 is not None and 選択 is not 自身.サイドバー.選択中:
            選択.setChecked(True)
            自身.サイドバー.ナビ選択を表示(選択)

    def showEvent(自身, イベント):
        super().showEvent(イベント)
        自身.ページ準備を予約()

    def ページ準備を予約(自身):
        if any(画面 is None for 画面 in 自身.一括):
            自身.ページ準備タイマー.start(120)
        elif 自身.Git is None:
            自身.ページ準備タイマー.start(900)

    def 次のページを準備(自身):
        if not 自身.isVisible():
            return
        if not (自身.処理中 or 自身.isMinimized() or QApplication.activeModalWidget()):
            番号 = next((番号 for 番号, 画面 in enumerate(自身.一括, 1) if 画面 is None), 3)
            自身.ページを準備(番号)
        自身.ページ準備を予約()

    def ページを準備(自身, 番号):
        if 番号 == 3 and 自身.Git is None:
            from .git_window import Git画面

            自身.Git = Git画面(自身)
            自身.空欄を置き換える(番号, 自身.Git.画面)
        elif 番号 in (1, 2) and 自身.一括[番号 - 1] is None:
            from .batch_window import 一括画面

            画面 = 一括画面(自身, 番号 == 2)
            自身.一括[番号 - 1] = 画面
            自身.空欄を置き換える(番号, 画面)

    def 空欄を置き換える(自身, 番号, 画面):
        空欄 = 自身.ページ.widget(番号)
        自身.ページ.removeWidget(空欄)
        空欄.deleteLater()
        自身.ページ.insertWidget(番号, 画面)

    def 使い方を開く(自身):
        from .help_dialog import 使い方画面

        使い方画面(自身).exec()

    def 抽出画面(自身):
        画面, 配置 = パネル(余白=22)
        配置.addWidget(ラベル("Officeファイル抽出", "heading"))
        タブ = 自身.抽出タブ = タブウィジェット()
        配置.addWidget(タブ, 1)

        抽出, 内容 = パネル(余白=18)
        ドロップ = ドロップ枠()
        ドロップ.ドロップ.connect(自身.対象をドロップ)
        入力欄 = QVBoxLayout(ドロップ)
        入力欄.setContentsMargins(24, 28, 24, 22)
        入力欄.addWidget(ラベル("Officeファイルをドロップ", "dropTitle"))
        入力欄.addWidget(ラベル("Excel・Word・Access", "muted"))
        入力欄.addSpacing(6)
        自身.対象 = パス欄(
            入力欄, "対象のOfficeファイル", ファイル=True, 選択形式=f"{対応形式};;{全形式}", 見出し=False,
        )
        自身.対象.setAcceptDrops(False)
        自身.対象.setPlaceholderText("ファイルのパスを入力")
        自身.対象.returnPressed.connect(自身.抽出を開始)
        内容.addWidget(ドロップ)

        オプション, 設定配置 = パネル(余白=18, 種類="card")
        自身.ファイル出力 = チェックボックス("ファイル出力", 青=True)
        設定配置.addWidget(自身.ファイル出力)
        保存欄, 保存配置 = パネル(余白=0)
        自身.保存先 = パス欄(保存配置, "出力先フォルダ", 自身.設定.保存先)
        自身.保存先.setPlaceholderText("空欄の場合は対象ファイルと同じフォルダ")
        自身.出力フォルダ名 = QLineEdit(自身.設定.出力フォルダ名)
        自身.出力フォルダ名.setAccessibleName("出力フォルダ名の書式")
        自身.出力フォルダ名.setPlaceholderText(既定の結果フォルダ名)
        横並び(保存配置, ラベル("出力フォルダ名"), 自身.出力フォルダ名)
        タグ = ラベル(
            "{filename} ファイル名（拡張子付き）  ／  {stem} 拡張子なし  ／  {ext} 拡張子\n"
            "{YYYYMMDD} 日付  ／  {HHmmss} 時刻  ／  {YYYY} 年  {MM} 月  {DD} 日  {HH} 時  {mm} 分  {ss} 秒",
            "hint",
        )
        タグ.setWordWrap(True)
        保存配置.addWidget(タグ)
        自身.出力名プレビュー = ラベル("", "muted")
        自身.出力名プレビュー.setWordWrap(True)
        保存配置.addWidget(自身.出力名プレビュー)
        自身.出力フォルダ名.textChanged.connect(自身.出力名を更新)
        自身.対象.textChanged.connect(自身.出力名を更新)
        自身.出力名を更新()
        自身.まとめ = チェックボックス("モジュール別テキストファイル生成")
        自身.ログ = チェックボックス("詳細ログを保存する")
        出力オプションを配置(保存配置, 自身.まとめ, 自身.ログ)
        設定配置.addWidget(保存欄)
        保存欄.hide()
        内容.addWidget(オプション)
        実行 = ボタン("抽出して表示", 自身.抽出を開始, 強調=True)
        自身.ファイル出力.toggled.connect(lambda 保存: (
            保存欄.setVisible(保存), 実行.setText("出力を実行" if 保存 else "抽出して表示")
        ))
        横並び(内容, None, 実行)
        内容.addStretch()
        タブ.addTab(抽出, "抽出設定")

        結果, 結果配置 = パネル()
        自身.結果ビュー = None
        自身.結果配置 = 結果配置
        自身.結果案内 = ラベル("「抽出設定」で抽出するか、「読み込み」で保存済みの結果を選択してください。", "muted")
        自身.結果操作 = QWidget()
        操作 = QVBoxLayout(自身.結果操作)
        操作.setContentsMargins(0, 0, 0, 0)
        自身.結果フォルダ = ボタン("出力フォルダを開く", lambda: 自身.フォルダを表示(自身.結果ビュー.結果.フォルダ))
        自身.プロジェクト配置 = 横並び(操作, ラベル("プロジェクト"), None,
             自身.結果フォルダ, ボタン("クリア", 自身.結果をクリア))
        自身.結果操作.hide()
        結果配置.addWidget(自身.結果案内)
        結果配置.addWidget(自身.結果操作)
        結果配置.addStretch()
        タブ.addTab(結果, "結果")
        自身.結果パス = 読み込み欄(
            タブ, "抽出結果フォルダ", 自身.結果を読む, 初期値=自身.設定.保存先,
            概要="過去に保存した抽出結果フォルダを読み込み、画面に表示します。",
            案内="「入力情報.json」があるフォルダを指定するか、入力欄へドロップしてください。",
            フォルダドロップ=True,
        )
        return 画面

    def 対象をドロップ(自身, 一覧):
        if len(一覧) != 1 or not Path(一覧[0]).is_file():
            自身.状態を表示("対象ファイルを1件だけドロップしてください。")
            return
        自身.対象.setText(一覧[0])
        自身.状態を表示("抽出する準備ができました。")

    def 出力名を更新(自身):
        try:
            名前 = 結果フォルダ名(Path(パス入力値(自身.対象)).name or "ツール名.xlsm", 自身.出力フォルダ名.text().strip())
            自身.出力名プレビュー.setText("フォルダ名の例  " + 名前)
        except ValueError:
            自身.出力名プレビュー.setText("フォルダ名のタグと波括弧を確認してください。")

    def 抽出を開始(自身):
        対象 = パス入力値(自身.対象)
        if not 対象:
            自身.状態を表示("対象ファイルを指定してください。")
            自身.対象.setFocus()
            return
        保存 = 自身.ファイル出力.isChecked()
        保存先 = パス入力値(自身.保存先) or None
        ログ, まとめ = 自身.ログ.isChecked(), 自身.まとめ.isChecked()
        シートを含む = 自身.設定.シートを含む
        出力名 = 自身.出力フォルダ名.text().strip() or 既定の結果フォルダ名
        if 保存:
            try:
                結果フォルダ名(Path(対象).name, 出力名)
            except ValueError:
                自身.状態を表示("出力フォルダ名のタグと波括弧を確認してください。")
                自身.出力フォルダ名.setFocus()
                return
            if 出力名 != 自身.設定.出力フォルダ名:
                try:
                    設定を保存(replace(設定を読む(), 出力フォルダ名=出力名))
                    自身.設定 = replace(自身.設定, 出力フォルダ名=出力名)
                except OSError:
                    自身.状態を表示("出力フォルダ名の設定を保存できませんでした。")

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

        自身.処理を開始("VBAソースと設定を抽出しています…", 処理, 自身.抽出を完了)

    def 抽出を完了(自身, 応答):
        実行, 結果 = 応答
        if 結果:
            自身.結果を表示(結果)
        if 実行.メッセージ:
            案内 = 実行.メッセージ + (f"  保存先：{実行.フォルダ}" if 実行.フォルダ else "")
        else:
            案内 = f"抽出結果：{実行.結果.状態}"
            if 結果 and 結果.フォルダ is None:
                案内 += "  ・  閲覧のみ"
            if 実行.終了コード == 3:
                案内 += "  ・  概要の「事象の詳細」を確認してください。"
        水準 = "ERROR" if 実行.メッセージ or 実行.結果.状態 == "失敗" else "WARNING" if 実行.終了コード == 3 else "INFO"
        自身.状態を表示(案内 + (f"  ・  {実行.設定の注意}" if 実行.設定の注意 else ""), 水準=水準)

    def 結果を読む(自身, パス):
        from .results import 結果を読む

        if パス:
            自身.処理を開始("結果フォルダを読み込んでいます…", lambda: 結果を読む(パス), 自身.読込を完了)
        else:
            自身.状態を表示("結果フォルダを指定してください。")

    def 読込を完了(自身, 結果):
        自身.結果を表示(結果)
        自身.状態を表示(f"{結果.入力.get('元ファイル名', 結果.フォルダ.name)} の結果を表示しています。")

    def 結果を表示(自身, 結果):
        if 自身.結果ビュー is None:
            from .viewer import 結果ビュー

            自身.結果ビュー = 結果ビュー(自身.設定, 自身.処理を開始)
            自身.プロジェクト配置.insertWidget(1, 自身.結果ビュー.プロジェクト欄)
            検索を開く = 自身.結果ビュー.検索を開く
            自身.検索ボタン = 丸アイコンボタン("magnifying-glass", "抽出結果を検索 (Ctrl+F)", 検索を開く)
            自身.プロジェクト配置.insertWidget(3, 自身.検索ボタン)
            キー = QShortcut(QKeySequence.StandardKey.Find, 自身.抽出タブ.widget(1))
            キー.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            キー.activated.connect(検索を開く)
            自身.結果配置.takeAt(自身.結果配置.count() - 1)
            自身.結果配置.addWidget(自身.結果ビュー, 1)
        自身.結果ビュー.結果を表示(結果)
        自身.結果パス.setText(str(結果.フォルダ) if 結果.フォルダ else "")
        自身.結果フォルダ.setEnabled(結果.フォルダ is not None)
        自身.検索ボタン.setEnabled(bool(結果.保存ファイル))
        自身.結果案内.hide()
        自身.結果操作.show()
        自身.結果ビュー.show()
        自身.抽出タブ.setCurrentIndex(1)

    def 結果をクリア(自身):
        自身.結果ビュー.クリア()
        自身.結果ビュー.hide()
        自身.結果操作.hide()
        自身.結果案内.show()
        自身.結果パス.clear()
        自身.状態を表示("表示をクリアしました。")

    def フォルダを表示(自身, フォルダ):
        if フォルダ and not パスを開く(フォルダ):
            自身.状態を表示(f"フォルダを表示できませんでした。{フォルダ}")

    def 現在の処理分類(自身):
        番号 = 自身.ナビボタン.checkedId()
        return ("抽出", "比較", "検索", "Git")[番号] if 0 <= 番号 < 4 else "アプリ"

    def 状態を表示(自身, メッセージ, *, 分類=None, 水準=None, 通知=None):
        概要, 改行, 詳細 = メッセージ.partition("\n")
        水準 = 水準 or ("ERROR" if any(語 in 概要 for 語 in ("失敗", "できません", "読み込めません")) else "INFO")
        if 自身.完了情報 is not None and not 自身.処理中:
            処理分類, 経過 = 自身.完了情報
            分, 秒 = divmod(int(経過), 60)
            時間 = (f"{分}分" if 分 else "") + f"{秒}秒"
            概要 += f"（{時間}）"
            分類 = 分類 or 処理分類
        if 自身.処理中:
            if 水準 == "INFO" and not 通知:
                自身.処理案内.setText(概要)
        else:
            自身.statusBar().showMessage(概要)
        自身.statusBar().setToolTip(概要 + 改行 + 詳細)
        分類 = 分類 or (自身.実行分類 if 自身.処理中 else 自身.現在の処理分類())
        本文 = 概要 + 改行 + 詳細
        自身.実行ログ.書く(分類, 本文, 水準)
        if 通知 is False:
            return
        if 自身.完了情報 is not None and not 自身.処理中:
            優先度 = {"INFO": 0, "WARNING": 1, "ERROR": 2}
            if 自身.完了通知 is None or 優先度.get(水準, 0) >= 優先度.get(自身.完了通知[1], 0):
                自身.完了通知 = (本文, 水準)
        elif 通知 or 水準 in ("ERROR", "WARNING"):
            自身.画面通知.表示(本文, 水準)

    def 処理を開始(自身, メッセージ, 処理, 完了処理, *, 分類=None):
        if 自身.処理中:
            return False
        開始 = monotonic()
        分類 = 分類 or 自身.現在の処理分類()
        自身.実行分類 = 分類
        自身.処理中 = True
        自身.完了処理 = 完了処理
        自身.statusBar().clearMessage()
        自身.状態を表示(メッセージ, 水準="INFO", 通知=False)
        自身.進捗.setVisible(自身.設定.アニメーション)
        自身.処理案内.進行を設定(True)
        自身.処理案内.show()
        自身.ページ.setEnabled(False)
        自身.設定ボタン.setEnabled(False)

        # ワーカーが触るのは入力値とデータだけ。ウィジェットの変更はタイマー経由で行う。
        def 実行():
            try:
                with 自身.実行ログ.収集(分類):
                    応答 = 処理()
            except Exception as 例外:
                自身.通知.put(("失敗", (例外, monotonic() - 開始, 分類)))
            else:
                自身.通知.put(("完了", (応答, monotonic() - 開始, 分類)))

        Thread(target=実行, daemon=True).start()
        自身.タイマー.start()
        return True

    def 進捗を通知(自身, メッセージ):
        自身.通知.put(("進捗", メッセージ))

    def 通知を処理(自身):
        while not 自身.通知.empty():
            種類, 値 = 自身.通知.get_nowait()
            if 種類 == "進捗":
                自身.状態を表示(値, 水準="INFO", 通知=False)
                continue
            自身.処理中 = False
            自身.タイマー.stop()
            自身.進捗.hide()
            自身.処理案内.進行を設定(False)
            自身.処理案内.hide()
            自身.ページ.setEnabled(True)
            自身.設定ボタン.setEnabled(True)
            値, 経過, 分類 = 値
            自身.完了情報 = 分類, 経過
            自身.完了通知 = None
            try:
                if 種類 == "失敗":
                    raise 値
                自身.完了処理(値)
            except Exception as 例外:
                自身.状態を表示(f"処理を完了できませんでした。\n{type(例外).__name__}: {例外}", 水準="ERROR")
            finally:
                if not 自身.処理中 and 自身.完了通知 is None and not 自身.statusBar().currentMessage():
                    自身.状態を表示("処理が完了しました。")
                if 自身.完了通知 is not None:
                    自身.画面通知.表示(*自身.完了通知)
                自身.完了通知 = None
                自身.完了情報 = None
            if 自身.終了予約 and not 自身.処理中:
                自身.終了する()
            break

    def 常駐を開始(自身, アイコン):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        自身.トレイ = QSystemTrayIcon(アイコン, 自身)
        自身.トレイ.setToolTip("VBA2SRC")
        メニュー = QMenu(自身)
        メニュー.addAction("VBA2SRCを表示", 自身.ウィンドウを表示)
        if os.name == "nt":
            メニュー.addAction("通知領域の表示設定", 自身.通知領域の設定を開く)
        メニュー.addSeparator()
        メニュー.addAction("終了", 自身.終了する)
        自身.トレイ.setContextMenu(メニュー)
        自身.トレイ.activated.connect(自身.トレイを押す)
        自身.トレイ.show()
        QApplication.instance().setQuitOnLastWindowClosed(False)

    def 通知領域の設定を開く(自身):
        from .taskbar import 通知領域設定を開く

        try:
            通知領域設定を開く()
        except OSError:
            自身.ウィンドウを表示()
            自身.状態を表示("Windowsのタスクバー設定を開けませんでした。")

    def トレイを押す(自身, 種類):
        if 種類 in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            自身.ウィンドウを表示()

    def ウィンドウを表示(自身):
        自身.setWindowState(自身.windowState() & ~Qt.WindowState.WindowMinimized)
        自身.show()
        自身.raise_()
        自身.activateWindow()

    def 終了する(自身):
        自身.終了予約 = True
        if 自身.処理中:
            案内 = "処理が終わり次第、VBA2SRCを終了します。"
            自身.状態を表示(案内)
            if 自身.トレイ is not None and not 自身.isVisible():
                自身.トレイ.showMessage("VBA2SRC", 案内)
            return
        if 自身.更新先 is not None:
            パス, 自身.更新先 = 自身.更新先, None
            if not 自身.更新.最新版を起動(パス):
                自身.終了予約 = False
                return
        if 自身.トレイ is not None:
            自身.トレイ.hide()
        QApplication.instance().quit()

    def closeEvent(自身, イベント):
        if 自身.トレイ is not None and (not 自身.終了予約 or 自身.処理中):
            自身.hide()
            イベント.ignore()
        elif 自身.処理中:
            自身.状態を表示("処理が完了してからウィンドウを閉じてください。")
            イベント.ignore()
        else:
            super().closeEvent(イベント)

    def 設定を開く(自身, *, ログ=False):
        from .settings_dialog import 設定画面

        _, 問題 = preferences.設定を診断()
        if not ログ and (自身.設定の問題 or 問題) and not 自身.設定の復旧を案内():
            return
        ダイアログ = 設定画面(自身, 自身.設定, 自身.設定を反映)
        if ログ:
            ダイアログ.ログを選ぶ()
        ダイアログ.exec()
        ダイアログ.deleteLater()

    def 外観を切り替える(自身):
        設定 = replace(自身.設定, 外観="light" if 自身.設定.外観 == "dark" else "dark")
        try:
            設定を保存(設定)
        except OSError as 例外:
            自身.状態を表示(f"外観を保存できませんでした。\n{例外}", 分類="設定", 水準="ERROR")
            return
        自身.設定を反映(設定, 通知=False)

    def ログを開く(自身):
        if 自身.ログの窓 is None:
            自身.ログの窓 = ログの別窓(自身, 自身.実行ログ)
            自身.ログの窓.finished.connect(lambda *_: setattr(自身, "ログの窓", None))
        else:
            自身.ログの窓.showNormal()
            自身.ログの窓.raise_()
        return 自身.ログの窓

    def 設定の復旧を案内(自身):
        _, 問題 = preferences.設定を診断()
        if not 問題:
            自身.設定の問題 = ""
            自身.設定を反映(設定を読む())
            return True
        確認 = QMessageBox(
            QMessageBox.Icon.Warning, "利用者設定の復旧",
            f"{問題}\n{preferences.設定パス}\n\n元のファイルを退避して設定を復旧できます。",
            QMessageBox.StandardButton.Cancel, 自身,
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
            自身.設定の問題 = preferences.設定を診断()[1]
            自身.状態を表示(f"設定を復旧できませんでした。{例外}")
            return False
        自身.設定の問題 = ""
        自身.設定を反映(設定を読む())
        自身.状態を表示(f"元の設定を退避しました。{保存先}", 分類="設定", 通知=True)
        return True

    def 設定を反映(自身, 設定, *, 通知=True):
        for 欄 in (自身.保存先, *(画面.出力先 for 画面 in 自身.一括 if 画面 is not None)):
            if パス入力値(欄) == 自身.設定.保存先:
                欄.setText(設定.保存先)
        if 自身.出力フォルダ名.text() == 自身.設定.出力フォルダ名:
            自身.出力フォルダ名.setText(設定.出力フォルダ名)
        解析設定変更 = (
            自身.設定.シートを含む != 設定.シートを含む
            or 自身.設定.VBA保存差分を無視 != 設定.VBA保存差分を無視
        )
        前の設定 = 自身.設定
        自身.設定 = 設定
        if any(getattr(前の設定, 項目) != getattr(設定, 項目) for 項目 in (
            "外観", "画面フォント", "画面サイズ", "コードフォント", "コードサイズ",
        )):
            外観を適用(設定)
        else:
            画面の動き().設定する(設定.アニメーション)
        自身.サイドバー.外観を表示(設定.外観 == "dark")
        自身.進捗.setVisible(自身.処理中 and 設定.アニメーション)
        if 自身.一括[0] is not None and 自身.一括[0].差分 is not None:
            from .git_controls import 絞り込みアイコン

            自身.一括[0].差分.配色を反映(設定.外観 == "dark")
            自身.一括[0].絞り込みボタン.setIcon(絞り込みアイコン(設定.外観 == "dark"))
        if 自身.Git is not None:
            from .git_controls import 絞り込みアイコン

            自身.Git.差分.配色を反映(設定.外観 == "dark")
            自身.Git.同期概要を表示()
            自身.Git.状態アイコンを更新(設定.外観 == "dark")
            自身.Git.絞り込み.setIcon(絞り込みアイコン(設定.外観 == "dark"))
            if 解析設定変更 and not 自身.処理中:
                自身.Git.タブを切り替える(自身.Git.タブ.currentIndex())
        自身.状態を表示("設定を保存しました。", 分類="設定", 通知=通知)
