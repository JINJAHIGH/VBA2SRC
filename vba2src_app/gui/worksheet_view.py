"""シートの抽出内容と差分を読み取り専用の表で表示する。"""

import json
import re

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QLineEdit,
    QMenu,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..batch import 差分行
from ..worksheet import JSON行, シート一覧パス, セル値を表示, セル項目, 範囲項目
from ..worksheet_compare import シート内容を読む, シート項目順, 目次を読む
from .animated_widgets import タブウィジェット, チェックボックス
from .code_language import コードの言語
from .result_table import ResultTable, SheetView, copy_values, filter_icon
from .results import 保存パスを取得
from .widgets import コメント印, パネル, ボタン, ラベル, 横並び, 読み取り欄


class 行モデル(QAbstractTableModel):
    def __init__(self, 親):
        super().__init__(親)
        self.列, self.行 = (), []
        self.order = range(0)
        self.filtered = set()
        self.clipboard_values = {}
        self.コメント = {}
        self.印を隠す = False

    def 更新(self, 列, 行):
        self.beginResetModel()
        self.列, self.行 = 列, 行
        self.order = range(len(行))
        self.filtered.clear()
        self.clipboard_values = {}
        self.コメント = {}
        self.endResetModel()

    def set_order(self, order, filtered):
        self.beginResetModel()
        self.order, self.filtered = order, filtered
        self.endResetModel()

    def rowCount(self, 親=QModelIndex()):
        return 0 if 親.isValid() else len(self.order)

    def columnCount(self, 親=QModelIndex()):
        return 0 if 親.isValid() else len(self.列)

    def headerData(self, 列, 方向, 役割):
        if 役割 == Qt.ItemDataRole.DisplayRole and 方向 == Qt.Orientation.Horizontal:
            return self.列[列]
        if 方向 == Qt.Orientation.Horizontal and 役割 == Qt.ItemDataRole.DecorationRole and 列 in self.filtered:
            return filter_icon()
        return None

    def data(self, 位置, 役割):
        if 位置.isValid() and 役割 == Qt.ItemDataRole.BackgroundRole and self.列[位置.column()] == "状態":
            色 = {"変更": "#edb320", "追加": "#27b874", "削除": "#ec5167"}.get(self.行[self.order[位置.row()]][位置.column()])
            if 色:
                背景 = QColor(色)
                背景.setAlpha(85)
                return 背景
        if 位置.isValid() and 役割 in (Qt.ItemDataRole.DecorationRole, Qt.ItemDataRole.ToolTipRole):
            本文 = self.コメント.get((self.order[位置.row()], 位置.column()))
            if 本文:
                if 役割 == Qt.ItemDataRole.DecorationRole:
                    return None if self.印を隠す else コメント印()
                return 本文
        if 位置.isValid() and 役割 == Qt.ItemDataRole.DisplayRole:
            値 = self.行[self.order[位置.row()]][位置.column()]
            # 全文は選択行の詳細欄へ表示する。
            return str(値).replace("\n", " ↵ ")[:350]
        return None


class シート表(QWidget):
    def __init__(self, 設定):
        super().__init__()
        self.配置 = QVBoxLayout(self)
        self.操作 = 横並び(self.配置)
        self.状態 = ラベル("", "muted")
        self.状態.setWordWrap(True)
        self.配置.addWidget(self.状態)
        self.一覧 = SheetView()
        self.一覧.setAlternatingRowColors(True)
        self.一覧.setWordWrap(False)
        self.一覧.verticalHeader().hide()
        self.一覧.verticalHeader().setDefaultSectionSize(27)
        self.モデル = 行モデル(self)
        self.一覧.setModel(self.モデル)
        ResultTable(self.一覧, sheet=True)
        self.一覧.selectionModel().currentRowChanged.connect(self.詳細を更新)
        self.分割 = QSplitter(Qt.Orientation.Vertical)
        self.分割.setChildrenCollapsible(False)
        self.分割.addWidget(self.一覧)
        self.詳細 = 読み取り欄(設定)
        self.言語 = コードの言語(self.詳細)
        self.詳細.setMinimumHeight(88)
        self.分割.addWidget(self.詳細)
        self.分割.setSizes([360, 155])
        self.配置.addWidget(self.分割, 1)
        self.配置.addWidget(self.言語, 0, Qt.AlignmentFlag.AlignRight)
        self.明細 = []
        self.モデル.modelReset.connect(lambda: self.詳細を表示(""))

    def 詳細を表示(self, 本文):
        self.言語.対象を設定("シート詳細.json" if 本文 else None)
        self.詳細.setPlainText(本文)

    def 行を設定(self, 列, 行, 明細):
        self.明細 = 明細
        self.一覧.grid.reset()
        self.モデル.更新(列, 行)
        self.一覧.grid.fit()
        if 行:
            self.一覧.setCurrentIndex(self.モデル.index(0, 0))

    def 詳細を更新(self, 現在, _以前):
        self.詳細を表示(self.明細[self.モデル.order[現在.row()]]() if 現在.isValid() else "")


def JSON詳細(値):
    return json.dumps(値, ensure_ascii=False, indent=2)


def 短い表示(値):
    return 値 if isinstance(値, str) else JSON行(値) if 値 is not None else ""


def 範囲に含まれる(番地, 範囲):
    セル = re.fullmatch(r"([A-Z]+)([0-9]+)", 番地)
    if not セル:
        return 番地 == 範囲
    列, 行 = セル.groups()
    for 区間 in 範囲.split():
        左, _, 右 = 区間.partition(":")
        開始 = re.fullmatch(r"([A-Z]*)([0-9]*)", 左)
        終了 = re.fullmatch(r"([A-Z]*)([0-9]*)", 右 or 左)
        if not 開始 or not 終了:
            continue
        左列, 上行 = 開始.groups()
        右列, 下行 = 終了.groups()
        if (
            (not 左列 or (len(左列), 左列) <= (len(列), 列))
            and (not 右列 or (len(列), 列) <= (len(右列), 右列))
            and int(上行 or 1) <= int(行) <= int(下行 or 1048576)
        ):
            return True
    return False


class シートと名前定義(タブウィジェット):
    def __init__(self, 名前定義画面, 設定):
        super().__init__()
        self.名前定義画面 = 名前定義画面
        self.内容 = シート表(設定)
        for name in ("値", "数式", *範囲項目, "保護"):
            page, _ = パネル(余白=0)
            self.addTab(page, name)
        self.widget(0).layout().addWidget(self.内容)
        self.addTab(名前定義画面, "名前定義")
        self.シート = QComboBox()
        self.シート.setAccessibleName("シート名")
        self.シート.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.シート.view().setTextElideMode(Qt.TextElideMode.ElideNone)
        self.番地 = QLineEdit()
        self.番地.setPlaceholderText("セル番地")
        self.番地.returnPressed.connect(self.番地に移動)
        分割 = QSplitter(Qt.Orientation.Horizontal)
        分割.setChildrenCollapsible(False)
        分割.addWidget(self.シート)
        操作, 操作配置 = パネル(余白=0)
        横並び(操作配置, self.番地, ボタン("移動", self.番地に移動))
        分割.addWidget(操作)
        分割.setStretchFactor(1, 1)
        分割.handle(1).setToolTip("左右にドラッグしてシート名の幅を調整")
        self.内容.操作.addWidget(分割)
        self.シート.currentIndexChanged.connect(self.シートを表示)
        self.currentChanged.connect(self.表を表示)
        self.結果 = None
        self.シート一覧 = []
        self.ブック保護 = None
        self.取得状態 = self.表示状態 = ""
        self.全シート = False
        self.表示シート = []

    def 設定(self, 結果):
        self.結果 = 結果
        try:
            本文 = self.本文を読む(シート一覧パス) if 結果 and シート一覧パス in 結果.保存ファイル else None
            目次 = 目次を読む(本文)
            self.シート一覧 = 目次["シート一覧"]
            self.ブック保護 = 目次.get("ブックの保護")
            self.取得状態 = 目次["取得状態"] if 結果 else ""
        except (OSError, KeyError, ValueError, TypeError):
            self.シート一覧 = []
            self.ブック保護 = None
            self.取得状態 = "シート一覧を読み込めません。"
        with QSignalBlocker(self.シート):
            self.シート.clear()
            self.シート.addItem("すべてのシート")
            self.シート.addItems([行["シート名"] for 行 in self.シート一覧])
        self.シートを表示()

    def 本文を読む(self, パス):
        if self.結果.閲覧内容 is not None:
            return self.結果.閲覧内容[パス]
        return 保存パスを取得(self.結果.フォルダ, パス).read_text(encoding="utf-8-sig")

    def シートを表示(self, *_):
        番号 = self.シート.currentIndex()
        self.全シート = 番号 == 0
        対象 = self.シート一覧 if self.全シート else self.シート一覧[番号 - 1:番号]
        self.表示シート = []
        self.表示状態 = self.取得状態
        警告 = []
        for シート in 対象:
            名前 = シート["シート名"]
            注意 = [f"{項目}：{状態}" for 項目, 状態 in シート["項目別取得状態"].items() if 状態 != "取得済み"]
            if not self.全シート:
                self.表示状態 = f'可視状態：{シート["表示状態"]}  ・  {シート["取得状態"]}'
            try:
                セル, 範囲 = (
                    シート内容を読む(self.本文を読む, シート["保存先"], 種類) for 種類 in ("セル", "範囲")
                )
            except (OSError, ValueError, KeyError, TypeError):
                セル, 範囲 = [], []
                注意.append("シートの保存データを読み込めません。")
            if 注意:
                警告.append(f"{名前}：" + "、".join(注意))
            self.表示シート.append((シート, セル, 範囲))
        if 警告:
            self.表示状態 += "  ・  " + "  ・  ".join(警告)
        self.表を表示()

    def セル詳細(self, 行, 範囲):
        設定 = [項目 for 項目 in 範囲 if 範囲に含まれる(行["番地"], 項目["範囲"])]
        return JSON詳細({**行, **({"適用範囲": 設定} if 設定 else {})})

    def 表を表示(self, *_):
        if self.currentWidget() is self.名前定義画面:
            return
        # どのタブでもシート選択と番地を保持し、大きな表は表示中の分だけ作る。
        if self.内容.parentWidget() is not self.currentWidget():
            self.currentWidget().layout().addWidget(self.内容)
            self.内容.show()
        種類 = self.tabText(self.currentIndex())
        self.内容.状態.setText(self.表示状態)
        列 = {
            "値": ("セル番地", "値", "付加情報"),
            "数式": ("セル番地", "数式", "付加情報"),
            "保護": ("対象", "設定"),
            "条件付き書式": ("適用範囲", "ルール数", "ルールの種類"),
        }.get(種類, ("範囲", "設定"))
        行一覧, 明細, コピー = [], [], {}
        値列 = 1 + int(self.全シート)
        if self.全シート:
            列 = ("シート", *列)
        if 種類 == "保護" and self.ブック保護 is not None:
            行一覧.append((("",) if self.全シート else ()) + ("ブック", 短い表示(self.ブック保護)))
            明細.append(lambda: JSON詳細(self.ブック保護))
        for シート, セル, 範囲 in self.表示シート:
            先頭 = (シート["シート名"],) if self.全シート else ()
            if 種類 in ("値", "数式"):
                for 行 in セル:
                    if 種類 not in 行 and (種類 != "値" or "数式" in 行):
                        continue
                    値 = 行.get("計算結果" if 種類 == "数式" else "値")
                    if 値:
                        コピー[len(行一覧), 値列] = 値["値"] if 値["型"] == "文字列" else セル値を表示(値)
                    elif isinstance(行.get("数式"), dict):
                        コピー[len(行一覧), 値列] = 行["数式"].get("式", "")
                    表示 = セル値を表示(行["値"]) if 種類 == "値" and "値" in 行 else 短い表示(行.get(種類))
                    付加 = "、".join(項目 for 項目 in ("メモ", "コメント", "リンク") if 項目 in 行)
                    行一覧.append((*先頭, 行["番地"], 表示, 付加))
                    明細.append(lambda 行=行, 範囲=範囲: self.セル詳細(行, 範囲))
            elif 種類 == "保護":
                保護 = シート.get("保護")
                if 保護 is not None:
                    行一覧.append((*先頭, "シート", 短い表示(保護)))
                    明細.append(lambda 保護=保護: JSON詳細(保護))
            else:
                for 行 in 範囲:
                    if 行["項目"] != 種類:
                        continue
                    if 種類 == "条件付き書式":
                        規則名 = "、".join(規則["ルール"].get("type", "不明") for 規則 in 行["設定"])
                        行一覧.append((*先頭, 行["範囲"], len(行["設定"]), 規則名))
                    else:
                        行一覧.append((*先頭, 行["範囲"], 短い表示(行.get("設定"))))
                    明細.append(lambda 行=行: JSON詳細(行))
        self.内容.行を設定(列, 行一覧, 明細)
        if self.全シート:
            self.内容.一覧.grid.initial_width(0, 155)
        if 種類 in ("値", "数式"):
            self.内容.モデル.clipboard_values = コピー
            self.内容.一覧.grid.initial_width(値列, 320)
            self.内容.一覧.grid.fit()

    def 番地に移動(self):
        番地 = self.番地.text().strip().upper().replace("$", "")
        if not 番地:
            return
        for 番号, source in enumerate(self.内容.モデル.order):
            行 = self.内容.モデル.行[source]
            if 範囲に含まれる(番地, 行[int(self.全シート)]):
                self.内容.一覧.setCurrentIndex(self.内容.モデル.index(番号, 0))
                self.内容.一覧.scrollTo(self.内容.モデル.index(番号, 0))
                self.内容.状態.setText(self.表示状態)
                return
        if self.tabText(self.currentIndex()) in ("値", "数式") and re.fullmatch(r"[A-Z]+[1-9][0-9]*", 番地):
            self.内容.状態.setText(f"{self.表示状態}  ・  {番地} に該当する表示行はありません。")
            範囲 = self.表示シート[0][2] if len(self.表示シート) == 1 else []
            self.内容.詳細を表示(self.セル詳細({"番地": 番地}, 範囲))
        else:
            self.内容.状態.setText(f"{self.表示状態}  ・  {番地} に対応する行がありません。")


class シート差分表(シート表):
    def __init__(self, 設定, テキストを表示=None, *, 差分のみ=None, コメントを開く=None):
        super().__init__(設定)
        self.行 = []
        self.表示キー = []
        self.セルコメント = {}
        self.行位置 = {}
        self.コメントを開く = コメントを開く
        if コメントを開く:
            self.一覧.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.一覧.customContextMenuRequested.connect(self.セルメニュー)
            self.一覧.setToolTip("右クリックまたは Ctrl+Enter でセルのコメントを追加・編集します。")
            for key in ("Ctrl+Return", "Ctrl+Enter"):
                shortcut = QShortcut(key, self.一覧)
                shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
                shortcut.activated.connect(self.セルを編集)
        self.一覧.setObjectName("worksheetDiff")
        self.差分のみ = 差分のみ or チェックボックス("差分のみ表示")
        self.絞り込み = QComboBox()
        self.絞り込み.addItems(("すべて", *セル項目, *範囲項目, "シート情報"))
        if テキストを表示:
            self.操作.addWidget(self.絞り込み)
            self.操作.addWidget(self.差分のみ)
            self.操作.addStretch()
            self.操作.addWidget(ボタン("テキスト差分", テキストを表示))
        self.絞り込み.currentIndexChanged.connect(self.表を表示)
        self.差分のみ.toggled.connect(self.表を表示)

    def コメントを対応付ける(self, 行一覧, 一覧):
        self.元行 = 行一覧
        self.行位置 = {}
        self.対象セル = {}
        キー = None
        for 番号, (種類, _, _, 本文) in enumerate(行一覧, 1):
            if 種類 == "項目":
                キー = 本文
                列 = (0, 1, 2)
            else:
                列 = {"追加": (4,), "削除": (3,), "同一": (3, 4)}[種類]
            self.対象セル[番号] = キー, 列
            for i in 列:
                self.行位置.setdefault((キー, i), []).append(番号)
        self.コメント更新(一覧)

    def コメント更新(self, 一覧):
        self.セルコメント = {}
        for 位置 in 一覧:
            if 位置.side != "diff":
                continue
            for 番号 in range(位置.line, (位置.end_line or 位置.line) + 1):
                キー, 列 = self.対象セル[番号]
                if 列 == (0, 1, 2) and 位置.start_column is not None:
                    境目 = キー.find(" / ")
                    if 境目 >= 0 and 位置.line == 番号 == 位置.end_line:
                        if 位置.end_column <= 境目:
                            列 = (0,)
                        elif 位置.start_column >= 境目 + 3:
                            列 = (1,)
                if 列 == (0, 1, 2):
                    列 += tuple(i for i in (3, 4) if (キー, i) not in self.行位置)
                for i in 列:
                    self.セルコメント.setdefault((キー, i), {})[位置] = 一覧[位置]
        self.印を更新()

    def 印を更新(self):
        self.モデル.コメント = {
            (行, 列): "\n".join(c.text for c in self.セルコメント[キー, 列].values())
            for 行, キー in enumerate(self.表示キー) for 列 in range(5)
            if (キー, 列) in self.セルコメント
        }
        self.一覧.viewport().update()

    def セル位置(self, index):
        キー = self.表示キー[self.モデル.order[index.row()]]
        列 = index.column()
        番号 = self.行位置.get((キー, 列)) or self.行位置[キー, 2]
        左, 右 = 0, len(self.元行[番号[-1] - 1][3])
        境目 = キー.find(" / ")
        if 境目 >= 0 and 列 == 0:
            右 = 境目
        elif 境目 >= 0 and 列 == 1:
            左 = 境目 + 3
        return ("diff", 番号[0], 左, 番号[-1], 右)

    def セルを編集(self):
        index = self.一覧.currentIndex()
        if index.isValid() and self.行位置:
            既存 = self.既存コメント(index)
            if 既存:
                self.編集(next(iter(既存)))
            else:
                self.コメントを開く(*self.セル位置(index))

    def 既存コメント(self, index):
        キー = self.表示キー[self.モデル.order[index.row()]]
        return self.セルコメント.get((キー, index.column()), {})

    def 編集(self, 位置):
        self.コメントを開く(位置.side, 位置.line, 位置.start_column, 位置.end_line, 位置.end_column)

    def セルメニュー(self, 点):
        index = self.一覧.indexAt(点)
        if not index.isValid() or not self.行位置:
            return
        self.一覧.setCurrentIndex(index)
        メニュー = QMenu(self.一覧)
        既存 = self.既存コメント(index)
        for 位置, コメント in 既存.items():
            メニュー.addAction("コメントを編集　" + コメント.text[:30], lambda checked=False, p=位置: self.編集(p))
        if not 既存:
            メニュー.addAction("セルにコメントを追加", self.セルを編集)
        メニュー.addAction("コピー", self.一覧.grid.copy)
        メニュー.exec(self.一覧.viewport().mapToGlobal(点))
        メニュー.deleteLater()

    def 表をコピー(self):
        表 = self.モデル
        行一覧 = [表.列]
        for i in self.一覧.grid.visible():
            行 = 表.order[i]
            行一覧.append([str(表.clipboard_values.get((行, j), 値)) for j, 値 in enumerate(表.行[行])])
        copy_values(行一覧)

    def 設定(self, 項目):
        self.状態.setText(項目.注記 or ("同一" if 項目.状態 == "同一" else ""))
        self.行 = []
        self.セルコメント.clear()
        明細 = 差分行(項目.左 or {}, 項目.右 or {}, 同一の項目を含む=True)
        for 状態, キー, 旧, _, 新 in sorted(明細, key=lambda 行: シート項目順(行[1])):
            番地, _, 種類 = キー.partition(" / ")
            self.行.append((番地, 種類, 旧, 新, 状態))
        self.表を表示()

    def 表を表示(self, *_):
        種類 = self.絞り込み.currentText()
        行一覧 = [行 for 行 in self.行 if (not self.差分のみ.isChecked() or 行[4] != "同一")
               and (種類 in ("すべて", 行[1]) or 種類 == "シート情報" and 行[0] in ("シート", "ブック"))]
        self.表示キー = [f"{行[0]} / {行[1]}" if 行[1] else 行[0] for 行 in 行一覧]
        表示行 = [(番地, 項目, 状態, *(
            (条件付き書式の概要(旧), 条件付き書式の概要(新)) if 項目 == "条件付き書式" else (旧, 新)
        )) for 番地, 項目, 旧, 新, 状態 in 行一覧]
        self.行を設定(("番地・範囲", "項目", "状態", "基準", "比較対象"), 表示行, [
            lambda 行=行: JSON詳細({"番地・範囲": 行[0], "項目": 行[1], "状態": 行[4],
                                "基準": JSON値(行[2]), "比較対象": JSON値(行[3])}) for 行 in 行一覧
        ])
        # 比較用のJSON表記から、文字列の引用符とエスケープを取り除く。
        for index, (_, kind, old, new, _) in enumerate(行一覧):
            if kind != "値":
                continue
            for column, text in ((3, old), (4, new)):
                if text.startswith('"'):
                    try:
                        self.モデル.clipboard_values[index, column] = json.loads(text)
                    except ValueError:
                        pass
        self.印を更新()
        self.一覧.grid.initial_width(2)
        self.一覧.grid.initial_width(3, 240)
        self.一覧.grid.fit()


def 条件付き書式の概要(値):
    内容 = JSON値(値)
    if not isinstance(内容, list):
        return 値
    return " / ".join(
        " ".join(項目 for 項目 in (
            規則["ルール"].get("type", "不明"), 規則["ルール"].get("operator", ""),
            ", ".join(規則.get("数式", [])),
        ) if 項目) for 規則 in 内容
    )


def JSON値(値):
    if 値.startswith(("{", "[")):
        try:
            return json.loads(値)
        except ValueError:
            pass
    return 値
