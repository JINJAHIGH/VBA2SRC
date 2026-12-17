"""自己完結型レポートのスタイル、スクリプトとデータ。"""

import json
import re
from html import escape
from pathlib import Path


def asset(name):
    return (Path(__file__).parent / "assets" / "report" / name).read_text("utf8")


def style(accent):
    color = accent if re.fullmatch(r"#[0-9a-fA-F]{6}", accent) else "#0065ce"
    return ":root{--rv-accent:" + color + "}" + asset("grid.css")


def data_block(name, data):
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/json" class="{name}">{payload}</script>'

def extraction_report(path, title, heading, accent, marker, payload, script):
    html = f"""<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VBA2SRC｜{escape(title)}</title><style>:root{{color-scheme:light dark}}{style(accent)}</style>
<body class="rv rv-extract"><h1>{escape(heading)}</h1><div id="extract"></div>
{marker}{payload.replace("<", "\\u003c")}</script>
<script>{asset("grid.js")}{asset("preview.js")}{asset(script)}</script></body></html>"""
    Path(path).write_text(html, encoding="utf8")
