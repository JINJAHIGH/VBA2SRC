"""比較ファイル一覧で、パスと変更状態を一つのセルに描く。"""

from functools import cache

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
)

from .git_controls import ファイルアイコン
from .icon_button import icon
from .motion import 画面の動き

差分状態役割 = Qt.ItemDataRole.UserRole
パス役割 = 差分状態役割 + 1


def ファイル種別(パス):
    拡張子 = パス.suffix.lower()
    if "Excelシート" in パス.parts or 拡張子 in (".xls", ".xlsx", ".xlsm", ".xlsb"):
        return "X", "#188356"
    if "VBAソース" in パス.parts or 拡張子 in (".bas", ".cls", ".frm", ".vba"):
        return "VB", "#6855b7"
    return {
        ".py": ("Py", "#3372a8"), ".pyw": ("Py", "#3372a8"),
        ".sql": ("SQL", "#0e7995"), ".json": ("{}", "#a56113"),
        ".js": ("JS", "#a56113"), ".ts": ("TS", "#2665bb"),
        ".ps1": (">_", "#2367b5"), ".csv": ("CSV", "#168067"),
        ".xml": ("<>", "#a84c29"), ".html": ("<>", "#bc4728"),
        ".md": ("M↓", "#596677"), ".txt": ("T", "#69788b"),
        ".docm": ("W", "#245da6"), ".accdb": ("A", "#a72b48"),
    }.get(拡張子, ("", ""))


@cache
def 種類アイコン(文字, 色):
    if not 文字:
        return icon("file-code", "#8694aa")
    画像 = QPixmap(160, 160)
    画像.fill(Qt.GlobalColor.transparent)
    with QPainter(画像) as 筆:
        筆.scale(4, 4)
        筆.setRenderHint(QPainter.RenderHint.Antialiasing)
        筆.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if 文字 == "変更":
            筆.setPen(QPen(QColor("#d0a00d"), 4))
            筆.setBrush(Qt.GlobalColor.white)
            筆.drawRoundedRect(4, 4, 32, 32, 5, 5)
            筆.setPen(Qt.PenStyle.NoPen)
            筆.setBrush(QColor("#d0a00d"))
            筆.drawEllipse(14, 14, 12, 12)
        else:
            筆.setPen(Qt.PenStyle.NoPen)
            筆.setBrush(QColor(色))
            筆.drawRoundedRect(1, 2, 38, 36, 6, 6)
            書体 = QFont("Segoe UI")
            書体.setBold(True)
            書体.setPixelSize({1: 26, 2: 21}.get(len(文字), 15))
            筆.setFont(書体)
            筆.setPen(Qt.GlobalColor.white)
            筆.drawText(QRect(0, 0, 40, 40), Qt.AlignmentFlag.AlignCenter, 文字)
    result = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 80):
        result.addPixmap(画像.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    return result


class 比較ツリー(QTreeWidget):
    ファイル選択 = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("comparisonTree")
        self.setAccessibleName("比較ファイル一覧")
        self.setHeaderLabel("ファイル")
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.setIndentation(12)
        self.setUniformRowHeights(True)
        self.setExpandsOnDoubleClick(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setItemDelegate(比較パスの描画(self))
        self.項目 = {}
        self.閉じた階層 = set()
        self.itemCollapsed.connect(lambda item: self.閉じた階層.add(item.data(0, パス役割)))
        self.itemExpanded.connect(lambda item: self.閉じた階層.discard(item.data(0, パス役割)))
        self.itemClicked.connect(self.開閉)
        self.currentItemChanged.connect(self.選択変更)
        self.setAnimated(画面の動き().有効)
        画面の動き().変更.connect(self.動きを更新)

    def 動きを更新(self):
        self.setAnimated(画面の動き().有効)

    def 開閉(self, item, column):
        if item.childCount():
            item.setExpanded(not item.isExpanded())

    def 選択変更(self, item, previous):
        if item and not item.childCount():
            self.ファイル選択.emit(item.data(0, パス役割))

    def 更新(self, 行一覧):
        self.clear()
        self.項目.clear()
        親一覧 = {(): self.invisibleRootItem()}
        for パス, 名前, 状態, 印 in 行一覧:
            親 = 親一覧[()]
            for 深さ, 部分 in enumerate(パス.parts[:-1], 1):
                階層 = パス.parts[:深さ]
                if 階層 not in 親一覧:
                    節 = QTreeWidgetItem(親, [部分])
                    節.setData(0, パス役割, 階層)
                    節.setFlags(節.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                    節.setToolTip(0, "/".join(階層))
                    親一覧[階層] = 節
                親 = 親一覧[階層]
            葉 = QTreeWidgetItem(親, [名前])
            葉.setData(0, パス役割, パス)
            葉.setData(0, 差分状態役割, 状態)
            葉.setToolTip(0, f"{パス.as_posix()}\n{状態}")
            葉.setIcon(0, 種類アイコン(*ファイル種別(パス)))
            if 印:
                葉.setData(0, パス役割 + 1, 印)
            self.項目[パス] = 葉
        for 階層, 節 in 親一覧.items():
            if 階層:
                節.setExpanded(階層 not in self.閉じた階層)
        self.setHeaderLabel(f"ファイル  ({len(self.項目)})")

    def 選ぶ(self, パス):
        葉 = self.項目[パス]
        親 = 葉.parent()
        while 親:
            親.setExpanded(True)
            親 = 親.parent()
        self.setCurrentItem(葉)
        self.scrollToItem(葉)

    def 順序(self):
        def 列挙(親):
            for i in range(親.childCount()):
                子 = 親.child(i)
                if 子.childCount():
                    yield from 列挙(子)
                else:
                    yield 子.data(0, パス役割)
        return list(列挙(self.invisibleRootItem()))


class 比較パスの描画(QStyledItemDelegate):
    def paint(self, 筆, オプション, 位置):
        表示 = QStyleOptionViewItem(オプション)
        self.initStyleOption(表示, 位置)
        種別 = {"追加": "A", "削除": "D", "変更": "M"}.get(位置.data(差分状態役割))
        印 = 位置.data(パス役割 + 1)
        スタイル = 表示.widget.style()
        # 状態印の領域を含め、枝から右端まで一度だけ選択背景を描く。
        if 表示.state & QStyle.StateFlag.State_Selected:
            筆.fillRect(表示.rect.adjusted(-表示.rect.left(), 0, 0, 0), 表示.palette.highlight())
            表示.state &= ~QStyle.StateFlag.State_Selected
            表示.state &= ~QStyle.StateFlag.State_MouseOver
        elif 表示.state & QStyle.StateFlag.State_MouseOver:
            筆.fillRect(表示.rect.adjusted(-表示.rect.left(), 0, 0, 0), QColor(135, 141, 150, 38))
            表示.state &= ~QStyle.StateFlag.State_MouseOver
        幅 = (int(bool(種別)) + int(bool(印))) * 20
        表示.rect.adjust(0, 0, -幅, 0)
        スタイル.drawControl(QStyle.ControlElement.CE_ItemViewItem, 表示, 筆, 表示.widget)
        右 = QRect(min(オプション.rect.right(), 表示.widget.viewport().width() - 1) - 18, 表示.rect.center().y() - 8, 16, 16)
        if 種別:
            ダーク = 表示.palette.base().color().lightness() < 128
            状態印 = 種類アイコン("変更", "") if 種別 == "M" else ファイルアイコン(種別, ダーク)
            状態印.paint(筆, 右)
            右.translate(-20, 0)
        if 印:
            印.paint(筆, 右)
