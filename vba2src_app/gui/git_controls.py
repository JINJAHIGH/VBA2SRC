"""Git画面で使う同期表示とファイル状態のアイコン。"""

from functools import cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def 同期先(状態):
    if not 状態:
        return ""
    if 状態.追跡リモート in 状態.リモート一覧:
        return 状態.追跡リモート
    if "origin" in 状態.リモート一覧:
        return "origin"
    return next(iter(状態.リモート一覧), "")


def 同期表示(状態):
    リモート = 同期先(状態)
    名前 = "Origin" if リモート in ("origin", "") else リモート
    if not (リモート and 状態.HEAD and 状態.ブランチ and not (状態.競合 or 状態.マージ中 or 状態.継続操作)):
        return "Fetch", f"Fetch {名前}", bool(リモート)
    if 状態.追跡リモート not in 状態.リモート一覧 or not 状態.追跡先:
        return "Push", f"Publish Branch · {名前}", True
    送信, 取得 = 状態.送信待ち, 状態.取得待ち
    if 取得:
        件数 = f"{送信} ↑  {取得} ↓" if 送信 else f"{取得} ↓"
        return "Pull", f"Pull {名前}    {件数}", True
    if 送信:
        return "Push", f"Push {名前}    {送信} ↑", True
    return "Fetch", f"Fetch {名前}", True


def 取得時刻の表示(経過秒):
    if 経過秒 is None:
        return "未取得"
    分 = max(0, int(経過秒) // 60)
    if not 分:
        return "たった今"
    if 分 < 60:
        return f"{分}分前"
    if 分 < 1440:
        return f"{分 // 60}時間前"
    return f"{分 // 1440}日前"


@cache
def ファイルアイコン(種類, ダーク):
    再生 = {"?": ("+", "#20803a", "#76db96"), "A": ("+", "#20803a", "#76db96"),
          "D": ("−", "#bd282f", "#ff9298"), "U": ("!", "#bd282f", "#ff9298"),
          "R": ("→", "#205aa0", "#9dc5ff"), "C": ("＋", "#205aa0", "#9dc5ff")}
    記号, 明色, 暗色 = 再生.get(種類, ("•", "#856000", "#ffd166"))
    画像 = QPixmap(32, 32)
    画像.setDevicePixelRatio(2)
    画像.fill(Qt.GlobalColor.transparent)
    筆 = QPainter(画像)
    筆.setRenderHint(QPainter.RenderHint.Antialiasing)
    ペン = QPen(QColor(暗色 if ダーク else 明色))
    ペン.setWidthF(1.2)
    筆.setPen(ペン)
    筆.drawRoundedRect(QRectF(1.5, 1.5, 13, 13), 2, 2)
    書体 = 筆.font()
    書体.setPixelSize(11)
    書体.setBold(True)
    筆.setFont(書体)
    筆.drawText(QRectF(0, 0, 16, 16), Qt.AlignmentFlag.AlignCenter, 記号)
    筆.end()
    return QIcon(画像)


@cache
def 取得アイコン(角度, 色):
    画像 = QPixmap(32, 32)
    画像.setDevicePixelRatio(2)
    画像.fill(Qt.GlobalColor.transparent)
    筆 = QPainter(画像)
    筆.setRenderHint(QPainter.RenderHint.Antialiasing)
    ペン = QPen(QColor(色))
    ペン.setWidthF(1.8)
    ペン.setCapStyle(Qt.PenCapStyle.RoundCap)
    筆.setPen(ペン)
    筆.drawArc(QRectF(2.5, 2.5, 11, 11), 角度 * 16, 260 * 16)
    筆.end()
    return QIcon(画像)
