"""直近の実行条件と概要。抽出データや診断メッセージは保存しない。"""
import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from .. import preferences
from .widgets import ボタン, ラベル, 横並び


class Recent(QWidget):
    def __init__(self, page, replay):
        super().__init__()
        self.path = preferences.設定パス.with_name(f"recent-{page}.json")
        self.replay = replay
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        self.note = ラベル("", "muted")
        self.clear = ボタン("履歴を消去", lambda: self.save([]))
        横並び(layout, self.note, None, self.clear)
        table = self.table = QTableWidget(0, 6)
        table.setHorizontalHeaderLabels(["実行日時", "モード", "対象", "ファイル数", "結果", ""])
        table.setWordWrap(False)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(42)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        table.setColumnWidth(0, table.fontMetrics().horizontalAdvance("2000-12-31 23:59:59") + 32)
        layout.addWidget(table)
        required = {
            "extract": {"folder", "recursive", "sheets"},
            "compare": {"mode", "sheets", "ignore"},
            "search": {"folder", "keyword", "kind", "output", "split", "log", "name"},
        }[page]
        self.records = []
        try:
            rows = json.loads(self.path.read_text("utf8"))
            if isinstance(rows, list):
                self.records = [row for row in rows if isinstance(row, dict)
                                and isinstance(row.get("options"), dict)
                                and required <= row["options"].keys()
                                and (page != "search" or not row["options"]["folder"]
                                     or {"recursive", "exclude"} <= row["options"].keys())
                                and isinstance(row["options"].get("paths"), str)
                                and all(isinstance(row.get(k), str) for k in ("time", "mode", "status", "count"))]
        except (OSError, ValueError):
            pass
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        cutoff = (datetime.now() - timedelta(days=7)).isoformat(timespec="seconds")
        rows = [r for r in self.records if r["time"] >= cutoff][:20]
        if rows != self.records:
            self.records = rows
            self.persist()
        self.clear.setEnabled(bool(rows))
        self.note.setText("過去7日間・最新20件まで。パスや検索語を含む実行条件と概要を端末に保存します。"
                          if rows else "実行履歴はありません。")
        self.table.setRowCount(0)
        for i, row in enumerate(rows):
            self.table.insertRow(i)
            opts = row["options"]
            paths = [p.strip().strip('"') for p in opts["paths"].splitlines() if p.strip()]
            target = (Path(paths[0]).name or paths[0]) if paths else "—"
            if len(paths) > 1:
                target += f" ほか{len(paths)-1}件"
            if "keyword" in opts:
                target = f"「{opts['keyword']}」 {target}"
            for j, value in enumerate((row["time"].replace("T", " "), row["mode"], target, row["count"], row["status"])):
                item = QTableWidgetItem(value)
                item.setToolTip(opts["paths"] if j == 2 else value)
                self.table.setItem(i, j, item)
            button = ボタン("再実行", lambda checked=False, data=opts: self.replay(data))
            cell = QWidget()
            buttons = QVBoxLayout(cell)
            buttons.setContentsMargins(8, 5, 8, 5)
            buttons.addWidget(button)
            self.table.setCellWidget(i, 5, cell)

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

    def run(self, app, mode, options, message, job, done, summary):
        started = datetime.now().isoformat(timespec="seconds")

        def record(count=None, status="失敗"):
            row = dict(time=started, mode=mode, options=options, status=status,
                       count=str(count) if count is not None else "—")
            self.save([row, *self.records[:19]])

        def complete(result):
            record(*summary(result))
            done(result)

        app.処理を開始(message, job, complete, on_error=record)
