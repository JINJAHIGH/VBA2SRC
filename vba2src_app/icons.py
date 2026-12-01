"""Font Awesome Freeの同梱アイコン。"""

from functools import cache
from pathlib import Path

アイコンフォルダ = Path(__file__).with_name("assets") / "fontawesome"


@cache
def アイコンのSVG(名前):
    内容 = (アイコンフォルダ / f"{名前}.svg").read_text(encoding="utf-8")
    return 内容.replace("<svg ", '<svg aria-hidden="true" focusable="false" fill="currentColor" ', 1)
