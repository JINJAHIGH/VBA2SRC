"""Noteの文書モデル、Markdown往復変換、安全なファイル保存。GUIに依存しない。"""

import base64
import binascii
import hashlib
import html
import os
import re
from dataclasses import dataclass, field, replace
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

MAX_FILE = 128 * 1024 * 1024
MAX_IMAGE = 24 * 1024 * 1024
MAX_DEPTH = 8
TEXT_KINDS = ("paragraph", "h1", "h2", "h3", "bullet", "number", "check", "quote")


@dataclass(frozen=True)
class Block:
    kind: str = "paragraph"
    text: str = ""
    id: str = field(default_factory=lambda: uuid4().hex)
    children: tuple = ()
    cells: tuple = (("項目", "内容"), ("", ""))
    image: str = ""
    width: int = 600
    alt: str = ""
    language: str = "text"
    checked: bool = False
    opened: bool = True


@dataclass
class DocumentModel:
    blocks: tuple = field(default_factory=lambda: (Block(),))
    # bytesは不変。履歴は参照だけを持ち、画像を毎回複製しない。
    images: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)

    def add_image(self, data, mime):
        if len(data) > MAX_IMAGE:
            raise ValueError("画像は1枚24MB以下にしてください。")
        if mime not in ("image/png", "image/jpeg"):
            raise ValueError("PNGまたはJPEG画像を選んでください。")
        key = hashlib.sha256(data).hexdigest()
        self.images[key] = (mime, data)
        return key

    def find(self, key, blocks=None):
        for block in self.blocks if blocks is None else blocks:
            if block.id == key:
                return block
            found = self.find(key, block.children)
            if found:
                return found
        return None

    def siblings(self, key, blocks=None):
        blocks = self.blocks if blocks is None else blocks
        if any(b.id == key for b in blocks):
            return blocks
        for block in blocks:
            found = self.siblings(key, block.children)
            if found is not None:
                return found
        return None


def replace_block(blocks, key, replacements):
    result = []
    for block in blocks:
        if block.id == key:
            result.extend(replacements)
        elif block.children:
            result.append(replace(block, children=replace_block(block.children, key, replacements)))
        else:
            result.append(block)
    return tuple(result)


def duplicate(block):
    return replace(block, id=uuid4().hex, children=tuple(duplicate(b) for b in block.children))


def extract_images(document):
    """AI連携等の呼出側が必要な場合にだけ埋め込み画像を取り出す。通信は行わない。"""
    used = set()

    def visit(blocks):
        for block in blocks:
            if block.image and block.image not in used:
                used.add(block.image)
                yield block.image, *document.images[block.image]
            yield from visit(block.children)

    yield from visit(document.blocks)


class _ImageTag(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.attrs = None
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.attrs = dict(attrs)


class MarkdownConverter:
    @staticmethod
    def dumps(document):
        if len(document.blocks) == 1 and document.blocks[0].kind == "raw":
            return document.blocks[0].text
        images = {}

        def render(block):
            text = block.text
            if block.kind == "raw":
                return text
            if block.kind == "paragraph":
                return text or "<!-- note:empty -->"
            if block.kind in ("h1", "h2", "h3"):
                return "#" * int(block.kind[1]) + " " + text
            if block.kind in ("bullet", "number", "check", "quote"):
                prefix = {"bullet": "- ", "number": "1. ", "check": "- [x] " if block.checked else "- [ ] ",
                          "quote": "> "}[block.kind]
                return "\n".join(prefix + line for line in text.split("\n"))
            if block.kind == "code":
                fence = "`" * max(3, 1 + max((len(x) for x in re.findall(r"`+", text)), default=0))
                marker = "<!-- note:code-no-eol -->\n" if text and not text.endswith("\n") else ""
                return marker + fence + block.language + "\n" + text + ("\n" if marker else "") + fence
            if block.kind == "table":
                def cell(text):
                    text = html.escape(text).replace("|", "&#124;").replace("\n", "<br>").replace("\t", "&#9;")
                    return re.sub(r"^ +| +$", lambda m: "&#32;" * len(m[0]), text)

                def row(cells):
                    return "| " + " | ".join(cell(c) for c in cells) + " |"
                return "\n".join([row(block.cells[0]), row(["---"] * len(block.cells[0])),
                                  *(row(r) for r in block.cells[1:])])
            if block.kind == "image":
                if block.image not in images:
                    mime, data = document.images[block.image]
                    images[block.image] = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
                return f'<img src="{images[block.image]}" width="{block.width}" alt="{html.escape(block.alt, quote=True)}">'
            if block.kind == "toggle":
                opened = " open" if block.opened else ""
                return (f"<details{opened}>\n<summary>{html.escape(text)}</summary>\n\n"
                        + "\n\n".join(render(b) for b in block.children) + "\n\n</details>")
            raise ValueError(f"未対応のブロックです: {block.kind}")

        return "\n\n".join(render(b) for b in document.blocks) + "\n"

    @staticmethod
    def loads(source):
        document = DocumentModel(blocks=())
        lines = source.replace("\r\n", "\n").replace("\r", "\n").splitlines()

        def raw(text):
            if "原文のまま保持した構文があります。保存は別名で行ってください。" not in document.warnings:
                document.warnings.append("原文のまま保持した構文があります。保存は別名で行ってください。")
            return Block("raw", text)

        def parse(start, end, depth=0):
            result, i = [], start
            while i < end:
                line = lines[i]
                if not line.strip():
                    i += 1
                    continue
                begin = i
                no_eol = line == "<!-- note:code-no-eol -->"
                if no_eol and i + 1 < end:
                    i += 1
                    line = lines[i]
                fence = re.fullmatch(r"(`{3,}|~{3,})([\w+-]*)[ \t]*", line)
                if fence:
                    i += 1
                    body = i
                    while i < end and not re.fullmatch(re.escape(fence[1][0]) + "{" + str(len(fence[1])) + r",}[ \t]*", lines[i]):
                        i += 1
                    if i == end:
                        result.append(raw("\n".join(lines[begin:end])))
                    else:
                        text = "\n".join(lines[body:i]) + ("\n" if i > body and not no_eol else "")
                        result.append(Block("code", text, language=fence[2] or "text"))
                        i += 1
                    continue
                if line in ("<details>", "<details open>") and depth < MAX_DEPTH:
                    level, j, code_fence = 1, i + 1, None
                    while j < end:
                        current = lines[j]
                        f = re.match(r"^(`{3,}|~{3,})", current)
                        if code_fence:
                            if re.fullmatch(re.escape(code_fence[0]) + "{" + str(len(code_fence)) + r",}\s*", current):
                                code_fence = None
                        elif f:
                            code_fence = f[1]
                        elif current in ("<details>", "<details open>"):
                            level += 1
                        elif current == "</details>":
                            level -= 1
                            if not level:
                                break
                        j += 1
                    summary = re.fullmatch(r"<summary>(.*?)</summary>", lines[i + 1]) if i + 1 < end else None
                    if j < end and summary and not re.search(r"<[^>]+>", summary[1]):
                        result.append(Block("toggle", html.unescape(summary[1]), opened=" open" in line,
                                            children=parse(i + 2, j, depth + 1)))
                        i = j + 1
                        continue
                    result.append(raw("\n".join(lines[i:min(j + 1, end)])))
                    i = min(j + 1, end)
                    continue
                if line == "<!-- note:empty -->":
                    result.append(Block())
                    i += 1
                    continue
                if re.fullmatch(r"<img\s+[^>]*>", line):
                    attrs = _ImageTag(line).attrs or {}
                    match = re.fullmatch(r"data:(image/(?:png|jpeg));base64,([A-Za-z0-9+/=\s]+)", attrs.get("src", ""))
                    try:
                        if not match or set(attrs) - {"src", "width", "alt"}:
                            raise ValueError
                        key = document.add_image(base64.b64decode(match[2], validate=True), match[1])
                        width = int(attrs.get("width", "600"))
                        if not 48 <= width <= 4096:
                            raise ValueError
                        result.append(Block("image", image=key, width=width, alt=attrs.get("alt", "")))
                    except (ValueError, binascii.Error):
                        result.append(raw(line))
                    i += 1
                    continue
                if (line.startswith("|") and i + 1 < end
                        and re.fullmatch(r"\|(?:\s*:?-+:?\s*\|)+\s*", lines[i + 1])):
                    j = i + 2
                    while j < end and lines[j].startswith("|"):
                        j += 1
                    rows = [tuple(html.unescape(c.strip().replace("<br>", "\n"))
                                  for c in row.strip().strip("|").split("|"))
                            for row in [line, *lines[i + 2:j]]]
                    if all(len(r) == len(rows[0]) for r in rows) and "\\|" not in "\n".join(lines[i:j]):
                        # 列寄せ等を失わないよう標準の単純表以外は原文として扱う。
                        if ":" in lines[i + 1]:
                            result.append(raw("\n".join(lines[i:j])))
                        else:
                            result.append(Block("table", cells=tuple(rows)))
                    else:
                        result.append(raw("\n".join(lines[i:j])))
                    i = j
                    continue
                heading = re.fullmatch(r"(#{1,3}) (.*)", line)
                item = re.fullmatch(r"(- \[([ xX])\] |- |\d+\. |> )(.*)", line)
                if heading:
                    kind, text, checked = "h" + str(len(heading[1])), heading[2], False
                elif item:
                    kind = "check" if item[2] else {"- ": "bullet", "> ": "quote"}.get(item[1], "number")
                    text, checked = item[3], item[2] in ("x", "X")
                else:
                    kind, text, checked = "paragraph", line, False
                    while i + 1 < end and lines[i + 1].strip() and not re.match(r"^(?:#|[-*>`~|<]|\d+\.)", lines[i + 1]):
                        i += 1
                        text += "\n" + lines[i]
                # HTML・参照リンク・画像・複雑なネスト等はQtの変換で消さない。
                if (re.search(r"<[^>]+>|!\[|\]\[|^\s{2,}|^\[.*\]:|^#{4,}|^(?:---|===|\*\*\*|~~~)|^\$\$", text, re.M)
                        or (kind == "paragraph" and re.match(r"^(?:\+ |\* |\d+\) |\t)", text))):
                    result.append(raw("\n".join(lines[begin:i + 1])))
                else:
                    result.append(Block(kind, text, checked=checked))
                i += 1
            return tuple(result)

        document.blocks = parse(0, len(lines)) or (Block(),)
        if document.warnings:
            # 未知の構文の境界まで推測して分割すると、YAMLやHTMLの意味を変える恐れがある。
            # この場合は文書全体を原文として保持し、編集後も元ファイルへの上書きを禁止する。
            document.blocks = (Block("raw", source.replace("\r\n", "\n").replace("\r", "\n")),)
        return document


class DocumentFileManager:
    def __init__(self):
        self.path = None
        self.original = None
        self.protected = False

    def load(self, path):
        path = Path(path)
        if path.stat().st_size > MAX_FILE:
            raise ValueError("Noteで開ける文書は128MB以下です。")
        data = path.read_bytes()
        document = MarkdownConverter.loads(data.decode("utf-8-sig"))
        self.path, self.original = path, data
        self.protected = bool(document.warnings)
        return document

    def save(self, document, path):
        path = Path(path)
        same = self.path is not None and path.resolve() == self.path.resolve()
        if same and self.protected:
            raise ValueError("原文保護のため、別のファイル名で保存してください。")
        if same and path.read_bytes() != self.original:
            raise ValueError("ファイルが外部で変更されています。別名で保存してください。")
        data = MarkdownConverter.dumps(document).encode("utf-8")
        if len(data) > MAX_FILE:
            raise ValueError("文書が128MBを超えています。画像を減らしてください。")
        stage = None
        try:
            with NamedTemporaryFile(dir=path.parent, prefix=".note-", suffix=".tmp", delete=False) as stream:
                stage = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(stage, path)
        finally:
            if stage is not None:
                stage.unlink(missing_ok=True)
        self.path, self.original, self.protected = path, data, False
