"""SQLのファイル一覧とセル単位で選択できる表、左右の比較。"""

import csv
import io
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QUrl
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
    QFileDialog,
    QHeaderView,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..diff_rows import 差分項目
from ..paths import HTML出力名, 結果フォルダ名
from ..preferences import GUI設定
from ..sql import report, snapshot
from .animated_widgets import チェックボックス
from .comparison_filter import 一覧操作
from .comparison_list import 差分状態役割, 比較ツリー
from .diff_view import 差分ビュー
from .find_dialog import 一致範囲, 比較検索
from .icon_button import draw_icon, icon, 丸アイコンボタン
from .output_dialog import OutputButton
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


def 表を揃える(列, 値):
    キー = 列[0]
    順 = list(dict.fromkeys(r[キー] for 行 in 値 for r in 行))
    for i, 行 in enumerate(値):
        辞書 = {r[キー]: r for r in 行}
        値[i] = [辞書.get(k, {}) for k in 順]
    return {i for i, (a, b) in enumerate(zip(*値)) if a != b}


class 権限比較欄(QWidget):
    def __init__(self):
        super().__init__()
        配置 = QVBoxLayout(self)
        配置.setContentsMargins(0, 0, 0, 0)
        self.説明 = ラベル("", "muted")
        self.説明.setTextFormat(Qt.PlainText)
        self.説明.setWordWrap(True)
        # エラー詳細は通知とオブジェクトのツールチップへ集約する。
        self.説明.hide()
        self.指定ロール = チェックボックス("指定ロールのみ表示")
        self.指定ロール.setChecked(True)
        self.指定ロール.toggled.connect(self.一覧更新)
        self.対象ロール = set()
        配置.addWidget(self.指定ロール)
        分割 = QSplitter()
        配置.addWidget(分割, 1)
        self.一覧 = QListWidget()
        self.一覧.currentRowChanged.connect(self.描画)
        分割.addWidget(self.一覧)
        self.表 = []
        self.表枠 = []
        for 名前 in ("変更前", "変更後"):
            枠, 中 = パネル(余白=0)
            表 = SQL表()
            見出し = ラベル(名前, "section")
            横並び(中, 見出し, None, ボタン("コピー", lambda _, t=表: t.コピー(True, True), 説明="選択セルまたはテーブル全体を見出し付きでコピーします。"))
            中.addWidget(表)
            self.表.append((見出し, 表))
            self.表枠.append(枠)
            分割.addWidget(枠)
        分割.setSizes([210, 420, 420])
        for 方向 in ("verticalScrollBar", "horizontalScrollBar"):
            a, b = [getattr(t, 方向)() for _, t in self.表]
            a.valueChanged.connect(b.setValue)
            b.valueChanged.connect(a.setValue)
        self.表示([], "")

    def 表示(self, 結果, 条件):
        self.結果 = 結果
        self.条件 = 条件
        self.一覧更新()
        self.setVisible(bool(結果))
        if 結果:
            self.一覧.setCurrentRow(0)
        else:
            self.説明.clear()
            for _, 表 in self.表:
                表.setRowCount(0)

    def ロールを設定(self, text):
        self.対象ロール = {x.strip().casefold() for x in text.split(",") if x.strip()}
        if hasattr(self, "結果"):
            self.一覧更新()

    def 対象データ(self, 行):
        def 対象(値):
            return [r for r in (値 or []) if not self.指定ロール.isChecked() or str(r.get("ロール名", "")).casefold() in self.対象ロール]
        return [対象(行.変更前), 対象(行.変更後)]

    def 一覧更新(self, *_):
        if not hasattr(self, "結果"):
            return
        現在 = self.一覧.currentRow()
        self.一覧.clear()
        self.差分有無 = []
        for 行 in self.結果:
            前, 後 = self.対象データ(行)
            変更 = 行.変更後 is not None and {r.get("ロール名"): r for r in 前} != {r.get("ロール名"): r for r in 後}
            self.差分有無.append(変更)
            状態 = 行.判定 if 行.判定 in ("エラー", "中止", "確認済み") else ("差分あり" if 変更 else "差分なし")
            item = QListWidgetItem(行.名前)
            item.setIcon(権限状態アイコン(行.判定))
            item.setToolTip(f"{行.名前}\n{行.判定} / {状態}\n{行.詳細}")
            item.setData(Qt.AccessibleTextRole, f"{行.名前} {行.判定} {状態}")
            self.一覧.addItem(item)
        if self.結果:
            self.一覧.setCurrentRow(min(max(0, 現在), len(self.結果) - 1))

    def 描画(self, i):
        if i < 0 or i >= len(self.結果):
            return
        行 = self.結果[i]
        値 = self.対象データ(行)
        列 = report.見出し("権限.json", 値[0] + 値[1])
        表を揃える(列, 値)
        for n, (見出し, 表) in enumerate(self.表):
            名前 = ("変更前", "変更後（試行・未反映）" if 行.判定 == "ROLLBACK" else "変更後")[n]
            取得済み = (行.変更前, 行.変更後)[n] is not None
            見出し.setText(名前 if 取得済み else 名前 + "（未取得）")
            if n == 1 and 行.判定 == "確認済み":
                見出し.setText("変更後（読み取りのみ）")
            self.表枠[n].setEnabled(n == 0 or 行.判定 != "確認済み")
            self.表枠[n].setStyleSheet(
                "QWidget { background-color: palette(midlight); }"
                if n == 1 and 行.判定 == "確認済み" else ""
            )
            色 = QColor(20, 176, 110, 55) if n else QColor(230, 80, 77, 55)
            表.設定(列, 値[n] if 取得済み else [], 値[1 - n] if 行.変更後 is not None else None, 色)
        for i in range(len(列)):
            幅 = max(表.columnWidth(i) for _, 表 in self.表)
            for _, 表 in self.表:
                表.setColumnWidth(i, 幅)


def 権限状態アイコン(状態):
    絵 = QPixmap(40, 40)
    絵.setDevicePixelRatio(2)
    絵.fill(Qt.transparent)
    p = QPainter(絵)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#dc3545" if 状態 == "エラー" else "#b57912" if 状態 == "中止" else "#13874b"))
    p.drawEllipse(QRectF(0, 0, 20, 20))
    draw_icon(p, "xmark" if 状態 == "エラー" else "minus" if 状態 == "中止" else "check", "#ffffff", QRectF(4, 4, 12, 12))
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
        self.比較 = 親.比較先 is not None
        self.現在 = None
        self.対象ファイル = {}
        self.変更行 = set()
        設定 = 親.親.設定 if 親.親 else GUI設定()
        self.並び順, self.絞る = 一覧操作(設定, self.絞り込み)
        self.並び順.currentIndexChanged.connect(self.一覧更新)
        self.絞る.setToolTip("オブジェクトの種類で絞り込みます")
        self.全件 = チェックボックス("すべてのファイルを表示")
        self.全件.setChecked(not self.比較)
        self.全件.setVisible(self.比較)
        self.全件.setToolTip("差分のないファイルも一覧に含めます。" if self.比較 else "定義取得ではすべてのファイルを表示します。")
        self.全件.toggled.connect(self.一覧更新)
        self.対象種別 = set()
        self.HTMLボタン = OutputButton("HTML出力", lambda folder: self.保存(True, folder))
        self.HTMLボタン.setObjectName("accent")
        全出力 = OutputButton("全ファイル出力", lambda folder: self.保存(False, folder))
        横並び(配置, None, 全出力, self.HTMLボタン)
        横並び(配置, self.並び順, self.絞る, self.全件, None, self.件数)
        分割 = QSplitter()
        配置.addWidget(分割, 1)
        self.ツリー = 比較ツリー()
        self.件数を更新()
        self.ツリー.setContextMenuPolicy(Qt.CustomContextMenu)
        self.ツリー.customContextMenuRequested.connect(self.名前メニュー)
        分割.setChildrenCollapsible(False)
        self.ツリー.setMinimumWidth(140)
        self.ツリー.setIndentation(18)
        self.ツリー.currentItemChanged.connect(self.選ぶ)
        分割.addWidget(self.ツリー)
        self.右枠, 右 = パネル(余白=0)
        分割.addWidget(self.右枠)
        self.表枠 = 左右 = QSplitter()
        self.差分 = 差分ビュー(
            設定,
            None,
            絞り込み=True,
            操作を集約=True,
            単体=親.比較先 is None,
        )
        右.addWidget(self.差分)
        self.差分.操作領域.layout().addWidget(左右, 1)
        self.差分.巡回を設定(lambda: self.現在, self.次のファイルを選ぶ)
        for 名前 in (self.差分.名前, self.差分.別窓名前):
            名前.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.形式, self.形式選択 = self.差分.形式切替を作る(lambda _: self.描画())
        self.形式選択.button(1).setChecked(True)
        self.検索ボタン = 丸アイコンボタン("magnifying-glass", "比較内を検索 (Ctrl+F)" if self.比較 else "検索 (Ctrl+F)",
                                    self.検索を開く, 白背景=True)
        self.表示区切り, self.言語区切り = self.差分.検索操作を配置(self.検索ボタン)
        self.差分.差分のみ.setToolTip("変更・追加・削除された行だけを表示します。")
        self.差分.差分のみ.toggled.connect(self.表を絞る)
        self.差分.別窓.finished.connect(self.別窓を戻す)
        self.検索窓 = 比較検索(self, self.検索, 比較=親.比較先 is not None)
        self.検索窓.範囲.setCurrentIndex(0)
        self.検索移動中 = False
        self.一致 = []
        for w in (self, self.差分.別窓):
            QShortcut(
                QKeySequence.StandardKey.Find, w, self.検索を開く, context=Qt.WidgetWithChildrenShortcut
            )
        self.欄 = []
        for i in range(2):
            枠, 中 = パネル(余白=0)
            名前 = ラベル("")
            名前.setTextFormat(Qt.PlainText)
            名前.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            名前.setWordWrap(True)
            横並び(中, 名前, ボタン("コピー", lambda _, n=i: self.コピー(n), 説明="選択セルをコピーします。未選択ならテーブル全体をコピーします。")).setStretch(0, 1)
            表 = SQL表()
            中.addWidget(表)
            左右.addWidget(枠)
            self.欄.append((枠, 名前, 表))
        分割.setStretchFactor(1, 1)
        分割.setSizes([285, 700])
        a, b = [x[2].verticalScrollBar() for x in self.欄]
        a.valueChanged.connect(b.setValue)
        b.valueChanged.connect(a.setValue)
        self.凡例 = ラベル("〇 付与　× 未付与　- 対象外　｜　オブジェクトに明示された権限を表示", "muted")
        配置.addWidget(self.凡例)

    def 件数を更新(self):
        件数 = self.ツリー.topLevelItemCount()
        self.ツリー.setHeaderLabel(f"オブジェクト（{件数}） / 出力ファイル（{len(self.対象ファイル)}）")
        全数 = sum(len(snapshot.ファイル一覧(組)) for 組 in self.結果)
        self.ツリー.headerItem().setToolTip(0, f"絞り込み前　オブジェクト（{len(self.結果)}） / 出力ファイル（{全数}）")

    def 名前メニュー(self, 点):
        項目 = self.ツリー.itemAt(点)
        if not 項目:
            return
        名前 = 項目.text(0)
        メニュー = QMenu(self)
        操作 = "フォルダ名をコピー" if 項目.parent() is None else "ファイル名をコピー"
        メニュー.addAction(icon("copy"), 操作, lambda: QApplication.clipboard().setText(名前))
        メニュー.exec(self.ツリー.viewport().mapToGlobal(点))
        メニュー.deleteLater()

    def 次のファイルを選ぶ(self):
        一覧 = list(self.対象ファイル)
        if len(一覧) < 2 or self.現在 not in 一覧:
            return False
        次 = 一覧[(一覧.index(self.現在) + 1) % len(一覧)]
        self.ツリー.setCurrentItem(self.対象ファイル[次])
        return True

    def 別窓を戻す(self):
        if not self.表枠.isHidden():
            self.差分.別窓ボタン.setEnabled(True)

    def 表を絞る(self):
        if self.表枠.isHidden() or not self.比較:
            return
        for _, _, 表 in self.欄:
            for i in range(表.rowCount()):
                表.setRowHidden(i, self.差分.差分のみ.isChecked() and i not in self.変更行)

    def クリア(self):
        self.検索窓.close()
        self.検索窓.語句.clear()
        self.検索窓.範囲.setCurrentIndex(0)
        self.検索窓.詳細.setChecked(False)
        self.検索窓.ワイルドカード.setChecked(True)
        self.検索窓.大小文字.setChecked(False)
        self.検索窓.単語.setChecked(False)
        self.差分.言語.選択済み.clear()
        self.差分.別窓.close()
        self.結果 = []
        self.現在 = self.組 = self.ファイル = None
        self.対象ファイル.clear()
        self.ツリー.clear()
        self.件数を更新()
        self.件数.clear()
        self.並び順.setCurrentIndex(0)
        self.形式選択.button(1).setChecked(True)
        self.差分.差分のみ.setChecked(False)
        self.種別変更(None)
        self.差分.案内を表示("")
        for _, 名前, 表 in self.欄:
            名前.clear()
            表.clear()
            表.setRowCount(0)
        self.凡例.hide()
        self.右枠.hide()

    def コピー(self, i):
        self.欄[i][2].コピー(全件=True)

    def 検索を開く(self):
        if not self.現在:
            return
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
                    self.形式選択.button(0).setChecked(True)
                    if key == self.現在 and not self.表枠.isHidden():
                        self.描画()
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
        menu.deleteLater()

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
        self.現在 = None
        self.欄[1][0].setVisible(self.比較)
        for w in (self.差分.表示モードボタン, self.差分.次ボタン, self.差分.差分のみ):
            w.setVisible(self.比較)
        self.種別変更(None)

    def 一覧更新(self, *_):
        if not self.結果:
            return
        self.検索窓.条件変更()
        self.差分.巡回をリセット()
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
            根 = QTreeWidgetItem([名])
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
                if 判定 == "同じ" and not self.全件.isChecked():
                    continue
                子 = QTreeWidgetItem(根, [ファイル])
                子.setToolTip(0, ファイル + "  " + 判定)
                子.setData(0, 差分状態役割, 判定)
                子.setData(0, Qt.UserRole + 8, (i, ファイル))
                self.対象ファイル[i, ファイル] = 子
                if 判定 and 判定 != "同じ":
                    変更 += 1

            if 根.childCount():
                self.ツリー.addTopLevelItem(根)
                根.setExpanded(True)
        self.件数を更新()
        件数 = self.ツリー.topLevelItemCount()
        self.件数.setText(f"差分・エラー {変更} ファイル" if self.比較 else "")
        self.右枠.setVisible(bool(件数))
        if 件数:
            self.ツリー.setCurrentItem(self.対象ファイル.get(self.現在, self.ツリー.topLevelItem(0).child(0)))
        else:
            self.現在 = None
            self.検索窓.close()
            self.凡例.hide()
            self.件数.setText("差分はありません。" if self.比較 and not self.全件.isChecked() else "表示するファイルがありません。")

    def 選ぶ(self, 項目, *_):
        if not 項目:
            return
        if 項目.childCount():
            項目 = 項目.child(0)
        i, self.ファイル = 項目.data(0, Qt.UserRole + 8)
        self.差分.巡回をリセット()
        self.現在 = i, self.ファイル
        self.組 = self.結果[i]
        self.形式.setVisible(self.ファイル.endswith(".json"))
        self.凡例.setVisible(self.ファイル == "権限.json")
        self.描画()

    def 描画(self, *_):
        if not self.現在:
            return
        名 = self.ファイル
        表示表 = 名.endswith(".json") and self.形式選択.checkedId() == 1 and not self.差分.巡回による選択
        if not self.検索移動中:
            self.検索窓.条件変更()
        if self.差分.巡回による選択 and 名.endswith(".json"):
            self.形式選択.button(0).setChecked(True)
        self.表枠.setVisible(表示表)
        self.差分.コード領域.setVisible(not 表示表)
        self.差分.コード操作を表示(not 表示表)
        self.差分.別窓ボタン.show()
        self.差分.表示モードボタン.setVisible(self.比較 and not 表示表)
        self.差分.次ボタン.setVisible(self.比較 and not 表示表)
        self.表示区切り.setVisible(self.比較 and not 表示表)
        self.言語区切り.setVisible(not 表示表)
        if not self.比較:
            self.差分.統合コピー.hide()
        資料 = [self.組[k] for k in ("基準", "比較対象") if k in self.組]
        見出し = "  ↔  ".join(x["名前"] for x in 資料) + "  /  " + 名
        self.差分.別窓集計.setVisible(self.比較 and not 表示表)
        self.差分.集計.setVisible(self.比較 and not 表示表)
        値 = [x["ファイル"].get(名, [] if 表示表 else "") for x in 資料]
        if 表示表:
            self.見出しを表示(見出し)
            self.差分.別窓ボタン.setEnabled(True)
            列 = report.見出し(名, sum(値, []))
            if self.比較:
                self.変更行 = 表を揃える(列, 値)
            for i, x in enumerate(資料):
                _, 名前, 表 = self.欄[i]
                名前.setText((("基準  ", "比較対象  ")[i] if self.比較 else "") + x["名前"])
                色 = QColor(20, 176, 110, 55) if i else QColor(230, 80, 77, 55)
                表.設定(列, 値[i], 値[1 - i] if self.比較 else None, 色)
            self.表を絞る()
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
        self.見出しを表示(見出し)
        if self.比較 and self.差分.コード領域.currentIndex() == 0 and not hasattr(self, "初期分割"):
            self.初期分割 = True
            self.差分.表示を切り替える()

    def 見出しを表示(self, 見出し):
        self.差分.名前.setText(見出し)
        self.差分.別窓名前.setText(見出し)
        self.差分.別窓.setWindowTitle(見出し + " — VBA2SRC")

    def 保存(self, html, folder=None):
        設定 = self.親.親.設定 if self.親.親 else GUI設定()
        既定 = Path(設定.保存先 or Path.home() / "Documents")
        元 = self.結果[0]["入力"]
        if html:
            名前 = HTML出力名(元, 設定.SQL比較HTML名 if self.比較 else 設定.SQL定義HTML名)
        else:
            名前 = 結果フォルダ名(元, 設定.SQL比較フォルダ名 if self.比較 else 設定.SQL定義フォルダ名)
        if folder is not None:
            先 = Path(folder)
        elif html:
            先, _ = QFileDialog.getSaveFileName(
                self, "HTML出力", str(既定 / 名前), "HTML (*.html)"
            )
        else:
            先 = QFileDialog.getExistingDirectory(self, "保存先の親フォルダー", str(既定))
        if not 先:
            return
        パス = Path(先) if html else Path(先) / 名前
        try:
            if html:
                if folder is not None:
                    from ..comparison_export import html_path

                    パス = html_path(先, 名前)
                try:
                    report.HTML出力(パス, self.結果, 設定.アクセントカラー,
                                  (設定.表の差分のみ, 設定.コードの差分のみ))
                except (OSError, ValueError):
                    if folder is not None:
                        パス.unlink(missing_ok=True)
                    raise
            else:
                番号 = 0
                while パス.exists():
                    番号 += 1
                    パス = Path(先) / f"{名前}_{番号:03d}"
                report.全出力(パス, self.結果)
            self.親.記録("INFO", f"出力しました  {パス}")
            self.親.通知.表示(f"出力しました  {パス}", "INFO")
            if self.親.親 and (設定.HTMLを開く if html else 設定.比較フォルダを開く):
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(パス)))
        except (OSError, ValueError) as e:
            self.親.記録("ERROR", str(e))
