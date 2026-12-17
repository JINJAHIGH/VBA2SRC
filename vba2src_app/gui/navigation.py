"""ページとタブの移動履歴をウィンドウ内で管理する。"""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QToolTip,
    QWidget,
)
from shiboken6 import isValid

from .icon_button import 丸アイコンボタン
from .toast import 通知一覧


class 画面履歴(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.pages = window.ページ
        self.history = []
        self.index = -1
        self.restoring = False
        self.buttons = []
        self.watched = set()
        for step, icon, title in ((-1, "chevron-left", "戻る"), (1, "chevron-right", "進む")):
            button = 丸アイコンボタン(icon, title, lambda checked=False, n=step: self.移動(n))
            button.setParent(self.pages)
            self.buttons.append(button)
        self.通知一覧 = 通知一覧(self.pages, window.画面通知.履歴)
        self.通知ボタン = 丸アイコンボタン("bell", "通知履歴", self.通知一覧.切替, アイコンサイズ=18)
        self.通知ボタン.setParent(self.pages)
        self.記録()
        QApplication.instance().installEventFilter(self)

    def 記録(self, *_):
        if self.restoring:
            return
        page = self.pages.currentWidget()
        tabs = []
        for tab in page.findChildren(QTabWidget):
            if tab not in self.watched:
                self.watched.add(tab)
                tab.currentChanged.connect(self.記録)
            if tab.isVisibleTo(page) and tab.currentIndex() >= 0:
                tabs.append((tab, tab.currentIndex()))
        state = (self.pages.currentIndex(), tuple(tabs))
        if self.index < 0 or self.history[self.index] != state:
            self.index += 1
            self.history[self.index:] = [state]
        self.配置()

    def 配置(self):
        for i, button in enumerate(self.buttons):
            button.move(self.pages.width() - 132 + i * 38, 16)
            button.setEnabled(self.index > 0 if not i else self.index + 1 < len(self.history))
            button.raise_()
        self.通知ボタン.move(self.pages.width() - 56, 16)
        self.通知ボタン.raise_()
        if isValid(self.通知一覧) and not self.通知一覧.isHidden():
            self.通知一覧.配置()

    def 移動(self, step):
        if not self.pages.isEnabled() or self.restoring:
            return
        self.restoring = True
        try:
            i = self.index + step
            while 0 <= i < len(self.history):
                page, tabs = self.history[i]
                if all(idx < tab.count() and tab.isTabEnabled(idx) for tab, idx in tabs):
                    self.index = i
                    self.window.画面を切り替える(page)
                    for tab, idx in tabs:
                        tab.setCurrentIndex(idx)
                    break
                i += step
        finally:
            self.restoring = False
            self.配置()

    def eventFilter(self, obj, event):
        kind = event.type()
        if (kind in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress) and isValid(self.通知一覧)
                and not self.通知一覧.isHidden() and isinstance(obj, QWidget) and obj.window() is self.window):
            if kind == QEvent.Type.KeyPress and event.key() == Qt.Key_Escape:
                self.通知一覧.hide()
                return True
            if (kind == QEvent.Type.MouseButtonPress and obj not in (self.通知一覧, self.通知ボタン)
                    and not self.通知一覧.isAncestorOf(obj)):
                self.通知一覧.hide()
        # 標準の入力・確認ダイアログも、Enterで既定ボタンを押さない。
        if (kind == QEvent.Type.KeyPress and isinstance(obj, (QDialog, QPushButton, QLineEdit, QComboBox))
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            dialog = obj.window()
            if isinstance(dialog, QDialog) and not isinstance(dialog, QFileDialog):
                owner = dialog.parentWidget()
                while owner and owner is not self.window:
                    owner = owner.parentWidget()
                if owner and isinstance(dialog, QInputDialog) and isinstance(obj, (QLineEdit, QComboBox)):
                    if (not event.isAutoRepeat() and event.modifiers() & ~Qt.KeypadModifier == Qt.ControlModifier):
                        dialog.accept()
                    event.accept()
                    return True
                if owner and isinstance(obj, (QDialog, QPushButton)):
                    event.accept()
                    return True
        if obj is self.pages and kind in (QEvent.Type.Resize, QEvent.Type.Show):
            self.配置()
        elif kind == QEvent.Type.Enter and isinstance(obj, (QAbstractButton, QComboBox, QLabel)) and obj.toolTip():
            QToolTip.showText(QCursor.pos(), obj.toolTip(), obj)
        elif kind == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget) and obj.window() is self.window:
            if event.button() in (Qt.MouseButton.BackButton, Qt.MouseButton.ForwardButton):
                self.移動(-1 if event.button() == Qt.MouseButton.BackButton else 1)
                return True
        return False
