"""Font Awesome Free 6.7.2 by Fonticons, Inc. (CC BY 4.0). See assets/fontawesome."""

import json
from functools import cache
from pathlib import Path


@cache
def paths():
    return json.loads((Path(__file__).parent / "assets/fontawesome/icons.json").read_bytes())


def svg(name, color="currentColor"):
    _, width, height, path = paths()[name]
    size = max(width, height)
    x, y = (width - size) / 2, (height - size) / 2
    paint = f'fill="{color}"'
    if name in ("filter", "gear"):
        stroke = 42 if name == "filter" else 34
        paint = f'fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linejoin="round"'
        x, y, size = x - 24, y - 24, size + 48
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {size} {size}" aria-hidden="true">'
            f'<path {paint} d="{path}"/></svg>')
