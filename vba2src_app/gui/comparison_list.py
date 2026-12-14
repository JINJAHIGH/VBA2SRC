"""比較ファイル一覧で、パスと変更状態を一つのセルに描く。"""

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeWidget, QTreeWidgetItem

from .git_controls import ファイルアイコン
from .icon_button import icon
from .motion import 画面の動き

差分状態役割 = Qt.ItemDataRole.UserRole
パス役割 = 差分状態役割 + 1


class 比較ツリー(QTreeWidget):
    ファイル選択 = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("comparisonTree")
        self.setAccessibleName("比較ファイル一覧")
        self.setHeaderLabel("ファイル")
        self.setIndentation(16)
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
        ファイル印 = icon("file-code", "#8694aa")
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
            葉.setIcon(0, 印 or ファイル印)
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
        if 種別:
            表示.rect.adjust(0, 0, -22, 0)
        スタイル = 表示.widget.style() if 表示.widget else QApplication.style()
        スタイル.drawControl(QStyle.ControlElement.CE_ItemViewItem, 表示, 筆, 表示.widget)
        if 種別:
            右 = QRect(表示.rect.right() + 3, 表示.rect.y(), 16, 表示.rect.height())
            ダーク = 表示.palette.base().color().lightness() < 128
            ファイルアイコン(種別, ダーク).paint(筆, 右)
