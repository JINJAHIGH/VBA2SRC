"""コードとの差分行番号を揃え、コメントとミニマップを表示する。"""

from bisect import bisect_right
from collections import defaultdict
from html import escape

from PySide6.QtCore import QEvent, QMimeData, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetricsF,
    QPainter,
    QPen,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..comparison_store import コメント範囲を割り当て
from ..diff_rows import タブ桁数, 変更の種類, 変更ブロック, 差分のみの行番号, 差分を整列
from .animated_widgets import チェックボックス, 進行ラベル
from .code_language import UTF16長, コードの言語
from .code_navigation import コード欄
from .icon_button import icon, 丸アイコンボタン
from .line_comment import コメントプレビュー
from .minimap import ミニマップ
from .style import コード書体, ダーク判定, 差分数を着色
from .syntax import プレーン
from .widgets import コメント印, ボタン, ラベル, 横並び


class 行番号欄(QWidget):
    def __init__(self, コード):
        super().__init__(コード)
        self.コード = コード
        self.setMouseTracking(True)
        self.setAccessibleName({"diff": "変更前と変更後の行番号", "old": "変更前の行番号",
                                "new": "変更後の行番号"}[コード.側])

    def 番号の左端(self):
        return self.width() - self.コード.番号幅 if self.コード.側 == "old" else 0

    def paintEvent(self, イベント):
        コード = self.コード
        筆 = QPainter(self)
        筆.fillRect(self.rect(), コード.palette().alternateBase())
        筆.setFont(コード.font())
        for 行, 上, 高さ in コード.表示行():
            種類, 旧, 新, _ = コード.差分行[行]
            if 種類 == "空き":
                コード.空き行を描画(筆, QRect(0, 上, self.width(), 高さ))
                if 行 == コード.強調行:
                    筆.fillRect(0, 上, 3, 高さ, コード.palette().highlight())
                continue
            if 種類 in コード.色:
                筆.fillRect(0, 上, self.width(), 高さ, コード.色[種類])
            if 行 == コード.強調行:
                筆.fillRect(0, 上, 3, 高さ, コード.palette().highlight())
            筆.setPen(コード.palette().text().color())
            幅 = コード.番号幅
            右寄せ = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
            番号一覧 = (旧, 新) if コード.側 == "diff" else (旧 or 新,)
            for 列, 番号 in enumerate(番号一覧):
                筆.drawText(QRect(self.番号の左端() + 幅 * 列, 上, 幅 - 6, 高さ), 右寄せ, str(番号))
            番号右端 = 幅 * コード.番号列数
            記号 = {"追加": "+", "削除": "−"}.get(種類, "")
            記号位置 = self.番号の左端() - 16 if コード.側 == "old" else 番号右端
            筆.drawText(QRect(記号位置, 上, 16, 高さ), Qt.AlignmentFlag.AlignCenter, 記号)
            if コード.行のコメント.get(行) and not コード.印を隠す:
                印位置 = 記号位置 - 16 if コード.側 == "old" else 番号右端 + 19
                コメント印().paint(筆, QRect(印位置, 上 + (高さ - 14) // 2, 14, 14))

    def 位置(self, イベント):
        y = イベント.position().y()
        return next((行 for 行, 上, 高さ in self.コード.表示行() if 上 <= y < 上 + 高さ), None)

    def 印の位置(self, x):
        境界 = self.コード.番号幅 * self.コード.番号列数
        印 = x < self.番号の左端() - 16 if self.コード.側 == "old" else x >= 境界 + 16
        return 印 and not self.コード.印を隠す

    def mouseMoveEvent(self, イベント):
        行 = self.位置(イベント)
        コメント = self.コード.行のコメント.get(行, ()) if self.印の位置(イベント.position().x()) else ()
        self.コード.ホバー(コメント[0] if コメント else None)

    def leaveEvent(self, イベント):
        self.コード.ホバー(None)

    def wheelEvent(self, イベント):
        QApplication.sendEvent(self.コード.viewport(), イベント)

    def mousePressEvent(self, イベント):
        行 = self.位置(イベント)
        if 行 is None:
            return
        コード = self.コード
        x = イベント.position().x()
        位置一覧 = コード.行のコメント.get(行, ())
        左クリック = イベント.button() == Qt.MouseButton.LeftButton
        if 位置一覧 and self.印の位置(x):
            画面位置 = イベント.globalPosition().toPoint()
            操作 = コード.固定を切り替える if 左クリック else コード.既存コメントを開く
            if len(位置一覧) == 1:
                操作(位置一覧[0])
            else:
                メニュー = QMenu(self)
                for 位置 in 位置一覧:
                    コメント = コード.コメント[位置]
                    抜粋 = " ".join(コメント.text.split())[:60]
                    メニュー.addAction(コメント印(), f"{位置.行表示()}  {抜粋}", lambda 位置=位置: 操作(位置))
                メニュー.exec(画面位置)
        elif (コード.コメントを開く and 左クリック
              and self.番号の左端() <= x < self.番号の左端() + コード.番号幅 * コード.番号列数):
            _, 旧, 新, 本文 = コード.差分行[行]
            番号 = 旧 if コード.側 == "old" or コード.側 == "diff" and x < コード.番号幅 else 新
            if 番号:
                コード.コメントを開く(*コード.行全体の範囲(行))


class 差分コード(コード欄):
    コメント固定変更 = Signal()

    def __init__(self, 設定, コメントを開く, 側="diff"):
        super().__init__()
        self.setObjectName("diffCode")
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setProperty("code", True)
        self.設定 = 設定
        self.側 = 側
        self.分割ペア = None
        self.編集時更新 = None
        self.番号列数 = 2 if 側 == "diff" else 1
        self.setFont(コード書体(設定))
        self.タブ幅を設定()
        self.setAccessibleName({"diff": "差分コード", "old": "変更前のコード", "new": "変更後のコード"}[側])
        self.コメントを開く = コメントを開く
        self.差分行 = ()
        self.統合行 = ()
        self.文字差分 = {}
        self.全文文字差分 = {}
        self.強調行 = None
        self.差分枠 = None
        self.差分枠を表示 = False
        self.構文元 = None
        self.コピー本文 = self.全文データ
        self.コメント = {}
        self.範囲 = {}
        self.点線 = {}
        self.行のコメント = {}
        self.固定 = set()
        self.全固定 = False
        self.プレビュー = {}
        self.印を隠す = False
        self.ホバー位置 = None
        self.一時表示 = None
        self.検索範囲 = {}
        self.ミニマップ = ミニマップ(側=None if 側 == "diff" else 側)
        self.ミニマップ.移動.connect(self.全体から移動)
        self.番号欄 = 行番号欄(self)
        self.viewport().setMouseTracking(True)
        self.番号幅 = 24
        self.桁数 = 2
        self.配色を反映(ダーク判定(設定))
        self.updateRequest.connect(self.スクロール更新)
        self.verticalScrollBar().valueChanged.connect(self.表示位置を更新)
        self.番号欄を配置()

    def 配色を反映(self, ダーク):
        self.ダーク = ダーク
        self.ミニマップ.配色を反映(ダーク)
        self.色 = dict(zip(("追加", "削除", "項目"), map(QColor,
            ("#244637", "#532c37", "#283955") if ダーク else ("#e4f5ec", "#fce7eb", "#e9f0fc")), strict=True))
        self.文字色 = {
            "追加": QColor("#306e50" if ダーク else "#a5dec1"),
            "削除": QColor("#854456" if ダーク else "#f2aebc"),
        }
        self.表示位置を更新()

    def タブ幅を設定(self):
        self.setTabStopDistance(QFontMetricsF(self.font()).horizontalAdvance(" ") * タブ桁数)

    def 番号欄を配置(self):
        self.番号幅 = max(28, self.fontMetrics().horizontalAdvance("0" * self.桁数) + 10)
        幅 = self.番号幅 * self.番号列数 + (36 if self.コメントを開く else 20)
        左側 = self.側 != "old"
        self.setViewportMargins(幅 if 左側 else 0, 0, 0 if 左側 else 幅, 0)
        枠 = self.viewport().geometry()
        self.番号欄.setGeometry(枠.x() - 幅 if 左側 else 枠.right() + 1, 枠.y(), 幅, 枠.height())

    def resizeEvent(self, イベント):
        super().resizeEvent(イベント)
        if hasattr(self, "番号欄"):
            self.番号欄を配置()
            self.表示位置を更新()

    def changeEvent(self, イベント):
        super().changeEvent(イベント)
        if イベント.type() == QEvent.Type.FontChange and hasattr(self, "番号欄"):
            self.タブ幅を設定()
            self.番号欄を配置()
            self.表示位置を更新()

    def 表示行(self):
        ブロック = self.firstVisibleBlock()
        高さ上限 = self.viewport().height()
        オフセット = self.contentOffset()
        while ブロック.isValid() and ブロック.blockNumber() < len(self.差分行):
            枠 = self.blockBoundingGeometry(ブロック).translated(オフセット)
            if 枠.top() >= 高さ上限:
                break
            if ブロック.isVisible():
                yield ブロック.blockNumber(), round(枠.top()), round(枠.height())
            ブロック = ブロック.next()

    def スクロール更新(self, 矩形, 移動量):
        if 移動量:
            self.ホバー(None)
            self.表示位置を更新()
        else:
            self.番号欄.update()

    def 空き行を描画(self, 筆, 枠):
        筆.fillRect(枠, QColor("#2d3037" if self.ダーク else "#eceef1"))
        線 = QColor("#3b3f49" if self.ダーク else "#cdd2da")
        筆.fillRect(枠, QBrush(線, Qt.BrushStyle.BDiagPattern))

    def paintEvent(self, イベント):
        super().paintEvent(イベント)
        if self.範囲:
            with QPainter(self.viewport()) as painter:
                painter.setPen(QPen(QColor("#ffe372" if self.ダーク else "#b47a00"), 1.6, Qt.PenStyle.DotLine))
                for i, top, height in self.表示行():
                    for start, end in self.点線.get(i, ()):
                        block = self.document().findBlockByNumber(i)
                        cursor = QTextCursor(block)
                        def x(offset):
                            cursor.setPosition(block.position() + min(offset, block.length() - 1))
                            return self.cursorRect(cursor).left()
                        left, right = x(start), x(end)
                        painter.drawRect(left - 1, top, max(5, right - left + 2), height - 1)
        if self.側 == "diff" and not self.差分枠を表示:
            return
        筆 = QPainter(self.viewport())
        幅 = self.viewport().width()
        表示 = list(self.表示行())
        if self.側 != "diff":
            for 行, 上, 高さ in 表示:
                if self.差分行[行][0] == "空き":
                    self.空き行を描画(筆, QRect(0, 上, 幅, 高さ))
        if self.差分枠を表示 and self.差分枠:
            開始, 終了 = self.差分枠
            範囲 = [(行, 上, 高さ) for 行, 上, 高さ in 表示 if 開始 <= 行 <= 終了]
            if 範囲:
                上 = 範囲[0][1] if 範囲[0][0] == 開始 else -3
                下 = 範囲[-1][1] + 範囲[-1][2] - 1 if 範囲[-1][0] == 終了 else self.viewport().height() + 3
                筆.setPen(QPen(QColor("#55a6ff" if self.ダーク else "#0065ce"), 2))
                筆.drawRect(QRect(1, 上, 幅 - 3, 下 - 上))

    def 表示位置を更新(self, *_):
        表示 = list(self.表示行())
        開始, 終了 = (表示[0][0], 表示[-1][0] + 1) if 表示 else (0, 0)
        self.ミニマップ.範囲を設定(開始, 終了)
        self.番号欄.update()
        選択 = []
        文書 = self.document()
        # 画面内の行だけに色を設定する。ファイル全体のハイライトはミニマップが受け持つ。
        for 行, _, _ in 表示:
            色 = self.色.get(self.差分行[行][0])
            if 色 is not None:
                装飾 = QTextEdit.ExtraSelection()
                装飾.cursor = QTextCursor(文書.findBlockByNumber(行))
                装飾.format.setBackground(色)
                装飾.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                選択.append(装飾)
        for 行, _, _ in 表示:
            種類, _, _, 本文 = self.差分行[行]
            for 左, 右 in self.文字差分.get(行, ()):
                装飾 = QTextEdit.ExtraSelection()
                装飾.cursor = QTextCursor(文書.findBlockByNumber(行))
                始点 = 装飾.cursor.position()
                装飾.cursor.setPosition(始点 + UTF16長(本文[:左]))
                装飾.cursor.setPosition(始点 + UTF16長(本文[:右]), QTextCursor.MoveMode.KeepAnchor)
                装飾.format.setBackground(self.文字色[種類])
                選択.append(装飾)
        強調 = {位置 for 位置 in self.範囲 if self.固定されている(位置)}
        if self.ホバー位置 is not None:
            強調.add(self.ホバー位置)
        if self.一時表示 is not None:
            強調.add(self.一時表示)
        for 位置 in 強調:
            for 行, 左, 右 in self.範囲.get(位置, ()):
                if not 開始 <= 行 < 終了 or (左 == 右 and self.差分行[行][3]):
                    continue
                装飾 = QTextEdit.ExtraSelection()
                装飾.cursor = QTextCursor(文書.findBlockByNumber(行))
                始点 = 装飾.cursor.position()
                装飾.cursor.setPosition(始点 + 左)
                装飾.cursor.setPosition(始点 + 右, QTextCursor.MoveMode.KeepAnchor)
                装飾.format.setBackground(QColor("#f5ce65"))
                装飾.format.setForeground(QColor("#2b2315"))
                if 左 == 右:
                    装飾.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                選択.append(装飾)
        for 行, _, _ in 表示:
            for 左, 右 in self.検索範囲.get(行, ()):
                本文 = self.差分行[行][3]
                装飾 = QTextEdit.ExtraSelection()
                装飾.cursor = QTextCursor(文書.findBlockByNumber(行))
                始点 = 装飾.cursor.position()
                装飾.cursor.setPosition(始点 + UTF16長(本文[:左]))
                装飾.cursor.setPosition(始点 + UTF16長(本文[:右]), QTextCursor.MoveMode.KeepAnchor)
                装飾.format.setBackground(QColor("#8bddf7"))
                装飾.format.setForeground(QColor("#123544"))
                選択.append(装飾)
        self.setExtraSelections(選択)
        self.プレビューを配置(表示)

    def 全体から移動(self, 割合):
        self.行へ移動(min(len(self.差分行) - 1, int(割合 * len(self.差分行))))

    def 行へ移動(self, 行):
        # 折り返しなしのエディターなので、スクロールバーの値は先頭の表示行に対応する。
        表示数 = max(1, self.ミニマップ.終了 - self.ミニマップ.開始)
        self.verticalScrollBar().setValue(行 - 表示数 // 2)

    def 全文(self):
        行一覧 = self.構文元[0] if self.構文元 is not None else self.差分行
        return "\n".join(行[3] for 行 in 行一覧 if 行[0] != "空き")

    def 内容を設定(self, 行一覧, 文字差分=None, 統合行=None, 構文元=None):
        self.プレビューを片付ける()
        self.コメント, self.範囲, self.行のコメント = {}, {}, {}
        self.ホバー位置 = None
        self.一時表示 = None
        self.検索範囲 = {}
        self.差分行 = 行一覧
        self.統合行 = 統合行 if 統合行 is not None else tuple(range(len(行一覧)))
        self.構文元 = 構文元
        self.文字差分 = 文字差分 or {}
        self.強調行 = None
        self.差分枠 = None
        最大番号 = max((番号 or 0 for 行 in 行一覧 for 番号 in 行[1:3]), default=0)
        self.桁数 = len(str(最大番号))
        # QtはUnicodeの行区切りを改行扱いする。1差分行を必ず1ブロックに保つ。
        本文 = "\n".join(行[3].translate({0x0D: 32, 0x2028: 32, 0x2029: 32}) for 行 in 行一覧)
        if not self.編集時更新:
            self.setPlainText(本文)
        self.番号欄を配置()
        self.ミニマップ.行を設定(行一覧)
        if self.編集時更新:
            self.表示位置を更新()
            return
        最初 = next((行 for 行, 内容 in enumerate(行一覧) if 内容[0] not in {"同一", "空き"}), 0)
        self.verticalScrollBar().setValue(max(0, 最初 - 2))
        self.表示位置を更新()

    def 行を絞る(self, 絞る):
        文書 = self.document()
        変更 = False
        行 = 文書.begin()
        while 行.isValid():
            i = 行.blockNumber()
            表示 = not 絞る or i >= len(self.差分行) or self.差分行[i][0] != "同一"
            if 行.isVisible() != 表示:
                行.setVisible(表示)
                行.setLineCount(int(表示))
                変更 = True
            行 = 行.next()
        if 変更:
            文書.markContentsDirty(0, 文書.characterCount())
            文書.documentLayout().requestUpdate()
            self.viewport().update()
            self.表示位置を更新()

    def コメントを表示(self, コメント, 対応行=None):
        self.プレビューを片付ける()
        self.固定.difference_update(set(self.コメント) - set(コメント))
        self.コメント = コメント
        self.ホバー位置 = self.一時表示 = None
        self.範囲 = defaultdict(list)
        self.行のコメント = defaultdict(list)
        if 対応行 is None:
            対応行 = ((位置, 行 - 1, 開始, 終了)
                      for 位置, 行, 開始, 終了 in コメント範囲を割り当て(self.差分行, コメント))
        for 位置, 行, 開始, 終了 in 対応行:
            本文 = self.差分行[行][3]
            if 位置 not in self.範囲:
                self.行のコメント[行].append(位置)
            self.範囲[位置].append((行, UTF16長(本文[:開始]), UTF16長(本文[:終了])))
        self.点線 = defaultdict(list)
        for ranges in self.範囲.values():
            for i, start, end in ranges:
                self.点線[i].append((start, end))
        self.ミニマップ.コメント行を設定(self.行のコメント, self.点線)
        self.viewport().update()
        self.表示位置を更新()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if not self.範囲 or event.buttons() or self.印を隠す:
            self.ホバー(None)
            return
        cursor = self.cursorForPosition(event.position().toPoint())
        row, col = cursor.blockNumber(), cursor.positionInBlock()
        self.ホバー(next((ref for ref, ranges in self.範囲.items()
                         if any(i == row and a <= col <= b for i, a, b in ranges)), None))

    def leaveEvent(self, event):
        self.ホバー(None)
        super().leaveEvent(event)

    def ホバー(self, 位置):
        if 位置 != self.ホバー位置:
            self.ホバー位置 = 位置
            self.表示位置を更新()

    def 検索結果を表示(self, 範囲):
        self.検索範囲 = 範囲
        self.表示位置を更新()

    def 検索位置へ移動(self, 行, 列):
        if not 0 <= 行 < len(self.差分行):
            return
        # カーソルで横方向も表示し、縦方向は行を中央に寄せる。
        ブロック = self.document().findBlockByNumber(行)
        カーソル = QTextCursor(ブロック)
        カーソル.setPosition(ブロック.position() + UTF16長(self.差分行[行][3][:列]))
        self.setTextCursor(カーソル)
        self.ensureCursorVisible()
        self.行へ移動(行)

    def 一時プレビュー(self, 位置):
        if self.一時表示 != 位置:
            self.一時表示 = 位置
            self.表示位置を更新()

    def 固定を切り替える(self, 位置):
        self.固定.symmetric_difference_update({位置})
        self.表示位置を更新()
        self.コメント固定変更.emit()

    def 固定されている(self, 位置):
        return self.全固定 != (位置 in self.固定)

    def プレビューを片付ける(self):
        for カード in self.プレビュー.values():
            カード.hide()
            カード.deleteLater()
        self.プレビュー.clear()

    def プレビューを配置(self, 表示):
        # 表示行からカードの座標を毎回求める。クリックで固定しても同じカードを再利用する。
        必要 = {
            位置: 行
            for 行, 上, 高さ in 表示 if self.isVisible()
            for 位置 in self.行のコメント.get(行, ())
            if 位置 in (self.ホバー位置, self.一時表示) or self.固定されている(位置)
        }
        for 位置 in self.プレビュー.keys() - 必要.keys():
            カード = self.プレビュー.pop(位置)
            カード.hide()
            カード.deleteLater()
        for 位置, 行 in 必要.items():
            if 位置 not in self.プレビュー:
                self.プレビュー[位置] = コメントプレビュー(self.window(), self.コメント[位置])
            範囲 = self.範囲[位置]
            行, 左, 右 = 範囲[0]
            始点 = self.document().findBlockByNumber(行)
            if not 始点.isValid():
                continue
            cursor = QTextCursor(始点)
            cursor.setPosition(始点.position() + min((左 + 右) // 2, 始点.length() - 1))
            rect = self.cursorRect(cursor)
            rect.moveLeft(max(12, min(rect.x(), self.viewport().width() - 12)))
            終点 = self.document().findBlockByNumber(範囲[-1][0])
            if 終点.isValid():
                rect.setBottom(min(self.viewport().height(), self.cursorRect(QTextCursor(終点)).bottom()))
            rect.moveTopLeft(self.viewport().mapTo(self.window(), rect.topLeft()))
            self.プレビュー[位置].行に配置(rect, self.固定されている(位置))

    def hideEvent(self, イベント):
        self.プレビューを片付ける()
        super().hideEvent(イベント)

    def showEvent(self, イベント):
        super().showEvent(イベント)
        self.表示位置を更新()

    def 既存コメントを開く(self, 位置):
        self.ホバー(None)
        self.コメントを開く(位置.side, 位置.line, 位置.start_column, 位置.end_line, 位置.end_column)

    def 行全体の範囲(self, 行):
        種類, 旧, 新, 本文 = self.差分行[行]
        if 種類 == "空き":
            return None
        if self.側 != "diff" and (番号 := 旧 or 新):
            return self.側, 番号, 0, 番号, len(本文)
        番号 = self.統合行[行]
        return ("diff", 番号 + 1, 0, 番号 + 1, len(本文)) if 番号 is not None else None

    def 選択範囲(self, 側=None):
        if self.編集時更新:
            self.編集時更新()
        選択 = self.textCursor()
        if not self.差分行 or not 選択.hasSelection():
            return None
        始点, 終点 = 選択.selectionStart(), 選択.selectionEnd()
        最初 = self.document().findBlock(始点)
        最後 = self.document().findBlock(終点)
        if 最後.blockNumber() >= len(self.差分行):
            最後 = 最後.previous()
            if not 最後.isValid() or 最初.blockNumber() > 最後.blockNumber():
                return None
            終点 = 最後.position() + 最後.length() - 1
        側 = 側 or self.側
        if 側 != "diff" and not any(self.差分行[最初.blockNumber()][1:3]):
            側 = "diff"
        if 側 == "diff":
            開始, 終了 = (self.統合行[行.blockNumber()] for 行 in (最初, 最後))
            if 開始 is None or 終了 is None:
                return None
            開始行, 終了行 = 開始 + 1, 終了 + 1
        else:
            列 = 1 if 側 == "old" else 2
            開始行, 終了行 = (self.差分行[行.blockNumber()][列] for 行 in (最初, 最後))
        if not 開始行 or not 終了行:
            return None

        def 文字位置(行, 絶対位置):
            本文 = self.差分行[行.blockNumber()][3]
            バイト数 = (絶対位置 - 行.position()) * 2
            return len(本文.encode("utf-16-le", errors="surrogatepass")[:バイト数].decode("utf-16-le", errors="ignore"))

        開始列, 終了列 = 文字位置(最初, 始点), 文字位置(最後, 終点)
        if (開始行, 開始列) < (終了行, 終了列):
            return 側, 開始行, 開始列, 終了行, 終了列
        return None

    def 表のセル(self, 行, 切出し=None):
        種類, 旧, 新, 本文 = self.差分行[行]
        背景 = self.色.get(種類)
        地色 = 背景.name() if 背景 else ("#202124" if self.ダーク else "#ffffff")
        前景 = "#eeeeee" if self.ダーク else "#202124"
        書式 = f"background-color:{地色};color:{前景};"
        番号列 = (旧, 新) if self.側 == "diff" else (旧 if self.側 == "old" else 新,)
        番号 = "".join(
            f'<td style="{書式}text-align:right">{escape(str(値 or ""))}</td>'
            for 値 in 番号列
        )
        # Excelでは連続した空白が縮むため、表示用の字下げと元の文字列を分ける。
        def 表示(文字):
            return escape(文字).replace(" ", "&nbsp;")

        部分 = []
        強調 = self.文字差分.get(行, ())
        開始, 終了 = 切出し or (0, len(本文))
        境界 = {0, len(本文), 開始, 終了}
        for 左, 右 in 強調:
            境界.update((左, 右))
        色分け = {}
        ブロック = self.document().findBlockByNumber(行)
        if ブロック.isValid():
            生 = 本文.encode("utf-16-le")
            for 範囲 in ブロック.layout().formats():
                左, 右 = (len(生[:i * 2].decode("utf-16-le", "ignore"))
                         for i in (範囲.start, 範囲.start + 範囲.length))
                境界.update((左, 右))
                色分け[左] = (右, 範囲.format.foreground().color().name())
        終端 = 0
        for 左, 右 in zip(sorted(境界), sorted(境界)[1:]):
            if 左 in 色分け:
                終端, 色 = 色分け[左]
            if 左 < 開始 or 右 > 終了:
                continue
            断片 = 表示(本文[左:右])
            if 左 < 終端:
                断片 = f'<font color="{色}">{断片}</font>'
            if any(a <= 左 < b for a, b in 強調):
                色名 = self.文字色[種類].name()
                断片 = f'<b><span style="background-color:{色名}">{断片}</span></b>'
            部分.append(断片)
        内容 = "".join(部分).replace("\t", "&nbsp;" * タブ桁数)
        if 切出し is not None:
            番号 = ""
        原文 = escape(本文[開始:終了]).replace("\t", "&#9;")
        return 番号 + (
            f'<td x:str="{原文}" style="{書式}mso-number-format:\\@;white-space:pre;'
            f'font-family:Consolas,monospace">{内容}</td>'
        )

    def createMimeDataFromSelection(self):
        if self.編集時更新:
            self.編集時更新()
        選択 = self.textCursor()
        if not 選択.hasSelection() or not self.差分行:
            return super().createMimeDataFromSelection()
        文書 = self.document()
        先頭 = 文書.findBlock(選択.selectionStart()).blockNumber()
        末尾 = 文書.findBlock(選択.selectionEnd() - 1).blockNumber()
        本文 = 選択.selection().toPlainText()
        if self.側 != "diff":
            行一覧 = []
            選択行 = []
            for i in range(先頭, min(末尾 + 1, len(self.差分行))):
                block = 文書.findBlockByNumber(i)
                if self.差分行[i][0] == "空き" or not block.isVisible():
                    continue
                raw = block.text().encode("utf-16-le")
                範囲 = tuple(len(raw[:max(0, pos - block.position()) * 2].decode("utf-16-le", "ignore"))
                           for pos in (選択.selectionStart(), 選択.selectionEnd()))
                選択行.append(block.text()[slice(*範囲)])
                行一覧.append(f"<tr>{self.表のセル(i, 範囲)}</tr>")
            終端 = "\n" if 本文.endswith("\n") else ""
            return self.HTMLデータ(行一覧, "\n".join(選択行) + 終端)
        return self.表データ((self,), range(先頭, 末尾 + 1), 本文)

    def 全文データ(self):
        if self.編集時更新:
            self.編集時更新()
        if self.構文元 and len(self.差分行) != len(self.構文元[0]):
            # 絞り込みで非表示の行も、全文用の文書で構文色を計算する。
            全文 = 差分コード(self.設定, None, self.側)
            try:
                全文.配色を反映(self.ダーク)
                言語 = コードの言語(全文)
                言語.対象を設定("全文", 既定=self.構文強調.言語)
                全文.内容を設定(self.構文元[0], self.全文文字差分)
                全文.構文強調.rehighlight()
                return 全文.全文データ()
            finally:
                全文.deleteLater()
        return self.表データ((self,), (i for i, row in enumerate(self.差分行) if row[0] != "空き"),
                          "\n".join(row[3] for row in self.差分行 if row[0] != "空き"))

    @staticmethod
    def 表データ(欄一覧, 行番号, 本文):
        表 = []
        for 行 in 行番号:
            組 = [行] * len(欄一覧) if isinstance(行, int) else 行
            セル = "".join(欄.表のセル(i) if i is not None else "<td></td><td></td>"
                         for 欄, i in zip(欄一覧, 組, strict=True))
            表.append(f"<tr>{セル}</tr>")
        return 差分コード.HTMLデータ(表, 本文)

    @staticmethod
    def HTMLデータ(表, 本文):
        表.insert(0, '<html xmlns:x="urn:schemas-microsoft-com:office:excel"><body><table>')
        表.append("</table></body></html>")
        データ = QMimeData()
        データ.setText(本文)
        データ.setHtml("".join(表))
        return データ

    def contextMenuEvent(self, イベント):
        メニュー = self.createStandardContextMenu()
        for 操作 in メニュー.actions():
            if 操作.text().endswith("Ctrl+C"):
                操作.setIcon(icon("copy"))
            elif 操作.text().endswith("Ctrl+A"):
                操作.setIcon(icon("file-lines"))
        範囲 = self.選択範囲()
        if not 範囲:
            行 = self.cursorForPosition(イベント.pos()).blockNumber()
            if 0 <= 行 < len(self.差分行):
                範囲 = self.行全体の範囲(行)
        if 範囲 and self.コメントを開く:
            メニュー.addAction(コメント印(), "コメントを追加\tCtrl+Space", lambda: self.コメントを開く(*範囲))
        メニュー.exec(イベント.globalPos())
        メニュー.deleteLater()

    def keyPressEvent(self, event):
        if (self.コメントを開く and event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            event.accept()
            if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
                範囲 = self.選択範囲()
                行 = self.textCursor().blockNumber()
                if not 範囲 and 行 < len(self.差分行):
                    範囲 = self.行全体の範囲(行)
                if 範囲:
                    self.コメントを開く(*範囲)
            return
        super().keyPressEvent(event)

    def 選択範囲を開く(self):
        範囲 = self.選択範囲()
        if 範囲 and self.コメントを開く:
            self.コメントを開く(*範囲)


class ファイル名ラベル(QLabel):
    """自然幅は一行分とし、収まらない長いパスだけ文字単位で折り返す。"""

    def __init__(self):
        super().__init__("差分")
        self.setObjectName("section")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.text()) + 4, fm.height() + 2)

    def minimumSizeHint(self):
        return QSize(1, self.fontMetrics().height())

    def heightForWidth(self, width):
        rect = self.fontMetrics().boundingRect(QRect(0, 0, max(1, width), 100000),
                                              Qt.TextFlag.TextWrapAnywhere, self.text())
        return rect.height() + 2

    def paintEvent(self, event):
        if self.textInteractionFlags() & Qt.TextSelectableByMouse:
            return super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setPen(self.palette().windowText().color())
            painter.drawText(self.rect(), Qt.TextFlag.TextWrapAnywhere, self.text())


class 差分ビュー(QWidget):
    def __init__(self, 設定, コメントを開く, *, ミニマップ分割=None, 絞り込み=False, 操作を集約=False, 単体=False):
        super().__init__()
        配置 = QVBoxLayout(self)
        配置.setContentsMargins(0, 0, 0, 0)
        self.名前 = ファイル名ラベル()
        配置.addWidget(self.名前)
        self.集計 = 進行ラベル("muted")
        self.ダーク = ダーク判定(設定)
        self.集計内容 = ("", None, "")
        self.集計注意 = ""
        self.件数の対象 = "行"
        配置.addWidget(self.集計)
        self.本体配置 = 配置
        self.別窓 = QDialog(self, Qt.WindowType.Window | Qt.WindowType.WindowMinMaxButtonsHint
                           | Qt.WindowType.WindowCloseButtonHint)
        self.別窓.resize(1050, 680)
        self.別窓.finished.connect(self.本体に戻す)
        self.別窓配置 = QVBoxLayout(self.別窓)
        self.別窓名前 = ファイル名ラベル()
        self.別窓集計 = QLabel()
        self.別窓配置.addWidget(self.別窓名前)
        self.別窓配置.addWidget(self.別窓集計)
        self.別窓案内 = QFrame()
        self.別窓案内.setObjectName("detachedDiff")
        案内配置 = QVBoxLayout(self.別窓案内)
        案内配置.setAlignment(Qt.AlignmentFlag.AlignCenter)
        案内配置.addWidget(ラベル("別ウィンドウで表示中", "muted"), 0, Qt.AlignmentFlag.AlignHCenter)
        案内配置.addWidget(丸アイコンボタン("window-maximize", "本体ウィンドウに戻す", self.別窓.close),
                          0, Qt.AlignmentFlag.AlignHCenter)
        配置.addWidget(self.別窓案内, 1)
        self.別窓案内.hide()

        self.操作領域 = QWidget()
        操作領域配置 = QVBoxLayout(self.操作領域)
        操作領域配置.setContentsMargins(0, 0, 0, 0)
        self.操作バー = QFrame()
        self.操作バー.setObjectName("diffToolbar")
        操作 = QHBoxLayout(self.操作バー)
        操作.setContentsMargins(6, 3, 6, 3)
        操作.setSpacing(4)
        self.表示モードボタン = 丸アイコンボタン(
            "window-split", "分割表示に切り替える", self.表示を切り替える,
            説明="変更前と変更後を並べて表示します。",
        )
        操作.addWidget(self.表示モードボタン)
        self.絞り込み = 絞り込み
        self.操作を集約 = 操作を集約
        self.編集時更新 = None
        self.差分のみ = チェックボックス("差分のみ表示")
        操作.addWidget(self.差分のみ)
        if not 絞り込み:
            self.差分のみ.hide()
        操作.addStretch()
        self.巡回案内 = ラベル("差分は以上です", "muted")
        self.巡回案内.hide()
        操作.addWidget(self.巡回案内)
        self.次ボタン = 丸アイコンボタン(
            "arrow-down", "次の差分へ", self.次の差分へ,
            説明="次の変更ブロックに移動します。ファイル一覧を一周するとお知らせします。",
        )
        self.別窓ボタン = 丸アイコンボタン(
            "window-restore", "別ウィンドウで表示", self.窓を切り替える,
            説明="コードとミニマップを別のウィンドウに移します。閉じると本体に戻ります。",
        )
        操作.addWidget(self.次ボタン)
        操作.addWidget(self.別窓ボタン)
        操作領域配置.addWidget(self.操作バー)
        self.コード領域 = QStackedWidget()
        操作領域配置.addWidget(self.コード領域, 1)
        配置.addWidget(self.操作領域, 1)

        self.コード = 差分コード(設定, コメントを開く, 'new' if 単体 else 'diff')
        self.先頭ボタン = self.コード.先頭ボタン
        if ミニマップ分割 is None:
            統合 = self.コードとマップ(self.コード)
        else:
            self.コード.ミニマップ.setMinimumWidth(40)
            self.コード.ミニマップ.setMaximumWidth(250)
            ミニマップ分割.addWidget(self.コード)
            ミニマップ分割.addWidget(self.コード.ミニマップ)
            ミニマップ分割.setSizes([500, 98])
            ミニマップ分割.setStretchFactor(0, 1)
            統合 = ミニマップ分割
        self.コード領域.addWidget(統合)
        左右 = QSplitter(Qt.Orientation.Horizontal)
        左右.setChildrenCollapsible(False)
        self.左右コード = tuple(差分コード(設定, コメントを開く, 側) for 側 in ("old", "new"))
        for コード in self.左右コード:
            コード.分割ペア = self.左右コード
        self.言語 = コードの言語(self.コード, *self.左右コード)
        for 元 in (self.コード, *self.左右コード):
            元.固定 = self.コード.固定
            for 先 in (self.コード, *self.左右コード):
                if 先 is not 元:
                    元.コメント固定変更.connect(先.表示位置を更新)
        for コード, 見出し in zip(self.左右コード, ("変更前", "変更後"), strict=True):
            コード.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
            if コード.側 == "old":
                コード.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            コード.ミニマップ.setFixedWidth(58)
            ペイン = QWidget()
            ペイン.setMinimumWidth(104)
            ペイン配置 = QVBoxLayout(ペイン)
            ペイン配置.setContentsMargins(0, 0, 0, 0)
            if self.操作を集約:
                コピー = コード.コピーボタン
                コピー.名前 = 見出し + "のコード全体をコピー"
                コピー.元に戻す()
                横並び(ペイン配置, ラベル(見出し, "muted"), コピー, None)
            else:
                ペイン配置.addWidget(ラベル(見出し, "muted"))
            ペイン配置.addWidget(self.コードとマップ(コード), 1)
            if not self.操作を集約:
                ペイン配置.addWidget(self.言語.同じ操作を作る(), 0, Qt.AlignmentFlag.AlignRight)
            左右.addWidget(ペイン)
        左右.setSizes([1, 1])
        左バー, 右バー = (コード.verticalScrollBar() for コード in self.左右コード)
        self.同期中 = False

        def 同期(相手, 値):
            if self.同期中:
                return
            self.同期中 = True
            try:
                相手.setValue(値)
            finally:
                self.同期中 = False

        左バー.valueChanged.connect(lambda v: 同期(右バー, v))
        右バー.valueChanged.connect(lambda v: 同期(左バー, v))
        self.コード領域.addWidget(左右)
        if self.操作を集約:
            操作.addWidget(self.言語)
            操作.insertWidget(操作.indexOf(self.別窓ボタン), self.表示モードボタン)
            self.コード.コピーボタン.hide()
            self.全コピー = ボタン("全てコピー", self.全てコピー)
            操作.insertWidget(1, self.全コピー)
            self.統合コピー = QWidget()
            行 = QHBoxLayout(self.統合コピー)
            行.setContentsMargins(0, 0, 0, 0)
            for 欄 in self.左右コード:
                行.addWidget(ボタン(欄.コピーボタン.名前, 欄.全文をコピー))
            行.addStretch()
            操作領域配置.insertWidget(1, self.統合コピー)
            self.コード操作を表示(True)
            if 単体:
                self.統合コピー.hide()
        else:
            操作領域配置.addWidget(self.言語, 0, Qt.AlignmentFlag.AlignRight)
        self.行対応 = ({}, {})
        self.統合行対応 = {}
        self.元の行 = ()
        self.表示中の項目 = None
        self.表示コメント = {}
        self.表示検索 = {}
        self.差分のみ.toggled.connect(self.行を描画)
        self.変更位置 = []
        self.移動先 = -1
        self.読み込み中 = False
        self.巡回開始 = None
        self.巡回経由 = None
        self.巡回による選択 = False
        self.巡回対象 = lambda: None
        self.巡回選択 = lambda: False
        self.巡回タイマー = QTimer(self, singleShot=True)
        self.巡回タイマー.timeout.connect(self.巡回を続ける)
        self.次ボタン.setEnabled(False)
        self.表示モードボタン.setEnabled(False)
        self.別窓ボタン.setEnabled(False)
        self.差分枠固定 = False
        self.差分枠ホバー = False
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, 対象, イベント):
        種類 = イベント.type()
        if 対象 is self.次ボタン and 種類 in (QEvent.Type.Enter, QEvent.Type.Leave):
            self.差分枠ホバー = 種類 == QEvent.Type.Enter
            self.差分枠を更新()
        elif (self.差分枠固定 or self.差分枠ホバー) and 種類 == QEvent.Type.MouseButtonPress and isinstance(対象, QWidget):
            if 対象.window() in (self.window(), self.別窓):
                self.差分枠固定 = self.差分枠ホバー = False
                self.差分枠を更新()
        return super().eventFilter(対象, イベント)

    def 差分枠を更新(self):
        表示 = self.差分枠固定 or self.差分枠ホバー
        for コード in (self.コード, *self.左右コード):
            コード.差分枠を表示 = 表示
            コード.viewport().update()

    @staticmethod
    def コードとマップ(コード):
        本文 = QWidget()
        行 = QHBoxLayout(本文)
        行.setContentsMargins(0, 0, 0, 0)
        行.setSpacing(4)
        if コード.側 == "old":
            行.addWidget(コード.ミニマップ)
            行.addWidget(コード, 1)
        else:
            行.addWidget(コード, 1)
            行.addWidget(コード.ミニマップ)
        return 本文

    def 形式切替を作る(self, 変更):
        形式 = QWidget()
        配置 = QHBoxLayout(形式)
        配置.setContentsMargins(0, 0, 0, 0)
        配置.setSpacing(2)
        選択 = QButtonGroup(形式)
        for 番号, 名前, 説明 in ((1, "表形式", "内容を表で表示します。"),
                              (0, "JSON形式", "JSONを行単位で表示します。")):
            切替 = ボタン(名前, lambda checked=False, i=番号: 変更(i))
            切替.setObjectName("gitCompact")
            切替.setCheckable(True)
            切替.setToolTip(説明)
            選択.addButton(切替, 番号)
            配置.addWidget(切替)
        選択.button(0).setChecked(True)
        self.操作バー.layout().insertWidget(2, 形式)
        形式.hide()
        return 形式, 選択

    def 検索操作を配置(self, 検索):
        表示区切り = ラベル("｜", "muted")
        言語区切り = ラベル("｜", "muted")
        表示区切り.setContentsMargins(5, 0, 5, 0)
        for 部品 in (self.次ボタン, 検索, 表示区切り, self.表示モードボタン,
                   self.別窓ボタン, 言語区切り, self.言語):
            self.操作バー.layout().addWidget(部品)
        return 表示区切り, 言語区切り

    def コード操作を表示(self, 表示):
        for 部品 in (self.表示モードボタン, self.言語, self.次ボタン, self.別窓ボタン):
            部品.setVisible(表示)
        self.統合コピー.setVisible(表示 and self.コード領域.currentIndex() == 0)
        self.全コピー.setVisible(表示)

    def 全てコピー(self):
        if self.編集時更新:
            self.編集時更新()
            行一覧 = [[欄.コピー対応.get(i) for 欄, i in zip(self.左右コード, 組, strict=True)]
                   for 組 in self.コピー行]
            本文 = "\n".join("\t".join(欄.差分行[i][3] if i is not None else ""
                                     for 欄, i in zip(self.左右コード, 組, strict=True)) for 組 in 行一覧)
            QApplication.clipboard().setMimeData(差分コード.表データ(self.左右コード, 行一覧, 本文))
            return
        欄一覧 = self.表示中のコード()
        行番号 = range(len(欄一覧[0].差分行))
        本文 = "\n".join("\t".join(欄.差分行[i][3] for 欄 in 欄一覧) for i in 行番号)
        QApplication.clipboard().setMimeData(差分コード.表データ(欄一覧, 行番号, 本文))

    def 表示を切り替える(self):
        番号 = 1 - self.コード領域.currentIndex()
        元 = self.表示中のコード()[0]
        行 = 元.verticalScrollBar().value()
        if self.コード領域.currentIndex() == 1:
            行 = next((対応[番号] for 番号 in range(行, len(元.統合行))
                      for 対応 in (self.左右コード[0].統合行, self.左右コード[1].統合行)
                      if 対応[番号] is not None), 0)
        self.コード領域.setCurrentIndex(番号)
        if self.操作を集約:
            self.コード操作を表示(True)
        else:
            self.言語.setVisible(番号 == 0)
        アイコン, 名前, 説明 = (
            ("window-maximize", "統合表示に切り替える", "変更前と変更後を1つのコード欄に表示します。")
            if 番号 == 1 else ("window-split", "分割表示に切り替える", "変更前と変更後を並べて表示します。")
        )
        self.表示モードボタン.表示を設定(アイコン, 名前, 説明=説明)
        表示 = self.表示中のコード()[0]
        if 番号 == 1:
            元 = self.コード.統合行[行] if 行 < len(self.コード.統合行) else None
            行 = self.行対応[0].get(元, self.行対応[1].get(元, 0))
        else:
            行 = self.統合行対応.get(行, 0)
        表示.verticalScrollBar().setValue(行)

    def 表示中のコード(self):
        return self.左右コード if self.コード領域.currentIndex() == 1 else (self.コード,)

    def 窓を切り替える(self):
        if self.別窓.isVisible():
            self.別窓.close()
            return
        self.別窓案内.show()
        self.別窓名前.setText(self.名前.text())
        self.別窓集計.setTextFormat(self.集計.textFormat())
        self.別窓集計.setText(self.集計.text())
        self.別窓配置.addWidget(self.操作領域)
        self.別窓.setWindowTitle(f"{self.名前.text()} — VBA2SRC 差分")
        self.別窓ボタン.表示を設定("window-maximize", "本体ウィンドウに戻す")
        self.別窓.show()
        self.操作領域.show()

    def 本体に戻す(self, *_):
        self.本体配置.addWidget(self.操作領域, 1)
        self.操作領域.show()
        self.別窓案内.hide()
        self.別窓ボタン.setEnabled(bool(self.編集時更新 or self.コード.差分行))
        self.別窓ボタン.表示を設定(
            "window-restore", "別ウィンドウで表示",
            説明="コードとミニマップを別のウィンドウに移します。閉じると本体に戻ります。",
        )

    def hideEvent(self, イベント):
        self.巡回をリセット()
        self.別窓.close()
        super().hideEvent(イベント)

    def 巡回を設定(self, 現在, 次を選ぶ):
        self.巡回対象 = 現在
        self.巡回選択 = 次を選ぶ

    def 巡回をリセット(self):
        if self.巡回による選択:
            return
        self.巡回タイマー.stop()
        self.巡回開始 = self.巡回経由 = None
        self.移動先 = -1
        self.差分枠固定 = self.差分枠ホバー = False
        for コード in (self.コード, *self.左右コード):
            コード.差分枠 = None
        self.差分枠を更新()
        self.巡回案内.hide()
        self.次ボタンを更新()

    def 次ボタンを更新(self):
        self.次ボタン.setEnabled(
            self.巡回経由 is None and not self.読み込み中 and self.巡回対象() is not None
        )

    def 次の差分へ(self):
        if self.編集時更新:
            self.編集時更新()
        if not self.次ボタン.isEnabled():
            return
        self.巡回案内.hide()
        self.巡回経由 = set()
        self.次ボタンを更新()
        if self.移動先 >= 0:
            次 = self.移動先 + 1
        else:
            先頭 = self.表示中のコード()[0].verticalScrollBar().value()
            候補 = self.変更位置
            if self.コード領域.currentIndex() == 1:
                左, 右 = self.行対応
                候補 = [左.get(行, 右.get(行)) for 行 in 候補]
            else:
                候補 = [self.統合行対応[行] for 行 in 候補]
            次 = bisect_right(候補, 先頭 - 1)
        self.巡回を続ける(次)

    def 巡回を続ける(self, 番号=0):
        if self.巡回経由 is None:
            return
        現在 = self.巡回対象()
        if 現在 is not None:
            if 番号 < len(self.変更位置):
                self.巡回位置へ移動(現在, 番号)
                return
            if 現在 not in self.巡回経由:
                # 変更行のないファイルは読み込み完了を待ってから次のファイルへ進む。
                self.巡回経由.add(現在)
                self.巡回による選択 = True
                try:
                    選択 = self.巡回選択()
                finally:
                    self.巡回による選択 = False
                if 選択:
                    return
                if self.変更位置:
                    self.巡回位置へ移動(現在, 0)
                    return
        self.巡回を終える()

    def 巡回を終える(self):
        self.巡回をリセット()
        self.巡回案内.show()

    def 巡回位置へ移動(self, 現在, 番号):
        行 = self.変更位置[番号]
        位置 = 現在, 行
        if 位置 == self.巡回開始:
            self.巡回を終える()
            return
        if self.巡回開始 is None:
            self.巡回開始 = 位置
        self.巡回経由 = None
        self.次ボタンを更新()
        self.移動先 = 番号
        終了 = 行 + 1
        while 終了 < len(self.元の行) and self.元の行[終了][0] in 変更の種類:
            終了 += 1
        統合位置 = self.統合行対応[行]
        self.コード.差分枠 = 統合位置, self.統合行対応[終了 - 1]
        self.コード.強調行 = 統合位置
        self.コード.番号欄.update()
        左, 右 = self.行対応
        左右の行 = 左.get(行, 右.get(行))
        左右の終了 = 左.get(終了 - 1, 右.get(終了 - 1))
        if self.編集時更新:
            # 編集中は挿入・削除分の仮の行がないため、各文書の実際の行番号を使う。
            for コード, 対応 in zip(self.左右コード, self.行対応, strict=True):
                対象 = [対応[i] for i in range(行, 終了) if i in 対応]
                コード.差分枠 = (対象[0], 対象[-1]) if 対象 else None
                コード.強調行 = 対象[0] if 対象 else None
                コード.番号欄.update()
                if 対象:
                    コード.検索位置へ移動(対象[0], 0)
            self.差分枠固定 = True
            self.差分枠を更新()
            return
        for コード in self.左右コード:
            コード.差分枠 = 左右の行, 左右の終了
            コード.強調行 = 左右の行
            コード.番号欄.update()
        self.差分枠固定 = True
        self.差分枠を更新()
        for コード in self.表示中のコード():
            コード.検索位置へ移動(統合位置 if コード.側 == "diff" else 左右の行, 0)

    def 案内を表示(self, 案内, *, 読み込み中=False):
        self.名前.setText("差分")
        self.集計内容 = (案内, None, "")
        self.集計注意 = ""
        self.集計を描画()
        self.言語.対象を設定(None)
        self.行を表示((), {}, 読み込み中=読み込み中)

    def 表示(self, 項目, コメント, *, 識別子=None, 言語パス=None, 右原文=None):
        行一覧 = list(項目.行を列挙())
        self.名前.setText(項目.パス.as_posix())
        self.別窓.setWindowTitle(f"{self.名前.text()} — VBA2SRC 差分")
        self.集計を設定(項目, 行一覧, コメント)
        本文 = "\n".join(行[3][:512] for 行 in 行一覧[:100])
        self.言語.対象を設定(言語パス or 項目.パス, 本文, 識別子=識別子,
                       既定=プレーン if 項目.種類 == "バイナリファイル" else None)
        self.行を表示(行一覧, コメント, 項目, 右原文=右原文)

    def 行を表示(self, 行一覧, コメント, 項目=None, *, 読み込み中=False, 右原文=None):
        self.右原文 = 右原文
        self.元の行 = 行一覧
        self.表示中の項目 = 項目
        self.表示コメント = コメント
        self.表示検索 = {}
        self.読み込み中 = 読み込み中
        self.集計.進行を設定(読み込み中)
        self.行を描画()
        if not 読み込み中 and self.巡回経由 is not None:
            self.巡回タイマー.start(0)

    def 行を描画(self, *_):
        行一覧 = self.元の行
        整列 = 差分を整列(行一覧, self.表示中の項目)
        self.変更位置 = 変更ブロック(行一覧)
        self.移動先 = -1
        self.次ボタンを更新()
        self.表示モードボタン.setEnabled(bool(整列.全行))
        self.別窓ボタン.setEnabled(bool(self.編集時更新 or 整列.全行) or self.別窓.isVisible())
        self.差分枠固定 = self.差分枠ホバー = False
        self.差分枠を更新()
        絞る = self.絞り込み and self.差分のみ.isChecked()
        番号一覧 = list(差分のみの行番号(整列.全行)) if 絞る else range(len(整列.全行))
        if self.絞り込み:
            統合行 = [整列.統合番号[番号] for 番号 in 番号一覧]
            文字差分 = {行: 整列.文字差分[元] for 行, 元 in enumerate(統合行) if 元 in 整列.文字差分}
            self.コード.内容を設定([整列.全行[番号] for 番号 in 番号一覧], 文字差分, 統合行,
                            (整列.全行, 番号一覧))
        else:
            self.コード.内容を設定(行一覧, 整列.文字差分)
        self.統合行対応 = {元: 行 for 行, 元 in enumerate(self.コード.統合行) if 元 is not None}
        残す行 = set(番号一覧) if 絞る else 番号一覧
        左右番号 = [番号 for 番号, 組 in enumerate(整列.左右) if any(元 in 残す行 for 元 in 組)]
        対応 = []
        if self.編集時更新:
            self.コピー行 = [整列.左右[i] for i in 左右番号]
        for 列, コード in enumerate(self.左右コード):
            元の統合 = 整列.元の行(列)
            if self.編集時更新:
                # 入力文書に整列用の空行を挿入せず、対応表だけを更新する。
                行一覧 = []
                統合行 = []
                コード.コピー対応 = {}
                for i, row in enumerate(整列.側の行(列)):
                    if row[0] == "空き":
                        continue
                    コード.コピー対応[整列.左右[i][列]] = len(行一覧)
                    統合行.append(元の統合[i])
                    行一覧.append(row)
                対応.append({n: i for i, n in enumerate(統合行) if n is not None})
                色 = {i: 整列.文字差分[n] for i, n in enumerate(統合行) if n in 整列.文字差分}
                コード.内容を設定(行一覧, 色, 統合行)
                コード.行を絞る(絞る)
                continue
            統合行 = [元の統合[番号] for 番号 in 左右番号]
            対応.append({元: 行 for 行, 元 in enumerate(統合行) if 元 is not None})
            文字差分 = {行: 整列.文字差分[元] for 行, 元 in enumerate(統合行) if 元 in 整列.文字差分}
            全行 = list(整列.側の行(列))
            if 列 == 1 and getattr(self, "右原文", None):
                # SQLの環境プレフィックスが異なる同一行も、右側では実際の名前で表示する。
                全行 = [(種, 旧, 新, self.右原文[新-1] if 新 else 文) for 種, 旧, 新, 文 in 全行]
            コード.全文文字差分 = {i: 整列.文字差分[n] for i, n in enumerate(元の統合) if n in 整列.文字差分}
            コード.内容を設定([全行[番号] for 番号 in 左右番号], 文字差分, 統合行, (全行, 左右番号))
        self.行対応 = tuple(対応)
        self.コメントを表示(self.表示コメント)
        self.検索結果を表示(self.表示検索)

    def コメントを表示(self, コメント):
        self.表示コメント = コメント
        対応 = list(コメント範囲を割り当て(self.元の行, コメント))
        for コード, 行対応 in zip((self.コード, *self.左右コード), (self.統合行対応, *self.行対応), strict=True):
            コード.コメントを表示(コメント, (
                (位置, 行対応[行 - 1], 左, 右)
                for 位置, 行, 左, 右 in 対応
                if (コード.側 == "diff" or 位置.side in ("diff", コード.側)) and 行 - 1 in 行対応
            ))

    def 検索結果を表示(self, 範囲):
        self.表示検索 = 範囲
        for コード, 行対応 in zip((self.コード, *self.左右コード), (self.統合行対応, *self.行対応), strict=True):
            コード.検索結果を表示({行対応[行]: 一致 for 行, 一致 in 範囲.items() if 行 in 行対応})

    def 検索位置へ移動(self, 行, 列):
        if 行 not in self.統合行対応 and self.差分のみ.isChecked():
            self.差分のみ.setChecked(False)
        if self.コード領域.currentIndex() == 0:
            if 行 in self.統合行対応:
                self.コード.検索位置へ移動(self.統合行対応[行], 列)
        else:
            for コード, 行対応 in zip(self.左右コード, self.行対応, strict=True):
                if 行 in 行対応:
                    コード.検索位置へ移動(行対応[行], 列)

    def 集計を設定(self, 項目, 行一覧, コメント):
        状態 = "差分なし" if 項目.状態 == "同一" else 項目.状態
        self.件数の対象 = "コード" if 項目.種類 == "VBAコード" else "行"
        件数, 補足 = None, ""
        if 項目.種類 == "バイナリファイル":
            状態 = "バイナリ  ・  " + 状態
        elif 項目.状態 != "同一":
            追加 = sum(行[0] == "追加" for 行 in 行一覧)
            削除 = sum(行[0] == "削除" for 行 in 行一覧)
            件数 = 追加, 削除
        if not 行一覧:
            補足 += "  ・  内容は空です。"
        if コメント:
            補足 += f"  ・  コメント {len(コメント)} 件"
        self.集計内容 = (状態, 件数, 補足)
        self.集計注意 = ""
        self.集計を描画()

    def 集計に追記(self, 注意):
        self.集計注意 = 注意
        self.集計を描画()

    def 集計を描画(self):
        状態, 件数, 補足 = self.集計内容
        注意 = "\n" + self.集計注意 if self.集計注意 else ""
        if 件数:
            追加 = 差分数を着色(件数[0], "+", self.ダーク, 追加=True)
            削除 = 差分数を着色(件数[1], "−", self.ダーク, 追加=False)
            本文 = f"{escape(状態)}  ・  {追加}  {削除}{escape(補足 + 注意)}".replace("\n", "<br>")
            self.集計.setTextFormat(Qt.TextFormat.RichText)
            判定 = self.件数の対象
            self.集計.setToolTip(f"{判定}の追加：{件数[0]}件\n{判定}の削除：{件数[1]}件")
        else:
            本文 = 状態 + 補足 + 注意
            self.集計.setToolTip("")
            self.集計.setTextFormat(Qt.TextFormat.PlainText)
        self.集計.setText(本文)
        if self.別窓.isVisible():
            self.別窓名前.setText(self.名前.text())
            self.別窓集計.setTextFormat(self.集計.textFormat())
            self.別窓集計.setText(本文)

    def 配色を反映(self, ダーク):
        for コード in (self.コード, *self.左右コード):
            コード.配色を反映(ダーク)
        self.ダーク = ダーク
        self.集計を描画()
