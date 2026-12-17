"""抽出・比較結果のセル選択、コピー、列単位の並べ替えと絞り込み。"""

import csv
import re
from decimal import Decimal
from html import escape
from io import StringIO

from PySide6.QtCore import (
    QAbstractListModel,
    QEvent,
    QMimeData,
    QModelIndex,
    QObject,
    QRectF,
    QSize,
    Qt,
    QTimer,
)
from PySide6.QtGui import QCursor, QIcon, QKeySequence, QPainter, QPalette, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListView,
    QPushButton,
    QSpinBox,
    QTableView,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from .animated_widgets import チェックボックス
from .icon_button import draw_icon, icon
from .widgets import 実行キー

CHECKED = Qt.CheckState.Checked
UNCHECKED = Qt.CheckState.Unchecked


def sort_key(value):
    if not value:
        return (2,)
    if re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d{1,6})?", value):
        return (0, Decimal(value))
    return (1, tuple((len(s.lstrip("0")), s.lstrip("0")) if i % 2 else s
                     for i, s in enumerate(re.split(r"(\d+)", value.casefold()))))


def paste_cell(value):
    text = escape(value).replace("\r\n", "\n").replace("\r", "\n")
    raw = text.replace("\t", "&#9;").replace("\n", "&#10;")
    text = text.replace("\n", '<br style="mso-data-placement:same-cell">')
    if re.fullmatch(r"-?(?:0|[1-9]\d*)(?:\.\d+)?", value) and len(value) <= 15:
        return f"<td>{text}</td>"
    return f'<td x:str="{raw}" style="mso-number-format:\\@;white-space:pre">{text}</td>'


def copy_values(rows):
    # 通常の貼り付け先にはTSV、Excelには型を区別できる書式なしの表を渡す。
    output = StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    html = ['<html xmlns:x="urn:schemas-microsoft-com:office:excel"><body><table>']
    for row in rows:
        writer.writerow(row)
        html.append("<tr>" + "".join(paste_cell(value) for value in row) + "</tr>")
    html.append("</table></body></html>")
    data = QMimeData()
    data.setText(output.getvalue()[:-1])
    data.setHtml("".join(html))
    QApplication.clipboard().setMimeData(data)


def filter_icon():
    return icon("filter", QApplication.palette().color(QPalette.ColorRole.Accent))


class SelectionFrame:
    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.selectionModel() or not self.selectionModel().hasSelection():
            return
        # 選択範囲を結合して外周だけを描く。複数列の内側に枠を重ねない。
        region = self.visualRegionForSelection(self.selectionModel().selection())
        inside = region
        for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)):
            inside = inside.intersected(region.translated(dx, dy))
        painter = QPainter(self.viewport())
        painter.setClipRegion(region.subtracted(inside))
        painter.fillRect(event.rect(), self.palette().color(QPalette.ColorRole.Accent))
        painter.end()

    def selectionChanged(self, selected, deselected):
        super().selectionChanged(selected, deselected)
        self.viewport().update()


class ResultWidget(SelectionFrame, QTableWidget):
    pass


class SheetView(SelectionFrame, QTableView):
    pass


class ResultTable(QObject):
    def __init__(self, table, *, sheet=False):
        super().__init__(table)
        self.table = table
        self.sheet = sheet
        table.grid = self
        self.filters = {}
        self.sort = None
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        header = table.horizontalHeader()
        self.manual = set()
        self.fit_first = False
        self.fitting = False
        self.last_default = 100
        header.setSectionsClickable(True)
        header.setMinimumSectionSize(32)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.sectionResized.connect(self.resized)
        table.viewport().installEventFilter(self)
        table.setWordWrap(False)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        header.setToolTip("クリックで列選択、ダブルクリックで列幅、右クリックで並べ替え・フィルター")
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self.menu)
        header.sectionDoubleClicked.connect(self.edit_width)
        header.installEventFilter(self)
        self.shortcut = QShortcut(QKeySequence.StandardKey.Copy, table)
        self.shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        self.shortcut.activated.connect(self.copy)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.PaletteChange and self.filters and not self.sheet:
            for column in self.filters:
                item = self.table.horizontalHeaderItem(column)
                if item:
                    item.setIcon(filter_icon())
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show) and obj is self.table.viewport():
            self.fit()
        return False

    def resized(self, column, old, new):
        if self.fitting or old <= 0 or new <= 0:
            return
        self.manual.add(column)
        self.fit()

    def fit(self):
        table = self.table
        last = table.horizontalHeader().count() - 1
        if last < 0 or last in self.manual or self.fitting:
            return
        available = table.viewport().width() - sum(table.columnWidth(i) for i in range(last))
        self.initial_width(last, max(self.last_default, available))

    def initial_width(self, column, width=None):
        if column in self.manual:
            return
        self.fitting = True
        try:
            if width is None:
                self.table.resizeColumnToContents(column)
            else:
                self.table.setColumnWidth(column, width)
        finally:
            self.fitting = False

    def reset(self):
        if self.filters or self.sort:
            self.filters.clear()
            self.sort = None
            if not self.sheet:
                self.apply()
            self.table.horizontalHeader().setSortIndicatorShown(False)

    def text(self, row, column):
        if self.sheet:
            return str(self.table.model().行[row][column])
        item = self.table.item(row, column)
        return item.text() if item else ""

    def rows(self):
        return range(len(self.table.model().行) if self.sheet else self.table.rowCount())

    def visible(self):
        table = self.table
        header = table.verticalHeader()
        return [row for i in range(header.count()) if not table.isRowHidden(row := header.logicalIndex(i))]

    def reveal(self, row):
        if self.table.isRowHidden(row):
            self.filters.clear()
            self.apply()
        self.table.setCurrentCell(row, 0)

    def copy(self):
        table = self.table
        cells = {}
        for index in table.selectionModel().selectedIndexes():
            row = index.row()
            if not table.isRowHidden(row):
                source = table.model().order[row] if self.sheet else row
                column = index.column()
                value = self.text(source, column)
                if self.sheet:
                    value = table.model().clipboard_values.get((source, column), value)
                cells.setdefault(row, {})[column] = str(value)
        if not cells:
            return
        columns = sorted({c for values in cells.values() for c in values})
        copy_values([cells[row].get(c, "") for c in columns]
                    for row in sorted(cells, key=table.verticalHeader().visualIndex))

    def edit_width(self, column):
        if column < 0:
            return
        self.open_dialog(column, self.table.horizontalHeader().viewport().mapFromGlobal(QCursor.pos()), True)

    def menu(self, pos):
        self.open_dialog(self.table.horizontalHeader().logicalIndexAt(pos.x()), pos, False)

    def open_dialog(self, column, pos, width_only):
        header = self.table.horizontalHeader()
        if column < 0:
            return
        dialog = ColumnDialog(self, column, width_only)
        self.dialog = dialog
        point = header.viewport().mapToGlobal(pos)
        bounds = header.screen().availableGeometry()
        dialog.adjustSize()
        dialog.move(max(bounds.left(), min(point.x(), bounds.right() - dialog.width())),
                    max(bounds.top(), min(point.y(), bounds.bottom() - dialog.height())))
        dialog.show()
        dialog.activateWindow()
        if width_only:
            dialog.width_field.setFocus()
            dialog.width_field.selectAll()
        else:
            dialog.controls.search.setFocus()

    def sort_by(self, column, reverse):
        self.sort = column, reverse
        self.apply()

    def filter_by(self, column, values):
        if values is None:
            self.filters.pop(column, None)
        else:
            self.filters[column] = values
        self.apply()

    def reset_all(self):
        self.sort = None
        self.filters.clear()
        self.apply()

    def matches(self, row, skip=None):
        return all(self.text(row, col) in values for col, values in self.filters.items() if col != skip)

    def apply(self):
        # 通常の一覧は論理行を固定し、シートは大量の行を一括で並べ替える。
        table = self.table
        header = table.horizontalHeader()
        header.setSortIndicatorShown(self.sort is not None)
        order = list(self.rows())
        if self.sort:
            column, reverse = self.sort
            header.setSortIndicator(column, Qt.SortOrder.DescendingOrder if reverse else Qt.SortOrder.AscendingOrder)
            order.sort(key=lambda row: sort_key(self.text(row, column)), reverse=reverse)
        table.setUpdatesEnabled(False)
        try:
            table.clearSelection()
            if self.sheet:
                model = table.model()
                model.set_order([row for row in order if self.matches(row)], set(self.filters))
                table.setCurrentIndex(model.index(0, 0))
            else:
                for col in range(table.columnCount()):
                    table.horizontalHeaderItem(col).setIcon(filter_icon() if col in self.filters else QIcon())
                vertical = table.verticalHeader()
                for index, row in enumerate(order):
                    if vertical.visualIndex(row) != index:
                        vertical.moveSection(vertical.visualIndex(row), index)
                    table.setRowHidden(row, not self.matches(row))
                first = next((r for r in order if not table.isRowHidden(r)), -1)
                table.setCurrentCell(first, 0 if first >= 0 else -1)
            table.scrollToTop()
        finally:
            table.setUpdatesEnabled(True)
            table.viewport().update()
            header.viewport().update()


def check_icon(checked):
    pixmap = QPixmap(32, 32)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QApplication.palette().color(QPalette.ColorRole.Accent)
    painter.setPen(color)
    if checked:
        painter.setBrush(color)
    painter.drawRoundedRect(QRectF(1.5, 1.5, 13, 13), 3, 3)
    if checked:
        ink = Qt.GlobalColor.black if color.lightness() > 154 else Qt.GlobalColor.white
        draw_icon(painter, "check", ink, QRectF(3, 3, 10, 10))
    painter.end()
    return QIcon(pixmap)


class Values(QAbstractListModel):
    """値が多いシートでも、候補ごとにウィジェットを生成しない。"""

    def __init__(self, parent, values, selected):
        super().__init__(parent)
        self.values = sorted(values, key=sort_key)
        self.shown = self.values
        self.selected = set(selected)
        self.icons = (check_icon(False), check_icon(True))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.shown)

    def data(self, index, role):
        if not index.isValid():
            return None
        value = self.shown[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return value or "（空白）"
        if role == Qt.ItemDataRole.DecorationRole:
            return self.icons[value in self.selected]
        if role == Qt.ItemDataRole.SizeHintRole:
            return QSize(0, 27)
        if role == Qt.ItemDataRole.ToolTipRole:
            return value
        return None

    def find(self, query):
        self.beginResetModel()
        query = query.casefold()
        self.shown = [v for v in self.values if query in (v or "（空白）").casefold()]
        self.endResetModel()


class ColumnDialog(QDialog):
    """IMEの入力先を持つ通常のツールウィンドウ。メニューのキー処理を経由しない。"""

    def __init__(self, grid, column, width_only=False):
        super().__init__(grid.table, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setObjectName("columnDialog")
        self.setWindowTitle("列の操作")
        layout = QVBoxLayout(self)

        def button(label, action, symbol=None):
            control = QPushButton(label)
            control.setAutoDefault(False)
            if symbol:
                control.setIcon(icon(symbol))
            control.clicked.connect(lambda: (self.close(), action()))
            return control

        layout.setSpacing(1)
        if not width_only:
            layout.addWidget(button("昇順", lambda: grid.sort_by(column, False), "arrow-up"))
            layout.addWidget(button("降順", lambda: grid.sort_by(column, True), "arrow-down"))
        else:
            width = self.width_field = QSpinBox()
            width.setAccessibleName("列幅")
            width.setRange(grid.table.horizontalHeader().minimumSectionSize(), 10000)
            width.setSuffix(" px")
            width.setValue(grid.table.columnWidth(column))
            sizing = QHBoxLayout()
            sizing.addWidget(QLabel("列幅"))
            sizing.addWidget(width, 1)
            apply = button("適用", lambda: grid.table.setColumnWidth(column, width.value()))
            sizing.addWidget(apply)
            layout.addLayout(sizing)
            実行キー(width, apply.click)
            return
        clear = button("この列のフィルターを解除", lambda: grid.filter_by(column, None))
        clear.setEnabled(column in grid.filters)
        layout.addWidget(clear)
        reset = button("すべての条件を解除", grid.reset_all)
        reset.setEnabled(bool(grid.filters or grid.sort))
        layout.addWidget(reset)
        for action in self.findChildren(QPushButton):
            action.setObjectName("columnAction")
        line = QWidget()
        line.setObjectName("columnDivider")
        line.setFixedHeight(1)
        layout.addSpacing(4)
        layout.addWidget(line)
        self.controls = FilterList(grid, column, self)
        self.controls.layout().setContentsMargins(0, 4, 0, 0)
        layout.addWidget(self.controls)
        for child in self.findChildren(QPushButton):
            child.setAutoDefault(False)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isVisible() and not self.isActiveWindow():
            QTimer.singleShot(0, self.dismiss)

    def dismiss(self):
        if self.isVisible() and not self.isActiveWindow():
            self.close()


class FilterList(QWidget):
    def __init__(self, grid, column, menu):
        super().__init__(menu)
        self.setMinimumWidth(290)
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("検索")
        self.search.setAccessibleName("フィルターの候補を検索")
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.all = チェックボックス("すべて選択")
        layout.addWidget(self.all)
        self.list = QListView()
        self.list.setFixedHeight(190)
        self.list.setUniformItemSizes(True)
        self.list.setAccessibleName("表示する値")
        self.list.setIconSize(QSize(16, 16))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(self.list)
        values = {grid.text(row, column) for row in grid.rows() if grid.matches(row, column)}
        self.model = Values(self, values, grid.filters.get(column, values))
        self.list.setModel(self.model)
        self.list.clicked.connect(self.toggle_one)
        self.space = QShortcut(Qt.Key.Key_Space, self.list)
        self.space.setContext(Qt.ShortcutContext.WidgetShortcut)
        self.space.activated.connect(lambda: self.toggle_one(self.list.currentIndex()))
        buttons = QHBoxLayout()
        buttons.addStretch()
        ok = QPushButton("OK")
        ok.setAutoDefault(False)
        ok.setObjectName("accent")
        cancel = QPushButton("キャンセル")
        cancel.setAutoDefault(False)
        buttons.addWidget(ok)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

        def submit():
            chosen = self.model.selected.intersection(self.model.shown)
            menu.close()
            grid.filter_by(column, None if chosen == values else chosen)

        ok.clicked.connect(submit)
        実行キー(self.search, submit)
        cancel.clicked.connect(menu.close)
        self.all.clicked.connect(self.toggle)
        self.search.textChanged.connect(self.model.find)
        self.model.modelReset.connect(self.sync)
        self.sync()

    def toggle_one(self, index):
        if index.isValid():
            self.model.selected.symmetric_difference_update([self.model.shown[index.row()]])
            self.model.dataChanged.emit(index, index)
            self.sync()

    def toggle(self, checked):
        model = self.model
        if checked:
            model.selected.update(model.shown)
        else:
            model.selected.difference_update(model.shown)
        if model.shown:
            model.dataChanged.emit(model.index(0), model.index(len(model.shown) - 1))
        self.sync()

    def sync(self):
        shown = self.model.shown
        count = len(self.model.selected.intersection(shown))
        self.all.setEnabled(bool(shown))
        self.all.setCheckState(UNCHECKED if not count else CHECKED if count == len(shown)
                               else Qt.CheckState.PartiallyChecked)
