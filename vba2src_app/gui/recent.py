"""直近の実行条件と概要。抽出データや診断メッセージは保存しない。"""
import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QRect, QSize, Qt, QTimer
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import preferences
from .animated_widgets import チェックボックス
from .widgets import ボタン, ラベル, 横並び

PAGES = ("extract", "compare", "search", "sql")


def valid_records(page, rows):
    if not isinstance(rows, list):
        return []
    valid = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("options"), dict):
            continue
        opts = row["options"]
        strings, flags = ["paths"], []
        if page == "extract":
            flags = ["folder", "recursive", "sheets"]
        elif page == "sql":
            strings.append("connection")
        elif page == "compare":
            strings.append("mode")
            flags = ["sheets", "ignore"]
            if "partial" in opts:
                flags.append("partial")
        else:
            strings.extend(("keyword", "kind", "output", "name"))
            flags = ["folder", "split", "log"]
            if opts.get("folder"):
                flags.append("recursive")
                exclude = opts.get("exclude")
                if not isinstance(exclude, list) or len(exclude) != 2 or not all(
                    isinstance(group, list) and all(isinstance(v, str) for v in group) for group in exclude
                ):
                    continue
        keys = ("time", "mode", "status", "count")
        if not (all(isinstance(row.get(k), str) for k in keys)
                and all(isinstance(opts.get(k), str) for k in strings)
                and all(isinstance(opts.get(k), bool) for k in flags)):
            continue
        clean = {k: opts[k] for k in strings + flags}
        if page == "search" and opts["folder"]:
            clean["exclude"] = exclude
        valid.append({**{k: row[k] for k in keys}, "options": clean})
    return valid


def history_data(settings):
    cutoff = (datetime.now() - timedelta(days=settings.履歴日数)).isoformat(timespec="seconds")
    data = {}
    for page in PAGES:
        path = preferences.設定パス.with_name(f"recent-{page}.json")
        if path.exists():
            rows = valid_records(page, json.loads(path.read_text("utf8")))
            data[page] = [row for row in rows if row["time"] >= cutoff][:settings.履歴件数]
    return data


def merge_history(app, data):
    if not isinstance(data, dict):
        return
    for page in PAGES:
        incoming = valid_records(page, data.get(page))
        if not incoming:
            continue
        history = next((h for h in app.histories() if h.page == page), None)
        if history is None:
            history = Recent(page, None, app.設定)
            history.deleteLater()
        rows = sorted(history.records + incoming, key=lambda r: r["time"], reverse=True)
        unique = {json.dumps(row, sort_keys=True): row for row in rows}
        history.save(list(unique.values()))


class PathDelegate(QStyledItemDelegate):
    """区切りのない長い英数字も列幅で折り返す。"""

    flags = int(Qt.TextFlag.TextWrapAnywhere) | int(Qt.AlignmentFlag.AlignVCenter)

    def sizeHint(self, option, index):
        if not option.widget.wordWrap():
            return super().sizeHint(option, index)
        width = option.widget.columnWidth(index.column())
        bounds = QRect(0, 0, max(1, width - 20), 100000)
        height = option.fontMetrics.boundingRect(bounds, self.flags, index.data()).height()
        return QSize(width, height + 16)

    def paint(self, painter, option, index):
        if not option.widget.wordWrap():
            return super().paint(painter, option, index)
        style = QStyleOptionViewItem(option)
        self.initStyleOption(style, index)
        text, style.text = style.text, ""
        style.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, style, painter, style.widget)
        selected = style.state & QStyle.StateFlag.State_Selected
        painter.save()
        painter.setFont(style.font)
        painter.setPen(style.palette.color(QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text))
        painter.drawText(style.rect.adjusted(8, 4, -8, -4), self.flags, text)
        painter.restore()


class RestoredOptions(QWidget):
    """履歴からの一時的な上書き。個人設定には書き戻さない。"""

    def __init__(self, layout):
        super().__init__()
        self.fields = {}
        content = QVBoxLayout(self)
        content.setContentsMargins(0, 0, 0, 0)
        横並び(content, ラベル("履歴から復元した設定", "muted"), None, ボタン("現在の設定に戻す", self.reset))
        for key, label in (("sheets", "Excelシートの内容を取得する"),
                           ("recursive", "サブフォルダを含める"), ("ignore", "VBA保存差分を無視する")):
            self.fields[key] = チェックボックス(label)
            content.addWidget(self.fields[key])
        self.name = ラベル("", "muted")
        self.name.setWordWrap(True)
        content.addWidget(self.name)
        layout.addWidget(self)
        self.hide()

    def reset(self):
        self.hide()
        self.pattern = None
        self.name.clear()
        for field in self.fields.values():
            field.setChecked(False)
            field.hide()

    def restore(self, opts):
        for key, field in self.fields.items():
            field.setVisible(key in opts and (key != "recursive" or opts.get("folder", False)))
            field.setChecked(opts.get(key, False))
        self.pattern = opts.get("name")
        self.name.setVisible(bool(self.pattern))
        self.name.setText(f"検索フォルダ名　{self.pattern}")
        self.show()

    def value(self, key, default):
        if self.isHidden():
            return default
        if key == "name":
            return self.pattern
        field = self.fields[key]
        return default if field.isHidden() else field.isChecked()


class Recent(QWidget):
    def __init__(self, page, replay, settings=None):
        super().__init__()
        self.path = preferences.設定パス.with_name(f"recent-{page}.json")
        self.replay = replay
        self.settings = settings or preferences.GUI設定()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        self.note = ラベル("", "muted")
        self.clear = ボタン("履歴を消去", lambda: self.save([]))
        self.note.setWordWrap(True)
        self.detail = チェックボックス("オブジェクト名を複数行で表示" if page == "sql" else "フルパスを複数行で表示")
        self.detail.setChecked(True)
        self.detail.toggled.connect(self.refresh)
        横並び(layout, self.note, self.clear).setStretch(0, 1)
        layout.addWidget(self.detail)
        table = self.table = QTableWidget(0, 5)
        count_label = "件数" if page == "sql" else "ファイル数"
        table.setHorizontalHeaderLabels(["実行日時", "モード", "対象", count_label, "結果"])
        table.setItemDelegateForColumn(2, PathDelegate(table))
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        table.setVerticalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
        table.verticalHeader().setMinimumSectionSize(42)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(42)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header = table.horizontalHeader()
        header.setMinimumSectionSize(52)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for i, sample in enumerate(("2000-12-31 23:59:59", "サブフォルダ含む", "対象", "ファイル数", "一部成功")):
            table.setColumnWidth(i, 420 if i == 2 else table.fontMetrics().horizontalAdvance(sample) + 32)
        if page == "sql":
            header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
            for i, sample in ((1, "定義取得"), (3, count_label)):
                table.setColumnWidth(i, table.fontMetrics().horizontalAdvance(sample) + 32)
        self.resize_timer = QTimer(self)
        self.resize_timer.setSingleShot(True)
        self.resize_timer.timeout.connect(table.resizeRowsToContents)
        header.sectionResized.connect(lambda *_: self.resize_timer.start(60))
        layout.addWidget(table)
        self.restore = ボタン("条件を復元", lambda: self.action(False))
        self.run_again = ボタン("再実行", lambda: self.action(True), 強調=True)
        横並び(layout, None, self.restore, self.run_again)
        table.itemSelectionChanged.connect(self.selection_changed)
        self.page = page
        try:
            rows = json.loads(self.path.read_text("utf8"))
            self.records = valid_records(page, rows)
        except (OSError, ValueError):
            self.records = []
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def selection_changed(self):
        for button in (self.restore, self.run_again):
            button.setEnabled(bool(self.table.selectedItems()))

    def action(self, execute):
        index = self.table.currentRow()
        if 0 <= index < len(self.records) and self.table.selectedItems():
            self.replay(self.records[index]["options"], execute)

    def refresh(self):
        days, limit = self.settings.履歴日数, self.settings.履歴件数
        cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        rows = [r for r in self.records if r["time"] >= cutoff][:limit]
        if rows != self.records:
            self.records = rows
            self.persist()
        self.clear.setEnabled(bool(rows))
        state = "履歴の保存はオフです。" if not self.settings.履歴を保存 else ""
        self.note.setText(state + f"過去{days}日間・最新{limit}件まで。"
                          + ("行を選択してください。" if rows else "実行履歴はありません。"))
        selected = self.table.currentRow()
        self.table.setRowCount(0)
        self.table.setWordWrap(self.detail.isChecked())
        for i, row in enumerate(rows):
            self.table.insertRow(i)
            opts = row["options"]
            paths = [p.strip().strip('"') for p in opts["paths"].splitlines() if p.strip()]
            target = (Path(paths[0]).name or paths[0]) if paths else "—"
            if len(paths) > 1:
                target += f" ほか{len(paths)-1}件"
            if "keyword" in opts:
                target = f"「{opts['keyword']}」 {target}"
            details = list(paths)
            if self.page == "sql":
                details.insert(0, f"接続先：{opts['connection']}")
            if "keyword" in opts:
                details.insert(0, f"検索語：{opts['keyword']}")
                details.append(f"出力先：{opts['output']}")
            full = "\n".join(details) or "—"
            if self.detail.isChecked():
                target = full
            for j, value in enumerate((row["time"].replace("T", " "), row["mode"], target, row["count"], row["status"])):
                item = QTableWidgetItem(value)
                item.setToolTip(full if j == 2 else value)
                self.table.setItem(i, j, item)
        self.table.resizeRowsToContents()
        if rows:
            self.table.selectRow(max(0, min(selected, len(rows)-1)))
        self.selection_changed()

    def save(self, rows):
        self.records = rows
        self.refresh()
        self.persist()

    def persist(self):
        try:
            if not self.records:
                self.path.unlink(missing_ok=True)
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self.path.parent, delete=False) as f:
                f.write(json.dumps(self.records, ensure_ascii=False).encode("utf8"))
            Path(f.name).replace(self.path)
        except OSError:
            self.note.setText("履歴ファイルを更新できませんでした。")

    def recorder(self, mode, options):
        started = datetime.now().isoformat(timespec="seconds")

        def record(count=None, status="失敗"):
            if not self.settings.履歴を保存:
                return
            row = dict(time=started, mode=mode, options=options, status=status,
                       count=str(count) if count is not None else "—")
            self.save([row, *self.records[:self.settings.履歴件数 - 1]])

        return record

    def run(self, app, mode, options, message, job, done, summary):
        record = self.recorder(mode, options)

        def complete(result):
            record(*summary(result))
            done(result)

        app.処理を開始(message, job, complete, on_error=record)
