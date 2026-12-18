"""移行前の確認。移行先を左、移行元を右にそろえて表示する。"""

import json
from collections import Counter
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..diff_rows import 差分項目
from ..sql import snapshot
from .animated_widgets import タブウィジェット, チェックボックス
from .diff_view import 差分ビュー
from .sql_results import SQL表, 種別アイコン
from .widgets import パネル, ボタン, ラベル, 横並び


def セル値(値):
    if 値 is None:
        return "NULL"
    if isinstance(値, bytes):
        return "0x" + 値.hex()
    if isinstance(値, str):
        return json.dumps(値, ensure_ascii=False)
    return str(値)


class 移行比較欄(QWidget):
    def __init__(self, 設定):
        super().__init__()
        配置 = QVBoxLayout(self)
        配置.setContentsMargins(0, 0, 0, 0)
        self.結果 = []
        self.件数 = ラベル("")
        self.絞る = チェックボックス("差分・エラーのみ")
        self.絞る.setToolTip("同一のオブジェクトを隠します。")
        self.絞る.toggled.connect(self.絞り込み)
        横並び(配置, self.絞る, self.件数, None)
        分割 = QSplitter()
        分割.setChildrenCollapsible(False)
        配置.addWidget(分割, 1)
        self.一覧 = 表 = QTableWidget(0, 3)
        表.setHorizontalHeaderLabels(["オブジェクト", "種類", "状態"])
        表.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        表.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        表.setWordWrap(False)
        表.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        表.setColumnWidth(2, 表.fontMetrics().horizontalAdvance("エラー") + 38)
        表.verticalHeader().hide()
        表.setEditTriggers(QAbstractItemView.NoEditTriggers)
        表.setSelectionBehavior(QAbstractItemView.SelectRows)
        表.setSelectionMode(QAbstractItemView.SingleSelection)
        表.currentCellChanged.connect(self.選択)
        分割.addWidget(表)
        self.右, 右 = パネル(余白=0)
        分割.addWidget(self.右)
        分割.setSizes([300, 720])
        self.対象 = ラベル("")
        self.対象.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.対象.setWordWrap(True)
        右.addWidget(self.対象)
        self.タブ = タブウィジェット(ページ演出=False)
        右.addWidget(self.タブ, 1)
        データ, 枠 = パネル(余白=6)
        self.タブ.addTab(データ, "データ差分")
        self.件数内訳 = ラベル("", "section")
        self.件数内訳.setWordWrap(True)
        枠.addWidget(self.件数内訳)
        self.概要 = ラベル("", "muted")
        self.概要.setWordWrap(True)
        枠.addWidget(self.概要)
        左右 = QSplitter()
        枠.addWidget(左右, 1)
        self.表 = []
        self.見出し = []
        for 側 in ("移行先", "移行元"):
            欄, 中 = パネル(余白=0)
            名前 = ラベル("")
            値 = SQL表()
            コピー = ボタン("コピー", lambda _, t=値: t.コピー(全件=True))
            コピー.setToolTip(f"{側}の選択セルをコピーします。未選択なら表示中の全行をコピーします。")
            横並び(中, 名前, None, コピー)
            中.addWidget(値)
            左右.addWidget(欄)
            self.表.append(値)
            self.見出し.append(名前)
        for a, b in (self.表, self.表[::-1]):
            a.verticalScrollBar().valueChanged.connect(b.verticalScrollBar().setValue)
            a.horizontalScrollBar().valueChanged.connect(b.horizontalScrollBar().setValue)
        self.差分 = 差分ビュー(設定, None, 絞り込み=True)
        self.タブ.addTab(self.差分, "定義")
        self.差分.表示を切り替える()
        self.差分.差分のみ.setToolTip("定義の変更行だけを表示します。")

    def クリア(self):
        self.差分.別窓.close()
        self.結果 = []
        self.対象.clear()
        self.一覧.setRowCount(0)
        self.差分.案内を表示("")
        for 表 in self.表:
            表.setRowCount(0)

    def 表示(self, 結果):
        self.結果 = 結果
        表 = self.一覧
        表.setRowCount(len(結果))
        件数 = Counter(r["diff"] for r in 結果)
        self.件数.setText(f"全 {len(結果)} 件　" + "　".join(f"{k} {n}" for k, n in 件数.items()))
        for i, r in enumerate(結果):
            種類 = r["kind"]
            名前 = QTableWidgetItem(種別アイコン(種類), r["name"])
            名前.setToolTip(f"移行元  {r['src']}\n移行先  {r['dst']}")
            表.setItem(i, 0, 名前)
            種 = QTableWidgetItem(種類)
            種.setToolTip(snapshot.種類名.get(種類, "取得不可"))
            表.setItem(i, 1, 種)
            状態 = QTableWidgetItem(r["diff"])
            色 = {"変更": "#dca20c", "新規": "#16b16a", "エラー": "#ef5050"}.get(r["diff"])
            if 色:
                背景 = QColor(色)
                背景.setAlpha(60)
                状態.setBackground(背景)
            表.setItem(i, 2, 状態)
        if self.絞る.isChecked() and 件数["同一"] == len(結果):
            self.絞る.setChecked(False)
        else:
            self.絞り込み()

    def 絞り込み(self):
        候補 = []
        for i, r in enumerate(self.結果):
            同一 = r["diff"] == "同一"
            隠す = 同一 and self.絞る.isChecked()
            self.一覧.setRowHidden(i, 隠す)
            if not 隠す:
                候補.append((同一, i))
        self.右.setVisible(bool(候補))
        if 候補:
            self.一覧.setCurrentCell(min(候補)[1], 0)
        else:
            self.差分.別窓.close()

    def 選択(self, i, *_):
        if i < 0:
            return
        r = self.結果[i]
        案内 = [f"移行先  {r['dst']}　←　移行元  {r['src']}", "　".join(r["warnings"]), r["error"]]
        self.対象.setText("\n".join(filter(None, 案内)))
        左, 右 = r["before"], r["after"]
        状態 = "変更" if 左 != 右 else "同一"
        self.タブ.setTabText(1, "定義" + ("（変更）" if 左 != 右 else ""))
        self.差分.表示(差分項目(Path("定義.sql"), 状態, "テキスト", 左, 右), {}, 右原文=右.splitlines())
        self.差分.名前.setText("変更前  移行先　／　変更後  移行元")
        if r["error"] and not 左 and not 右:
            self.差分.案内を表示("定義を取得できませんでした。")
        d = r["data"]
        self.タブ.setTabVisible(0, d is not None)
        if d is not None:
            self.データを表示(d)
        self.タブ.setCurrentIndex(0 if d and (d.total or 左 == 右) else 1)

    def データを表示(self, d):
        行数 = f"{d.total:,} 行" + ("超" if d.truncated else "")
        self.タブ.setTabText(0, f"データ差分（{行数}）")
        基準 = (
            "主キー  " + "、".join(d.keys)
            if d.keys
            else "共通の主キーなし。全列で照合し、変更は削除と追加で表示します。"
        )
        件数 = f"追加 {d.added:,}　削除 {d.removed:,}　変更 {d.changed:,}"
        if d.truncated:
            件数 = f"差分が{d.total}行を超えたため、比較を打ち切りました。先頭{d.total}行のみ表示します。"
            基準 = f"表示分　追加 {d.added}　削除 {d.removed}　変更 {d.changed}　／　{基準}"
        self.件数内訳.setText(件数)
        self.概要.setText(基準)
        左右 = [[], []]
        状態 = []
        for 旧, 新 in d.details:
            状態.append("追加" if 旧 is None else "削除" if 新 is None else "変更")
            for 行, 値 in zip(左右, (旧, 新)):
                行.append(dict(zip(d.columns, map(セル値, 値))) if 値 else {})
        self.見出し[0].setText("移行先" if d.truncated else f"移行先  {d.destination:,} 行")
        self.見出し[1].setText("移行元" if d.truncated else f"移行元  {d.source:,} 行")
        for i, 表 in enumerate(self.表):
            色 = QColor(20, 176, 110, 55) if i else QColor(230, 80, 77, 55)
            表.設定(d.columns, 左右[i], 左右[1 - i], 色)
            for 行, 値 in enumerate(左右[i]):
                if not 値:
                    for j in range(len(d.columns)):
                        表.item(行, j).setData(Qt.BackgroundRole, None)
            表.setVerticalHeaderLabels(状態)
            表.scrollToTop()
            表.horizontalScrollBar().setValue(0)
        for j in range(len(d.columns)):
            幅 = max(表.columnWidth(j) for 表 in self.表)
            for 表 in self.表:
                表.setColumnWidth(j, 幅)
