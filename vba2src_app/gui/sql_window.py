"""SQL Serverの定義取得、比較、権限設定と移行。"""

from pathlib import Path
from threading import Event

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QRadioButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..sql import db, inspection, jobs, report, rows, runner, snapshot
from ..sql.config import SQL候補, SQL設定, 接続一覧
from ..sql.inspection import 表示結果
from ..sql.logfile import LogFile
from .animated_widgets import タブウィジェット, チェックボックス
from .sql_results import 結果画面
from .toast import 画面通知
from .widgets import パネル, ページ見出し, ボタン, ラベル, 横並び, 読み込み欄


class 差分色(QSyntaxHighlighter):
    def highlightBlock(self, 本文):
        if 本文.startswith(("+ ", "- ")):
            書式 = QTextCharFormat()
            書式.setBackground(QColor(22, 177, 103, 48) if 本文.startswith("+") else QColor(240, 74, 79, 48))
            self.setFormat(0, len(本文), 書式)


class SQL処理(QThread):
    記録 = Signal(str, str)
    進捗 = Signal(int, int, str)

    def __init__(self, 処理):
        super().__init__()
        self.処理 = 処理
        self.中止 = Event()
        self.結果 = None

    def run(self):
        try:
            self.結果 = self.処理(self.記録.emit, self.中止, self.進捗.emit)
        except Exception as 例外:
            self.記録.emit("ERROR", str(例外))


def 選択欄(候補, 初期=0):
    欄 = QComboBox()
    欄.addItems(list(候補))
    欄.setCurrentIndex(初期)
    return 欄


def 一覧表(項目, 編集=False):
    表 = QTableWidget(0, len(項目))
    表.setHorizontalHeaderLabels(項目)
    表.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    表.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    表.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    if not 編集:
        表.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        表.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    return 表


def 行追加(表, 値):
    番号 = 表.rowCount()
    表.insertRow(番号)
    for 列, 文字 in enumerate(値):
        表.setItem(番号, 列, QTableWidgetItem(str(文字)))


class SQL画面:
    def __init__(self, 親=None, 比較先=None):
        self.比較先 = 比較先
        self.親 = 親
        self.接続変更 = False
        self.画面, 配置 = パネル(余白=22)
        self.処理中 = None
        self.終了時 = None
        self.結果 = []
        self.再開 = None
        self.保存先 = Path.home() / "Documents" / "VBA2SRC" / "SQL"
        self.記録先 = LogFile(self.保存先 / "logs")
        if 比較先 is None:
            横並び(配置, ページ見出し("SQL", "database"), ラベル("BETA", "beta"), None)
        try:
            self.接続先, self.上限 = SQL設定()
            if 親 and 親.設定.SQL接続:
                self.接続先 = 接続一覧(親.設定.SQL接続)
        except Exception as 例外:
            配置.addWidget(ラベル(f"vba2src_config.py のSQL設定を確認してください。\n{例外}"))
            配置.addStretch()
            return
        self.通知 = 画面通知(
            比較先 if 比較先 is not None else self.画面,
            lambda: 親.設定を開く(ログ=True) if 親 else self.ログを開く(),
        )
        self.操作, 上 = パネル(余白=0)
        配置.addWidget(self.操作)
        候補 = [f"{s.表示名} ({s.server})" for s in self.接続先]
        self.元 = 選択欄(候補, next((i for i, s in enumerate(self.接続先) if not s.production), 0))
        self.先 = 選択欄(候補, next((i for i, s in enumerate(self.接続先) if s.production), 0))
        for 欄 in (self.元, self.先):
            for i, s in enumerate(self.接続先):
                欄.setItemData(i, f"{s.server}  /  {s.認証}", Qt.ItemDataRole.ToolTipRole)
            欄.currentIndexChanged.connect(self.警告を更新)
        self.元表示, self.先表示 = ラベル("接続先"), ラベル("比較対象")
        self.左 = 選択欄(inspection.環境, 1)
        self.右 = 選択欄(inspection.環境, 2)
        self.注意 = ラベル("")
        for 欄 in (self.左, self.右):
            欄.setToolTip("環境プレフィックス  開発_ / UAT_ / 本番は接頭辞なし")
        self.接続行, 接続枠 = パネル(余白=0)
        self.幅を調整()
        self.元表示.setFixedWidth(65)
        self.先表示.setFixedWidth(65)
        横並び(接続枠, self.元表示, self.元, self.左, None, self.注意)
        self.相手行, 相手枠 = パネル(余白=0)
        横並び(相手枠, self.先表示, self.先, self.右, None)
        接続枠.addWidget(self.相手行)
        self.タブ = タブウィジェット()
        上.addWidget(self.タブ)
        上.addWidget(self.接続行)
        self.入力 = QPlainTextEdit()
        self.入力.setPlaceholderText(
            "DB.スキーマ.オブジェクトを1行に1件入力\n例  sample.dbo.売上\n      sample.dbo.売上_取得"
        )
        self.入力.setFixedHeight(80)
        self.入力.textChanged.connect(self.結果を消す)
        for 欄 in (self.元, self.先, self.左, self.右):
            欄.currentIndexChanged.connect(self.結果を消す)
        self.タブ欄 = []
        for 名 in ("定義取得", "比較", "権限設定", "移行"):
            ページ, 枠 = パネル(余白=6)
            self.タブ.addTab(ページ, 名)
            self.タブ欄.append(枠)
        self.条件 = []
        self.再操作 = []
        for i, 名 in enumerate(("定義と権限を取得", "比較実行")):
            条件, 枠 = パネル(余白=0)
            横並び(
                枠,
                None,
                ボタン("スキーマ切替", self.スキーマ切替),
                ボタン("環境切替", self.環境切替),
                ボタン(名, self.取得, 強調=True),
            )
            戻る, 下 = パネル(余白=0)
            横並び(
                下,
                None,
                ボタン("設定画面へ戻る", lambda: self.表示切替(False)),
                ボタン("再取得" if i == 0 else "再比較", self.取得, 強調=True),
            )
            self.タブ欄[i].addWidget(条件)
            self.タブ欄[i].addWidget(戻る)
            self.条件.append(条件)
            self.再操作.append(戻る)
        self.付与先 = QLineEdit()
        self.付与先.setPlaceholderText("ロール名（複数はカンマ区切り）")
        self.権限操作 = 選択欄(inspection.操作一覧)
        self.権限 = 選択欄(inspection.権限一覧)
        self.権限.setToolTip(
            "自動はEXECUTEまたはSELECT。標準一括は表とビューにINSERT・DELETE・UPDATEも設定します。"
        )
        self.権限試行 = チェックボックス("dry-run")
        self.権限試行.setChecked(True)
        横並び(
            self.タブ欄[2],
            self.付与先,
            self.権限操作,
            self.権限,
            self.権限試行,
            ボタン("権限を設定", self.権限変更, 強調=True),
        )
        self.移行欄を作る(self.タブ欄[3])
        上.addWidget(self.入力, 1)
        self.消去欄, 下 = パネル(余白=0)
        横並び(
            下,
            ラベル("DB.スキーマ.オブジェクトを1行に1件入力", "muted"),
            None,
            ボタン("クリア", self.入力.clear),
        )
        上.addWidget(self.消去欄)
        self.読込欄, 読込枠 = パネル(余白=0)
        self.読込パス = 読み込み欄(
            読込枠,
            "SQL比較HTMLまたは比較結果フォルダ" if 比較先 else "SQL定義HTMLまたは抽出結果フォルダ",
            self.読込,
            初期値=親.設定.保存先 if 親 else "",
            title="保存した結果を読み込む" if 比較先 else "過去に抽出した結果を読み込む",
            heading="section" if 比較先 else "extractHeading",
        )
        上.addWidget(self.読込欄)
        上.addWidget(self.対象表)
        self.出力 = QLineEdit(str(self.保存先 / "out"))
        self.出力欄, 枠 = パネル(余白=0)
        横並び(枠, ラベル("出力先"), self.出力, ボタン("参照", self.参照))
        上.addWidget(self.出力欄)
        self.全体配置 = 配置
        self.専用 = 結果画面(self)
        配置.addWidget(self.専用, 1)
        self.従来, 枠 = パネル(余白=0)
        配置.addWidget(self.従来, 1)
        self.結果欄を作る(枠)
        self.作業欄, 作業 = パネル(余白=0)
        横並び(作業, self.集計, self.進捗, self.停止)
        配置.addWidget(self.作業欄)
        self.タブ.currentChanged.connect(self.切替)
        if 比較先 is None:
            self.タブ.setTabVisible(1, False)
            self.切替(0)
        else:
            self.タブ.setCurrentIndex(1)
            for i in (0, 2, 3):
                self.タブ.setTabVisible(i, False)
            self.タブ.tabBar().hide()
            self.タブ.setFixedHeight(52)
            配置.setContentsMargins(0, 0, 0, 0)
            配置.removeWidget(self.専用)
            比較先.SQL結果配置.addWidget(self.専用)
            self.専用.hide()

    def 幅を調整(self):
        for 欄 in (self.元, self.先):
            欄.setSizeAdjustPolicy(QComboBox.AdjustToContents)
            幅 = max(欄.fontMetrics().horizontalAdvance(欄.itemText(i)) for i in range(欄.count())) + 66
            欄.setFixedWidth(max(幅, 欄.sizeHint().width()))
            欄.view().setMinimumWidth(幅)

    def 接続を更新(self):
        if self.処理中:
            self.接続変更 = True
            return
        self.接続変更 = False
        if not hasattr(self, "元"):
            return
        self.表示切替(False)
        self.接続先 = 接続一覧(self.親.設定.SQL接続) if self.親.設定.SQL接続 else SQL設定()[0]
        for 欄, 本番 in ((self.元, False), (self.先, True)):
            欄.blockSignals(True)
            欄.clear()
            for i, s in enumerate(self.接続先):
                欄.addItem(f"{s.表示名} ({s.server})")
                欄.setItemData(i, f"{s.server} / {s.認証}", Qt.ItemDataRole.ToolTipRole)
            欄.setCurrentIndex(next((i for i, s in enumerate(self.接続先) if s.production == 本番), 0))
            欄.blockSignals(False)
        self.幅を調整()
        self.警告を更新()
        self.結果を消す()

    def 移行欄を作る(self, 枠):
        self.対象表 = 一覧表(["移行元", "移行先（省略可）", "前方一致"], True)
        self.対象表.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.対象表.setFixedHeight(118)
        self.行を追加()
        self.対象表.model().rowsRemoved.connect(self.結果を消す)
        self.対象表.itemChanged.connect(self.結果を消す)
        横並び(
            枠,
            ボタン("行追加", lambda: self.行を追加()),
            ボタン("削除", self.削除),
            ボタン("全消去", self.全消去),
            None,
            *[ボタン(名, lambda _, n=名: self.Excel(n)) for 名 in ("Excel読込", "書き出し", "ひな形")],
        )
        self.選択 = [チェックボックス(n) for n in ("抽出", "反映", "データ入替", "既存行を削除", "dry-run")]
        self.選択[0].setChecked(True)
        self.選択[-1].setChecked(True)
        self.選択[3].setEnabled(False)
        self.選択[2].toggled.connect(self.選択[3].setEnabled)
        横並び(
            枠,
            *self.選択,
            None,
            ボタン("対象の確認", lambda: self.移行(True)),
            ボタン("実行", lambda: self.移行(False), 強調=True),
        )

    def 結果欄を作る(self, 配置):
        self.集計 = ラベル("結果")
        self.表示 = 選択欄([])
        self.表示.currentTextChanged.connect(self.表示する)
        self.進捗 = QProgressBar()
        self.進捗.setMaximumWidth(130)
        self.停止 = ボタン("中止", self.中止する)
        self.停止.hide()
        self.進捗.hide()
        横並び(配置, None, self.表示, ボタン("コピー", self.コピー))
        分割 = QSplitter(Qt.Orientation.Vertical)
        配置.addWidget(分割, 1)
        左右 = QSplitter()
        分割.addWidget(左右)
        self.一覧 = 一覧表(["オブジェクト", "種類", "状態"])
        self.一覧.currentCellChanged.connect(self.選択変更)
        左右.addWidget(self.一覧)
        右, 枠 = パネル(余白=0)
        左右.addWidget(右)
        self.本文 = QPlainTextEdit(readOnly=True)
        self.色分け = 差分色(self.本文.document())
        self.本文.setFont(QFont("Consolas", 11))
        self.本文.setStyleSheet(
            "QPlainTextEdit {font-family: Consolas, 'BIZ UDゴシック', monospace; font-size: 14px;}"
        )
        self.本文.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.本文.setPlaceholderText("左の一覧で対象を選ぶと、ここに内容を表示します。")
        枠.addWidget(self.本文)
        左右.setSizes([310, 560])
        記録, 枠 = パネル(余白=0)
        分割.addWidget(記録)
        self.ログ = QPlainTextEdit(readOnly=True)
        self.ログ.setMaximumBlockCount(3000)
        横並び(
            枠,
            ラベル("実行ログ"),
            None,
            ボタン("ログを開く", self.ログを開く),
            ボタン("コピー", lambda: QApplication.clipboard().setText(self.ログ.toPlainText())),
            ボタン("クリア", self.ログ.clear),
        )
        枠.addWidget(self.ログ)
        分割.setSizes([350, 110])
        self.記録("INFO", "SQLページを開きました。")

    def 切替(self, 番号):
        self.タブ.setFixedHeight(124 if 番号 == 3 else 84)
        self.元表示.setText(("接続先", "基準", "接続先", "移行元")[番号])
        self.相手行.setVisible(番号 in (1, 3))
        self.先表示.setText("比較対象" if 番号 == 1 else "移行先")
        for 欄 in (self.先表示, self.先):
            欄.setVisible(番号 in (1, 3))
        for 欄 in (self.左, self.右):
            欄.setVisible(番号 == 1)
        self.入力.setVisible(番号 != 3)
        self.対象表.setVisible(番号 == 3)
        self.出力欄.setVisible(番号 >= 2)
        self.警告を更新()
        self.結果を消す()
        self.表示切替(False)

    def 表示切替(self, 結果):
        i = self.タブ.currentIndex()
        検索 = i < 2
        self.結果表示中 = 結果
        if self.比較先 is not None and 結果:
            self.比較先.SQL結果を開く()
            return
        if self.比較先 is None:
            self.専用.setVisible(結果)
        self.読込欄.setVisible(検索 and not 結果)
        self.従来.setVisible(not 検索)
        self.作業欄.setVisible(not 検索 or bool(self.処理中))
        self.接続行.setVisible(not 結果)
        self.入力.setVisible(i != 3 and not 結果)
        self.消去欄.setVisible(検索 and not 結果)
        self.入力.setMinimumHeight(95 if 検索 else 80)
        self.入力.setMaximumHeight(16777215 if 検索 else 80)
        self.全体配置.setStretchFactor(self.操作, 1 if 検索 and not 結果 else 0)
        for 条件, 再操作 in zip(self.条件, self.再操作):
            条件.setVisible(not 結果)
            再操作.setVisible(結果)

    def 一括(self, **条件):
        元 = self.入力.toPlainText()
        try:
            変更 = snapshot.一括変換(元, **条件)
        except ValueError as e:
            return self.記録("WARN", str(e))
        if 変更 == 元:
            return self.記録("WARN", "変更する名前がありません。")
        self.入力.selectAll()
        self.入力.insertPlainText(変更)
        版 = self.入力.document().revision()

        def 戻す():
            if self.入力.document().revision() == 版:
                self.入力.undo()
            else:
                self.記録("WARN", "編集後のため元に戻せません。")

        self.通知.表示("オブジェクト名を一括変更しました。", "INFO", 操作=("元に戻す", 戻す), 秒=10)

    def スキーマ切替(self):
        候補 = (self.親 and self.親.設定.SQLスキーマ候補) or SQL候補("SQLスキーマ候補") or ["SampleDB.dbo"]
        d = QDialog(self.画面)
        d.setWindowTitle("スキーマ切替")
        d.setMinimumWidth(370)
        枠 = QVBoxLayout(d)
        選択 = 選択欄(候補)
        自由 = QLineEdit()
        自由.setPlaceholderText("例：" + 候補[0])
        for w in (ラベル("DB.スキーマを選択"), 選択, ラベル("自由入力"), 自由):
            枠.addWidget(w)
        選択.activated.connect(lambda i: (自由.setText(候補[i]), d.accept()))
        ok = ボタン("OK", d.accept, 強調=True)
        ok.setDefault(True)
        横並び(枠, None, ボタン("キャンセル", d.reject), ok)
        if d.exec():
            self.一括(スキーマ=自由.text().strip() or 候補[0])

    def 環境切替(self):
        d = QDialog(self.画面)
        d.setWindowTitle("環境切替")
        枠 = QVBoxLayout(d)
        選択 = [QRadioButton(n + "環境") for n in ("開発", "UAT", "本番")]
        for 欄 in 選択:
            枠.addWidget(欄)
        選択[0].setChecked(True)
        横並び(枠, ボタン("キャンセル", d.reject), ボタン("一括反映", d.accept, 強調=True))
        if d.exec():
            self.一括(環境=next(v for w, v in zip(選択, ("開発_", "UAT_", "")) if w.isChecked()))

    def 読込(self, 名):
        if not 名:
            return self.記録("WARN", "SQL結果フォルダまたはHTMLを指定してください。")
        try:
            結果 = report.読込(名, self.タブ.currentIndex() == 1)
            self.入力.setPlainText("\n".join(r["入力"] for r in 結果))
            self.専用.表示(結果)
            self.表示切替(True)
            self.記録("INFO", f"結果を読み込みました  {名}")
        except (ValueError, TypeError, KeyError, AttributeError, OSError) as e:
            self.記録("ERROR", f"読み込めません。{e}")

    def 警告を更新(self):
        欄 = self.先 if self.タブ.currentIndex() in (1, 3) else self.元
        接続 = self.接続先[欄.currentIndex()]
        self.注意.setText("本番サーバー" if 接続.production else "")
        self.注意.setStyleSheet(
            "background: #ffe1da; color:#922911; padding:4px 9px; border-radius:6px;"
            if 接続.production
            else ""
        )
        self.注意.setToolTip(接続.server)
        self.権限試行.setChecked(True)
        self.選択[-1].setChecked(True)

    def 結果を消す(self):
        self.結果 = []
        self.一覧.setRowCount(0)
        self.表示.clear()
        self.本文.show()
        self.本文.clear()
        self.集計.setText("結果")

    def 選択変更(self, *_):
        i = self.一覧.currentRow()
        if 0 <= i < len(self.結果):
            項目 = self.結果[i]
            self.表示.clear()
            self.表示.addItems(list(項目.内容))

    def 表示する(self, 種類):
        i = self.一覧.currentRow()
        if not 種類 or not 0 <= i < len(self.結果):
            return
        項目 = self.結果[i]
        self.本文.setPlainText(項目.内容[種類])

    def コピー(self):
        QApplication.clipboard().setText(self.本文.toPlainText())

    def 行を追加(self, 行=None):
        行 = 行 or rows.TargetRow("")
        行追加(self.対象表, (行.src, 行.dst, ""))
        目印 = self.対象表.item(self.対象表.rowCount() - 1, 2)
        目印.setFlags(
            Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable
        )
        目印.setCheckState(Qt.CheckState.Checked if 行.prefix else Qt.CheckState.Unchecked)
        目印.setToolTip("前方一致では移行先名を指定できません。")

    def 全消去(self):
        self.対象表.setRowCount(0)
        self.結果を消す()

    def 削除(self):
        for i in sorted({a.row() for a in self.対象表.selectedIndexes()}, reverse=True):
            self.対象表.removeRow(i)
        self.結果を消す()

    def 行一覧(self):
        表 = self.対象表
        return [
            [
                表.item(i, 0).text().strip(),
                表.item(i, 1).text().strip(),
                表.item(i, 2).checkState() == Qt.CheckState.Checked,
            ]
            for i in range(表.rowCount())
        ]

    def Excel(self, 操作):
        選ぶ = QFileDialog.getOpenFileName if 操作 == "Excel読込" else QFileDialog.getSaveFileName
        名前, _ = 選ぶ(self.画面, 操作, "", "Excel (*.xlsx)")
        if not 名前:
            return
        try:
            パス = Path(名前)
            if 操作 == "Excel読込":
                一覧 = rows.read_excel(パス)
                self.対象表.setRowCount(0)
                for 行 in 一覧:
                    self.行を追加(行)
                self.結果を消す()
            elif 操作 == "ひな形":
                rows.write_template(パス)
            else:
                rows.write_excel(パス, [rows.TargetRow(*r) for r in self.行一覧() if r[0] or r[1]])
            self.記録("INFO", f"{操作}  {パス}")
        except Exception as 例外:
            self.記録("ERROR", str(例外))

    def 参照(self):
        先 = QFileDialog.getExistingDirectory(self.画面, "出力先", self.出力.text())
        if 先:
            self.出力.setText(先)

    def 記録(self, 種類, 本文):
        self.記録先.write(種類, 本文)
        if self.親:
            self.親.実行ログ.書く("SQL", 本文, 種類)
        if self.タブ.currentIndex() < 2 and 種類 in ("WARN", "ERROR"):
            self.通知.表示(本文, "WARNING" if 種類 == "WARN" else "ERROR")
        self.ログ.appendPlainText(f"[{種類}] {本文}")

    def ログを開く(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.記録先.folder)))

    def 対象(self):
        return list(dict.fromkeys(s.strip() for s in self.入力.toPlainText().splitlines() if s.strip()))

    def 取得(self):
        行 = self.対象()
        if not 行:
            return self.記録("WARN", "オブジェクト名を入力してください。")
        元 = self.接続先[self.元.currentIndex()]
        先 = self.接続先[self.先.currentIndex()] if self.タブ.currentIndex() == 1 else None
        左, 右 = (self.左.currentText(), self.右.currentText()) if 先 else ("入力どおり", "")
        self.開始(lambda log, c, p: snapshot.収集(元, 先, 行, 左, 右, c, p, log))

    def 確認(self, 先, 内容, 試行):
        案内 = f"{先.表示名}  /  {先.server}\n{内容}"
        if 試行:
            if not 先.production:
                return True
            return (
                QMessageBox.question(
                    self.画面,
                    "本番での試行",
                    案内 + "\n本番でdry-runを実行しますか？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                == QMessageBox.StandardButton.Yes
            )
        if 先.production:
            名前, 了承 = QInputDialog.getText(
                self.画面, "本番への反映", 案内 + "\n本番を変更します。サーバーアドレスを入力してください。"
            )
            return 了承 and 名前 == 先.server
        return (
            QMessageBox.question(
                self.画面,
                "変更の確認",
                案内 + "\n変更を確定しますか？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        )

    def 権限変更(self):
        元 = self.接続先[self.元.currentIndex()]
        行 = self.対象()
        相手 = self.付与先.text().strip()
        操作, 権限 = self.権限操作.currentText(), self.権限.currentText()
        試行 = self.権限試行.isChecked()
        先 = Path(self.出力.text().strip() or self.保存先 / "out")
        if not 行 or not 相手:
            return self.記録("WARN", "オブジェクト名と権限の付与先を入力してください。")
        if 権限 == "標準一括" and not 試行:
            if (
                QMessageBox.question(
                    self.画面,
                    "標準権限",
                    "表・ビューはSELECT、INSERT、DELETE、UPDATEの4権限が対象です。続けますか？",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
        if self.確認(元, f"{len(行)}件  {操作}  {権限}  /  {相手}", 試行):
            self.開始(lambda log, c, p: inspection.権限を設定(元, 行, 相手, 操作, 権限, 試行, 先, log, c, p))

    def 移行(self, 確認のみ):
        元, 先 = (self.接続先[w.currentIndex()] for w in (self.元, self.先))
        一覧 = self.行一覧()
        if any(b and c for a, b, c in 一覧):
            return self.記録("WARN", "前方一致を使う行は移行先名を空欄にしてください。")
        if 確認のみ:
            return self.開始(lambda log, c, p: jobs.preview(db.connect, 元, 先, 一覧, self.上限, log))
        操作 = runner.Ops(*(w.isChecked() for w in self.選択))
        if not any((操作.extract, 操作.apply, 操作.swap)):
            return self.記録("WARN", "操作を選んでください。")
        if 操作.swap and (元.認証 != "Windows" or 先.認証 != "Windows"):
            return self.記録("ERROR", "bcpによる入替はWindows認証の接続先で実行してください。")
        出力 = Path(self.出力.text().strip() or self.保存先 / "out")
        if (操作.apply or 操作.swap) and not self.確認(
            先, f"移行元 {元.server}\n{jobs._op_names(操作)}", 操作.dry_run
        ):
            return

        def 実行(再確認):
            return lambda log, c, p: jobs.start(
                db.connect, 元, 先, 一覧, 操作, 出力, self.上限, 再確認, log, p, c
            )

        self.再開 = 実行(True)
        self.開始(実行(False))

    def 開始(self, 処理):
        if self.処理中:
            return
        self.結果を消す()
        self.操作.setEnabled(False)
        self.作業欄.show()
        self.専用.setEnabled(False)
        self.進捗.setRange(0, 0)
        self.進捗.show()
        self.停止.show()
        self.停止.setEnabled(True)
        self.記録("INFO", self.タブ.tabText(self.タブ.currentIndex()) + " を開始")
        self.処理中 = SQL処理(処理)
        self.処理中.記録.connect(self.記録)
        self.処理中.進捗.connect(self.進捗を更新)
        self.処理中.finished.connect(self.完了)
        self.処理中.start()

    def 進捗を更新(self, 済, 全体, 名前):
        self.進捗.setRange(0, 全体)
        self.進捗.setValue(済)
        self.進捗.setToolTip(名前)
        self.集計.setText(f"{済} / {全体}  {名前[:26]}")

    def 中止する(self):
        if self.処理中:
            self.処理中.中止.set()
            self.停止.setEnabled(False)
            self.記録("WARN", "中止を受け付けました。確定済みの変更は残ります。")

    def 完了(self):
        処理 = self.処理中
        self.処理中 = None
        処理.deleteLater()
        self.停止.hide()
        self.進捗.hide()
        self.操作.setEnabled(True)
        self.専用.setEnabled(True)
        self.作業欄.setVisible(self.タブ.currentIndex() >= 2)
        self.集計.setText("結果")
        if self.終了時:
            終了, self.終了時 = self.終了時, None
            終了()
            return
        if self.接続変更:
            self.接続を更新()
            return
        if 処理.中止.is_set():
            return self.記録("WARN", "処理を停止しました。")
        値 = 処理.結果
        if self.タブ.currentIndex() < 2:
            if 値:
                self.専用.表示(値)
                self.表示切替(True)
                失敗 = sum(
                    any("取得エラー.txt" in r[k]["ファイル"] for k in ("基準", "比較対象") if k in r)
                    for r in 値
                )
                文 = (
                    ("比較" if self.比較先 else "取得")
                    + f"完了 {len(値)}件"
                    + (f"（エラー {失敗}件）" if 失敗 else "")
                )
                self.記録("INFO", 文)
                self.通知.表示(文, "WARNING" if 失敗 else "INFO")
            return
        if isinstance(値, jobs.StartResult):
            if 値.large:
                数, 上限 = 値.large
                if (
                    QMessageBox.question(
                        self.画面,
                        "大容量テーブル",
                        f"{上限:,}行を超える表が{数}件あります。続けますか？",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    == QMessageBox.StandardButton.Yes
                ):
                    self.開始(self.再開)
            return
        if isinstance(値, jobs.PreviewResult):
            if not 値.ok:
                return self.記録("WARN", 値.error)
            値 = 移行結果(値)
        if isinstance(値, list):
            self.結果 = 値
            for 行 in 値:
                行追加(self.一覧, (行.名前, 行.種類, 行.判定))
            件数 = [行.判定 for 行 in 値]
            詳細 = "  ".join(f"{k} {件数.count(k)}" for k in dict.fromkeys(件数))
            self.集計.setText(f"{len(値)}件  {詳細}")
            self.記録("INFO", self.集計.text())
            if 値:
                self.一覧.setCurrentCell(0, 0)


def 移行結果(値):
    結果 = []
    for 行, 差分 in zip(値.items, 値.diffs):
        詳細 = [行["src"], "→ " + 行["dst"]]
        if 行["rows"] >= 0:
            詳細.append(f"{行['rows']:,} 行")
        for key, 文 in (
            ("columnsDiffer", "列構成が違います"),
            ("tableDiffers", "表定義の変更は反映できません"),
            ("identity", "IDENTITYあり"),
            ("large", "大容量テーブル"),
            ("trigger", "トリガーあり"),
        ):
            if 行.get(key):
                詳細.append(文)
        if 行["missingPrincipals"]:
            詳細.append("移行先にない付与先  " + ", ".join(行["missingPrincipals"]))
        詳細.extend([行["error"], "− 移行先 / ＋ 移行元", *差分])
        結果.append(
            表示結果(行["src"], 行["kind"], 行["diff"] or "エラー", {"移行前の確認": "\n".join(詳細)})
        )
    return 結果
