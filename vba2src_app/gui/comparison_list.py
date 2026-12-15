"""比較ファイル一覧で、パスと変更状態を一つのセルに描く。"""

from functools import cache

from PySide6.QtCore import QEvent, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
)

from ..comparison_sources import ファイル種別
from .git_controls import ファイルアイコン
from .icon_button import icon
from .motion import 画面の動き

差分状態役割 = Qt.ItemDataRole.UserRole
パス役割 = 差分状態役割 + 1


@cache
def 種類アイコン(文字, 色):
    if not 文字:
        return icon("file-code", "#8694aa")
    return 描画アイコン(文字, 色, 16, 1.0)


@cache
def 描画アイコン(文字, 色, 辺, 倍率):
    if not 文字:
        return icon("file-code", "#8694aa")
    px = round(辺 * 倍率)
    画像 = QPixmap(px, px)
    画像.fill(Qt.GlobalColor.transparent)
    with QPainter(画像) as 筆:
        筆.setRenderHint(QPainter.RenderHint.Antialiasing)
        筆.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if 文字 == "変更":
            筆.scale(px / 40, px / 40)
            筆.setPen(QPen(QColor("#d0a00d"), 4))
            筆.setBrush(Qt.GlobalColor.white)
            筆.drawRoundedRect(4, 4, 32, 32, 5, 5)
            筆.setPen(Qt.PenStyle.NoPen)
            筆.setBrush(QColor("#d0a00d"))
            筆.drawEllipse(14, 14, 12, 12)
        else:
            筆.setPen(Qt.PenStyle.NoPen)
            筆.setBrush(QColor(色))
            筆.drawRoundedRect(0, 1, px, px - 2, px / 6, px / 6)
            書体 = QFont("Segoe UI")
            書体.setWeight(QFont.Weight.DemiBold if len(文字) > 2 else QFont.Weight.Bold)
            size = round(px * {1: .70, 2: .56}.get(len(文字), .43))
            while size > 6:
                書体.setPixelSize(size)
                筆.setFont(書体)
                if 筆.fontMetrics().horizontalAdvance(文字) <= px - 2:
                    break
                size -= 1
            筆.setPen(Qt.GlobalColor.white)
            筆.drawText(画像.rect(), Qt.AlignmentFlag.AlignCenter, 文字)
    画像.setDevicePixelRatio(倍率)
    return QIcon(画像)


class 比較ツリー(QTreeWidget):
    ファイル選択 = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("comparisonTree")
        self.setIconSize(QSize(24, 24))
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

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            for path, item in self.項目.items():
                item.setIcon(0, 描画アイコン(*ファイル種別(path), 24, self.devicePixelRatioF()))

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
            葉.setIcon(0, 描画アイコン(*ファイル種別(パス), 24, self.devicePixelRatioF()))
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
