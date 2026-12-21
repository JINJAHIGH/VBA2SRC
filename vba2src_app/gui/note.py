"""標準Qt Widgetsで編集する、遅延生成のNoteページ。"""

from dataclasses import replace
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QMimeData, Qt, QTimer
from PySide6.QtGui import (
    QDrag,
    QFont,
    QFontDatabase,
    QImage,
    QImageReader,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QUndoCommand,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..note import (
    MAX_DEPTH,
    MAX_IMAGE,
    TEXT_KINDS,
    Block,
    DocumentFileManager,
    DocumentModel,
    duplicate,
    replace_block,
)
from .code_language import 構文強調
from .widgets import ページ見出し, ラベル, 横並び

KINDS = {"paragraph": "テキスト", "h1": "見出し1", "h2": "見出し2", "h3": "見出し3",
         "bullet": "箇条書き", "number": "番号付きリスト", "check": "チェックリスト", "quote": "引用",
         "image": "画像", "table": "表", "toggle": "折りたたみ", "code": "コード", "raw": "原文"}
LANGUAGES = {"vb": "VBA", "sql": "SQL", "python": "Python", "json": "JSON", "xml": "XML",
             "powershell": "PowerShell", "text": "プレーンテキスト"}
BLOCK_MIME = "application/x-vba2src-note-block"


def button(text, action, layout):
    widget = QPushButton(text)
    widget.clicked.connect(action)
    layout.addWidget(widget)
    return widget


class EditCommand(QUndoCommand):
    def __init__(self, page, before, after, title, merge_key=None, live=False):
        super().__init__(title)
        self.page, self.before, self.after = page, before, after
        self.merge_key, self.time, self.first = merge_key, monotonic(), live
        self.focus_key = page.active_key

    def id(self):
        return 1 if self.merge_key else -1

    def mergeWith(self, other):
        if self.merge_key != other.merge_key or other.time - self.time > 1:
            return False
        self.after, self.time = other.after, other.time
        return True

    def redo(self):
        self.page.model.blocks = self.after
        if not self.first:
            self.page.render()
            self.page.focus_block(self.focus_key, end=True)
        self.first = False

    def undo(self):
        self.page.model.blocks = self.before
        self.page.render()
        self.page.focus_block(self.focus_key, end=True)


class TextEditor(QTextEdit):
    def __init__(self, row, block):
        super().__init__()
        self.row, self.composing = row, False
        self.setAcceptRichText(False)
        self.setAcceptDrops(False)
        self.setUndoRedoEnabled(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setPlaceholderText("文章を入力…  / でブロックを選択")
        self.setTabChangesFocus(True)
        font = self.font()
        font.setPointSize(11 if block.kind not in ("h1", "h2", "h3") else {"h1": 24, "h2": 19, "h3": 15}[block.kind])
        font.setBold(block.kind.startswith("h"))
        self.setFont(font)
        self.setMarkdown(block.text)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.textChanged.connect(self.changed)
        self.document().documentLayout().documentSizeChanged.connect(self.fit)
        self.fit()

    def fit(self, *_):
        self.setFixedHeight(max(42, min(700, round(self.document().size().height()) + 8)))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if self.height() >= 700
                                        else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def changed(self):
        self.row.page.edit(self.row.key, text=self.toMarkdown().rstrip("\n"))

    def focusInEvent(self, event):
        self.row.page.active_text = self
        self.row.page.active_key = self.row.key
        super().focusInEvent(event)

    def inputMethodEvent(self, event):
        self.composing = bool(event.preeditString())
        super().inputMethodEvent(event)

    def insertFromMimeData(self, source):
        if source.hasImage() or source.hasUrls():
            if self.row.page.insert_mime(source, after=self.row.key):
                return
        # 外部HTMLの画像・表などをテキスト欄に紛れ込ませない。
        self.insertPlainText(source.text())

    def keyPressEvent(self, event):
        if not self.composing and not event.modifiers():
            cursor = self.textCursor()
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.row.page.split(self.row.key, self)
                return
            if event.key() == Qt.Key.Key_Backspace and cursor.position() == 0 and not cursor.hasSelection():
                self.row.page.join(self.row.key)
                return
            if event.text() == "/" and not self.toPlainText():
                self.row.page.block_menu(self.row, convert=True)
                return
        super().keyPressEvent(event)


class CodeEditor(QPlainTextEdit):
    def __init__(self, row, block):
        super().__init__()
        self.row = row
        self.setUndoRedoEnabled(False)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setAcceptDrops(False)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.setPlainText(block.text)
        self.setMinimumHeight(130)
        self.setMaximumHeight(320)
        self.gutter = QWidget(self)
        self.gutter.installEventFilter(self)
        self.blockCountChanged.connect(self.update_gutter)
        self.updateRequest.connect(lambda *_: self.gutter.update())
        self.highlighter = 構文強調(self)
        self.highlighter.言語 = LANGUAGES.get(block.language, "プレーンテキスト")
        self.highlighter.rehighlight()
        self.textChanged.connect(lambda: row.page.edit(row.key, text=self.toPlainText()))
        self.update_gutter()

    def update_gutter(self, *_):
        self.margin = 12 + self.fontMetrics().horizontalAdvance("9") * len(str(self.blockCount()))
        self.setViewportMargins(self.margin, 0, 0, 0)
        self.gutter.setGeometry(1, 1, self.margin - 1, self.height() - 2)
        self.gutter.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_gutter()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "highlighter"):
            self.highlighter.配色を反映(self.palette().base().color().lightness() < 128)

    def eventFilter(self, obj, event):
        if obj is getattr(self, "gutter", None) and event.type() == QEvent.Type.Paint:
            painter = QPainter(self.gutter)
            painter.fillRect(self.gutter.rect(), self.palette().alternateBase())
            painter.setPen(self.palette().placeholderText().color())
            block = self.firstVisibleBlock()
            top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
            while block.isValid() and top < self.height():
                height = round(self.blockBoundingRect(block).height())
                if block.isVisible():
                    painter.drawText(0, top, self.margin - 5, height, Qt.AlignmentFlag.AlignRight, str(block.blockNumber() + 1))
                top += height
                block = block.next()
            painter.end()
            return True
        return super().eventFilter(obj, event)


class NoteTable(QTableWidget):
    def __init__(self, row, block):
        super().__init__(len(block.cells), len(block.cells[0]))
        self.row = row
        for r, cells in enumerate(block.cells):
            for c, text in enumerate(cells):
                self.setItem(r, c, QTableWidgetItem(text))
        self.setMinimumHeight(140)
        self.setMaximumHeight(360)
        self.horizontalHeader().setStretchLastSection(True)
        self.cellChanged.connect(self.changed)

    def changed(self, *_):
        cells = tuple(tuple(self.item(r, c).text() if self.item(r, c) else "" for c in range(self.columnCount()))
                      for r in range(self.rowCount()))
        self.row.page.edit(self.row.key, cells=cells)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy):
            area = self.selectedRanges()
            if area:
                a = area[0]
                QApplication.clipboard().setText("\n".join("\t".join(
                    self.item(r, c).text() if self.item(r, c) else "" for c in range(a.leftColumn(), a.rightColumn() + 1))
                    for r in range(a.topRow(), a.bottomRow() + 1)))
            return
        if event.matches(QKeySequence.StandardKey.Paste):
            text = QApplication.clipboard().text()
            rows = text.splitlines()
            r, c = max(0, self.currentRow()), max(0, self.currentColumn())
            if len(rows) > 1000 or max((len(x.split("\t")) for x in rows), default=0) > 100:
                self.row.page.error("貼り付けは1000行・100列以下にしてください。")
                return
            self.blockSignals(True)
            self.setRowCount(max(self.rowCount(), r + len(rows)))
            for i, line in enumerate(rows):
                values = line.split("\t")
                self.setColumnCount(max(self.columnCount(), c + len(values)))
                for j, value in enumerate(values):
                    self.setItem(r + i, c + j, QTableWidgetItem(value))
            self.blockSignals(False)
            self.changed()
            return
        super().keyPressEvent(event)


class ImageView(QWidget):
    def __init__(self, row, pixmap, width):
        super().__init__()
        self.row, self.original, self.image_width = row, pixmap, width
        self.dragging = False
        self.cached = None
        self.setMouseTracking(True)
        self.setToolTip("右下のハンドルをドラッグしてサイズを変更")
        self.setMinimumHeight(60)

    def fit(self):
        width = max(48, min(self.image_width, max(48, self.width() - 12)))
        if not self.original.isNull():
            if self.cached is None or self.cached.width() != width:
                self.cached = self.original.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
            self.setFixedHeight(self.cached.height() + 12)
        return width

    def resizeEvent(self, event):
        self.fit()
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        if self.cached:
            painter.drawPixmap(0, 0, self.cached)
            painter.fillRect(self.cached.width() - 8, self.cached.height() - 8, 12, 12, self.palette().highlight())
        else:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "画像を表示できません（元データは保持しています）")
        painter.end()

    def mousePressEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton and self.cached
                and abs(event.position().x() - self.cached.width()) < 20
                and abs(event.position().y() - self.cached.height()) < 20):
            self.dragging = True
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)

    def mouseMoveEvent(self, event):
        if self.dragging:
            self.image_width = max(48, min(4096, self.width() - 12, round(event.position().x())))
            self.fit()
            self.update()

    def mouseReleaseEvent(self, event):
        if self.dragging:
            self.dragging = False
            self.unsetCursor()
            self.row.page.edit(self.row.key, live=False, width=self.image_width)


class BlockHandle(QToolButton):
    def __init__(self, row):
        super().__init__(row)
        self.row = row
        self.origin = None
        self.setText("⋮⋮")
        self.setToolTip("クリックで操作 / ドラッグで同じ階層内を移動")
        self.setAccessibleName("ブロック操作")
        self.clicked.connect(lambda: row.page.block_menu(row))
        self.setFixedWidth(28)

    def mousePressEvent(self, event):
        self.origin = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self.origin is not None and event.buttons() & Qt.MouseButton.LeftButton
                and (event.position().toPoint() - self.origin).manhattanLength() >= QApplication.startDragDistance()):
            self.origin = None
            mime = QMimeData()
            mime.setData(BLOCK_MIME, self.row.key.encode("ascii"))
            drag = QDrag(self)
            drag.setMimeData(mime)
            drag.exec(Qt.DropAction.MoveAction)
        else:
            super().mouseMoveEvent(event)


class BlockRow(QFrame):
    def __init__(self, page, block, depth=0):
        super().__init__()
        self.page, self.key, self.depth = page, block.id, depth
        self.drop_edge = None
        self.setAcceptDrops(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 3, 0, 3)
        layout.setSpacing(6)
        self.handle = BlockHandle(self)
        layout.addWidget(self.handle, 0, Qt.AlignmentFlag.AlignTop)
        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(5)
        layout.addLayout(body, 1)
        self.editor = None
        if block.kind in TEXT_KINDS:
            line = QHBoxLayout()
            if block.kind == "check":
                check = QCheckBox()
                check.setChecked(block.checked)
                check.toggled.connect(lambda value: page.edit(self.key, checked=value))
                line.addWidget(check)
            elif block.kind in ("bullet", "number", "quote"):
                siblings = page.model.siblings(block.id)
                index = next(i for i, b in enumerate(siblings) if b.id == block.id)
                number = 1
                while index > 0 and siblings[index - 1].kind == "number":
                    number += 1
                    index -= 1
                line.addWidget(QLabel({"bullet": "•", "number": f"{number}.", "quote": "│"}[block.kind]))
            self.editor = TextEditor(self, block)
            line.addWidget(self.editor, 1)
            body.addLayout(line)
        elif block.kind in ("code", "raw"):
            top = QHBoxLayout()
            body.addLayout(top)
            if block.kind == "code":
                languages = QComboBox()
                for value, label in LANGUAGES.items():
                    languages.addItem(label, value)
                if block.language not in LANGUAGES:
                    languages.addItem(block.language, block.language)
                languages.setCurrentIndex(languages.findData(block.language))
                top.addWidget(languages)
                self.editor = CodeEditor(self, block)
                languages.currentIndexChanged.connect(lambda _: page.edit(self.key, live=False, language=languages.currentData()))
            else:
                top.addWidget(QLabel("原文を保持（未対応のMarkdown / HTML）"))
                self.editor = QPlainTextEdit(block.text)
                self.editor.setUndoRedoEnabled(False)
                self.editor.setMinimumHeight(100)
                self.editor.setMaximumHeight(280)
                self.editor.textChanged.connect(lambda: page.edit(self.key, text=self.editor.toPlainText()))
            top.addStretch()
            button("コピー", lambda: QApplication.clipboard().setText(self.editor.toPlainText()), top)
            body.addWidget(self.editor)
        elif block.kind == "table":
            top = QHBoxLayout()
            body.addLayout(top)
            self.editor = NoteTable(self, block)
            for text, axis, delta in (("行＋", "row", 1), ("行−", "row", -1), ("列＋", "column", 1), ("列−", "column", -1)):
                button(text, lambda checked=False, a=axis, d=delta: self.resize_table(a, d), top)
            top.addStretch()
            body.addWidget(self.editor)
        elif block.kind == "toggle":
            top = QHBoxLayout()
            body.addLayout(top)
            opened = QToolButton()
            opened.setText("▼" if block.opened else "▶")
            opened.setToolTip("折りたたみを開閉")
            top.addWidget(opened)
            title = QLineEdit(block.text)
            title.setPlaceholderText("折りたたみのタイトル")
            top.addWidget(title, 1)
            title.textEdited.connect(lambda value: page.edit(self.key, text=value))
            opened.clicked.connect(lambda: page.edit(self.key, live=False, opened=not page.model.find(self.key).opened))
            if block.opened:
                for child in block.children:
                    row = BlockRow(page, child, depth + 1)
                    page.rows[child.id] = row
                    body.addWidget(row)
                button("＋ 子ブロック", lambda: page.add_menu(self, child=True), body)
        elif block.kind == "image":
            pixmap = page.image_cache.get(block.image)
            if pixmap is None:
                try:
                    image = decode_image(page.model.images[block.image][1])
                    pixmap = QPixmap.fromImage(image)
                except ValueError:
                    pixmap = QPixmap()
                page.image_cache[block.image] = pixmap
            view = ImageView(self, pixmap, block.width)
            body.addWidget(view)
            top = QHBoxLayout()
            body.addLayout(top)
            top.addWidget(QLabel("幅"))
            width = QSpinBox()
            width.setRange(48, 4096)
            width.setSuffix(" px")
            width.setValue(block.width)
            width.setKeyboardTracking(False)
            top.addWidget(width)
            width.valueChanged.connect(lambda value: page.edit(self.key, live=False, width=value))
            alt = QLineEdit(block.alt)
            alt.setPlaceholderText("画像の説明（AIや読み上げ用）")
            top.addWidget(alt, 1)
            alt.textEdited.connect(lambda value: page.edit(self.key, alt=value))
        if self.editor:
            self.editor.setAccessibleName(KINDS[block.kind])
            self.editor.setAcceptDrops(False)

    def resize_table(self, axis, delta):
        table = self.editor
        rows = [list(row) for row in self.page.model.find(self.key).cells]
        if axis == "row":
            if delta > 0:
                rows.insert(max(1, table.currentRow() + 1), [""] * len(rows[0]))
            elif len(rows) > 1:
                rows.pop(max(0, table.currentRow()))
        elif delta > 0:
            for row in rows:
                row.insert(max(0, table.currentColumn() + 1), "")
        elif len(rows[0]) > 1:
            for row in rows:
                row.pop(max(0, table.currentColumn()))
        self.page.edit(self.key, live=False, cells=tuple(tuple(row) for row in rows))

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(BLOCK_MIME):
            key = bytes(event.mimeData().data(BLOCK_MIME)).decode("ascii", errors="ignore")
            siblings = self.page.model.siblings(self.key)
            if key != self.key and any(b.id == key for b in siblings):
                event.acceptProposedAction()
        elif event.mimeData().hasUrls() or event.mimeData().hasImage():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        self.drop_edge = event.position().y() >= self.height() / 2
        self.update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.drop_edge = None
        self.update()

    def dropEvent(self, event):
        if event.mimeData().hasFormat(BLOCK_MIME):
            key = bytes(event.mimeData().data(BLOCK_MIME)).decode("ascii", errors="ignore")
            self.page.move_to(key, self.key, bool(self.drop_edge))
        else:
            self.page.insert_mime(event.mimeData(), after=self.key)
        self.drop_edge = None
        self.update()
        event.acceptProposedAction()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.drop_edge is not None:
            painter = QPainter(self)
            painter.setPen(QPen(self.palette().highlight().color(), 3))
            y = self.height() - 2 if self.drop_edge else 2
            painter.drawLine(30, y, self.width(), y)
            painter.end()


def decode_image(data):
    if len(data) > MAX_IMAGE:
        raise ValueError("画像は1枚24MB以下にしてください。")
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    if bytes(reader.format()).lower() not in (b"png", b"jpeg", b"jpg"):
        raise ValueError("PNGまたはJPEG画像を選んでください。")
    size = reader.size()
    if size.width() * size.height() > 32_000_000 or not size.isValid():
        raise ValueError("画像の解像度が大きすぎるか、破損しています（上限3200万画素）。")
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ValueError("画像を読み込めません。破損していないか確認してください。")
    return image


class NotePage(QWidget):
    def __init__(self):
        super().__init__()
        self.model, self.files = DocumentModel(), DocumentFileManager()
        self.rows, self.image_cache = {}, {}
        self.active_text = self.active_key = None
        self.edit_epoch = 0
        self.restoring = False
        self.stack = QUndoStack(self)
        self.stack.setUndoLimit(200)
        self.setAcceptDrops(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        横並び(layout, ページ見出し("Note", "file-lines"), ラベル("BETA", "beta"), None)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        for text, action in (("新規", self.new), ("開く", self.open), ("保存", self.save),
                             ("名前を付けて保存", lambda: self.save(save_as=True))):
            button(text, action, toolbar)
        formatting = QHBoxLayout()
        self.undo_button = button("元に戻す", self.stack.undo, formatting)
        self.redo_button = button("やり直す", self.stack.redo, formatting)
        self.stack.canUndoChanged.connect(self.undo_button.setEnabled)
        self.stack.canRedoChanged.connect(self.redo_button.setEnabled)
        self.undo_button.setEnabled(False)
        self.redo_button.setEnabled(False)
        toolbar.addStretch()
        button("＋ ブロック", self.add_menu, toolbar)
        layout.addLayout(formatting)
        for label, kind in (("B", "bold"), ("I", "italic"), ("取り消し線", "strike"),
                            ("コード", "inline"), ("リンク", "link")):
            b = button(label, lambda checked=False, k=kind: self.format_text(k), formatting)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        formatting.addStretch()
        hint = QLabel("/ で追加  ·  ⋮⋮ で移動・複製  ·  画像を貼り付け / ドロップ")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content = QWidget()
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(8, 20, 24, 40)
        self.body.setSpacing(4)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll, 1)
        self.stack.cleanChanged.connect(self.update_status)
        QApplication.instance().installEventFilter(self)
        self.render()
        self.update_status()

    def update_status(self, *_):
        name = str(self.files.path) if self.files.path else "無題のドキュメント"
        state = "保存済み" if self.stack.isClean() else "未保存の変更あり"
        warning = "  ·  原文保護：別名保存が必要です" if self.files.protected else ""
        self.status.setText(f"{name}  ·  {state}{warning}")

    def error(self, message):
        QMessageBox.warning(self, "Note", str(message))

    def render(self):
        self.restoring = True
        scroll = self.scroll.verticalScrollBar().value()
        self.active_text = None
        while self.body.count():
            item = self.body.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self.rows = {}
        for block in self.model.blocks:
            row = BlockRow(self, block)
            self.rows[block.id] = row
            self.body.addWidget(row)
        button("＋ ブロックを追加", self.add_menu, self.body)
        self.body.addStretch(1)
        self.restoring = False
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(scroll))

    def commit(self, after, title="ブロックを編集", merge_key=None, live=False):
        if after != self.model.blocks:
            self.stack.push(EditCommand(self, self.model.blocks, after, title, merge_key, live))

    def edit(self, key, live=True, **changes):
        if self.restoring:
            return
        block = self.model.find(key)
        if block:
            self.commit(replace_block(self.model.blocks, key, (replace(block, **changes),)),
                        merge_key=(key, tuple(changes), self.edit_epoch)
                        if live and set(changes) <= {"text", "alt"} else None, live=live)

    def focus_block(self, key, end=False):
        row = self.rows.get(key)
        if row and row.editor:
            row.editor.setFocus()
            if isinstance(row.editor, (QTextEdit, QPlainTextEdit)):
                cursor = row.editor.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.End if end else QTextCursor.MoveOperation.Start)
                row.editor.setTextCursor(cursor)
            self.scroll.ensureWidgetVisible(row)

    def split(self, key, editor):
        block = self.model.find(key)
        if not editor.toPlainText() and block.kind in ("bullet", "number", "check", "quote"):
            self.edit(key, live=False, kind="paragraph")
            self.focus_block(key)
            return
        cursor = editor.textCursor()
        # QTextCursorの位置をそのまま使うので、絵文字・日本語でもUTF-16の境界を維持する。
        left = QTextCursor(editor.document())
        left.setPosition(cursor.selectionStart(), QTextCursor.MoveMode.KeepAnchor)
        right = QTextCursor(editor.document())
        right.setPosition(cursor.selectionEnd())
        right.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        a, b = left.selection().toMarkdown().rstrip("\n"), right.selection().toMarkdown().rstrip("\n")
        next_kind = block.kind if block.kind in ("bullet", "number", "check") and editor.toPlainText() else "paragraph"
        new = Block(next_kind, b)
        self.commit(replace_block(self.model.blocks, key, (replace(block, text=a), new)), "段落を分割")
        self.focus_block(new.id)

    def join(self, key):
        siblings = self.model.siblings(key)
        index = next(i for i, b in enumerate(siblings) if b.id == key)
        if not index or siblings[index - 1].kind not in TEXT_KINDS:
            return
        previous, block = siblings[index - 1:index + 1]
        document = QTextDocument()
        document.setMarkdown(previous.text)
        cursor = QTextCursor(document)
        cursor.movePosition(QTextCursor.MoveOperation.End)
        other = QTextDocument()
        other.setMarkdown(block.text)
        selection = QTextCursor(other)
        selection.select(QTextCursor.SelectionType.Document)
        cursor.insertFragment(selection.selection())
        after = replace_block(self.model.blocks, previous.id, (replace(previous, text=document.toMarkdown().rstrip("\n")),))
        self.commit(replace_block(after, key, ()), "段落を結合")
        self.focus_block(previous.id, end=True)

    def add(self, kind="paragraph", after=None, parent=None, block=None):
        if kind == "image" and block is None:
            path, _ = QFileDialog.getOpenFileName(self, "画像を挿入", "", "画像 (*.png *.jpg *.jpeg)")
            if path:
                self.insert_image(Path(path).read_bytes(), after=after, parent=parent)
            return
        block = block or Block(kind, "詳細" if kind == "toggle" else "")
        if parent:
            target = self.model.find(parent)
            result = replace_block(self.model.blocks, parent, (replace(target, children=(*target.children, block)),))
        elif after and self.model.find(after):
            result = replace_block(self.model.blocks, after, (self.model.find(after), block))
        else:
            result = (*self.model.blocks, block)
        self.commit(result, "ブロックを追加")
        self.focus_block(block.id)

    def add_menu(self, row=None, child=False):
        if not isinstance(row, BlockRow):
            row = None
        if child and row.depth >= MAX_DEPTH:
            self.error("折りたたみは8階層までです。")
            return
        menu = QMenu(self)
        for kind, title in KINDS.items():
            if kind == "raw" or (kind == "toggle" and child and row.depth >= MAX_DEPTH - 1):
                continue
            menu.addAction(title, lambda k=kind: self.safe_add(k, row.key if row and not child else None,
                                                            row.key if row and child else None))
        menu.exec((row or self).mapToGlobal((row or self).rect().topLeft()))

    def safe_add(self, kind, after=None, parent=None):
        try:
            self.add(kind, after, parent)
        except (OSError, ValueError) as error:
            self.error(error)

    def block_menu(self, row, convert=False):
        menu = QMenu(self)
        block = self.model.find(row.key)
        if not convert:
            menu.addAction("上へ移動", lambda: self.move(row.key, -1))
            menu.addAction("下へ移動", lambda: self.move(row.key, 1))
            menu.addAction("複製", lambda: self.add(after=row.key, block=duplicate(block)))
            menu.addAction("削除", lambda: self.commit(replace_block(self.model.blocks, row.key, ()) or (Block(),), "ブロックを削除"))
            menu.addAction("下に追加", lambda: self.add_menu(row))
            menu.addSeparator()
        if block.kind in TEXT_KINDS:
            for kind, title in KINDS.items():
                if kind in TEXT_KINDS:
                    menu.addAction(title, lambda k=kind: self.edit(row.key, live=False, kind=k))
                elif convert and not block.text and kind != "raw":
                    menu.addAction(title, lambda k=kind: self.safe_add(k, after=row.key))
        menu.exec(row.mapToGlobal(row.rect().topLeft()))

    def move(self, key, delta):
        siblings = self.model.siblings(key)
        index = next(i for i, b in enumerate(siblings) if b.id == key)
        if 0 <= index + delta < len(siblings):
            self.move_to(key, siblings[index + delta].id, delta > 0)

    def move_to(self, key, target, below):
        siblings = self.model.siblings(target)
        if key == target or siblings is None or not any(b.id == key for b in siblings):
            return
        block, destination = self.model.find(key), self.model.find(target)
        after = replace_block(self.model.blocks, key, ())
        pair = (destination, block) if below else (block, destination)
        self.commit(replace_block(after, target, pair), "ブロックを移動")

    def format_text(self, kind):
        editor = self.active_text
        if editor is None or QApplication.focusWidget() is not editor:
            return
        cursor = editor.textCursor()
        form = QTextCharFormat()
        current = cursor.charFormat()
        if kind == "bold":
            form.setFontWeight(QFont.Weight.Normal if current.fontWeight() >= QFont.Weight.Bold else QFont.Weight.Bold)
        elif kind == "italic":
            form.setFontItalic(not current.fontItalic())
        elif kind == "strike":
            form.setFontStrikeOut(not current.fontStrikeOut())
        elif kind == "inline":
            form.setFontFixedPitch(not current.fontFixedPitch())
            form.setFontFamilies(["Consolas"] if not current.fontFixedPitch() else [self.font().family()])
        elif kind == "link":
            url, ok = QInputDialog.getText(self, "リンク", "URL（https://…）", text=current.anchorHref())
            if not ok:
                return
            if url and not url.lower().startswith(("https://", "http://", "mailto:", "#")):
                self.error("https / http / mailto / # のリンクを指定してください。")
                return
            form.setAnchor(bool(url))
            form.setAnchorHref(url)
            form.setFontUnderline(bool(url))
        self.edit_epoch += 1
        editor.mergeCurrentCharFormat(form)
        self.edit_epoch += 1
        editor.setFocus()

    def insert_image(self, data, after=None, parent=None):
        image = decode_image(data)
        mime = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
        key = self.model.add_image(data, mime)
        self.image_cache[key] = QPixmap.fromImage(image)
        self.add(after=after, parent=parent, block=Block("image", image=key, width=max(48, min(600, image.width()))))

    def insert_mime(self, mime, after=None):
        try:
            if mime.hasImage():
                image = QImage(mime.imageData())
                data = QByteArray()
                buffer = QBuffer(data)
                buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                if not image.save(buffer, "PNG"):
                    raise ValueError("クリップボードの画像を読み込めません。")
                self.insert_image(bytes(data), after=after)
                return True
            if mime.hasUrls():
                inserted = False
                for url in mime.urls():
                    if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in (".png", ".jpg", ".jpeg"):
                        path = Path(url.toLocalFile())
                        if path.stat().st_size > MAX_IMAGE:
                            raise ValueError("画像は1枚24MB以下にしてください。")
                        self.insert_image(path.read_bytes(), after=after)
                        inserted = True
                return inserted
        except (OSError, ValueError) as error:
            self.error(error)
            return True
        return False

    def dragEnterEvent(self, event):
        if event.mimeData().hasImage() or event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if self.insert_mime(event.mimeData()):
            event.acceptProposedAction()

    def confirm_discard(self):
        self.flush_editor()
        if self.stack.isClean():
            return True
        answer = QMessageBox.question(self, "Noteの未保存変更", "変更を保存しますか？",
                                      QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                      | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return answer == QMessageBox.StandardButton.Discard

    def new(self):
        if self.confirm_discard():
            self.model, self.files = DocumentModel(), DocumentFileManager()
            self.image_cache.clear()
            self.stack.clear()
            self.render()
            self.update_status()

    def open(self):
        if not self.confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Markdownを開く", "", "Markdown (*.md *.markdown)")
        if path:
            try:
                files = DocumentFileManager()
                document = files.load(path)
            except (OSError, ValueError, UnicodeError) as error:
                self.error(error)
                return
            self.files, self.model = files, document
            self.image_cache.clear()
            self.stack.clear()
            self.render()
            self.update_status()
            if document.warnings:
                self.error("\n".join(document.warnings))

    def flush_editor(self):
        QApplication.inputMethod().commit()
        focused = QApplication.focusWidget()
        if focused is not None and self.isAncestorOf(focused):
            # 表のセル編集や幅の数値入力を、Ctrl+Sでもモデルへ確定する。
            focused.clearFocus()

    def save(self, *, save_as=False):
        self.flush_editor()
        path = self.files.path
        if save_as or path is None or self.files.protected:
            suggested = str(path.with_stem(path.stem + "_編集")) if path and self.files.protected else str(path or "無題.md")
            name, _ = QFileDialog.getSaveFileName(self, "Markdownを保存", suggested, "Markdown (*.md)")
            if not name:
                return False
            path = Path(name)
            if path.suffix.lower() != ".md":
                path = path.with_name(path.name + ".md")
                if path.exists() and QMessageBox.question(
                    self, "上書きの確認", f"{path.name} は存在します。上書きしますか？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return False
        try:
            self.files.save(self.model, path)
        except (OSError, ValueError) as error:
            self.error(error)
            return False
        self.stack.setClean()
        self.update_status()
        return True

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.FocusIn and isinstance(obj, QWidget)
                and self.isAncestorOf(obj)):
            parent = obj
            while parent is not None and parent is not self and not isinstance(parent, BlockRow):
                parent = parent.parentWidget()
            if isinstance(parent, BlockRow):
                self.active_key = parent.key
                if not isinstance(obj, TextEditor):
                    self.active_text = None
        if (self.isVisible() and isinstance(obj, QWidget) and (obj is self or self.isAncestorOf(obj))
                and event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)):
            commands = {"Ctrl+N": self.new, "Ctrl+O": self.open, "Ctrl+S": self.save,
                        "Ctrl+Shift+S": lambda: self.save(save_as=True), "Ctrl+Z": self.stack.undo,
                        "Ctrl+Y": self.stack.redo, "Ctrl+Shift+Z": self.stack.redo,
                        "Ctrl+B": lambda: self.format_text("bold"), "Ctrl+I": lambda: self.format_text("italic"),
                        "Ctrl+K": lambda: self.format_text("link")}
            sequence = QKeySequence(event.keyCombination()).toString()
            if sequence in commands:
                if event.type() == QEvent.Type.ShortcutOverride:
                    event.accept()
                else:
                    commands[sequence]()
                return True
            if sequence == "Ctrl+V" and QApplication.clipboard().mimeData().hasImage():
                if event.type() == QEvent.Type.ShortcutOverride:
                    event.accept()
                else:
                    self.insert_mime(QApplication.clipboard().mimeData(), after=self.active_key)
                return True
        return super().eventFilter(obj, event)
