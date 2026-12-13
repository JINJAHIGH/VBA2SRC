"""自己完結型レポートのスタイル、スクリプトとデータ。"""

import json
import re
from pathlib import Path


def asset(name):
    return (Path(__file__).parent / "assets" / "report" / name).read_text("utf8")


def style(accent):
    color = accent if re.fullmatch(r"#[0-9a-fA-F]{6}", accent) else "#0065ce"
    return ":root{--rv-accent:" + color + "}" + asset("grid.css")


def data_block(name, data):
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/json" class="{name}">{payload}</script>'
