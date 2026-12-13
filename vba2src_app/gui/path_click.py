"""出力メッセージのローカルパスを Ctrl+クリックで開く。"""

import re
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QPlainTextEdit, QStatusBar

from .widgets import パスを開く


def find_path(text, position=None):
    for match in re.finditer(r'(?:[A-Za-z]:[\\/]|\\\\)[^"<>|?*\r\n]*', text):
        start = match.start()
        raw = match.group()
        ends = [len(raw)] + [m.start() for m in reversed(list(re.finditer(r"[\s（）、。，）]", raw)))]
        for end in ends:
            if position is not None and not start <= position <= start + end:
                continue
            path = Path(raw[:end].rstrip())
            if not path.is_absolute():
                continue
            if path.is_file():
                return path.parent
            if path.is_dir():
                return path
    return None


class PathClick(QObject):
    def __init__(self, widget, text=None):
        super().__init__(widget)
        self.widget = widget
        self.text = text
        target = widget.viewport() if isinstance(widget, QPlainTextEdit) else widget
        target.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (event.type() != QEvent.Type.MouseButtonRelease or event.button() != Qt.MouseButton.LeftButton
                or not event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            return False
        widget = self.widget
        if isinstance(widget, QPlainTextEdit):
            cursor = widget.cursorForPosition(event.position().toPoint())
            text = cursor.block().text()
            pos = len(text.encode("utf-16-le")[:cursor.positionInBlock() * 2].decode("utf-16-le", "ignore"))
            path = find_path(text, pos)
        else:
            path = find_path(widget.currentMessage() if isinstance(widget, QStatusBar) else self.text)
        return bool(path and パスを開く(path))
