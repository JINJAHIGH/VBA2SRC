"""クラシックテーマのサイドバー用ベクターアイコン。"""

from functools import lru_cache

from PySide6.QtCore import QRectF
from PySide6.QtSvg import QSvgRenderer

図形 = {
    "database": '<g stroke="#24538c" fill="#d5eaff" stroke-width="2"><path d="M4 6v20a12 4 0 0 0 24 0V6"/><ellipse cx="16" cy="6" rx="12" ry="4"/><path d="M4 16a12 4 0 0 0 24 0"/></g>',
    "sun": """
        <path d="M16 1v5m0 20v5M1 16h5m20 0h5M5 5l4 4m14 14 4 4M5 27l4-4M23 9l4-4" stroke="#d38700" stroke-width="3"/>
        <circle cx="16" cy="16" r="9" fill="url(#gold)" stroke="#e78a09"/>""",
    "moon": """<path d="M17 2a14 14 0 1 0 13 19A15 15 0 0 1 17 2" fill="url(#gold)"/>""",
    "file-lines": """
        <path d="M6 2h13l7 7v20H6z" fill="url(#paper)" stroke="#24538c"/>
        <path d="M19 2v8h7M10 14h12m-12 4h12m-12 4h8" fill="none" stroke="#5085c0" stroke-width="2"/>
        <path d="M4 16h7v6h4L7.5 30 0 22h4z" fill="url(#green)" stroke="#216128"/>""",
    "clone": """
        <rect x="9" y="2" width="20" height="21" rx="2" fill="url(#paper)" stroke="#234d8d"/>
        <path d="M10 6h18" stroke="url(#blue)" stroke-width="6"/>
        <rect x="2" y="10" width="20" height="20" rx="2" fill="url(#paper)" stroke="#234d8d"/>
        <path d="M3 14h18" stroke="url(#blue)" stroke-width="6"/>
        <path d="M6 21h12m-12 4h9" stroke="#76a4b7" stroke-width="2"/>
        <path d="M18 12h3v3h-3zM25 4h3v3h-3z" fill="#e45521"/>""",
    "magnifying-glass": """
        <path d="M2 8h9l3 4h12v15H2z" fill="url(#gold)" stroke="#aa7217"/>
        <path d="M16 17 6 28" stroke="#15376a" stroke-width="6" stroke-linecap="round"/>
        <path d="M15 16 5 27" stroke="#6097d2" stroke-width="2"/>
        <circle cx="20" cy="12" r="10" fill="url(#glass)" stroke="#20466d" stroke-width="2"/>
        <path d="M14 11q1-5 7-5" stroke="white" stroke-width="3" fill="none"/>""",
    "code-branch": """
        <path d="M9 5v21M9 20c2-8 14-2 14-12" stroke="#344e73" stroke-width="4" fill="none"/>
        <circle cx="9" cy="6" r="5" fill="url(#green)" stroke="#1f6721"/>
        <circle cx="23" cy="7" r="5" fill="url(#gold)" stroke="#a86200"/>
        <circle cx="9" cy="26" r="5" fill="url(#blue)" stroke="#20538c"/>""",
    "gear": """
        <path d="M13 2h6l1 4 3 1 4-2 3 5-3 3v5l3 3-3 5-4-2-4 2-1 4h-5l-1-4-4-2-4 2-3-5 4-3v-5l-4-3 3-5 5 2 3-1z"
          stroke="#36547a" fill="url(#steel)"/>
        <circle cx="16" cy="16" r="7" fill="url(#blue)" stroke="white" stroke-width="2"/>
        <circle cx="16" cy="16" r="3" fill="#e3efff"/>""",
    "circle-question": """
        <circle cx="16" cy="16" r="14" fill="url(#blue)" stroke="#184b88"/>
        <path d="M10 11c0-8 14-8 12 0-1 4-6 3-6 8M16 24v1" stroke="white" stroke-width="4" stroke-linecap="round" fill="none"/>""",
}

色 = {"paper": ("#ffffff", "#c9e1f8"), "gold": ("#fffac2", "#f1a211"),
     "green": ("#c4f870", "#329016"), "steel": ("#fafcff", "#6989b5"),
     "glass": ("#eeffff", "#56b7f0"), "blue": ("#6abaff", "#0039b2")}


@lru_cache(maxsize=16)
def 描画器(theme, symbol):
    colors = dict(色)
    if theme == "win7":
        colors.update(blue=("#b0f0ff", "#0662bb"), green=("#ddff9d", "#00954c"),
                      steel=("#ffffff", "#51677d"), paper=("#ffffff", "#a6d8ef"))
    defs = ""
    for key, (light, dark) in colors.items():
        gloss = '<stop offset=".48" stop-color="#76b7e2"/><stop offset=".52" stop-color="'+dark+'"/>' if theme == "win7" and key in ("steel", "blue") else ""
        defs += f'<linearGradient id="{key}" x2="0" y2="1"><stop stop-color="{light}"/>{gloss}<stop offset="1" stop-color="{dark}"/></linearGradient>'
    if symbol == "logo":
        body = ""
        if theme == "win7":
            body = '<circle cx="16" cy="16" r="15" stroke="#053970" fill="url(#blue)"/><ellipse cx="16" cy="9" rx="11" ry="6" fill="#fff" opacity=".38"/>'
        scale = .66 if theme == "win7" else .94
        body += f'<g transform="translate(16 16) scale({scale}) translate(-16 -16) skewX(-12)">'
        for i, color in enumerate(("#f54a21", "#88c929", "#149fea", "#ffcb19")):
            x, y = 5 + 14*(i%2), 4 + 13*(i//2)
            curve = "4-2 9-2 13 0" if i%2==0 else "5 2 9 2 13 0"
            back = "-4-2-9-2-13 0" if i%2==0 else "-4 2-8 2-13 0"
            body += f'<path d="M{x} {y}c{curve}v12c{back}z" fill="{color}" stroke="white" stroke-width=".6"/>'
        body += '</g>'
    else:
        body = 図形[symbol]
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><defs>{defs}</defs>{body}</svg>'
    return QSvgRenderer(svg.encode())


def 描く(painter, theme, symbol, rect, angle=0):
    painter.save()
    painter.translate(rect.center())
    painter.rotate(angle)
    描画器(theme, symbol).render(painter, QRectF(-rect.width()/2, -rect.height()/2, rect.width(), rect.height()))
    painter.restore()
