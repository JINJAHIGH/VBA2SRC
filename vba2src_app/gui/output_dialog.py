"""抽出・比較結果の出力先と出力後の動作を選ぶ。"""

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QPushButton, QVBoxLayout

from ..preferences import 設定を保存
from .animated_widgets import チェックボックス
from .widgets import (
    パスを開く,
    パス入力値,
    パス欄,
    フォルダ入力,
    ボタン,
    ラベル,
    出力オプションを配置,
    横並び,
)


class OutputButton(QPushButton):
    def __init__(self, title, export):
        super().__init__(title)
        self.export = export
        self.setAcceptDrops(True)
        hint = "ブラウザーで閲覧できるHTMLを保存します。" if title == "HTML出力" else "全件の結果をフォルダに保存します。"
        self.setToolTip(hint + "\nクリックで出力先を選択。フォルダをドロップすると直接出力します。")
        self.clicked.connect(lambda: export(None))

    def dragEnterEvent(self, event):
        if フォルダ入力.ドロップ先(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dropEvent(self, event):
        if folder := フォルダ入力.ドロップ先(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.export(folder)


class OutputDialog(QDialog):
    def __init__(self, parent, html, initial, name, open_after, office, visible_count=None):
        super().__init__(parent)
        self.setWindowTitle("HTML出力" if html else "全ファイル出力")
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        self.folder = パス欄(layout, "出力先フォルダ", initial, 出力先=True)
        self.folder.setPlaceholderText("フォルダをドロップ、または参照から選択")
        preview = ラベル(("ファイル名の例　" if html else "フォルダ名の例　") + name, "muted")
        preview.setWordWrap(True)
        layout.addWidget(preview)
        self.modules = チェックボックス("モジュール別テキストファイル生成", self)
        self.logs = チェックボックス("詳細ログを保存する", self)
        if not html and office:
            出力オプションを配置(layout, self.modules, self.logs)
        else:
            self.modules.hide()
            self.logs.hide()
        self.filtered = None
        if html and visible_count is not None:
            self.filtered = チェックボックス("現在の絞り込みを適用する", self)
            layout.addWidget(self.filtered)
            note = ラベル(f"ファイル一覧の {visible_count} 件だけをHTMLとExcel用の表に出力します。"
                       "閉じたフォルダ内のファイルも含みます。", "muted")
            note.setStyleSheet("font-size: 9pt; padding-left: 22px;")
            note.setWordWrap(True)
            layout.addWidget(note)
            self.filtered.setToolTip(note.text())
        self.folder.setToolTip("出力先のフォルダを入力、参照、またはドロップします。")
        self.open_after = チェックボックス("出力完了後にファイルを開く" if html else "出力完了後にフォルダを開く")
        self.open_after.setChecked(open_after)
        layout.addWidget(self.open_after)
        submit = ボタン("出力", self.accept, 強調=True)
        submit.setDefault(True)
        submit.setToolTip("選択した設定で出力します。")
        self.open_after.setToolTip("出力が完了したら保存先を開きます。")
        self.folder.textChanged.connect(lambda: submit.setEnabled(bool(パス入力値(self.folder))))
        submit.setEnabled(bool(パス入力値(self.folder)))
        cancel = ボタン("キャンセル", self.reject)
        cancel.setToolTip("出力せずに閉じます。")
        横並び(layout, None, cancel, submit)


def run_export(app, html, folder, initial, name, office, writer, *, visible_count=None):
    settings = app.設定
    key = "HTMLを開く" if html else "比較フォルダを開く"
    open_after = getattr(settings, key)
    modules = logs = filtered = False
    if folder is None:
        dialog = OutputDialog(app, html, initial, name, open_after, office, visible_count)
        dialog.finished.connect(dialog.deleteLater)
        if not dialog.exec():
            return
        filtered = dialog.filtered is not None and dialog.filtered.isChecked()
        folder = パス入力値(dialog.folder)
        modules, logs = dialog.modules.isChecked(), dialog.logs.isChecked()
        if dialog.open_after.isChecked() != open_after:
            open_after = dialog.open_after.isChecked()
            settings = replace(settings, **{key: open_after})
            try:
                設定を保存(settings)
            except OSError as error:
                app.状態を表示(f"出力設定を保存できません。{error}", 水準="ERROR")
                return
            app.設定 = settings

    def write():
        if filtered:
            return writer(Path(folder).resolve(), modules, logs, filtered=True)
        return writer(Path(folder).resolve(), modules, logs)

    def done(path):
        message = "出力しました。"
        if open_after and not パスを開く(path):
            message = "出力しましたが、開けませんでした。"
        app.状態を表示(f"{message} {path}", 通知=True)

    app.処理を開始("結果を出力しています…", write, done)
