"""比較HTMLの統合表示を読み取る。スクリプトや外部ファイルは実行・参照しない。"""

import json
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path

from .batch import 抽出項目
from .comparison_html import 状態名
from .comparison_store import 日時を確認, 比較記録, 相対パスを読む, 行コメント, 行参照
from .diff_rows import 差分項目
from .worksheet_compare import シート差分の種類

状態 = {value: key for key, value in 状態名.items()}


class 比較HTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.metadata = None
        self.capture = None
        self.target = 0
        self.files = {}
        self.comments = {}
        self.article = self.row = self.comment = None
        self.complete = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and a.get("id") == "comparison-metadata":
            self.capture = tag
            self.data = []
        elif tag == "div" and "data-prefix" in a:
            self.target += 1
            self.files[0, self.target] = {}
        elif tag == "article":
            self.article = a
            self.path = 相対パスを読む(a["data-path"])
            self.sheet = (None, None)
            self.rows = []
            self.note = ""
        elif tag == "script" and self.article and a.get("class") == "sheet-values":
            self.capture = tag
            self.data = []
        elif tag == "tr" and "data-diff-row" in a:
            if int(a["data-diff-row"]) != len(self.rows) + 1:
                raise ValueError
            self.row = a
        elif tag == "code" and self.row is not None:
            self.capture = tag
            self.data = []
        elif tag == "aside" and a.get("class") == "line-comment":
            self.comment = a
            self.times = []
            self.editor = ""
            self.body = None
        elif tag == "time" and self.comment is not None:
            日時を確認(a["datetime"])
            self.times.append(a["datetime"])
        elif tag == "p" and (self.comment is not None or "file-note" in a.get("class", "").split()):
            self.capture = tag
            self.data = []

    def handle_data(self, data):
        if self.capture:
            self.data.append(data)
        elif self.comment is not None and len(self.times) == 1 and data.startswith("更新 "):
            self.editor = data[3:].rstrip()

    def handle_endtag(self, tag):
        if tag == self.capture:
            value = "".join(self.data)
            self.capture = None
            if tag == "script":
                if self.article:
                    pair = json.loads(value)
                    if not isinstance(pair, list) or len(pair) != 2 or not all(
                        v is None or isinstance(v, dict) and all(isinstance(s, str) for s in v.values()) for v in pair
                    ):
                        raise ValueError
                    self.sheet = pair
                else:
                    self.metadata = json.loads(value)
            elif tag == "code":
                a = self.row
                self.rows.append((状態[a["data-kind"]], int(a["data-before-line"] or 0) or "",
                                  int(a["data-after-line"] or 0) or "", value))
                self.row = None
            elif self.comment is not None:
                self.body = value
            else:
                self.note = value
        elif tag == "aside" and self.comment is not None:
            self.add_comment()
            self.comment = None
        elif tag == "article":
            a = self.article
            files = self.files[0, self.target]
            if self.path in files or self.row is not None:
                raise ValueError
            files[self.path] = 差分項目(self.path, 状態[a["data-status"]], a["data-type"],
                                     *self.sheet, 既存行=tuple(self.rows), 注記=self.note)
            # 旧HTMLの統合行は変更箇所だけだったため、表と同じ全行にコメント位置を移す。
            項目 = files[self.path]
            if a["data-type"] == シート差分の種類 and any(v is not None for v in self.sheet):
                全行, 対応 = 項目.全文の行(self.rows)
                if len(全行) > len(self.rows):
                    番号 = {元 + 1: 新 for 新, 元 in enumerate(対応, 1) if 元 is not None}
                    for key in list(self.comments):
                        if key.target == self.target and key.path == self.path.as_posix() and key.side == "diff":
                            新位置 = replace(key, line=番号[key.line], end_line=番号[key.end_line] if key.end_line else None)
                            self.comments[新位置] = self.comments.pop(key)
                    files[self.path] = replace(項目, 既存行=tuple(全行))
            self.article = None
        elif tag == "html":
            self.complete = True

    def add_comment(self):
        a = self.comment
        side = a["data-side"]
        line = int(a["data-line"])
        start = a.get("data-start-column")
        end = a.get("data-end-column")
        if side not in ("diff", "old", "new", "file") or line < 1 or self.body is None:
            raise ValueError
        key = 行参照(0, self.target, self.path.as_posix(), side, line,
                   int(start) if start else None, int(a.get("data-end-line") or line) if start else None,
                   int(end) if end else None)
        if side == "file" and (line != 1 or start or a.get("data-end-column")):
            raise ValueError
        if key in self.comments or (key.end_line or line) < line or min(key.start_column or 0, key.end_column or 0) < 0:
            raise ValueError
        self.comments[key] = 行コメント(self.body, a["data-user-id"], self.times[0],
                                     self.times[1] if len(self.times) > 1 else None, self.editor or None)

    def result(self):
        m = self.metadata
        if not self.complete or self.article or self.comment or not isinstance(m, dict):
            raise ValueError
        if m["schema"] != "vba2src.diff-report" or m["version"] != 1:
            raise ValueError
        targets = m.get("targets", [m["target"]])
        if not isinstance(targets, list) or not targets or len(targets) != self.target:
            raise ValueError
        if m["compared_at"] is not None:
            日時を確認(m["compared_at"])
        if not all(isinstance(x, str) and x for x in (m["comparison_id"], m["mode"], m["base"], *targets)):
            raise ValueError
        inputs = [抽出項目(Path(name), None, "成功", "", {}, {}) for name in [m["base"], *targets]]
        return 比較記録(None, m["compared_at"], m["mode"], inputs, m["comparison_id"], self.comments, self.files)


def 比較HTMLを読む(path):
    parser = 比較HTMLParser()
    try:
        parser.feed(path.read_text(encoding="utf-8-sig"))
        parser.close()
        if parser.metadata is None:
            from .legacy_compare import 旧版HTMLを読む

            return 旧版HTMLを読む(path)
        return parser.result()
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError) as error:
        raise ValueError("比較HTMLを復元できません。VBA2SRCで出力した比較HTMLを指定してください。") from error
