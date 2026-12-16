"""SQLのファイル一覧とセル単位で選択できる表、左右の比較。"""

import csv
import io
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QHeaderView,
    QPlainTextEdit,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..sql import report, snapshot
from .animated_widgets import チェックボックス
from .widgets import パネル, ボタン, ラベル, 横並び


class SQL表(QTableWidget):
    def __init__(self):
        super().__init__()
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setSectionsClickable(True)
        self.verticalHeader().setSectionsClickable(True)
        self.setCornerButtonEnabled(True)
        self.setWordWrap(False)
        self.setToolTip("Ctrl+C  値のみ　／　Ctrl+Shift+C  見出し付き")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_C and e.modifiers() in (
            Qt.ControlModifier,
            Qt.ControlModifier | Qt.ShiftModifier,
        ):
            self.コピー(bool(e.modifiers() & Qt.ShiftModifier))
            e.accept()
            return
        super().keyPressEvent(e)

    def コピー(self, ヘッダー=False, 全件=False):
        選択 = {(x.row(), x.column()) for x in self.selectedIndexes()}
        if not 選択 and not 全件:
            return
        行 = sorted({i for i, j in 選択}) if 選択 else range(self.rowCount())
        列 = sorted({j for i, j in 選択}) if 選択 else range(self.columnCount())
        出力 = io.StringIO()
        writer = csv.writer(出力, delimiter="\t", lineterminator="\n")
        if ヘッダー:
            writer.writerow([self.horizontalHeaderItem(j).text() for j in 列])
        for i in 行:
            writer.writerow([self.item(i, j).text() if not 選択 or (i, j) in 選択 else "" for j in 列])
        QApplication.clipboard().setText(出力.getvalue().removesuffix("\n"))

    def 設定(self, 列, データ, 比較, 色):
        self.clear()
        self.setColumnCount(len(列))
        self.setHorizontalHeaderLabels(列)
        self.setRowCount(len(データ))
        for i, r in enumerate(データ):
            for j, k in enumerate(列):
                cell = QTableWidgetItem(str(r.get(k, "")))
                if 比較 is not None and (i >= len(比較) or r.get(k) != 比較[i].get(k)):
                    cell.setBackground(色)
                self.setItem(i, j, cell)
        self.resizeColumnsToContents()
        for i in range(len(列)):
            self.setColumnWidth(i, min(480, self.columnWidth(i) + 12))


def 種別アイコン(種類):
    絵 = QPixmap(56, 44)
    絵.fill(Qt.transparent)
    p = QPainter(絵)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor({"U": "#19726e", "P": "#386bb6", "V": "#87609e"}.get(種類, "#596787")))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(0, 0, 56, 44, 9, 9)
    font = p.font()
    font.setPixelSize(25)
    font.setBold(True)
    p.setFont(font)
    p.setPen(Qt.white)
    p.drawText(絵.rect(), Qt.AlignCenter, 種類)
    p.end()
    return QIcon(絵)


class 結果画面(QWidget):
    def __init__(self, 親):
        super().__init__()
        self.親 = 親
        self.結果 = []
        配置 = QVBoxLayout(self)
        配置.setContentsMargins(0, 0, 0, 0)
        self.件数 = ラベル("")
        self.形式 = QComboBox()
        self.形式.addItems(["表", "JSON"])
        self.形式.currentIndexChanged.connect(self.描画)
        self.差分のみ = チェックボックス("差分のみ")
        self.差分のみ.toggled.connect(self.描画)
        横並び(
            配置,
            self.件数,
            None,
            self.差分のみ,
            self.形式,
            ボタン("全ファイル出力", lambda: self.保存(False)),
            ボタン("HTML出力", lambda: self.保存(True)),
        )
        分割 = QSplitter()
        配置.addWidget(分割, 1)
        self.ツリー = QTreeWidget()
        self.ツリー.setHeaderLabels(["オブジェクト / ファイル", "状態"])
        self.ツリー.setIconSize(QSize(26, 21))
        self.ツリー.setIndentation(14)
        self.ツリー.header().setStretchLastSection(False)
        self.ツリー.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.ツリー.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.ツリー.currentItemChanged.connect(self.選ぶ)
        分割.addWidget(self.ツリー)
        左右 = QSplitter()
        分割.addWidget(左右)
        self.欄 = []
        for i in range(2):
            枠, 中 = パネル(余白=0)
            名前 = ラベル("")
            名前.setTextFormat(Qt.PlainText)
            名前.setWordWrap(True)
            横並び(中, 名前, ボタン("コピー", lambda _, n=i: self.コピー(n))).setStretch(0, 1)
            表 = SQL表()
            本文 = QPlainTextEdit(readOnly=True)
            本文.setLineWrapMode(QPlainTextEdit.NoWrap)
            本文.setStyleSheet(
                "QPlainTextEdit {font-family: Consolas, 'BIZ UDゴシック', monospace; font-size:14px;}"
            )
            中.addWidget(表)
            中.addWidget(本文)
            左右.addWidget(枠)
            self.欄.append((枠, 名前, 表, 本文))
        分割.setSizes([270, 800])
        for j in (2, 3):
            a, b = [x[j].verticalScrollBar() for x in self.欄]
            a.valueChanged.connect(b.setValue)
            b.valueChanged.connect(a.setValue)
        self.凡例 = ラベル("〇 付与　× 未付与　- 対象外　｜　オブジェクトに明示された権限を表示", "muted")
        配置.addWidget(self.凡例)

    def コピー(self, i):
        _, _, 表, 文 = self.欄[i]
        if 表.isVisible():
            表.コピー(全件=True)
        else:
            QApplication.clipboard().setText(文.toPlainText())

    def 表示(self, 結果):
        self.ツリー.clear()
        self.結果 = 結果
        self.比較 = "比較対象" in 結果[0]
        self.ツリー.setColumnHidden(1, not self.比較)
        self.欄[1][0].setVisible(self.比較)
        変更 = 0
        for i, 組 in enumerate(結果):
            名 = 組["入力"] if self.比較 else 組["基準"]["名前"]
            種類 = 組["基準"]["種類"]
            if 種類 == "?":
                種類 = 組.get("比較対象", {}).get("種類", "?")
            根 = QTreeWidgetItem(self.ツリー, [名])
            根.setIcon(0, 種別アイコン(種類))
            根.setToolTip(0, snapshot.種類名.get(種類, "取得不可") + "  " + 名)
            for ファイル in snapshot.ファイル一覧(組):
                判定 = snapshot.状態(組, ファイル)
                子 = QTreeWidgetItem(根, [ファイル, 判定])
                子.setData(0, Qt.UserRole, (i, ファイル))
                if 判定 and 判定 != "同じ":
                    変更 += 1
                    子.setForeground(1, QColor("#d07824"))
            根.setExpanded(True)
        self.件数.setText(f"{len(結果)} 件" + (f"  /  差分・エラー {変更} ファイル" if self.比較 else ""))
        self.ツリー.setCurrentItem(self.ツリー.topLevelItem(0).child(0))

    def 選ぶ(self, 項目, *_):
        if not 項目:
            return
        if 項目.childCount():
            項目 = 項目.child(0)
        i, self.ファイル = 項目.data(0, Qt.UserRole)
        self.組 = self.結果[i]
        self.形式.setVisible(self.ファイル.endswith(".json"))
        self.凡例.setVisible(self.ファイル == "権限.json")
        self.描画()

    def 描画(self, *_):
        if not self.結果:
            return
        名 = self.ファイル
        表示表 = 名.endswith(".json") and self.形式.currentIndex() == 0
        self.差分のみ.setVisible(self.比較 and not 表示表)
        資料 = [self.組[k] for k in ("基準", "比較対象") if k in self.組]
        値 = [x["ファイル"].get(名, [] if 表示表 else "") for x in 資料]
        if 表示表:
            列 = report.見出し(名, sum(値, []))
            if self.比較:
                キー = 列[0]
                順 = list(dict.fromkeys(r[キー] for 行 in 値 for r in 行))
                for i, 行 in enumerate(値):
                    辞書 = {r[キー]: r for r in 行}
                    値[i] = [辞書.get(k, {}) for k in 順]
        elif self.比較:
            差分 = [
                r for r in snapshot.差分行(self.組, 名) if r[0] != "equal" or not self.差分のみ.isChecked()
            ]
        for i, x in enumerate(資料):
            _, 名前, 表, 文 = self.欄[i]
            名前.setText((("基準  ", "比較対象  ")[i] if self.比較 else "") + x["名前"])
            表.setVisible(表示表)
            文.setVisible(not 表示表)
            色 = QColor(20, 176, 110, 55) if i else QColor(230, 80, 77, 55)
            if 表示表:
                表.設定(列, 値[i], 値[1 - i] if self.比較 else None, 色)
                continue
            if not self.比較:
                文.setPlainText(snapshot.本文(値[i]))
                continue
            文.setPlainText("\n".join(r[i + 1] for r in 差分) if 差分 else "差分なし")
            印 = []
            for n, r in enumerate(差分):
                if r[0] == "equal":
                    continue
                s = QTextEdit.ExtraSelection()
                s.cursor = QTextCursor(文.document().findBlockByNumber(n))
                s.format.setProperty(QTextFormat.FullWidthSelection, True)
                s.format.setBackground(色)
                印.append(s)
            文.setExtraSelections(印)

    def 保存(self, html):
        設定 = self.親.親.設定 if self.親.親 else None
        既定 = Path(設定.保存先 if 設定 and 設定.保存先 else Path.home() / "Documents")
        名前 = ("SQL比較" if self.比較 else "SQL定義") + "_" + datetime.now().strftime("%Y%m%d_%H%M%S")
        if html:
            先, _ = QFileDialog.getSaveFileName(
                self, "HTML出力", str(既定 / (名前 + ".html")), "HTML (*.html)"
            )
        else:
            先 = QFileDialog.getExistingDirectory(self, "保存先の親フォルダー", str(既定))
        if not 先:
            return
        パス = Path(先) if html else Path(先) / 名前
        try:
            if html:
                report.HTML出力(パス, self.結果)
            else:
                report.全出力(パス, self.結果)
            self.親.記録("INFO", f"出力しました  {パス}")
            self.親.通知.表示(f"出力しました  {パス}", "INFO")
            if 設定 and (設定.HTMLを開く if html else 設定.比較フォルダを開く):
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(パス)))
        except (OSError, ValueError) as e:
            self.親.記録("ERROR", str(e))
