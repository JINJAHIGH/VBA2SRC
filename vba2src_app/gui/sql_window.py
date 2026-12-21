"""SQL Serverの定義取得、比較、権限設定と移行。"""

import csv
from datetime import datetime
from io import StringIO
from pathlib import Path
from threading import Event

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt, QThread, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QBoxLayout,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QHeaderView,
    QItemDelegate,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QRadioButton,
    QSizePolicy,
    QSplitter,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..paths import 出力ファイル名, 結果フォルダ名
from ..preferences import GUI設定
from ..sql import db, inspection, jobs, report, rows, runner, snapshot, swap
from ..sql.config import SQL候補, SQL設定, 接続一覧
from ..sql.logfile import LogFile
from .animated_widgets import タブウィジェット, チェックボックス
from .color_picker import 接続色
from .confirmation import 実行確認
from .icon_button import draw_icon
from .migration_results import 移行比較欄
from .motion import 動きを開始, 画面の動き
from .recent import Recent
from .result_table import ResultWidget, copy_values
from .sql_results import 権限比較欄, 結果画面
from .toast import 画面通知
from .widgets import (
    スクロール欄,
    パネル,
    ヘルプボタン,
    ページ見出し,
    ボタン,
    ラベル,
    実行キー,
    横並び,
    読み込み欄,
)


class オブジェクト入力(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        候補 = SQL候補("SQLスキーマ候補")
        先頭 = 候補[0] if 候補 else "DB.スキーマ"
        self.setPlaceholderText(f"{先頭}.銘柄マスタ\n{先頭}.株数取得")
        self.setAccessibleName("SQLオブジェクト")
        self.setToolTip("1行に1件入力します。ExcelのDB、スキーマ、オブジェクト名の3列も貼り付けられます。")

    def insertFromMimeData(self, data):
        if not data.hasText() or "\t" not in data.text():
            return super().insertFromMimeData(data)
        行 = data.text().replace("\r\n", "\n").replace("\r", "\n").split("\n")
        self.insertPlainText("\n".join(s.replace("\t", ".") if s.count("\t") == 2 else s for s in 行))


class 接続選択行(QWidget):
    """狭い画面では接続先の下に環境選択を並べる。"""

    def __init__(self, 見出し, 欄, 注意, 初期):
        super().__init__()
        self.配置 = QBoxLayout(QBoxLayout.LeftToRight, self)
        self.配置.setContentsMargins(0, 0, 0, 0)
        self.接続 = 横並び(self.配置, 見出し, 欄, 注意, None)
        self.環境 = QButtonGroup(self)
        self.選択 = 横並び(self.配置)
        for i, 名 in enumerate(inspection.環境):
            選択 = QRadioButton("入力通り" if i == 0 else 名)
            選択.setToolTip("環境プレフィックス  開発_ / UAT_ / 本番は接頭辞なし")
            self.環境.addButton(選択, i)
            選択.setChecked(i == 初期)
            self.選択.addWidget(選択)
        self.選択.addStretch()
        self.配置.setStretch(0, 1)

    def minimumSizeHint(self):
        最小 = super().minimumSizeHint()
        最小.setWidth(max(self.接続.minimumSize().width(), self.選択.minimumSize().width()))
        return 最小

    def resizeEvent(self, event):
        super().resizeEvent(event)
        幅 = self.接続.itemAt(0).sizeHint().width() + self.接続.itemAt(1).sizeHint().width()
        幅 += self.選択.sizeHint().width() + self.fontMetrics().horizontalAdvance("本番サーバー") + 64
        向き = QBoxLayout.TopToBottom if self.width() < 幅 else QBoxLayout.LeftToRight
        if self.配置.direction() != 向き:
            self.配置.setDirection(向き)
            self.updateGeometry()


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


class チェック選択描画(QItemDelegate):
    """Windowsの標準配色に依存せず、選択状態を見える色で描く。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.動き = {}
        self.状態 = {}
        self.行 = -1

    def drawFocus(self, painter, option, rect):
        # 現在行は選択背景で示し、Windowsの黒いフォーカス枠は描かない。
        pass

    def paint(self, painter, option, index):
        self.行 = index.row()
        checked = index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked.value
        previous = self.状態.get(self.行, checked)
        self.状態[self.行] = checked
        if previous != checked and 画面の動き().有効:
            animation = self.動き.get(self.行)
            if animation is None:
                animation = QVariantAnimation(self, duration=360)
                animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
                animation.valueChanged.connect(self.parent().view().viewport().update)
                self.動き[self.行] = animation
            start = animation.currentValue() if animation.state() == animation.State.Running else float(previous)
            animation.stop()
            animation.setStartValue(start)
            animation.setEndValue(float(checked))
            動きを開始(animation)
        super().paint(painter, option, index)

    def sizeHint(self, オプション, インデックス):
        大きさ = super().sizeHint(オプション, インデックス)
        大きさ.setHeight(max(大きさ.height(), オプション.fontMetrics.height() + 12))
        return 大きさ

    def drawCheck(self, 筆, オプション, 枠, 状態):
        if not 枠.isValid():
            return
        筆.save()
        筆.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not オプション.state & QStyle.StateFlag.State_Enabled:
            筆.setOpacity(0.5)
        強調 = オプション.palette.color(QPalette.ColorRole.Accent)
        選択中 = 状態 != Qt.CheckState.Unchecked
        進み = float(選択中)
        animation = self.動き.get(self.行)
        if animation is not None and animation.state() == animation.State.Running and 画面の動き().有効:
            進み = animation.currentValue()
        領域 = QRectF(枠).adjusted(.5, .5, -.5, -.5)
        筆.setPen(QPen(強調, 1))
        筆.setBrush(強調 if 選択中 else オプション.palette.color(QPalette.ColorRole.Base))
        筆.drawRoundedRect(領域, 3, 3)
        if 進み:
            筆.setOpacity(筆.opacity() * (1 if 選択中 else 進み))
            筆.setBrush(強調)
            筆.drawRoundedRect(領域, 3, 3)
            印 = "minus" if 状態 == Qt.CheckState.PartiallyChecked else "check"
            文字 = QColor("#181c22") if 強調.lightness() > 154 else QColor("#ffffff")
            clip = 領域.adjusted(2, 2, -2, -2)
            clip.setWidth(clip.width() * 進み)
            筆.setClipRect(clip, Qt.ClipOperation.IntersectClip)
            draw_icon(筆, 印, 文字, 領域.adjusted(2, 2, -2, -2))
        筆.restore()


class チェック選択欄(QComboBox):
    選択変更 = Signal()

    def __init__(self, 候補, 選択=(), 自動排他=False):
        super().__init__()
        self.自動排他 = 自動排他
        self.選択反映中 = False
        self.setEditable(True)
        self.lineEdit().setReadOnly(True)
        self.setItemDelegate(チェック選択描画(self))
        self.addItems(list(候補))
        for i in range(self.count()):
            self.model().item(i).setCheckable(True)
        self.model().itemChanged.connect(self.チェック変更)
        self.view().viewport().installEventFilter(self)
        self.view().installEventFilter(self)
        self.lineEdit().installEventFilter(self)
        self.currentIndexChanged.connect(self.概要更新)
        self.選択する(選択)

    def 選択値(self):
        return [self.itemText(i) for i in range(self.count()) if self.model().item(i).checkState() == Qt.Checked]

    def 選択する(self, 値):
        値 = {x.casefold() for x in 値}
        self.選択反映中 = True
        try:
            # dataChangedは一覧の再描画に必要。再入する選択処理だけを止める。
            for i in range(self.count()):
                self.model().item(i).setCheckState(Qt.Checked if self.itemText(i).casefold() in 値 else Qt.Unchecked)
        finally:
            self.選択反映中 = False
        self.概要更新()

    def 概要更新(self, *_):
        self.lineEdit().setText(", ".join(self.選択値()) or "選択してください")

    def チェック変更(self, item):
        if self.選択反映中:
            return
        値 = self.選択値()
        if self.自動排他 and item.checkState() == Qt.Checked:
            値 = ["自動"] if item.text() == "自動" else [x for x in 値 if x != "自動"]
        self.選択する(値)
        self.選択変更.emit()

    def eventFilter(self, obj, event):
        if obj is self.lineEdit() and event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            # 押下時に開くと、同じクリックのリリースが新しいポップアップへ届いて閉じてしまう。
            if self.lineEdit().rect().contains(event.position().toPoint()):
                self.showPopup()
            return True
        if obj is self.view().viewport() and event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            if event.type() == QEvent.MouseButtonRelease:
                index = self.view().indexAt(event.position().toPoint())
                if index.isValid():
                    item = self.model().item(index.row())
                    item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)
            return True
        if obj is self.view() and event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            index = self.view().currentIndex()
            if index.isValid():
                item = self.model().item(index.row())
                item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)
            return True
        return super().eventFilter(obj, event)

    def wheelEvent(self, event):
        event.ignore()


class ロール入力(QLineEdit):
    選択要求 = Signal()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() in (Qt.MouseFocusReason, Qt.TabFocusReason, Qt.BacktabFocusReason):
            QTimer.singleShot(0, self.選択要求.emit)

    def mousePressEvent(self, event):
        既に = self.hasFocus()
        super().mousePressEvent(event)
        if 既に and event.button() == Qt.LeftButton:
            self.選択要求.emit()


class 移行対象表(ResultWidget):
    """Excelの矩形選択・TSV貼り付けに対応する入力表。"""

    def __init__(self):
        super().__init__(1, 2)
        self.setHorizontalHeaderLabels(["移行元", "移行先（省略可）"])
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        self.setColumnWidth(0, 360)
        self.setItem(0, 0, QTableWidgetItem(""))
        self.setItem(0, 1, QTableWidgetItem(""))
        self.itemChanged.connect(self.空行を追加)

    def 空行を追加(self, *_):
        last = self.rowCount() - 1
        if last < 0 or any(self.item(last, c) and self.item(last, c).text() for c in range(2)):
            self.insertRow(self.rowCount())

    def 貼り付け(self):
        values = list(csv.reader(StringIO(QApplication.clipboard().text()), delimiter="\t"))
        r, c = max(0, self.currentRow()), max(0, self.currentColumn())
        if any(len(row) + c > 2 for row in values):
            return
        self.blockSignals(True)
        try:
            self.setRowCount(max(self.rowCount(), r + len(values)))
            for i, row in enumerate(values):
                for j, value in enumerate(row):
                    self.setItem(r + i, c + j, QTableWidgetItem(value))
        finally:
            self.blockSignals(False)
        self.空行を追加()
        if values and self.item(r, c):
            self.itemChanged.emit(self.item(r, c))

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Paste):
            self.貼り付け()
            return
        if event.matches(QKeySequence.Copy) or event.matches(QKeySequence.Cut):
            indexes = self.selectedIndexes()
            if indexes:
                selected = {(i.row(), i.column()) for i in indexes}
                copy_values([[self.item(r, c).text() if (r, c) in selected and self.item(r, c) else ""
                              for c in range(min(i.column() for i in indexes), max(i.column() for i in indexes)+1)]
                             for r in range(min(i.row() for i in indexes), max(i.row() for i in indexes)+1)])
            if event.matches(QKeySequence.Copy):
                return
        elif event.key() not in (Qt.Key_Delete, Qt.Key_Backspace):
            return super().keyPressEvent(event)
        for index in self.selectedIndexes():
            self.setItem(index.row(), index.column(), QTableWidgetItem(""))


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
            履歴=親.画面通知.履歴 if 親 else None,
            分類="比較" if 比較先 is not None else "SQL",
        )
        self.操作, 上 = パネル(余白=0)
        配置.addWidget(self.操作)
        self.元, self.先 = QComboBox(), QComboBox()
        self.接続候補を設定()
        for 欄 in (self.元, self.先):
            欄.currentIndexChanged.connect(self.警告を更新)
        self.元表示, self.先表示 = ラベル("接続先"), ラベル("比較対象")
        self.注意, self.先注意 = ラベル(""), ラベル("")
        self.タブ = タブウィジェット()
        上.addWidget(self.タブ)
        self.タブ欄 = []
        for 名 in ("定義取得", "比較", "権限設定", "移行"):
            ページ, 枠 = パネル(余白=6)
            self.タブ.addTab(ページ, 名)
            self.タブ欄.append(枠)
        if 比較先 is None:
            self.recent = Recent("sql", self.履歴を復元, 親.設定 if 親 else None)
            self.タブ.addTab(self.recent, "履歴")
        self.履歴記録 = None
        self.条件, 枠 = パネル(余白=0)
        横並び(枠, None, ボタン("クリア", self.クリア, 説明="入力と表示中の結果を消します。"))
        self.再操作, 下 = パネル(余白=0)
        取得説明 = "両側の定義と権限を取得して比較します。" if 比較先 else "指定したオブジェクトの定義と権限を取得します。"
        横並び(下, None, ボタン("設定画面へ戻る", lambda: self.表示切替(False), 説明="接続先と対象の設定に戻ります。"),
            ボタン("再比較" if 比較先 else "再取得", self.取得, 強調=True, 説明=取得説明))
        self.タブ欄[0].addWidget(self.条件)
        if 比較先:
            上.addWidget(self.再操作)
        else:
            self.タブ欄[0].addWidget(self.再操作)

        内容, 中 = パネル(余白=0)
        中.setSpacing(12)
        self.設定欄 = スクロール欄(内容)
        上.addWidget(self.設定欄, 1)
        self.カード, 枠 = パネル(余白=16, 種類="card")
        中.addWidget(self.カード, 1)
        self.表題 = ラベル("SQL Serverのオブジェクトを比較" if 比較先 else "SQL Serverから取得",
                         "section" if 比較先 else "extractHeading")
        枠.addWidget(self.表題)
        self.接続行, 接続枠 = パネル(余白=0)
        枠.addWidget(self.接続行)
        self.幅を調整()
        self.相手行, 相手枠 = パネル(余白=0)
        self.左 = self.接続欄を作る(接続枠, self.元表示, self.元, self.注意, 1)
        self.右 = self.接続欄を作る(相手枠, self.先表示, self.先, self.先注意, 2)
        接続枠.addWidget(self.相手行)
        self.切替欄, 切替枠 = パネル(余白=0)
        横並び(切替枠, ラベル("DB.スキーマ.オブジェクトを1行に1件入力", "muted"), None,
            ボタン("db.スキーマ切替", self.スキーマ切替, 説明="入力した全行のDBとスキーマを変更します。"), ボタン("環境切替", self.環境切替, 説明="入力した全行の環境名を変更します。"))
        枠.addWidget(self.切替欄)
        self.入力 = オブジェクト入力()
        self.件数表示 = ラベル("0 件", "muted")
        self.入力.textChanged.connect(lambda: self.件数表示.setText(f"{len(self.対象())} 件"))
        self.入力.textChanged.connect(self.結果を消す)
        実行キー(self.入力, self.入力を実行)
        枠.addWidget(self.入力, 1)
        枠.addWidget(self.件数表示)
        self.取得欄, 下 = パネル(余白=0)
        行 = 横並び(下, None)
        if 比較先:
            self.結果へ = ボタン("結果に戻る", lambda: self.表示切替(True), 説明="直前の比較結果を表示します。")
            self.結果へ.hide()
            行.addWidget(self.結果へ)
            行.addWidget(ボタン("クリア", self.クリア, 説明="入力と表示中の結果を消します。"))
        行.addWidget(ボタン("比較実行" if 比較先 else "取得", self.取得, 強調=True, 説明=取得説明))
        枠.addWidget(self.取得欄)
        self.権限ログ = []
        self.権限条件 = self.権限ログ元 = ""
        self.未保存 = False
        self.監査結果 = []
        self.確認のみ = False
        self.ログ出力 = ボタン("ログ出力", self.権限ログを保存, 説明="実行者・日時・サーバーと権限変更をMarkdownに保存します。")
        self.ログ出力.setEnabled(False)
        横並び(self.タブ欄[2], None, self.ログ出力, ボタン("クリア", self.権限クリア, 説明="権限の入力・結果・画面のログを消します。"))
        self.既定ロール = ", ".join(self.ロール候補())
        self.付与先 = ロール入力(self.既定ロール)
        self.ロール選択中 = False
        self.付与先.選択要求.connect(self.ロール選択)
        self.付与先.setAccessibleName("ロール名")
        self.付与先.setPlaceholderText("ロール名（複数はカンマ区切り）")
        self.権限操作 = 選択欄(inspection.操作一覧)
        self.権限 = チェック選択欄(inspection.権限一覧, ["自動"], 自動排他=True)
        self.権限.setMinimumWidth(220)
        self.権限ヘルプ = ヘルプボタン("権限の選択",
            "チェックで複数選択できます。「自動」は単独で選択します。\n\n"
            "● 自動：プロシージャ・スカラー関数\nEXECUTE\n\n"
            "● 自動：テーブル値関数\nSELECT / EXECUTE\n\n"
            "● 自動：テーブル・ビュー\nSELECT / INSERT / UPDATE / VIEW DEFINITION\n\n"
            "注意\nサーバーが対応しない権限はエラーとして通知し、対象オブジェクトの変更を取り消します。"
        )
        self.ロール行, ロール枠 = パネル(余白=0)
        横並び(ロール枠, ラベル("ロール名"), self.付与先)
        枠.insertWidget(2, self.ロール行)
        self.権限試行 = チェックボックス("dry-run")
        self.権限試行.setChecked(True)
        self.権限実行 = ボタン("権限を設定", self.権限変更, 強調=True, 説明="選択した権限を設定します。dry-runでは変更を取り消します。")
        横並び(
            self.タブ欄[2],
            self.権限操作,
            self.権限,
            self.権限ヘルプ,
            None,
            ボタン("現在の権限を確認", self.現在権限を確認, 説明="対象の権限を読み取り、変更前に表示します。権限の変更は行いません。"),
            self.権限実行,
        )
        横並び(self.タブ欄[2], None, self.権限試行)
        self.試行連動(self.権限試行, self.権限実行)
        self.移行入力, 入力枠 = パネル(余白=0)
        枠.addWidget(self.移行入力)
        self.移行欄を作る(self.タブ欄[3], 入力枠)
        実行キー(self.付与先, self.権限変更)
        self.読込欄, 読込枠 = パネル(余白=0)
        self.読込パス = 読み込み欄(
            読込枠,
            "SQL比較HTMLまたは比較結果フォルダ" if 比較先 else "SQL定義HTMLまたは抽出結果フォルダ",
            self.読込,
            初期値=親.設定.保存先 if 親 else "",
            title="保存した結果を読み込む" if 比較先 else "過去に抽出した結果を読み込む",
            heading="section" if 比較先 else "extractHeading",
        )
        中.addWidget(self.読込欄)
        実行キー(self.対象表, self.入力を実行)
        self.全体配置 = 配置
        self.専用 = 結果画面(self)
        配置.addWidget(self.専用, 1)
        self.権限比較 = 権限比較欄()
        self.付与先.textChanged.connect(lambda text: self.権限比較.ロールを設定(text))
        self.権限比較.ロールを設定(self.付与先.text())
        配置.addWidget(self.権限比較, 1)
        self.余白 = QWidget()
        配置.addWidget(self.余白, 1)
        self.移行結果欄, 枠 = パネル(余白=0)
        配置.addWidget(self.移行結果欄, 1)
        self.結果欄を作る(枠)
        self.作業欄, 作業 = パネル(余白=0)
        横並び(作業, self.集計, self.進捗, self.停止)
        if 親:
            self.作業欄.hide()
            親.statusBar().addPermanentWidget(self.作業欄)
        else:
            配置.addWidget(self.作業欄)
        self.先.currentIndexChanged.connect(self.本番選択確認)
        self.タブ.currentChanged.connect(self.切替)
        if 比較先 is None:
            self.タブ.setTabVisible(1, False)
            self.切替(0)
        else:
            self.タブ.setCurrentIndex(1)
            for i in (0, 2, 3):
                self.タブ.setTabVisible(i, False)
            self.タブ.tabBar().hide()
            self.タブ.hide()
            配置.setContentsMargins(0, 6, 0, 0)

    def 試行連動(self, check, button):
        def changed(on):
            if not on and not 実行確認(self.画面, "dry-runをオフ", "変更が実際に確定される設定に切り替えますか？", 実行名="オフにする", 注意="実行すると接続先が変更されます。"):
                check.setChecked(True)
                return
            button.setStyleSheet("" if on else "QPushButton { background: #c62828; color: white; } QPushButton:hover { background: #a51f1f; }")
        check.toggled.connect(changed)

    def BK警告(self, title):
        return 実行確認(self.画面, title, "移行先のバックアップを作成しません。続けますか？", 実行名="続ける", 注意="変更前の定義・データをこの操作から復元できなくなります。")

    def BK変更(self, on):
        if not on and not self.BK警告("BK作成をオフ"):
            self.BK.setChecked(True)
            return
        self.BK方式.setEnabled(on)

    def 本番選択確認(self, index):
        server = self.先.currentData()
        if self.タブ.currentIndex() == 3 and server and server.production:
            if not 実行確認(self.画面, "本番サーバーの選択", f"{server.表示名} / {server.server}", 実行名="本番を選択", 注意="本番サーバーを移行先に選択します。"):
                self.先.blockSignals(True)
                self.先.setCurrentIndex(self.直前移行先)
                self.先.blockSignals(False)
                self.警告を更新()
                return
        self.直前移行先 = self.先.currentIndex()

    def 移行接続初期化(self):
        self.元.setCurrentIndex(next((i for i in range(self.元.count()) if self.元.itemData(i).production), 0))
        self.先.setCurrentIndex(next((i for i in range(self.先.count()) if not self.先.itemData(i).production), -1))
        self.直前移行先 = self.先.currentIndex()

    def 移行クリア(self):
        self.全消去()
        self.対象表.setColumnWidth(0, 360)
        self.抽出.setChecked(True)
        self.反映.setChecked(False)
        self.入替.setChecked(False)
        self.方式.setCurrentIndex(0)
        self.試行.setChecked(True)
        self.BK.setChecked(True)
        self.BK方式.setCurrentIndex(0)
        self.移行接続初期化()
        self.移行ログ.clear()
        self.移行集計表.setRowCount(0)
        self.移行集計表.hide()
        self.再開 = None
        self.表示切替(False)
        self.設定欄.verticalScrollBar().setValue(0)
        self.通知を消す()

    def 移行ログを保存(self):
        設定 = self.親.設定 if self.親 else GUI設定()
        name = f"移行ログ_{datetime.now():%Y%m%d_%H%M%S}.md"
        path, _ = QFileDialog.getSaveFileName(self.画面, "移行ログを保存", str(Path(設定.保存先 or self.保存先) / name), "Markdown (*.md)")
        if path:
            try:
                Path(path).write_text("# 移行ログ\n\n" + "\n".join("    " + line for entry in self.移行ログ for line in entry.splitlines()) + "\n", encoding="utf-8-sig")
                self.通知.表示("移行ログを保存しました。", "INFO")
            except OSError as e:
                self.記録("ERROR", str(e))

    def ロール候補(self):
        候補 = self.親.設定.SQL権限ロール候補 if self.親 else None
        return SQL候補("SQL権限ロール候補") if 候補 is None else 候補

    def ロール選択(self):
        if self.ロール選択中 or self.処理中:
            return
        self.ロール選択中 = True
        d = QDialog(self.画面)
        d.setWindowTitle("権限ロールを選択")
        d.setMinimumWidth(420)
        枠 = QVBoxLayout(d)
        候補 = self.ロール候補()
        自由 = QLineEdit(self.付与先.text())
        自由.setAccessibleName("権限ロールの自由入力")
        選択 = チェック選択欄(候補, [x.strip() for x in 自由.text().split(",") if x.strip()])
        選択.setAccessibleName("権限ロール候補")
        for w in (ラベル("権限ロール候補（複数選択）"), 選択, ラベル("自由入力（カンマ区切り）"), 自由):
            枠.addWidget(w)

        def 選択を反映():
            登録 = {x.casefold() for x in 候補}
            自由分 = [x.strip() for x in 自由.text().split(",") if x.strip() and x.strip().casefold() not in 登録]
            自由.setText(", ".join(選択.選択値() + 自由分))

        選択.選択変更.connect(選択を反映)
        自由.textChanged.connect(lambda text: 選択.選択する([x.strip() for x in text.split(",") if x.strip()]))
        ok = ボタン("適用", d.accept, 強調=True)
        横並び(枠, None, ボタン("キャンセル", d.reject), ok)
        try:
            if d.exec():
                self.付与先.setText(", ".join(dict.fromkeys(x.strip() for x in 自由.text().split(",") if x.strip())))
        finally:
            d.deleteLater()
            self.ロール選択中 = False

    def 接続欄を作る(self, 枠, 見出し, 欄, 注意, 初期):
        見出し.setFixedWidth(max(65, 見出し.fontMetrics().horizontalAdvance("比較対象") + 5))
        欄.currentIndexChanged.connect(self.結果を消す)
        注意.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        if self.比較先 is None:
            横並び(枠, 見出し, 欄, 注意, None)
            return None
        行 = 接続選択行(見出し, 欄, 注意, 初期)
        行.環境.idClicked.connect(self.結果を消す)
        枠.addWidget(行)
        return 行.環境

    def 入力を実行(self):
        番号 = self.タブ.currentIndex()
        if 番号 in (0, 1):
            self.取得()
        elif 番号 == 2:
            self.権限変更()
        elif 番号 == 3:
            self.移行(False)

    def クリア(self):
        self.表示切替(False)
        self.入力.clear()
        self.読込パス.clear()
        if self.比較先 is None:
            self.設定欄.verticalScrollBar().setValue(0)
        self.元.setCurrentIndex(next((i for i, s in enumerate(self.接続先) if not s.production), 0))
        self.結果を消す()
        self.専用.クリア()
        if self.比較先:
            self.結果へ.hide()
        self.通知を消す()

    def 通知を消す(self):
        for card in tuple(self.通知.カード):
            self.通知.取り除く(card)

    def 履歴を復元(self, options, 実行):
        番号 = next((i for i, s in enumerate(self.接続先) if s.接続名 == options["connection"]), None)
        if 番号 is None:
            return self.記録("WARN", "履歴の接続先が見つかりません。設定を確認してください。")
        self.タブ.setCurrentIndex(0)
        self.クリア()
        self.元.setCurrentIndex(番号)
        self.入力.setPlainText(options["paths"])
        if 実行:
            self.取得()

    def 接続候補を設定(self):
        for 欄 in (self.元, self.先):
            欄.blockSignals(True)
            欄.clear()
            比較対象 = 欄 is self.先 and self.比較先 is not None
            for s in self.接続先:
                i = 欄.count()
                欄.addItem(f"{s.表示名} ({s.server})", s)
                接続色(欄, i, s.色)
                欄.setItemData(i, f"{s.server} / {s.認証}", Qt.ToolTipRole)
            初期 = next((i for i in range(欄.count()) if 欄.itemData(i).production == 比較対象), -1 if 欄 is self.先 and not 比較対象 else 0)
            欄.setCurrentIndex(初期)
            欄.blockSignals(False)
        self.直前移行先 = self.先.currentIndex()
        self.先.setPlaceholderText("移行先なし")
        self.先.setEnabled(bool(self.先.count()))

    def 幅を調整(self):
        for 欄 in (self.元, self.先):
            欄.setSizeAdjustPolicy(QComboBox.AdjustToContents)
            幅 = max((欄.fontMetrics().horizontalAdvance(欄.itemText(i)) for i in range(欄.count())), default=96) + 66
            欄.setMinimumWidth(148)
            欄.setMaximumWidth(max(幅, 欄.sizeHint().width()))
            欄.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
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
        self.接続候補を設定()
        self.幅を調整()
        self.警告を更新()
        self.結果を消す()

    def 移行欄を作る(self, 枠, 入力枠):
        self.移行ログ = []
        self.移行ログ出力 = ボタン("ログ出力", self.移行ログを保存, 説明="移行の実行ログ全文をMarkdownファイルに保存します。")
        横並び(枠, None, self.移行ログ出力, ボタン("クリア", self.移行クリア, 説明="移行ページの入力・設定・結果・ログを初期状態に戻します。"))
        self.対象表 = 移行対象表()
        self.対象表.setFixedHeight(136)
        self.対象表.setToolTip("Excelの2列をCtrl+Vで貼り付けます。行は自動追加されます。オブジェクト名は完全一致です。")
        self.対象表.model().rowsRemoved.connect(self.結果を消す)
        self.対象表.itemChanged.connect(self.結果を消す)
        横並び(
            入力枠,
            ボタン("行追加", lambda: self.行を追加(), 説明="一覧の末尾に入力行を追加します。"),
            ボタン("削除", self.削除, 説明="選択した行を入力一覧から外します。"),
            ボタン("全削除", self.全消去, 説明="入力一覧のすべての行を消します。"),
            None,
        )
        入力枠.addWidget(self.対象表)
        self.戻る = ボタン("入力に戻る", lambda: self.表示切替(False), 説明="入力と移行方式を確認し、実行できます。")
        self.再確認 = ボタン("再確認", lambda: self.移行(True), 説明="定義とデータを再取得して比較します。")
        横並び(枠, None, self.戻る, self.再確認)
        self.再表示 = ボタン("結果に戻る", lambda: self.表示切替(True), 説明="直前に確認した差分を表示します。")
        選択行 = 横並び(入力枠)
        選択行.setSpacing(12)

        def 項目(部品, 名前, 説明):
            組, 中 = パネル(余白=0)
            横並び(中, 部品, ヘルプボタン(名前, 説明)).setSpacing(3)
            選択行.addWidget(組)
            return 部品

        def チェック(名前, 説明):
            return 項目(チェックボックス(名前), 名前, 説明)

        self.抽出 = チェック("定義抽出", "移行元の定義をSQLファイルに保存します。\nテーブルのレコードは含みません。")
        self.反映 = チェック("定義反映", "移行先に定義を反映します。\n既存のテーブルの構造は変更しません。")
        self.入替 = チェック("データ入替", "選んだ方式で移行元のテーブルからデータを転送します。\n確認画面の表示上限は転送に影響しません。")
        self.方式 = 項目(
            選択欄([m.value for m in swap.Mode]), "データ入替の方式",
            "● 追記\n全行を追加します。重複エラー時はテーブル単位で取り消します。\n\n"
            "● 追記（重複スキップ）\n移行先に同じ主キーがある行を飛ばします。\n\n"
            "● 追記・更新（UPSERT）\n同じ主キーの行を更新し、新しい行を追加します。\n\n"
            "● 全件入替\n移行先の全行を削除してから登録します。",
        )
        self.方式.setAccessibleName("データ入替の方式")
        self.方式.setToolTip("重複スキップとUPSERTには、移行先の主キーが必要です。")
        self.方式.setEnabled(False)
        self.入替.toggled.connect(self.方式.setEnabled)
        選択行.addStretch()
        選択行 = 横並び(入力枠)
        選択行.setSpacing(12)
        self.BK = チェック("BK作成", "dry-runオフ時に移行先の全対象を変更前にバックアップします。失敗した対象は変更しません。")
        self.BK.setChecked(True)
        self.BK方式 = 項目(選択欄(["SQL Server上に出力", "フォルダに出力"]), "BKの出力先",
            "SQL Server上：移行先サーバーに移行元名_bkyyyymmddで作成。重複時は連番。テーブルはデータも保存します。\n"
            "テーブルはSELECT INTOでコピーします。BK用の定義SQLファイルは保存しません。\n"
            "フォルダ：移行先の定義SQLとテーブルデータを保存します。dry-run時はBKを作成しません。")
        self.BK.toggled.connect(self.BK変更)
        self.試行 = チェックボックス("dry-run")
        self.試行.setToolTip("定義反映・データ入替を試し、変更をロールバックします。BKは作成しません。採番・外部処理・出力ファイルは元に戻りません。")
        self.抽出.setChecked(True)
        self.試行.setChecked(True)
        選択行.addStretch()
        self.移行実行 = ボタン("実行", lambda: self.移行(False), 強調=True, 説明="出力先を選び、チェックした操作を順に実行します。")
        横並び(
            入力枠, None, self.再表示,
            ボタン("対象の確認", lambda: self.移行(True), 説明="定義とデータを比較します。明細はテーブルごとに100行まで表示します。"),
            self.移行実行,
        )

        横並び(入力枠, None, self.試行)
        self.試行連動(self.試行, self.移行実行)

    def 結果欄を作る(self, 配置):
        self.集計 = ラベル("結果")
        self.進捗 = QProgressBar()
        self.進捗.setMaximumWidth(130)
        self.停止 = ボタン("中止", self.中止する, 説明="処理の中止を要求します。確定済みの変更は残ります。")
        self.停止.hide()
        self.進捗.hide()
        self.分割 = QSplitter(Qt.Vertical)
        配置.addWidget(self.分割, 1)
        self.移行比較 = None
        self.移行集計表 = 一覧表(["移行先", "操作", "結果"])
        self.分割.addWidget(self.移行集計表)
        self.移行集計表.hide()

    def 切替(self, 番号):
        self.通知を消す()
        self.元表示.setText(("接続先", "基準", "接続先", "移行元", "")[番号])
        self.相手行.setVisible(番号 in (1, 3))
        self.先表示.setText("比較対象" if 番号 == 1 else "移行先")
        self.表題.setVisible(番号 < 2)
        self.切替欄.setVisible(番号 < 3)
        self.入力.setVisible(番号 < 3)
        self.入力.setMinimumHeight(95 if 番号 < 2 else 74)
        self.入力.setMaximumHeight(16777215 if 番号 < 2 else 80)
        self.取得欄.setVisible(番号 < 2)
        self.読込欄.setVisible(番号 < 2)
        self.移行入力.setVisible(番号 == 3)
        self.件数表示.setVisible(番号 < 3)
        self.カード.layout().setSpacing(4 if 番号 == 2 else 9)
        self.接続行.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.切替欄.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        if 番号 == 3:
            self.移行接続初期化()
        self.ロール行.setVisible(番号 == 2)
        self.警告を更新()
        self.結果を消す()
        self.表示切替(False)

    def 表示切替(self, 結果):
        i = self.タブ.currentIndex()
        self.結果表示中 = 結果
        self.専用.setVisible(結果 and i < 2)
        self.戻る.setVisible(i == 3 and 結果)
        self.再確認.setVisible(i == 3 and 結果)
        if self.移行比較 is not None:
            self.移行比較.setVisible(i == 3 and 結果)
            if not 結果:
                self.移行比較.差分.別窓.close()
        self.再表示.setVisible(i == 3 and not 結果 and bool(self.移行比較 and self.移行比較.結果))
        self.移行結果欄.setVisible(i == 3)
        self.権限比較.setVisible(i == 2 and bool(self.権限比較.結果))
        self.余白.setVisible(i == 2 and not self.権限比較.結果)
        self.作業欄.setVisible(bool(self.処理中))
        self.設定欄.setVisible(i != 4 and (not 結果 or i == 3))
        self.条件.setVisible(not 結果 or i == 3)
        self.再操作.setVisible(結果 and i < 2)
        if i == 4:
            self.タブ.setMinimumHeight(0)
            self.タブ.setMaximumHeight(16777215)
        elif self.比較先 is None:
            高さ = self.タブ.tabBar().sizeHint().height() + self.タブ.currentWidget().sizeHint().height()
            self.タブ.setFixedHeight(高さ + 4)
        self.操作.setMaximumHeight(16777215)
        if i in (2, 3):
            self.設定欄.widget().layout().activate()
            高さ = self.設定欄.widget().minimumSizeHint().height() + 12
            self.設定欄.setMaximumHeight(高さ)
            self.操作.setMaximumHeight(self.タブ.height() + 高さ + 12)
        else:
            self.設定欄.setMaximumHeight(16777215)
        # 移行の入力中は表下の実行ボタンまでを優先し、残りをログに割り当てる。
        伸縮 = 8 if i == 3 else 1 if i in (0, 1, 4) else 0
        self.全体配置.setStretchFactor(self.操作, 0 if 結果 else 伸縮)
        if self.比較先:
            self.結果へ.setVisible(bool(self.専用.結果))
            if 結果:
                self.比較先.タブ.setCurrentIndex(1)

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
        候補 = (self.親 and self.親.設定.SQLスキーマ候補) or SQL候補("SQLスキーマ候補") or ["DB.スキーマ"]
        d = QDialog(self.画面)
        d.setWindowTitle("db.スキーマ切替")
        d.setMinimumWidth(370)
        枠 = QVBoxLayout(d)
        選択 = 選択欄(候補)
        自由 = QLineEdit()
        自由.setPlaceholderText("例：" + 候補[0])
        for w in (ラベル("DB.スキーマを選択"), 選択, ラベル("自由入力"), 自由):
            枠.addWidget(w)
        選択.activated.connect(lambda i: 自由.setText(候補[i]))
        ok = ボタン("OK", d.accept, 強調=True)
        実行キー(自由, ok.click)
        実行キー(選択, ok.click)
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
        for 欄 in 選択:
            実行キー(欄, d.accept)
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
        for 欄, 注意 in ((self.元, self.注意), (self.先, self.先注意)):
            接続 = 欄.currentData()
            if 接続 is None:
                注意.setText("接続先を選択してください。")
                注意.show()
                continue
            注意.setText("本番サーバー" if 接続.production else "")
            注意.setVisible(接続.production)
            注意.setStyleSheet("background: #ffe1da; color:#922911; padding:4px 9px; border-radius:6px;")
            注意.setToolTip(接続.server)
            欄.setToolTip(欄.currentText())
        self.権限試行.setChecked(True)
        self.試行.setChecked(True)

    def 結果を消す(self):
        if hasattr(self, "移行集計表"):
            self.移行集計表.hide()
        if self.移行比較 is not None and self.移行比較.結果:
            self.移行比較.クリア()
            self.表示切替(False)
        self.集計.setText("結果")

    def 行を追加(self, 行=None):
        行 = 行 or rows.TargetRow("")
        行追加(self.対象表, (行.src, 行.dst))

    def 全消去(self):
        self.対象表.setRowCount(1)
        self.対象表.clearContents()
        self.結果を消す()

    def 削除(self):
        for i in sorted({a.row() for a in self.対象表.selectedIndexes()}, reverse=True):
            self.対象表.removeRow(i)
        self.対象表.空行を追加()
        self.結果を消す()

    def 行一覧(self):
        表 = self.対象表
        return [
            [
                表.item(i, 0).text().strip() if 表.item(i, 0) else "",
                表.item(i, 1).text().strip() if 表.item(i, 1) else "",
                False,
            ]
            for i in range(表.rowCount())
        ]

    def 記録(self, 種類, 本文):
        if self.タブ.currentIndex() == 2 and self.処理中:
            self.権限ログ.append(f"[{種類}] {本文}")
        self.記録先.write(種類, 本文)
        if self.親:
            self.親.実行ログ.書く("SQL", 本文, 種類)
        if 種類 in ("WARN", "ERROR"):
            self.通知.表示(本文, "WARNING" if 種類 == "WARN" else "ERROR", 全文=種類 == "ERROR")
        if self.タブ.currentIndex() == 3:
            self.移行ログ.append(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] [{種類}] {本文}")

    def ログを開く(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.記録先.folder)))

    def 対象(self):
        return list(dict.fromkeys(s.strip() for s in self.入力.toPlainText().splitlines() if s.strip()))

    def 取得(self):
        if self.処理中:
            return
        行 = self.対象()
        if not 行:
            return self.記録("WARN", "オブジェクト名を入力してください。")
        元 = self.接続先[self.元.currentIndex()]
        先 = self.先.currentData() if self.タブ.currentIndex() == 1 else None
        if 先:
            左, 右 = (tuple(inspection.環境)[欄.checkedId()] for 欄 in (self.左, self.右))
            if 元.server.strip().casefold() == 先.server.strip().casefold() and 左 == 右:
                return self.記録("ERROR", "基準と比較対象の接続先と環境が同じです。どちらかを変更してください。")
        else:
            左, 右 = "入力どおり", ""
            self.履歴記録 = self.recent.recorder("定義取得", {"paths": "\n".join(行), "connection": 元.接続名})
        self.開始(lambda log, c, p: snapshot.収集(元, 先, 行, 左, 右, c, p, log))

    def 確認(self, 先, 内容, 試行):
        案内 = f"{先.表示名}  /  {先.server}\n{内容}"
        if 試行:
            if not 先.production:
                return True
            return 実行確認(self.画面, "本番での試行", 案内, 実行名="試行する", 注意="本番サーバーで実行します。変更はロールバックされます。")
        if 先.production:
            return 実行確認(self.画面, "本番への反映", 案内, 実行名="本番に反映", 照合=先.server, 注意="本番の権限・データを変更します。対象を確認してください。")
        return 実行確認(self.画面, "変更の確認", 案内, 実行名="変更を反映", 注意="dry-runはオフです。変更は実際に確定されます。")

    def 権限クリア(self):
        if self.未保存 and not 実行確認(
            self.画面, "権限設定のクリア", "未保存の権限ログがあります。保存せずにクリアしますか？",
            実行名="クリアする", 注意="保存していない操作記録は失われます。",
        ):
            return
        self.権限比較.表示([], "")
        self.余白.show()
        self.権限条件 = self.権限ログ元 = ""
        self.設定欄.verticalScrollBar().setValue(0)
        self.権限ログ.clear()
        self.監査結果.clear()
        self.ログ出力.setEnabled(False)
        self.未保存 = False
        self.付与先.setText(self.既定ロール)
        self.権限操作.setCurrentIndex(0)
        self.権限.選択する(["自動"])
        self.権限試行.setChecked(True)
        self.入力.clear()
        self.元.setCurrentIndex(next((i for i, s in enumerate(self.接続先) if not s.production), 0))
        self.通知を消す()
        if self.親 and not self.親.処理中:
            self.親.statusBar().clearMessage()

    def 権限ログを保存(self):
        設定 = self.親.設定 if self.親 else GUI設定()
        名前 = str(Path(出力ファイル名(self.権限ログ元, 設定.権限ログ名, ".md")).with_suffix(".md"))
        先, _ = QFileDialog.getSaveFileName(
            self.画面, "権限ログを保存", str(Path(設定.保存先 or self.保存先) / 名前), "Markdown (*.md)"
        )
        if not 先:
            return
        try:
            本文 = inspection.権限監査Markdown(self.監査結果, self.権限ログ)
            Path(先).write_text(本文.replace("\r\n", "\n"), encoding="utf-8-sig", newline="\r\n")
        except OSError as e:
            return self.記録("ERROR", f"権限ログを保存できません。{e}")
        self.未保存 = False
        self.通知.表示(f"権限ログを保存しました。 {先}", "INFO")
        if 設定.保存先:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(先).parent)))

    def 権限完了(self, 結果, 中止):
        self.監査結果.extend(結果)
        self.権限比較.表示(結果, self.権限条件)
        self.余白.setVisible(not 結果)
        self.未保存 = True
        self.ログ出力.setEnabled(True)
        失敗 = sum(r.判定 == "エラー" for r in 結果)
        状態 = "中止" if 中止 else "完了" if 結果 else "失敗"
        文 = f"{'権限確認' if self.確認のみ else '権限設定'}{状態}　{len(結果)} 件（エラー {失敗} 件）"
        if not self.確認のみ and self.権限試行.isChecked():
            文 += "　dry-run・未反映"
        self.権限ログ.append(文)
        self.記録("INFO", 文)
        self.通知.表示(文, "WARNING" if 中止 or 失敗 or not 結果 else "INFO")
        if self.親 and not self.親.処理中:
            self.親.statusBar().clearMessage()

    def 権限変更(self):
        if self.処理中:
            return

        元 = self.接続先[self.元.currentIndex()]
        行 = self.対象()
        相手 = self.付与先.text().strip()
        操作, 権限 = self.権限操作.currentText(), ", ".join(self.権限.選択値())
        試行 = self.権限試行.isChecked()
        先 = self.保存先 / "out"
        if not 行 or not 相手:
            return self.記録("WARN", "オブジェクト名と権限の付与先を入力してください。")
        if not 権限:
            return self.記録("WARN", "権限を1つ以上選択してください。")
        確認内容 = f"操作：{操作}\n権限：{権限}\n権限ロール：{相手}\n\n対象オブジェクト（{len(行)}件）\n" + "\n".join(行)
        if self.確認(元, 確認内容, 試行):
            self.確認のみ = False
            self.権限ログ元 = 行[0]
            試行表示 = "dry-run" if 試行 else "反映"
            self.権限条件 = f"{元.表示名}　{操作} {権限}　{相手}　{試行表示}"
            self.権限ログ.append(f"\n{datetime.now():%Y/%m/%d %H:%M:%S}　{self.権限条件}")
            self.開始(lambda log, c, p: inspection.権限を設定(元, 行, 相手, 操作, 権限, 試行, 先, log, c, p))

    def 現在権限を確認(self):
        if self.処理中:
            return
        行 = self.対象()
        if not 行:
            return self.記録("WARN", "オブジェクト名を入力してください。")
        元 = self.元.currentData()
        相手 = self.付与先.text().strip()
        self.確認のみ = True
        self.権限ログ元 = 行[0]
        self.権限条件 = f"{元.表示名}　現在の権限（読み取りのみ）"
        self.開始(lambda log, c, p: inspection.現在の権限(元, 行, 相手, log, c, p))

    def 移行(self, 確認のみ):
        if self.処理中:
            return
        元, 先 = self.元.currentData(), self.先.currentData()
        if 元 is None or 先 is None:
            return self.記録("WARN", "移行元と移行先を設定してください。")
        一覧 = self.行一覧()
        if not any(a or b for a, b, c in 一覧):
            return self.記録("WARN", "移行対象を入力してください。")
        if 確認のみ:
            return self.開始(lambda log, c, p: jobs.preview(db.connect, 元, 先, 一覧, self.上限, log, c, p))
        操作 = runner.Ops(
            extract=self.抽出.isChecked(),
            apply=self.反映.isChecked(),
            swap=self.入替.isChecked(),
            mode=swap.Mode(self.方式.currentText()),
            dry_run=self.試行.isChecked(),
            backup=self.BK.isChecked(),
            backup_mode=self.BK方式.currentText(),
        )
        if not any((操作.extract, 操作.apply, 操作.swap)):
            return self.記録("WARN", "操作を選んでください。")
        if 操作.swap and (元.認証 != "Windows" or 先.認証 != "Windows"):
            return self.記録("ERROR", "bcpによる入替はWindows認証の接続先で実行してください。")
        if not 操作.dry_run and not 操作.backup and not self.BK警告("BKなしで実行"):
            return
        設定 = self.親.設定 if self.親 else GUI設定()
        出力 = QFileDialog.getExistingDirectory(self.画面, "移行の出力先を選択", 設定.保存先 or str(self.保存先))
        if not 出力:
            return
        if (操作.apply or 操作.swap or (操作.backup and not 操作.dry_run)) and not self.確認(
            先, f"移行元 {元.server}\n{jobs._op_names(操作)}", 操作.dry_run
        ):
            return

        名前 = 結果フォルダ名(元.表示名, 設定.移行フォルダ名)

        def 実行(再確認):
            return lambda log, c, p: jobs.start(
                db.connect, 元, 先, 一覧, 操作, Path(出力), self.上限, 再確認, log, p, c, folder_name=名前
            )

        self.再開 = 実行(True)
        self.開始(実行(False))

    def 開始(self, 処理):
        if self.処理中:
            return
        self.結果を消す()
        self.通知を消す()
        self.操作.setEnabled(False)
        self.権限比較.setEnabled(False)
        if self.親 and not self.親.処理中:
            self.親.statusBar().showMessage(self.タブ.tabText(self.タブ.currentIndex()) + " を開始…")
        self.集計.setVisible(not self.親)
        self.集計.setText("比較中…" if self.比較先 else "処理中…")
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
        if self.親 and not self.親.処理中:
            self.親.statusBar().showMessage(f"{self.タブ.tabText(self.タブ.currentIndex())}　{済} / {全体}　{名前}")
        self.進捗.setRange(0, 全体)
        self.進捗.setValue(済)
        self.進捗.setToolTip(名前)
        self.集計.setText(("比較中  " if self.比較先 else "") + f"{済} / {全体}  {名前[:26]}")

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
        self.権限比較.setEnabled(True)
        self.専用.setEnabled(True)
        self.集計.show()
        self.作業欄.hide()
        if self.親 and not self.親.処理中:
            self.親.statusBar().clearMessage()
        self.集計.setText("結果")
        値 = 処理.結果
        if self.タブ.currentIndex() == 2:
            self.権限完了(値 or [], 処理.中止.is_set())
        if self.タブ.currentIndex() < 2:
            件数 = len(値 or [])
            失敗 = sum(any("取得エラー.txt" in r[k]["ファイル"] for k in ("基準", "比較対象") if k in r)
                     for r in 値 or [])
            状態 = ("中止" if 処理.中止.is_set() else "失敗" if not 件数 or 失敗 == 件数
                  else "一部成功" if 失敗 else "成功")
            if self.履歴記録:
                self.履歴記録(件数, 状態)
                self.履歴記録 = None
            名 = "比較" if self.比較先 else "取得"
            文 = 名 + (状態 if 状態 in ("中止", "失敗") else "完了") + f" {件数}件"
            if 失敗:
                文 += f"（エラー {失敗}件）"
            if self.比較先 and self.親 and not self.親.処理中:
                self.親.statusBar().showMessage(文)
        if self.終了時:
            終了, self.終了時 = self.終了時, None
            終了()
            return
        if self.接続変更:
            self.接続を更新()
            return
        if self.タブ.currentIndex() == 2:
            return
        if 処理.中止.is_set():
            return self.記録("WARN", "処理を停止しました。")
        if self.タブ.currentIndex() < 2:
            if 値:
                self.専用.表示(値)
                self.表示切替(True)
                self.記録("INFO", 文)
                self.通知.表示(文, "WARNING" if 失敗 else "INFO")
            return
        if isinstance(値, jobs.StartResult):
            if 値.summary:
                summary = 値.summary
                self.移行集計表.setRowCount(0)
                for row in summary.results:
                    行追加(self.移行集計表, row)
                self.移行集計表.show()
                self.通知.表示(f"移行{'中止' if summary.cancelled else '完了'}：成功 {summary.ok}・失敗 {summary.error}・スキップ {summary.skip}", "WARNING" if summary.error or summary.cancelled else "INFO")
            if 値.large:
                数, 上限 = 値.large
                if 実行確認(
                    self.画面, "大容量テーブル",
                    f"{上限:,}行を超えるテーブルが{数}件あります。続けますか？",
                    実行名="処理を続ける", 注意="データ量に応じて時間がかかる場合があります。",
                ):
                    self.開始(self.再開)
            return
        if isinstance(値, jobs.PreviewResult):
            if not 値.ok:
                return self.記録("WARN", 値.error)
            if self.移行比較 is None:
                self.移行比較 = 移行比較欄(self.親.設定 if self.親 else GUI設定())
                self.分割.insertWidget(0, self.移行比較)
                self.分割.setSizes([460, 115])
            self.移行比較.表示(値.items)
            self.表示切替(True)
            self.記録("INFO", self.移行比較.件数.text())
