"""Web版Noteの可読Markdownと再編集情報。画像は本文に埋め込み、編集情報には参照だけを持つ。"""

import base64
import copy
import hashlib
import html
import json
import re
import zlib
from pathlib import Path

from .note import MAX_FILE, MAX_IMAGE, Block, DocumentFileManager, DocumentModel, MarkdownConverter

MARKER = "<!-- vba2src-note-v2:"
MAX_STATE = 16 * 1024 * 1024
NODE_TYPES = {
    "doc", "pageTitle", "paragraph", "text", "hardBreak", "heading", "blockquote",
    "bulletList", "orderedList", "listItem", "taskList", "taskItem", "codeBlock",
    "horizontalRule", "image", "details", "detailsSummary", "detailsContent",
    "table", "tableRow", "tableHeader", "tableCell", "rawBlock",
}


def empty_document():
    return {"type": "doc", "content": [{"type": "pageTitle"}, {"type": "paragraph"}]}


def validate_document(document):
    count = 0

    def visit(node, depth=0):
        nonlocal count
        count += 1
        if depth > 64 or count > 50000 or not isinstance(node, dict) or node.get("type") not in NODE_TYPES:
            raise ValueError("文書の構造を読み取れません。")
        if "text" in node and not isinstance(node["text"], str):
            raise ValueError("本文の形式が不正です。")
        if not isinstance(node.get("attrs", {}), dict) or not isinstance(node.get("content", []), list):
            raise ValueError("ブロックの形式が不正です。")
        for mark in node.get("marks", []):
            if not isinstance(mark, dict) or mark.get("type") not in {"bold", "italic", "strike", "code", "link", "underline"}:
                raise ValueError("対応していない文字装飾があります。")
        for child in node.get("content", []):
            visit(child, depth + 1)

    visit(document)
    content = document.get("content", [])
    if document["type"] != "doc" or len(content) < 2 or content[0]["type"] != "pageTitle":
        raise ValueError("ページの構造が不正です。")


def asset_from_data(data, mime):
    if len(data) > MAX_IMAGE or mime not in {"image/png", "image/jpeg"}:
        raise ValueError("画像は24MB以下のPNGまたはJPEGにしてください。")
    return "note-asset:" + hashlib.sha256(data).hexdigest(), f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def plain(node):
    return node.get("text", "") + "".join(plain(c) for c in node.get("content", []))


def markdown(document, assets):
    def inline(nodes):
        pieces = []
        for node in nodes:
            if node["type"] == "hardBreak":
                pieces.append("  \n")
                continue
            value = html.escape(node.get("text", ""), quote=False)
            value = re.sub(r"([\\`*_\[\]~])", r"\\\1", value)
            marks = node.get("marks", [])
            if any(m["type"] == "code" for m in marks):
                value = node.get("text", "")
                fence = "`" * (1 + max((len(s) for s in re.findall(r"`+", value)), default=0))
                pad = " " if value.startswith(("`", " ")) or value.endswith(("`", " ")) else ""
                value = fence + pad + value + pad + fence
            for mark in marks:
                kind = mark["type"]
                wrapper = {"bold": "**", "italic": "*", "strike": "~~"}.get(kind)
                if wrapper:
                    match = re.fullmatch(r"(\s*)(.*?)(\s*)", value, re.S)
                    value = match[1] + (wrapper + match[2] + wrapper if match[2] else "") + match[3]
                elif kind == "underline":
                    value = "<u>" + value + "</u>"
                elif kind == "link":
                    href = mark.get("attrs", {}).get("href", "")
                    href = href.replace("\\", "%5C").replace("(", "%28").replace(")", "%29").replace("\n", "%0A").replace(" ", "%20")
                    value = f"[{value}]({href})"
            pieces.append(value)
        return "".join(pieces)

    def render(node):
        kind, attrs, children = node["type"], node.get("attrs", {}), node.get("content", [])
        text = inline(children) if kind in {"pageTitle", "paragraph", "heading", "detailsSummary"} else ""
        if kind == "pageTitle":
            return "# " + text if text else ""
        if kind == "paragraph":
            text = re.sub(r"(?m)^( *)([#>+\-])(?=\s)", r"\1\\\2", text)
            text = re.sub(r"(?m)^( *\d+)([.)])(?=\s)", r"\1\\\2", text)
            return text or "<!-- note:empty -->"
        if kind == "heading":
            return "#" * max(1, min(3, int(attrs.get("level", 1)))) + " " + text
        if kind == "rawBlock":
            return plain(node)
        if kind == "horizontalRule":
            return "---"
        if kind == "blockquote":
            return "\n".join("> " + line for line in blocks(children).split("\n"))
        if kind in {"bulletList", "orderedList", "taskList"}:
            result = []
            for i, child in enumerate(children, int(attrs.get("start", 1))):
                prefix = f"{i}. " if kind == "orderedList" else "- "
                if kind == "taskList":
                    prefix += "[x] " if child.get("attrs", {}).get("checked") else "[ ] "
                lines = blocks(child.get("content", [])).split("\n")
                result.append(prefix + lines[0] + "".join("\n" + " " * len(prefix) + line for line in lines[1:]))
            return "\n".join(result)
        if kind == "codeBlock":
            code = plain(node)
            fence = "`" * max(3, 1 + max((len(s) for s in re.findall(r"`+", code)), default=0))
            lang = re.sub(r"[^\w+-]", "", attrs.get("language") or "text")
            return fence + lang + "\n" + code + ("" if code.endswith("\n") else "\n") + fence
        if kind == "image":
            source = attrs.get("src", "")
            if source in assets:
                source = assets[source]
            elif source.startswith(("https://", "http://")):
                source = html.escape(source, quote=True)
            elif source.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")):
                mime, encoded = source[5:].split(";base64,", 1)
                asset_from_data(base64.b64decode(encoded, validate=True), mime)
            else:
                raise ValueError("画像データが見つかりません。保存を中止しました。")
            width = max(48, min(4096, int(attrs.get("width") or 600)))
            alt = html.escape(attrs.get("alt") or "", quote=True)
            return f'<img src="{source}" width="{width}" alt="{alt}">'
        if kind == "details":
            summary = next((c for c in children if c["type"] == "detailsSummary"), {})
            body = next((c for c in children if c["type"] == "detailsContent"), {})
            opened = " open" if attrs.get("open") else ""
            return f'<details{opened}>\n<summary>{inline(summary.get("content", []))}</summary>\n\n{blocks(body.get("content", []))}\n\n</details>'
        if kind == "table":
            rows = []
            for row in children:
                cells = [blocks(c.get("content", [])).replace("<!-- note:empty -->", "").replace("|", "&#124;").replace("\n", "<br>") for c in row.get("content", [])]
                rows.append("| " + " | ".join(cells) + " |")
            if rows:
                rows.insert(1, "| " + " | ".join("---" for c in children[0].get("content", [])) + " |")
            return "\n".join(rows)
        return blocks(children)

    def blocks(nodes):
        return "\n\n".join(render(n) for n in nodes)

    return blocks(document["content"]).strip("\n") + "\n"


class WebDocumentFiles(DocumentFileManager):
    """UTF-8/LF・原子的置換と外部変更の検出は既存Noteと共通。"""

    def __init__(self):
        super().__init__()
        self.assets = {}

    def save_web(self, document, path):
        validate_document(document)
        body = markdown(document, self.assets)
        metadata = json.dumps({"body": hashlib.sha256(body.encode()).hexdigest(), "document": document}, ensure_ascii=False, separators=(",", ":")).encode()
        if len(metadata) > MAX_STATE:
            raise ValueError("編集情報が16MBを超えています。文書を分割してください。")
        packed = base64.b64encode(zlib.compress(metadata)).decode("ascii")
        source = body + "\n" + MARKER + packed + " -->\n"
        # 画像の巨大な複製を避け、画像バイナリ自体は本文だけに格納する。
        super().save(DocumentModel(blocks=(Block("raw", source),)), path)

    def load_web(self, path):
        path = Path(path)
        if path.stat().st_size > MAX_FILE:
            raise ValueError("Noteで開ける文書は128MB以下です。")
        data = path.read_bytes()
        source = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        self.path, self.original = path, data
        match = re.search(r"\n" + re.escape(MARKER) + r"([A-Za-z0-9+/=]+) -->\n?$", source)
        if match:
            try:
                compressed = base64.b64decode(match[1], validate=True)
                decoder = zlib.decompressobj()
                unpacked = decoder.decompress(compressed, MAX_STATE + 1)
                if len(unpacked) > MAX_STATE or not decoder.eof:
                    raise ValueError
                metadata = json.loads(unpacked)
                body = source[:match.start()]
                if metadata["body"] != hashlib.sha256(body.encode()).hexdigest():
                    raise ValueError
                document = metadata["document"]
                validate_document(document)
                assets = {}
                for mime, encoded in re.findall(r'data:(image/(?:png|jpeg));base64,([A-Za-z0-9+/=]+)', body):
                    key, uri = asset_from_data(base64.b64decode(encoded, validate=True), mime)
                    assets[key] = uri
                self.assets = assets
                markdown(document, assets)  # 参照切れもここで検出する。
                self.protected = False
                return document, None
            except (ValueError, KeyError, TypeError, OverflowError, zlib.error, RecursionError):
                self.protected = True
                return None, DocumentModel(blocks=(Block("raw", source),), warnings=["再編集情報と本文が一致しません。原文を保持し、別名保存で開きます。"])
        legacy = MarkdownConverter.loads(source)
        self.protected = bool(legacy.warnings)
        self.assets = {"note-asset:" + key: f"data:{mime};base64," + base64.b64encode(value).decode("ascii") for key, (mime, value) in legacy.images.items()}
        return None, legacy


def legacy_document(legacy, inline_parser):
    """以前のNote文書を、ブロックと装飾を保ったまま移行する。"""
    def text(value):
        return [{"type": "text", "text": value}] if value else []

    def convert(block):
        content = inline_parser(block.text) if block.kind in {"paragraph", "h1", "h2", "h3", "bullet", "number", "check", "quote", "toggle"} else text(block.text)
        paragraph = {"type": "paragraph", "content": content}
        if block.kind == "paragraph":
            return paragraph
        if block.kind.startswith("h") and block.kind in {"h1", "h2", "h3"}:
            return {"type": "heading", "attrs": {"level": int(block.kind[1])}, "content": content}
        if block.kind in {"bullet", "number", "check"}:
            return {"type": {"bullet": "bulletList", "number": "orderedList", "check": "taskList"}[block.kind], "content": [{"type": "taskItem" if block.kind == "check" else "listItem", "attrs": {"checked": block.checked} if block.kind == "check" else {}, "content": [paragraph]}]}
        if block.kind == "quote":
            return {"type": "blockquote", "content": [paragraph]}
        if block.kind in {"code", "raw"}:
            return {"type": "codeBlock" if block.kind == "code" else "rawBlock", "attrs": {"language": block.language}, "content": text(block.text)}
        if block.kind == "image":
            return {"type": "image", "attrs": {"src": "note-asset:" + block.image, "width": block.width, "alt": block.alt}}
        if block.kind == "table":
            return {"type": "table", "content": [{"type": "tableRow", "content": [{"type": "tableHeader" if i == 0 else "tableCell", "content": [{"type": "paragraph", "content": text(cell)}]} for cell in row]} for i, row in enumerate(block.cells)]}
        if block.kind == "toggle":
            return {"type": "details", "attrs": {"open": block.opened}, "content": [{"type": "detailsSummary", "content": content}, {"type": "detailsContent", "content": [convert(c) for c in block.children] or [{"type": "paragraph"}]}]}
        raise ValueError("未対応のブロックです。")

    content = [convert(b) for b in legacy.blocks]
    title = {"type": "pageTitle"}
    if content and content[0]["type"] == "heading" and content[0]["attrs"]["level"] == 1:
        title = copy.deepcopy(content.pop(0))
        title["type"] = "pageTitle"
        title.pop("attrs", None)
    return {"type": "doc", "content": [title, *(content or [{"type": "paragraph"}])]}
