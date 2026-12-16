"""SQLのファイル一覧とセル単位で選択できる表、左右の比較。"""

import csv
import io
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QHeaderView,
    QMenu,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..diff_rows import 差分項目
from ..preferences import GUI設定
from ..sql import report, snapshot
from .comparison_filter import 並び順一覧
from .comparison_list import 差分状態役割, 描画アイコン, 比較ツリー
from .diff_view import 差分ビュー
from .find_dialog import 一致範囲, 比較検索
from .git_controls import 絞り込みアイコン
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
        self.並び順 = QComboBox()
        self.並び順.addItems(並び順一覧)
        self.並び順.currentIndexChanged.connect(self.一覧更新)
        self.絞る = ボタン("絞り込み", self.絞り込み)
        self.絞る.setObjectName("gitCompact")
        self.絞る.setIcon(絞り込みアイコン(False))
        self.対象種別 = set()
        横並び(
            配置,
            self.件数,
            None,
            self.並び順,
            self.絞る,
            self.形式,
            ボタン("全ファイル出力", lambda: self.保存(False)),
            ボタン("HTML出力", lambda: self.保存(True)),
        )
        分割 = QSplitter()
        配置.addWidget(分割, 1)
        self.ツリー = 比較ツリー()
        self.ツリー.setHeaderLabel("オブジェクト / ファイル")
        self.ツリー.setIndentation(18)
        self.ツリー.currentItemChanged.connect(self.選ぶ)
        分割.addWidget(self.ツリー)
        self.右枠, 右 = パネル(余白=0)
        分割.addWidget(self.右枠)
        self.表枠 = 左右 = QSplitter()
        右.addWidget(左右)
        self.差分 = 差分ビュー(
            親.親.設定 if 親.親 else GUI設定(),
            lambda *_: None,
            絞り込み=True,
            操作を集約=True,
            単体=親.比較先 is None,
        )
        右.addWidget(self.差分)
        self.検索窓 = 比較検索(self, self.検索, 比較=親.比較先 is not None)
        self.検索窓.範囲.setCurrentIndex(0)
        self.検索移動中 = False
        self.一致 = []
        self.差分.操作バー.layout().insertWidget(0, ボタン("検索", self.検索を開く))
        for w in (self.差分, self.差分.別窓):
            QShortcut(
                QKeySequence.StandardKey.Find, w, self.検索を開く, context=Qt.WidgetWithChildrenShortcut
            )
        self.欄 = []
        for i in range(2):
            枠, 中 = パネル(余白=0)
            名前 = ラベル("")
            名前.setTextFormat(Qt.PlainText)
            名前.setWordWrap(True)
            横並び(中, 名前, ボタン("コピー", lambda _, n=i: self.コピー(n))).setStretch(0, 1)
            表 = SQL表()
            中.addWidget(表)
            左右.addWidget(枠)
            self.欄.append((枠, 名前, 表))
        分割.setSizes([285, 800])
        a, b = [x[2].verticalScrollBar() for x in self.欄]
        a.valueChanged.connect(b.setValue)
        b.valueChanged.connect(a.setValue)
        self.凡例 = ラベル("〇 付与　× 未付与　- 対象外　｜　オブジェクトに明示された権限を表示", "muted")
        配置.addWidget(self.凡例)

    def コピー(self, i):
        self.欄[i][2].コピー(全件=True)

    def 検索を開く(self):
        self.検索窓.show()
        self.検索窓.raise_()
        self.検索窓.語句.setFocus()
        self.検索窓.語句.selectAll()

    def 検索(self, 条件, 位置):
        if 位置 < 0:
            self.差分.検索結果を表示({})
            self.一致 = []
            return 0
        if 条件:
            正規, 全て, 対象 = 条件
            self.一致 = []
            for key in self.対象ファイル if 全て else [self.現在]:
                i, 名 = key
                組 = self.結果[i]
                if self.比較:
                    行一覧 = snapshot.表示行(組, 名)
                else:
                    本文 = snapshot.本文(組["基準"]["ファイル"][名])
                    行一覧 = (("同一", n, n, 文) for n, 文 in enumerate(本文.splitlines(), 1))
                self.一致.extend((key, 行, 左, 右) for 行, 左, 右 in 一致範囲(行一覧, 正規, 対象))
        if self.一致:
            key, 番号, 列, _ = self.一致[位置]
            self.検索移動中 = True
            try:
                if key[1].endswith(".json"):
                    self.形式.setCurrentIndex(1)
                self.ツリー.setCurrentItem(self.対象ファイル[key])
                self.差分.差分のみ.setChecked(False)
            finally:
                self.検索移動中 = False
            範囲 = {}
            for k, 行, 左, 右 in self.一致:
                if k == key:
                    範囲.setdefault(行, []).append((左, 右))
            self.差分.検索結果を表示(範囲)
            self.差分.検索位置へ移動(番号, 列)
        return len(self.一致)

    def 絞り込み(self):
        menu = QMenu(self)
        menu.addAction("すべて", lambda: self.種別変更(None))
        for k in sorted({self.情報(x)["種類"] for x in self.結果}):
            a = menu.addAction(snapshot.種類名.get(k, "取得不可"))
            a.setCheckable(True)
            a.setChecked(k in self.対象種別)
            a.triggered.connect(lambda _, 種=k: self.種別変更(種))
        menu.exec(self.絞る.mapToGlobal(self.絞る.rect().bottomLeft()))

    def 種別変更(self, 種):
        if 種:
            self.対象種別.symmetric_difference_update({種})
        else:
            self.対象種別.clear()
        self.絞る.setText(f"絞り込み ({len(self.対象種別)})" if self.対象種別 else "絞り込み")
        self.一覧更新()

    @staticmethod
    def 情報(組):
        return 組["比較対象"] if 組["基準"]["種類"] == "?" and "比較対象" in 組 else 組["基準"]

    def 表示(self, 結果):
        self.結果 = 結果
        self.比較 = "比較対象" in 結果[0]
        self.欄[1][0].setVisible(self.比較)
        for w in (self.差分.表示モードボタン, self.差分.次ボタン, self.差分.差分のみ):
            w.setVisible(self.比較)
        self.種別変更(None)

    def 一覧更新(self, *_):
        if not self.結果:
            return
        self.ツリー.clear()
        self.対象ファイル = {}
        順 = self.並び順.currentIndex()

        def キー(組):
            x = self.情報(組)
            return (
                x["名前"].casefold(),
                str(x.get("変更日時", "")),
                len(x["ファイル"].get("スクリプト.sql", "").encode("utf8")),
            )[順 // 2]

        変更 = 0
        for i, 組 in sorted(enumerate(self.結果), key=lambda p: キー(p[1]), reverse=順 in (1, 2, 4)):
            x = self.情報(組)
            種類 = x["種類"]
            if self.対象種別 and 種類 not in self.対象種別:
                continue
            名 = 組["入力"] if self.比較 else 組["基準"]["名前"]
            根 = QTreeWidgetItem(self.ツリー, [名])
            根.setIcon(0, 種別アイコン(種類))
            根.setToolTip(
                0,
                snapshot.種類名.get(種類, "取得不可")
                + "  "
                + 名
                + f"\n変更日時  {x.get('変更日時', '―')}\n定義サイズ  {len(x['ファイル'].get('スクリプト.sql', '').encode('utf8')):,} B",
            )
            for ファイル in snapshot.ファイル一覧(組):
                判定 = snapshot.状態(組, ファイル)
                子 = QTreeWidgetItem(根, [ファイル])
                子.setToolTip(0, ファイル + "  " + 判定)
                子.setData(0, 差分状態役割, 判定)
                拡張子 = ファイル.split(".")[-1]
                子.setIcon(
                    0,
                    描画アイコン(
                        {"sql": "SQL", "json": "{}"}.get(拡張子, "!"),
                        {"sql": "#3474be", "json": "#198575"}.get(拡張子, "#c75241"),
                        22,
                        self.devicePixelRatioF(),
                    ),
                )
                子.setData(0, Qt.UserRole + 8, (i, ファイル))
                self.対象ファイル[i, ファイル] = 子
                if 判定 and 判定 != "同じ":
                    変更 += 1

            根.setExpanded(True)
        self.件数.setText(
            f"{self.ツリー.topLevelItemCount()} 件"
            + (f"  /  差分・エラー {変更} ファイル" if self.比較 else "")
        )
        self.右枠.setVisible(bool(self.ツリー.topLevelItemCount()))
        if self.ツリー.topLevelItemCount():
            self.ツリー.setCurrentItem(self.ツリー.topLevelItem(0).child(0))

    def 選ぶ(self, 項目, *_):
        if not 項目:
            return
        if 項目.childCount():
            項目 = 項目.child(0)
        i, self.ファイル = 項目.data(0, Qt.UserRole + 8)
        self.現在 = i, self.ファイル
        self.組 = self.結果[i]
        self.形式.setVisible(self.ファイル.endswith(".json"))
        self.凡例.setVisible(self.ファイル == "権限.json")
        self.描画()

    def 描画(self, *_):
        if not self.結果:
            return
        名 = self.ファイル
        表示表 = 名.endswith(".json") and self.形式.currentIndex() == 0
        if not self.検索移動中:
            self.検索窓.条件変更()
        if 表示表:
            self.差分.別窓.close()
        self.表枠.setVisible(表示表)
        self.差分.setVisible(not 表示表)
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
            for i, x in enumerate(資料):
                _, 名前, 表 = self.欄[i]
                名前.setText((("基準  ", "比較対象  ")[i] if self.比較 else "") + x["名前"])
                色 = QColor(20, 176, 110, 55) if i else QColor(230, 80, 77, 55)
                表.設定(列, 値[i], 値[1 - i] if self.比較 else None, 色)
            return
        左, 右 = snapshot.本文(値[0]), snapshot.本文(値[-1])
        行 = tuple(snapshot.表示行(self.組, 名)) if self.比較 else None
        状態 = "変更" if 行 and any(r[0] != "同一" for r in 行) else "同一"
        パス = Path(self.組["入力"]) / 名
        self.差分.表示(
            差分項目(パス, 状態, "テキスト", 左, 右, 既存行=行),
            {},
            言語パス=Path(名),
            右原文=右.splitlines() if self.比較 else None,
        )
        self.差分.名前.setText("  ↔  ".join(x["名前"] for x in 資料) + "  /  " + 名)
        self.差分.集計.setVisible(self.比較)
        if self.比較 and self.差分.コード領域.currentIndex() == 0 and not hasattr(self, "初期分割"):
            self.初期分割 = True
            self.差分.表示を切り替える()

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
                report.HTML出力(パス, self.結果, 設定.アクセントカラー if 設定 else "#0065ce")
            else:
                report.全出力(パス, self.結果)
            self.親.記録("INFO", f"出力しました  {パス}")
            self.親.通知.表示(f"出力しました  {パス}", "INFO")
            if 設定 and (設定.HTMLを開く if html else 設定.比較フォルダを開く):
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(パス)))
        except (OSError, ValueError) as e:
            self.親.記録("ERROR", str(e))
