"""差分全体を右端の小さな画像に圧縮し、表示中の範囲を重ねる。"""

from PySide6.QtCore import QEvent, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from ..diff_rows import タブ桁数


class ミニマップ(QWidget):
    移動 = Signal(float)

    def __init__(self, *, 差分=True, 側=None):
        super().__init__()
        self.setFixedWidth(98)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("差分のミニマップ" if 差分 else "コードのミニマップ")
        操作 = "クリック、ドラッグ、またはキーで移動"
        案内 = {"old": "赤は削除。", "new": "緑は追加。"}.get(側, "左の赤は削除、右の緑は追加。")
        self.setToolTip(f"{案内}黄色はコメント。{操作}" if 差分 else 操作)
        self.側 = 側
        self.ダーク = self.palette().window().color().lightness() < 128
        self.行一覧 = ()
        self.コメント範囲 = ()
        self.コメント行 = frozenset()
        self.画像 = None
        self.開始, self.終了 = 0, 0

    def 配色を反映(self, ダーク):
        self.ダーク = ダーク
        self.画像 = None
        self.update()

    def changeEvent(self, イベント):
        super().changeEvent(イベント)
        if イベント.type() == QEvent.Type.PaletteChange and hasattr(self, "画像"):
            self.配色を反映(self.palette().window().color().lightness() < 128)

    def 背景色(self):
        return QColor("#262932" if self.ダーク else "#ffffff")

    def 行を設定(self, 行一覧):
        self.コメント行 = frozenset()
        self.コメント範囲 = ()
        self.行一覧 = [
            (種類, len(展開) - len(展開.lstrip()), len(展開.rstrip()))
            for 種類, _, _, 内容 in 行一覧 for 展開 in (内容.expandtabs(タブ桁数),)
        ]
        self.画像 = None
        self.update()

    def コメント行を設定(self, 行一覧, 範囲=None):
        新しい行 = frozenset(行一覧)
        新範囲 = tuple(範囲 or 新しい行)
        if 新しい行 != self.コメント行 or 新範囲 != self.コメント範囲:
            self.コメント範囲 = 新範囲
            self.コメント行 = 新しい行
            self.画像 = None
            self.update()

    def 範囲を設定(self, 開始, 終了):
        self.開始, self.終了 = 開始, 終了
        self.update()

    def 描画高さ(self):
        return max(1, min(self.height() - 8, len(self.行一覧) * 3))

    def 画像を作成(self):
        # 背景はファイル切替、サイズ変更、DPI変更のときにだけ再作成する。
        高さ = self.描画高さ()
        倍率 = self.devicePixelRatioF()
        画像 = QImage(round(self.width() * 倍率), round(高さ * 倍率), QImage.Format.Format_RGB32)
        画像.setDevicePixelRatio(倍率)
        画像.fill(self.背景色())
        筆 = QPainter(画像)
        行数 = len(self.行一覧)
        幅 = self.width()
        半分 = 幅 / 2
        コード色 = QColor("#8992a5" if self.ダーク else "#a1a9b7")
        追加色 = QColor("#58edac" if self.ダーク else "#aee5ca")
        削除色 = QColor("#ff778d" if self.ダーク else "#f5b6c0")
        項目色 = QColor("#79adf6" if self.ダーク else "#4077ba")
        if 行数:
            行高 = max(1 / 倍率, 高さ / 行数 - 0.5)
            for 番号, (_, インデント, 文字数) in enumerate(self.行一覧):
                y = 番号 * 高さ / 行数
                左 = 5 + min(30, インデント) * 0.7
                長さ = min(幅 - 左 - 5, max(0, (文字数 - インデント) * 0.85))
                if 長さ:
                    筆.fillRect(QRectF(左, y, 長さ, 行高), コード色)
            # 色を別のパスで重ねると、複数の行が1画素に縮んでも色を維持できる。
            色付き = []
            for 番号, (種類, _, _) in enumerate(self.行一覧):
                y = 番号 * 高さ / 行数
                if 種類 in {"削除", "追加"}:
                    左 = 半分 if 種類 == "追加" and self.側 is None else 0
                    長さ = 幅 if self.側 else 半分
                    色付き.append((QRectF(左, y, 長さ, 行高), 削除色 if 種類 == "削除" else 追加色,
                                 "#ed5875" if 種類 == "削除" else "#31b977"))
                elif 種類 == "項目":
                    色付き.append((QRectF(半分 - 1, y, 2, 行高), 項目色, "#6799dc"))
            for 枠, 色, 光の色 in 色付き:
                光 = QColor(色 if self.ダーク else 光の色)
                光.setAlpha(55)
                筆.fillRect(枠.adjusted(0, -2, 0, 2), 光)
            for 枠, 色, _ in 色付き:
                筆.fillRect(枠, 色)
            黄色 = QColor("#ffda54")
            for i in self.コメント範囲:
                筆.fillRect(0, round(i * 高さ / 行数), 幅, max(2, round(高さ / 行数)), 黄色)
        筆.end()
        self.画像 = 画像

    def paintEvent(self, イベント):
        if self.画像 is None or self.画像.devicePixelRatio() != self.devicePixelRatioF():
            self.画像を作成()
        筆 = QPainter(self)
        筆.fillRect(self.rect(), self.背景色())
        筆.drawImage(0, 4, self.画像)
        if self.行一覧:
            行数, 高さ = len(self.行一覧), self.描画高さ()
            上 = min(高さ - 1, self.開始 * 高さ / 行数)
            下 = min(高さ, max(上 + 3, self.終了 * 高さ / 行数))
            範囲 = QRectF(1, 4 + 上, self.width() - 2, 下 - 上)
            # 白い背景でも表示範囲が見えるよう、ライトでは青灰色を薄く重ねる。
            筆.fillRect(範囲, QColor(255, 255, 255, 44) if self.ダーク else QColor(47, 110, 173, 29))
            筆.setPen(QColor(255, 255, 255, 130) if self.ダーク else QColor(47, 110, 173, 125))
            筆.drawLine(範囲.topLeft(), 範囲.topRight())
            筆.drawLine(範囲.bottomLeft(), 範囲.bottomRight())
        if self.コメント行:
            from .widgets import コメント印
            step = self.描画高さ() / len(self.行一覧)
            for 番号 in self.コメント行:
                y = round(4 + (番号 + .5) * step)
                コメント印().paint(筆, QRect(1, max(0, min(y - 7, self.height() - 14)), 14, 14))
        if self.hasFocus():
            筆.setBrush(Qt.BrushStyle.NoBrush)
            筆.setPen(QColor("#79adf6"))
            筆.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def resizeEvent(self, イベント):
        self.画像 = None
        super().resizeEvent(イベント)

    def mousePressEvent(self, イベント):
        if イベント.button() == Qt.MouseButton.LeftButton:
            self.位置へ移動(イベント.position().y())

    def mouseMoveEvent(self, イベント):
        if イベント.buttons() & Qt.MouseButton.LeftButton:
            self.位置へ移動(イベント.position().y())

    def 位置へ移動(self, y):
        if self.行一覧:
            self.移動.emit(max(0.0, min(1.0, (y - 4) / self.描画高さ())))

    def keyPressEvent(self, イベント):
        キー = イベント.key()
        中心 = (self.開始 + self.終了) / 2
        表示数 = max(1, self.終了 - self.開始)
        行数 = len(self.行一覧)
        行 = {
            Qt.Key.Key_Home: 0, Qt.Key.Key_End: 行数,
            Qt.Key.Key_Up: 中心 - 3, Qt.Key.Key_Down: 中心 + 3,
            Qt.Key.Key_PageUp: 中心 - 表示数, Qt.Key.Key_PageDown: 中心 + 表示数,
        }.get(キー)
        if 行 is None or not 行数:
            super().keyPressEvent(イベント)
            return
        self.移動.emit(max(0.0, min(1.0, 行 / 行数)))
