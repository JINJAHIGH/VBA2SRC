"""Noteを開く時だけ起動する、ローカル完結のTiptap編集画面。"""

import base64
import json
from pathlib import Path
from threading import Thread

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QEvent,
    QEventLoop,
    QIODevice,
    QObject,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QDesktopServices, QFont, QImageReader, QPalette, QShortcut, QTextDocument
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMenu, QMessageBox, QVBoxLayout, QWidget

from ..note import MAX_IMAGE
from ..note_web import WebDocumentFiles, asset_from_data, empty_document, legacy_document, validate_document
from .widgets import ページ見出し, ボタン, ラベル, 横並び


class FileOperation(QObject):
    finished = Signal(object)

    def run(self, action):
        try:
            self.finished.emit((action(), None))
        except Exception as error:
            self.finished.emit((None, error))


def inline_nodes(markdown):
    """旧NoteのインラインMarkdownをQtで解釈して、新しい文書へ移す。"""
    document = QTextDocument()
    document.setMarkdown(markdown)
    result = []
    block = document.begin()
    while block.isValid():
        if result:
            result.append({"type": "hardBreak"})
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid() and fragment.text():
                fmt = fragment.charFormat()
                marks = []
                for name, enabled in (("bold", fmt.fontWeight() >= QFont.Weight.Bold), ("italic", fmt.fontItalic()),
                                      ("strike", fmt.fontStrikeOut()), ("code", fmt.fontFixedPitch())):
                    if enabled:
                        marks.append({"type": name})
                if fmt.isAnchor():
                    marks.append({"type": "link", "attrs": {"href": fmt.anchorHref()}})
                item = {"type": "text", "text": fragment.text()}
                if marks:
                    item["marks"] = marks
                result.append(item)
            iterator += 1
        block = block.next()
    return result


class LocalRequests(QWebEngineUrlRequestInterceptor):
    def __init__(self, directory, parent):
        super().__init__(parent)
        self.directory = directory.resolve()

    def interceptRequest(self, info):
        url = info.requestUrl()
        allowed = url.scheme() in {"data", "blob", "qrc"}
        if url.isLocalFile():
            allowed = Path(url.toLocalFile()).resolve().is_relative_to(self.directory)
        if not allowed:
            info.block(True)


class EditorPage(QWebEnginePage):
    def __init__(self, profile, parent, entry):
        super().__init__(profile, parent)
        self.entry = entry
        self.errors = []

    def acceptNavigationRequest(self, url, navigation, main_frame):
        if url == self.entry:
            return True
        if navigation == QWebEnginePage.NavigationType.NavigationTypeLinkClicked and url.scheme() in {"https", "http", "mailto"}:
            QDesktopServices.openUrl(url)
        return False

    def javaScriptConsoleMessage(self, level, message, line, source):
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            self.errors.append(f"{line}: {message}")


class NoteBridge(QObject):
    documentReady = Signal(str)
    themeChanged = Signal(str)

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    @Slot()
    def ready(self):
        self.owner.channel_ready = True
        self.owner.send_document()

    @Slot()
    def loaded(self):
        self.owner.ready = True
        self.owner.loading.hide()

    @Slot(bool)
    def changed(self, dirty):
        self.owner.dirty = dirty
        self.owner.update_status()

    @Slot(str)
    def action(self, action):
        # WebChannel応答を終えてから、モーダルダイアログや保存処理へ入る。
        actions = {"new": self.owner.new, "open": self.owner.open, "save": self.owner.save,
                   "saveAs": lambda: self.owner.save(save_as=True)}
        if action in actions:
            QTimer.singleShot(0, actions[action])

    @Slot(str)
    def reportError(self, message):
        self.owner.ready = False
        self.owner.web_page.errors.append(message)
        self.owner.loading.setText("Noteを表示できません。ページを開き直してください。")
        self.owner.loading.show()

    @Slot(str)
    def copyText(self, text):
        QApplication.clipboard().setText(text)

    @Slot(str)
    def openLink(self, url):
        target = QUrl(url)
        if target.scheme() in {"https", "http", "mailto"}:
            QDesktopServices.openUrl(target)

    @Slot(str, str, result=str)
    def importImage(self, uri, name):
        try:
            if len(uri) > MAX_IMAGE * 4 // 3 + 100:
                raise ValueError("画像は24MB以下にしてください。")
            prefix, encoded = uri.split(",", 1)
            mime = {"data:image/png;base64": "image/png", "data:image/jpeg;base64": "image/jpeg"}.get(prefix)
            if mime is None:
                raise ValueError("PNGまたはJPEG画像を選んでください。")
            data = base64.b64decode(encoded, validate=True)
            buffer = QBuffer()
            buffer.setData(QByteArray(data))
            buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            reader = QImageReader(buffer)
            size = reader.size()
            if not size.isValid() or size.width() * size.height() > 40_000_000:
                raise ValueError("画像を読み取れないか、解像度が4000万画素を超えています。")
            if reader.read().isNull():
                raise ValueError("画像が破損しているため読み込めません。")
            key, uri = asset_from_data(data, mime)
            self.owner.files.assets[key] = uri
            return json.dumps({"key": key, "uri": uri, "width": size.width()})
        except (ValueError, TypeError) as error:
            return json.dumps({"error": str(error)}, ensure_ascii=False)


class NotePage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.files = WebDocumentFiles()
        self.document = empty_document()
        self.dirty = self.ready = self.channel_ready = self.busy = False
        self.warning = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(9)
        横並び(layout, ページ見出し("Note", "file-lines"), ラベル("BETA", "beta"), None)
        self.save_button = ボタン("保存", self.save, 強調=True, 説明="Markdownに保存します（Ctrl+S）。")
        self.display_button = ボタン("表示", self.display_menu)
        self.insert_button = ボタン("ブロック追加", lambda: self.command("Note.addBlock()"))
        横並び(layout, ボタン("新規", self.new), ボタン("開く", self.open), self.save_button,
            ボタン("名前を付けて保存", lambda: self.save(save_as=True)), None, self.display_button)
        self.status = ラベル("新規文書", "hint")
        横並び(layout,
            ボタン("元に戻す", lambda: self.command("noteEditor.chain().focus().undo().run()")),
            ボタン("やり直す", lambda: self.command("noteEditor.chain().focus().redo().run()")),
            self.insert_button, None, self.status)
        self.loading = QLabel("Noteを準備しています…", self)
        self.loading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.loading)
        directory = Path(__file__).resolve().parents[1] / "assets/note"
        entry = QUrl.fromLocalFile(str(directory / "index.html"))
        self.profile = QWebEngineProfile(self)
        self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        self.interceptor = LocalRequests(directory, self.profile)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        self.view = QWebEngineView(self)
        self.web_page = EditorPage(self.profile, self.view, entry)
        self.view.setPage(self.web_page)
        settings = self.web_page.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        # ローカルのJS/CSSを読み込む。アクセス先はLocalRequestsで同梱ディレクトリに限定する。
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.bridge = NoteBridge(self)
        self.channel = QWebChannel(self.web_page)
        self.channel.registerObject("note", self.bridge)
        self.web_page.setWebChannel(self.channel)
        self.view.loadFinished.connect(self.load_finished)
        self.web_page.renderProcessTerminated.connect(self.renderer_stopped)
        layout.addWidget(self.view, 1)
        self.view.setUrl(entry)
        for keys, action in (("Ctrl+N", self.new), ("Ctrl+O", self.open), ("Ctrl+S", self.save),
                             ("Ctrl+Shift+S", lambda: self.save(save_as=True))):
            shortcut = QShortcut(keys, self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)

    def load_finished(self, succeeded):
        if not succeeded:
            self.loading.setText("Noteの編集画面を読み込めませんでした。")
        self.apply_theme()

    def renderer_stopped(self, status, code):
        self.ready = False
        self.loading.setText("Noteの描画が停止しました。未保存の内容があるため、このまま終了せず状態を確認してください。")
        self.loading.show()

    def apply_theme(self):
        if self.channel_ready:
            palette = self.palette()
            colors = {name: palette.color(role).name() for name, role in {
                "bg": QPalette.ColorRole.Base, "fg": QPalette.ColorRole.Text,
                "panel": QPalette.ColorRole.Base, "code": QPalette.ColorRole.Window,
                "blue": QPalette.ColorRole.Accent, "selected": QPalette.ColorRole.Highlight,
            }.items()}
            colors["muted"] = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text).name()
            colors["font"] = self.font().family()
            colors["dark"] = palette.color(QPalette.ColorRole.Window).lightness() < 128
            self.bridge.themeChanged.emit(json.dumps(colors))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in {QEvent.Type.PaletteChange, QEvent.Type.ApplicationPaletteChange, QEvent.Type.FontChange} and hasattr(self, "bridge"):
            self.apply_theme()

    def update_status(self):
        name = self.files.path.name if self.files.path else "新規文書"
        text = name + ("  •  未保存の変更" if self.dirty else "")
        self.status.setText(self.status.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, 160))
        self.status.setToolTip(str(self.files.path or ""))

    def command(self, source):
        if self.ready and not self.busy:
            self.web_page.runJavaScript(source)

    def display_menu(self):
        if not self.ready:
            return
        try:
            attrs = self.snapshot()["document"].get("attrs", {})
        except ValueError as error:
            self.error(error)
            return
        menu = QMenu(self)
        for label, key in (("左右の余白を縮小", "wide"), ("文字を小さく", "small")):
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(bool(attrs.get(key)))
            action.triggered.connect(lambda value, name=key: self.command(f"Note.option({json.dumps(name)}, {json.dumps(value)})"))
        menu.addSeparator()
        for label, value in (("標準の書体", "sans"), ("明朝", "serif"), ("等幅", "mono")):
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(attrs.get("font", "sans") == value)
            action.triggered.connect(lambda checked=False, name=value: self.command(f"Note.option('font', {json.dumps(name)})"))
        menu.exec(self.display_button.mapToGlobal(self.display_button.rect().bottomLeft()))

    def send_document(self):
        self.ready = False
        self.bridge.documentReady.emit(json.dumps({"document": self.document, "assets": self.files.assets,
                                                    "path": str(self.files.path or ""), "warning": self.warning}, ensure_ascii=False))
        self.apply_theme()

    def javascript(self, source, *, timeout=5000):
        """保存・終了の境界でだけ最新状態を取得し、毎打鍵で文書を転送しない。"""
        loop = QEventLoop(self)
        timer = QTimer(self, singleShot=True)
        timer.timeout.connect(loop.quit)
        result = []
        active = True

        def received(value):
            if active:
                result.append(value)
                loop.quit()

        self.web_page.runJavaScript(source, received)
        timer.start(timeout)
        loop.exec()
        active = False
        timer.stop()
        timer.deleteLater()
        loop.deleteLater()
        if not result or result[0] is None:
            raise ValueError("Noteの応答を確認できません。少し待ってから再実行してください。")
        return result[0]

    def snapshot(self):
        if not self.ready:
            raise ValueError("Noteの準備が終わるまでお待ちください。")
        QApplication.inputMethod().commit()
        data = json.loads(self.javascript("window.Note.snapshot()"))
        validate_document(data["document"])
        self.document = data["document"]
        self.dirty = data["dirty"]
        return data

    def file_operation(self, action):
        """大きな画像や共有フォルダのI/O中も、Qtのイベント処理を継続する。"""
        loop = QEventLoop(self)
        worker = FileOperation(self)
        result = []

        def finished(value):
            result.append(value)
            loop.quit()

        worker.finished.connect(finished)
        enabled = self.view.isEnabled()
        was_busy = self.busy
        self.busy = True
        self.view.setEnabled(False)
        self.loading.setText("Noteのファイルを処理しています…")
        self.loading.show()
        thread = Thread(target=worker.run, args=(action,), daemon=True)
        thread.start()
        loop.exec()
        thread.join()
        self.view.setEnabled(enabled)
        self.loading.hide()
        self.busy = was_busy
        worker.deleteLater()
        loop.deleteLater()
        value, error = result[0]
        if error is not None:
            raise error
        return value

    def error(self, error):
        QMessageBox.warning(self, "Note", str(error))

    def confirm_discard(self):
        if self.busy:
            return False
        try:
            if self.ready:
                self.snapshot()
            elif self.dirty:
                raise ValueError("Noteの応答がありません。未保存の変更があるため終了を中止しました。")
        except (ValueError, TypeError) as error:
            self.error(error)
            return False
        if not self.dirty:
            return True
        answer = QMessageBox.question(self, "Noteの未保存変更", "変更を保存しますか？",
                                      QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                                      QMessageBox.StandardButton.Save)
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return answer == QMessageBox.StandardButton.Discard

    def new(self):
        if self.confirm_discard():
            self.files, self.document, self.warning = WebDocumentFiles(), empty_document(), ""
            self.dirty = False
            self.send_document()

    def load_path(self, path):
        files = WebDocumentFiles()
        document, legacy = self.file_operation(lambda: files.load_web(path))
        if legacy is not None:
            document = legacy_document(legacy, inline_nodes)
        self.files, self.document = files, document
        self.warning = "\n".join(legacy.warnings) if legacy is not None else ""
        self.dirty = False
        if self.channel_ready:
            self.send_document()

    def open(self):
        if not self.confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Markdownを開く", "", "Markdown (*.md *.markdown)")
        if path:
            try:
                self.load_path(path)
            except (OSError, ValueError, UnicodeError) as error:
                self.error(error)

    def save(self, *, save_as=False, path=None):
        if self.busy:
            return False
        self.busy = True
        try:
            data = self.snapshot()
            target = Path(path) if path is not None else self.files.path
            if path is None and (save_as or target is None or self.files.protected):
                suggested = str(target.with_stem(target.stem + "_編集")) if target and self.files.protected else str(target or "無題.md")
                name, _ = QFileDialog.getSaveFileName(self, "Markdownを保存", suggested, "Markdown (*.md)")
                if not name:
                    return False
                target = Path(name)
                if target.suffix.lower() != ".md":
                    target = target.with_name(target.name + ".md")
                    if target.exists() and QMessageBox.question(self, "上書きの確認", f"{target.name} は存在します。上書きしますか？",
                                                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                                               QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                        return False
            self.file_operation(lambda: self.files.save_web(data["document"], target))
            serialized = json.dumps(data["document"], ensure_ascii=False, separators=(",", ":"))
            self.web_page.runJavaScript(f"Note.saved({data['revision']}, {json.dumps(str(target))}, {json.dumps(serialized)})")
            self.dirty = False
            return True
        except (OSError, ValueError, TypeError, UnicodeError) as error:
            self.error(error)
            return False
        finally:
            self.busy = False
