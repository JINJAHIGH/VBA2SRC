"""コードとの差分行番号を揃え、コメントとミニマップを表示する。"""

from bisect import bisect_right
from collections import defaultdict
from html import escape

from PySide6.QtCore import QEvent, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetricsF,
    QKeySequence,
    QPainter,
    QPen,
    QShortcut,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QMenu,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QStyle,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..comparison_store import コメント範囲を割り当て
from ..diff_rows import タブ桁数, 変更の種類, 変更ブロック, 差分のみの行番号, 差分を整列
from .animated_widgets import チェックボックス, 進行ラベル
from .code_language import UTF16長, コードの言語
from .code_navigation import コード欄
from .icon_button import 丸アイコンボタン
from .line_comment import コメントプレビュー
from .minimap import ミニマップ
from .style import コード書体, 差分数を着色
from .syntax import プレーン
from .widgets import コメント印, ラベル


class 行番号欄(QWidget):
    def __init__(自身, コード):
        super().__init__(コード)
        自身.コード = コード
        自身.setMouseTracking(True)
        自身.setAccessibleName({"diff": "変更前と変更後の行番号", "old": "変更前の行番号",
                                "new": "変更後の行番号"}[コード.側])

    def 番号の左端(自身):
        return 自身.width() - 自身.コード.番号幅 if 自身.コード.側 == "old" else 0

    def paintEvent(自身, イベント):
        コード = 自身.コード
        筆 = QPainter(自身)
        筆.fillRect(自身.rect(), コード.palette().alternateBase())
        筆.setFont(コード.font())
        for 行, 上, 高さ in コード.表示行():
            種類, 旧, 新, _ = コード.差分行[行]
            if 種類 == "空き":
                コード.空き行を描画(筆, QRect(0, 上, 自身.width(), 高さ))
                if 行 == コード.強調行:
                    筆.fillRect(0, 上, 3, 高さ, コード.palette().highlight())
                continue
            if 種類 in コード.色:
                筆.fillRect(0, 上, 自身.width(), 高さ, コード.色[種類])
            if 行 == コード.強調行:
                筆.fillRect(0, 上, 3, 高さ, コード.palette().highlight())
            筆.setPen(コード.palette().text().color())
            幅 = コード.番号幅
            右寄せ = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
            番号一覧 = (旧, 新) if コード.側 == "diff" else (旧 or 新,)
            for 列, 番号 in enumerate(番号一覧):
                筆.drawText(QRect(自身.番号の左端() + 幅 * 列, 上, 幅 - 6, 高さ), 右寄せ, str(番号))
            番号右端 = 幅 * コード.番号列数
            記号 = {"追加": "+", "削除": "−"}.get(種類, "")
            記号位置 = 自身.番号の左端() - 16 if コード.側 == "old" else 番号右端
            筆.drawText(QRect(記号位置, 上, 16, 高さ), Qt.AlignmentFlag.AlignCenter, 記号)
            if コード.行のコメント.get(行) and not コード.印を隠す:
                印位置 = 記号位置 - 16 if コード.側 == "old" else 番号右端 + 19
                コメント印().paint(筆, QRect(印位置, 上 + (高さ - 14) // 2, 14, 14))

    def 位置(自身, イベント):
        y = イベント.position().y()
        return next((行 for 行, 上, 高さ in 自身.コード.表示行() if 上 <= y < 上 + 高さ), None)

    def 印の位置(自身, x):
        境界 = 自身.コード.番号幅 * 自身.コード.番号列数
        印 = x < 自身.番号の左端() - 16 if 自身.コード.側 == "old" else x >= 境界 + 16
        return 印 and not 自身.コード.印を隠す

    def mouseMoveEvent(自身, イベント):
        行 = 自身.位置(イベント)
        コメント = 自身.コード.行のコメント.get(行, ()) if 自身.印の位置(イベント.position().x()) else ()
        自身.コード.ホバー(コメント[0] if コメント else None)

    def leaveEvent(自身, イベント):
        自身.コード.ホバー(None)

    def wheelEvent(自身, イベント):
        QApplication.sendEvent(自身.コード.viewport(), イベント)

    def mousePressEvent(自身, イベント):
        行 = 自身.位置(イベント)
        if 行 is None:
            return
        コード = 自身.コード
        x = イベント.position().x()
        位置一覧 = コード.行のコメント.get(行, ())
        左クリック = イベント.button() == Qt.MouseButton.LeftButton
        if 位置一覧 and 自身.印の位置(x):
            画面位置 = イベント.globalPosition().toPoint()
            操作 = コード.固定を切り替える if 左クリック else コード.既存コメントを開く
            if len(位置一覧) == 1:
                操作(位置一覧[0])
            else:
                メニュー = QMenu(自身)
                for 位置 in 位置一覧:
                    コメント = コード.コメント[位置]
                    抜粋 = " ".join(コメント.text.split())[:60]
                    メニュー.addAction(コメント印(), f"{位置.行表示()}  {抜粋}", lambda 位置=位置: 操作(位置))
                メニュー.exec(画面位置)
        elif (コード.コメントを開く and 左クリック
              and 自身.番号の左端() <= x < 自身.番号の左端() + コード.番号幅 * コード.番号列数):
            _, 旧, 新, 本文 = コード.差分行[行]
            番号 = 旧 if コード.側 == "old" or コード.側 == "diff" and x < コード.番号幅 else 新
            if 番号:
                コード.コメントを開く(*コード.行全体の範囲(行))


class 差分コード(コード欄):
    コメント固定変更 = Signal()

    def __init__(自身, 設定, コメントを開く, 側="diff"):
        super().__init__()
        自身.setObjectName("diffCode")
        自身.setReadOnly(True)
        自身.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        自身.setProperty("code", True)
        自身.側 = 側
        自身.番号列数 = 2 if 側 == "diff" else 1
        自身.setFont(コード書体(設定))
        自身.タブ幅を設定()
        自身.setAccessibleName({"diff": "差分コード", "old": "変更前のコード", "new": "変更後のコード"}[側])
        自身.コメントを開く = コメントを開く
        自身.差分行 = ()
        自身.統合行 = ()
        自身.文字差分 = {}
        自身.強調行 = None
        自身.差分枠 = None
        自身.差分枠を表示 = False
        自身.構文元 = None
        自身.コピー本文 = 自身.全文
        自身.コメント = {}
        自身.範囲 = {}
        自身.行のコメント = {}
        自身.固定 = set()
        自身.全固定 = False
        自身.プレビュー = {}
        自身.印を隠す = False
        自身.ホバー位置 = None
        自身.一時表示 = None
        自身.検索範囲 = {}
        自身.ミニマップ = ミニマップ(側=None if 側 == "diff" else 側)
        自身.ミニマップ.移動.connect(自身.全体から移動)
        自身.番号欄 = 行番号欄(自身)
        自身.番号幅 = 24
        自身.桁数 = 2
        自身.配色を反映(設定.外観 == "dark")
        自身.updateRequest.connect(自身.スクロール更新)
        自身.verticalScrollBar().valueChanged.connect(自身.表示位置を更新)
        操作 = QShortcut(QKeySequence("Ctrl+Return"), 自身)
        操作.activated.connect(自身.選択範囲を開く)
        自身.番号欄を配置()

    def 配色を反映(自身, ダーク):
        自身.ダーク = ダーク
        自身.ミニマップ.配色を反映(ダーク)
        自身.色 = dict(zip(("追加", "削除", "項目"), map(QColor,
            ("#244637", "#532c37", "#283955") if ダーク else ("#e4f5ec", "#fce7eb", "#e9f0fc")), strict=True))
        自身.文字色 = {
            "追加": QColor("#306e50" if ダーク else "#a5dec1"),
            "削除": QColor("#854456" if ダーク else "#f2aebc"),
        }
        自身.表示位置を更新()

    def タブ幅を設定(自身):
        自身.setTabStopDistance(QFontMetricsF(自身.font()).horizontalAdvance(" ") * タブ桁数)

    def 番号欄を配置(自身):
        自身.番号幅 = max(28, 自身.fontMetrics().horizontalAdvance("0" * 自身.桁数) + 10)
        幅 = 自身.番号幅 * 自身.番号列数 + (36 if 自身.コメントを開く else 20)
        左側 = 自身.側 != "old"
        自身.setViewportMargins(幅 if 左側 else 0, 0, 0 if 左側 else 幅, 0)
        枠 = 自身.viewport().geometry()
        自身.番号欄.setGeometry(枠.x() - 幅 if 左側 else 枠.right() + 1, 枠.y(), 幅, 枠.height())

    def resizeEvent(自身, イベント):
        super().resizeEvent(イベント)
        if hasattr(自身, "番号欄"):
            自身.番号欄を配置()
            自身.表示位置を更新()

    def changeEvent(自身, イベント):
        super().changeEvent(イベント)
        if イベント.type() == QEvent.Type.FontChange and hasattr(自身, "番号欄"):
            自身.タブ幅を設定()
            自身.番号欄を配置()
            自身.表示位置を更新()

    def 表示行(自身):
        ブロック = 自身.firstVisibleBlock()
        高さ上限 = 自身.viewport().height()
        オフセット = 自身.contentOffset()
        while ブロック.isValid() and ブロック.blockNumber() < len(自身.差分行):
            枠 = 自身.blockBoundingGeometry(ブロック).translated(オフセット)
            if 枠.top() >= 高さ上限:
                break
            yield ブロック.blockNumber(), round(枠.top()), round(枠.height())
            ブロック = ブロック.next()

    def スクロール更新(自身, 矩形, 移動量):
        if 移動量:
            自身.ホバー(None)
            自身.表示位置を更新()
        else:
            自身.番号欄.update()

    def 空き行を描画(自身, 筆, 枠):
        筆.fillRect(枠, QColor("#2d3037" if 自身.ダーク else "#eceef1"))
        線 = QColor("#3b3f49" if 自身.ダーク else "#cdd2da")
        筆.fillRect(枠, QBrush(線, Qt.BrushStyle.BDiagPattern))

    def paintEvent(自身, イベント):
        super().paintEvent(イベント)
        if 自身.側 == "diff" and not 自身.差分枠を表示:
            return
        筆 = QPainter(自身.viewport())
        幅 = 自身.viewport().width()
        表示 = list(自身.表示行())
        if 自身.側 != "diff":
            for 行, 上, 高さ in 表示:
                if 自身.差分行[行][0] == "空き":
                    自身.空き行を描画(筆, QRect(0, 上, 幅, 高さ))
        if 自身.差分枠を表示 and 自身.差分枠:
            開始, 終了 = 自身.差分枠
            範囲 = [(行, 上, 高さ) for 行, 上, 高さ in 表示 if 開始 <= 行 <= 終了]
            if 範囲:
                上 = 範囲[0][1] if 範囲[0][0] == 開始 else -3
                下 = 範囲[-1][1] + 範囲[-1][2] - 1 if 範囲[-1][0] == 終了 else 自身.viewport().height() + 3
                筆.setPen(QPen(QColor("#55a6ff" if 自身.ダーク else "#0065ce"), 2))
                筆.drawRect(QRect(1, 上, 幅 - 3, 下 - 上))

    def 表示位置を更新(自身, *_):
        表示 = list(自身.表示行())
        開始, 終了 = (表示[0][0], 表示[-1][0] + 1) if 表示 else (0, 0)
        自身.ミニマップ.範囲を設定(開始, 終了)
        自身.番号欄.update()
        選択 = []
        文書 = 自身.document()
        # 画面内の行だけに色を設定する。ファイル全体のハイライトはミニマップが受け持つ。
        for 行, _, _ in 表示:
            色 = 自身.色.get(自身.差分行[行][0])
            if 色 is not None:
                装飾 = QTextEdit.ExtraSelection()
                装飾.cursor = QTextCursor(文書.findBlockByNumber(行))
                装飾.format.setBackground(色)
                装飾.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                選択.append(装飾)
        for 行, _, _ in 表示:
            種類, _, _, 本文 = 自身.差分行[行]
            for 左, 右 in 自身.文字差分.get(行, ()):
                装飾 = QTextEdit.ExtraSelection()
                装飾.cursor = QTextCursor(文書.findBlockByNumber(行))
                始点 = 装飾.cursor.position()
                装飾.cursor.setPosition(始点 + UTF16長(本文[:左]))
                装飾.cursor.setPosition(始点 + UTF16長(本文[:右]), QTextCursor.MoveMode.KeepAnchor)
                装飾.format.setBackground(自身.文字色[種類])
                選択.append(装飾)
        強調 = {位置 for 位置 in 自身.範囲 if 自身.固定されている(位置)}
        if 自身.ホバー位置 is not None:
            強調.add(自身.ホバー位置)
        if 自身.一時表示 is not None:
            強調.add(自身.一時表示)
        for 位置 in 強調:
            for 行, 左, 右 in 自身.範囲.get(位置, ()):
                if not 開始 <= 行 < 終了 or (左 == 右 and 自身.差分行[行][3]):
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
            for 左, 右 in 自身.検索範囲.get(行, ()):
                本文 = 自身.差分行[行][3]
                装飾 = QTextEdit.ExtraSelection()
                装飾.cursor = QTextCursor(文書.findBlockByNumber(行))
                始点 = 装飾.cursor.position()
                装飾.cursor.setPosition(始点 + UTF16長(本文[:左]))
                装飾.cursor.setPosition(始点 + UTF16長(本文[:右]), QTextCursor.MoveMode.KeepAnchor)
                装飾.format.setBackground(QColor("#8bddf7"))
                装飾.format.setForeground(QColor("#123544"))
                選択.append(装飾)
        自身.setExtraSelections(選択)
        自身.プレビューを配置(表示)

    def 全体から移動(自身, 割合):
        自身.行へ移動(min(len(自身.差分行) - 1, int(割合 * len(自身.差分行))))

    def 行へ移動(自身, 行):
        # 折り返しなしのエディターなので、スクロールバーの値は先頭の表示行に対応する。
        表示数 = max(1, 自身.ミニマップ.終了 - 自身.ミニマップ.開始)
        自身.verticalScrollBar().setValue(行 - 表示数 // 2)

    def 全文(自身):
        行一覧 = 自身.構文元[0] if 自身.構文元 is not None else 自身.差分行
        return "\n".join(行[3] for 行 in 行一覧 if 行[0] != "空き")

    def 内容を設定(自身, 行一覧, 文字差分=None, 統合行=None, 構文元=None):
        自身.プレビューを片付ける()
        自身.コメント, 自身.範囲, 自身.行のコメント = {}, {}, {}
        自身.ホバー位置 = None
        自身.一時表示 = None
        自身.検索範囲 = {}
        自身.差分行 = 行一覧
        自身.統合行 = 統合行 if 統合行 is not None else tuple(range(len(行一覧)))
        自身.構文元 = 構文元
        自身.文字差分 = 文字差分 or {}
        自身.強調行 = None
        自身.差分枠 = None
        最大番号 = max((番号 or 0 for 行 in 行一覧 for 番号 in 行[1:3]), default=0)
        自身.桁数 = len(str(最大番号))
        # QtはUnicodeの行区切りを改行扱いする。1差分行を必ず1ブロックに保つ。
        本文 = "\n".join(行[3].translate({0x0D: 32, 0x2028: 32, 0x2029: 32}) for 行 in 行一覧)
        自身.setPlainText(本文)
        自身.番号欄を配置()
        自身.ミニマップ.行を設定(行一覧)
        最初 = next((行 for 行, 内容 in enumerate(行一覧) if 内容[0] not in {"同一", "空き"}), 0)
        自身.verticalScrollBar().setValue(max(0, 最初 - 2))
        自身.表示位置を更新()

    def コメントを表示(自身, コメント, 対応行=None):
        自身.プレビューを片付ける()
        自身.固定.difference_update(set(自身.コメント) - set(コメント))
        自身.コメント = コメント
        自身.ホバー位置 = 自身.一時表示 = None
        自身.範囲 = defaultdict(list)
        自身.行のコメント = defaultdict(list)
        if 対応行 is None:
            対応行 = ((位置, 行 - 1, 開始, 終了)
                      for 位置, 行, 開始, 終了 in コメント範囲を割り当て(自身.差分行, コメント))
        for 位置, 行, 開始, 終了 in 対応行:
            本文 = 自身.差分行[行][3]
            if 位置 not in 自身.範囲:
                自身.行のコメント[行].append(位置)
            自身.範囲[位置].append((行, UTF16長(本文[:開始]), UTF16長(本文[:終了])))
        自身.ミニマップ.コメント行を設定(自身.行のコメント)
        自身.表示位置を更新()

    def ホバー(自身, 位置):
        if 位置 != 自身.ホバー位置:
            自身.ホバー位置 = 位置
            自身.表示位置を更新()

    def 検索結果を表示(自身, 範囲):
        自身.検索範囲 = 範囲
        自身.表示位置を更新()

    def 検索位置へ移動(自身, 行, 列):
        # カーソルで横方向も表示し、縦方向は行を中央に寄せる。
        ブロック = 自身.document().findBlockByNumber(行)
        カーソル = QTextCursor(ブロック)
        カーソル.setPosition(ブロック.position() + UTF16長(自身.差分行[行][3][:列]))
        自身.setTextCursor(カーソル)
        自身.ensureCursorVisible()
        自身.行へ移動(行)

    def 一時プレビュー(自身, 位置):
        if 自身.一時表示 != 位置:
            自身.一時表示 = 位置
            自身.表示位置を更新()

    def 固定を切り替える(自身, 位置):
        自身.固定.symmetric_difference_update({位置})
        自身.表示位置を更新()
        自身.コメント固定変更.emit()

    def 固定されている(自身, 位置):
        return 自身.全固定 != (位置 in 自身.固定)

    def プレビューを片付ける(自身):
        for カード in 自身.プレビュー.values():
            カード.hide()
            カード.deleteLater()
        自身.プレビュー.clear()

    def プレビューを配置(自身, 表示):
        # 表示行からカードの座標を毎回求める。クリックで固定しても同じカードを再利用する。
        必要 = {
            位置: 上 + 高さ
            for 行, 上, 高さ in 表示 if 自身.isVisible()
            for 位置 in 自身.行のコメント.get(行, ())
            if 位置 in (自身.ホバー位置, 自身.一時表示) or 自身.固定されている(位置)
        }
        for 位置 in 自身.プレビュー.keys() - 必要.keys():
            カード = 自身.プレビュー.pop(位置)
            カード.hide()
            カード.deleteLater()
        for 位置, 上 in 必要.items():
            if 位置 not in 自身.プレビュー:
                自身.プレビュー[位置] = コメントプレビュー(自身.viewport(), 自身.コメント[位置])
            自身.プレビュー[位置].行に配置(上, 自身.固定されている(位置))

    def hideEvent(自身, イベント):
        自身.プレビューを片付ける()
        super().hideEvent(イベント)

    def showEvent(自身, イベント):
        super().showEvent(イベント)
        自身.表示位置を更新()

    def 既存コメントを開く(自身, 位置):
        自身.ホバー(None)
        自身.コメントを開く(位置.side, 位置.line, 位置.start_column, 位置.end_line, 位置.end_column)

    def 行全体の範囲(自身, 行):
        種類, 旧, 新, 本文 = 自身.差分行[行]
        if 種類 == "空き":
            return None
        if 自身.側 != "diff" and (番号 := 旧 or 新):
            return 自身.側, 番号, 0, 番号, len(本文)
        番号 = 自身.統合行[行]
        return ("diff", 番号 + 1, 0, 番号 + 1, len(本文)) if 番号 is not None else None

    def 選択範囲(自身, 側=None):
        選択 = 自身.textCursor()
        if not 自身.差分行 or not 選択.hasSelection():
            return None
        始点, 終点 = 選択.selectionStart(), 選択.selectionEnd()
        最初 = 自身.document().findBlock(始点)
        最後 = 自身.document().findBlock(終点)
        側 = 側 or 自身.側
        if 側 == "diff":
            開始, 終了 = (自身.統合行[行.blockNumber()] for 行 in (最初, 最後))
            if 開始 is None or 終了 is None:
                return None
            開始行, 終了行 = 開始 + 1, 終了 + 1
        else:
            列 = 1 if 側 == "old" else 2
            開始行, 終了行 = (自身.差分行[行.blockNumber()][列] for 行 in (最初, 最後))
        if not 開始行 or not 終了行:
            return None

        def 文字位置(行, 絶対位置):
            本文 = 自身.差分行[行.blockNumber()][3]
            バイト数 = (絶対位置 - 行.position()) * 2
            return len(本文.encode("utf-16-le", errors="surrogatepass")[:バイト数].decode("utf-16-le", errors="ignore"))

        開始列, 終了列 = 文字位置(最初, 始点), 文字位置(最後, 終点)
        if (開始行, 開始列) < (終了行, 終了列):
            return 側, 開始行, 開始列, 終了行, 終了列
        return None

    def contextMenuEvent(自身, イベント):
        メニュー = 自身.createStandardContextMenu()
        # 標準メニューのアイコンがない環境にもコピーと全選択の印を表示する。
        for 操作 in メニュー.actions():
            if not 操作.icon().isNull() or 操作.isSeparator():
                continue
            if 操作.text().endswith("Ctrl+C"):
                操作.setIcon(自身.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
            elif 操作.text().endswith("Ctrl+A"):
                操作.setIcon(自身.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView))
        範囲 = 自身.選択範囲()
        if not 範囲:
            行 = 自身.cursorForPosition(イベント.pos()).blockNumber()
            if 0 <= 行 < len(自身.差分行):
                範囲 = 自身.行全体の範囲(行)
        if 範囲 and 自身.コメントを開く:
            メニュー.addAction(コメント印(), "コメントを追加", lambda: 自身.コメントを開く(*範囲))
        メニュー.exec(イベント.globalPos())
        メニュー.deleteLater()

    def 選択範囲を開く(自身):
        範囲 = 自身.選択範囲()
        if 範囲 and 自身.コメントを開く:
            自身.コメントを開く(*範囲)


class 差分ビュー(QWidget):
    def __init__(自身, 設定, コメントを開く, *, ミニマップ分割=None, 絞り込み=False):
        super().__init__()
        配置 = QVBoxLayout(自身)
        配置.setContentsMargins(0, 0, 0, 0)
        自身.名前 = ラベル("差分", "section")
        自身.名前.setWordWrap(True)
        配置.addWidget(自身.名前)
        自身.集計 = 進行ラベル("muted")
        自身.ダーク = 設定.外観 == "dark"
        自身.集計内容 = ("", None, "")
        自身.集計注意 = ""
        自身.件数の対象 = "行"
        配置.addWidget(自身.集計)
        自身.本体配置 = 配置
        自身.別窓 = QDialog(自身, Qt.WindowType.Window | Qt.WindowType.WindowMinMaxButtonsHint
                           | Qt.WindowType.WindowCloseButtonHint)
        自身.別窓.resize(1050, 680)
        自身.別窓.finished.connect(自身.本体に戻す)
        自身.別窓配置 = QVBoxLayout(自身.別窓)
        自身.別窓案内 = QFrame()
        自身.別窓案内.setObjectName("detachedDiff")
        案内配置 = QVBoxLayout(自身.別窓案内)
        案内配置.setAlignment(Qt.AlignmentFlag.AlignCenter)
        案内配置.addWidget(ラベル("別ウィンドウで表示中", "muted"), 0, Qt.AlignmentFlag.AlignHCenter)
        案内配置.addWidget(丸アイコンボタン("window", "本体ウィンドウに戻す", 自身.別窓.close),
                          0, Qt.AlignmentFlag.AlignHCenter)
        配置.addWidget(自身.別窓案内, 1)
        自身.別窓案内.hide()

        自身.操作領域 = QWidget()
        操作領域配置 = QVBoxLayout(自身.操作領域)
        操作領域配置.setContentsMargins(0, 0, 0, 0)
        操作 = QHBoxLayout()
        自身.表示モードボタン = 丸アイコンボタン(
            "split-window", "分割表示に切り替える", 自身.表示を切り替える,
            説明="変更前と変更後を並べて表示します。",
        )
        操作.addWidget(自身.表示モードボタン)
        自身.絞り込み = 絞り込み
        自身.差分のみ = チェックボックス("差分のみ表示")
        自身.差分のみ.setVisible(絞り込み)
        操作.addWidget(自身.差分のみ)
        操作.addStretch()
        自身.巡回案内 = ラベル("差分は以上です", "muted")
        自身.巡回案内.hide()
        操作.addWidget(自身.巡回案内)
        自身.次ボタン = 丸アイコンボタン(
            "arrow-down", "次の差分へ", 自身.次の差分へ,
            説明="次の変更ブロックに移動します。ファイル一覧を一周するとお知らせします。",
        )
        自身.別窓ボタン = 丸アイコンボタン(
            "picture-in-picture", "別ウィンドウで表示", 自身.窓を切り替える,
            説明="コードとミニマップを別のウィンドウに移します。閉じると本体に戻ります。",
        )
        操作.addWidget(自身.次ボタン)
        操作.addWidget(自身.別窓ボタン)
        操作領域配置.addLayout(操作)
        自身.コード領域 = QStackedWidget()
        操作領域配置.addWidget(自身.コード領域, 1)
        配置.addWidget(自身.操作領域, 1)

        自身.コード = 差分コード(設定, コメントを開く)
        自身.先頭ボタン = 自身.コード.先頭ボタン
        if ミニマップ分割 is None:
            統合 = 自身.コードとマップ(自身.コード)
        else:
            自身.コード.ミニマップ.setMinimumWidth(40)
            自身.コード.ミニマップ.setMaximumWidth(250)
            ミニマップ分割.addWidget(自身.コード)
            ミニマップ分割.addWidget(自身.コード.ミニマップ)
            ミニマップ分割.setSizes([500, 98])
            ミニマップ分割.setStretchFactor(0, 1)
            統合 = ミニマップ分割
        自身.コード領域.addWidget(統合)
        左右 = QSplitter(Qt.Orientation.Horizontal)
        左右.setChildrenCollapsible(False)
        自身.左右コード = tuple(差分コード(設定, コメントを開く, 側) for 側 in ("old", "new"))
        自身.言語 = コードの言語(自身.コード, *自身.左右コード)
        for 元 in (自身.コード, *自身.左右コード):
            元.固定 = 自身.コード.固定
            for 先 in (自身.コード, *自身.左右コード):
                if 先 is not 元:
                    元.コメント固定変更.connect(先.表示位置を更新)
        for コード, 見出し in zip(自身.左右コード, ("変更前", "変更後"), strict=True):
            コード.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
            if コード.側 == "old":
                コード.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            コード.ミニマップ.setFixedWidth(58)
            ペイン = QWidget()
            ペイン.setMinimumWidth(104)
            ペイン配置 = QVBoxLayout(ペイン)
            ペイン配置.setContentsMargins(0, 0, 0, 0)
            ペイン配置.addWidget(ラベル(見出し, "muted"))
            ペイン配置.addWidget(自身.コードとマップ(コード), 1)
            ペイン配置.addWidget(自身.言語.同じ操作を作る(), 0, Qt.AlignmentFlag.AlignRight)
            左右.addWidget(ペイン)
        左右.setSizes([1, 1])
        左バー, 右バー = (コード.verticalScrollBar() for コード in 自身.左右コード)
        左バー.valueChanged.connect(右バー.setValue)
        右バー.valueChanged.connect(左バー.setValue)
        自身.コード領域.addWidget(左右)
        操作領域配置.addWidget(自身.言語, 0, Qt.AlignmentFlag.AlignRight)
        自身.行対応 = ({}, {})
        自身.統合行対応 = {}
        自身.元の行 = ()
        自身.表示中の項目 = None
        自身.表示コメント = {}
        自身.表示検索 = {}
        自身.差分のみ.toggled.connect(自身.行を描画)
        自身.変更位置 = []
        自身.移動先 = -1
        自身.読み込み中 = False
        自身.巡回開始 = None
        自身.巡回経由 = None
        自身.巡回による選択 = False
        自身.巡回対象 = lambda: None
        自身.巡回選択 = lambda: False
        自身.巡回タイマー = QTimer(自身, singleShot=True)
        自身.巡回タイマー.timeout.connect(自身.巡回を続ける)
        自身.次ボタン.setEnabled(False)
        自身.表示モードボタン.setEnabled(False)
        自身.別窓ボタン.setEnabled(False)
        自身.差分枠固定 = False
        自身.差分枠ホバー = False
        QApplication.instance().installEventFilter(自身)

    def eventFilter(自身, 対象, イベント):
        種類 = イベント.type()
        if 対象 is 自身.次ボタン and 種類 in (QEvent.Type.Enter, QEvent.Type.Leave):
            自身.差分枠ホバー = 種類 == QEvent.Type.Enter
            自身.差分枠を更新()
        elif (自身.差分枠固定 or 自身.差分枠ホバー) and 種類 == QEvent.Type.MouseButtonPress and isinstance(対象, QWidget):
            if 対象.window() in (自身.window(), 自身.別窓):
                自身.差分枠固定 = 自身.差分枠ホバー = False
                自身.差分枠を更新()
        return super().eventFilter(対象, イベント)

    def 差分枠を更新(自身):
        表示 = 自身.差分枠固定 or 自身.差分枠ホバー
        for コード in (自身.コード, *自身.左右コード):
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

    def 表示を切り替える(自身):
        番号 = 1 - 自身.コード領域.currentIndex()
        元 = 自身.表示中のコード()[0]
        行 = 元.verticalScrollBar().value()
        if 自身.コード領域.currentIndex() == 1:
            行 = next((対応[番号] for 番号 in range(行, len(元.統合行))
                      for 対応 in (自身.左右コード[0].統合行, 自身.左右コード[1].統合行)
                      if 対応[番号] is not None), 0)
        自身.コード領域.setCurrentIndex(番号)
        自身.言語.setVisible(番号 == 0)
        アイコン, 名前, 説明 = (
            ("window", "統合表示に切り替える", "変更前と変更後を1つのコード欄に表示します。")
            if 番号 == 1 else ("split-window", "分割表示に切り替える", "変更前と変更後を並べて表示します。")
        )
        自身.表示モードボタン.表示を設定(アイコン, 名前, 説明=説明)
        表示 = 自身.表示中のコード()[0]
        if 番号 == 1:
            元 = 自身.コード.統合行[行] if 行 < len(自身.コード.統合行) else None
            行 = 自身.行対応[0].get(元, 自身.行対応[1].get(元, 0))
        else:
            行 = 自身.統合行対応.get(行, 0)
        表示.verticalScrollBar().setValue(行)

    def 表示中のコード(自身):
        return 自身.左右コード if 自身.コード領域.currentIndex() == 1 else (自身.コード,)

    def 窓を切り替える(自身):
        if 自身.別窓.isVisible():
            自身.別窓.close()
            return
        自身.別窓案内.show()
        自身.別窓配置.addWidget(自身.操作領域)
        自身.別窓.setWindowTitle(f"{自身.名前.text()} — VBA2SRC 差分")
        自身.別窓ボタン.表示を設定("window", "本体ウィンドウに戻す")
        自身.別窓.show()
        自身.操作領域.show()

    def 本体に戻す(自身, *_):
        自身.本体配置.addWidget(自身.操作領域, 1)
        自身.操作領域.show()
        自身.別窓案内.hide()
        自身.別窓ボタン.setEnabled(bool(自身.コード.差分行))
        自身.別窓ボタン.表示を設定(
            "picture-in-picture", "別ウィンドウで表示",
            説明="コードとミニマップを別のウィンドウに移します。閉じると本体に戻ります。",
        )

    def hideEvent(自身, イベント):
        自身.巡回をリセット()
        自身.別窓.close()
        super().hideEvent(イベント)

    def 巡回を設定(自身, 現在, 次を選ぶ):
        自身.巡回対象 = 現在
        自身.巡回選択 = 次を選ぶ

    def 巡回をリセット(自身):
        if 自身.巡回による選択:
            return
        自身.巡回タイマー.stop()
        自身.巡回開始 = 自身.巡回経由 = None
        自身.移動先 = -1
        自身.差分枠固定 = 自身.差分枠ホバー = False
        for コード in (自身.コード, *自身.左右コード):
            コード.差分枠 = None
        自身.差分枠を更新()
        自身.巡回案内.hide()
        自身.次ボタンを更新()

    def 次ボタンを更新(自身):
        自身.次ボタン.setEnabled(
            自身.巡回経由 is None and not 自身.読み込み中 and 自身.巡回対象() is not None
        )

    def 次の差分へ(自身):
        if not 自身.次ボタン.isEnabled():
            return
        自身.巡回案内.hide()
        自身.巡回経由 = set()
        自身.次ボタンを更新()
        if 自身.移動先 >= 0:
            次 = 自身.移動先 + 1
        else:
            先頭 = 自身.表示中のコード()[0].verticalScrollBar().value()
            候補 = 自身.変更位置
            if 自身.コード領域.currentIndex() == 1:
                左, 右 = 自身.行対応
                候補 = [左.get(行, 右.get(行)) for 行 in 候補]
            else:
                候補 = [自身.統合行対応[行] for 行 in 候補]
            次 = bisect_right(候補, 先頭 - 1)
        自身.巡回を続ける(次)

    def 巡回を続ける(自身, 番号=0):
        if 自身.巡回経由 is None:
            return
        現在 = 自身.巡回対象()
        if 現在 is not None:
            if 番号 < len(自身.変更位置):
                自身.巡回位置へ移動(現在, 番号)
                return
            if 現在 not in 自身.巡回経由:
                # 変更行のないファイルは読み込み完了を待ってから次のファイルへ進む。
                自身.巡回経由.add(現在)
                自身.巡回による選択 = True
                try:
                    選択 = 自身.巡回選択()
                finally:
                    自身.巡回による選択 = False
                if 選択:
                    return
                if 自身.変更位置:
                    自身.巡回位置へ移動(現在, 0)
                    return
        自身.巡回を終える()

    def 巡回を終える(自身):
        自身.巡回をリセット()
        自身.巡回案内.show()

    def 巡回位置へ移動(自身, 現在, 番号):
        行 = 自身.変更位置[番号]
        位置 = 現在, 行
        if 位置 == 自身.巡回開始:
            自身.巡回を終える()
            return
        if 自身.巡回開始 is None:
            自身.巡回開始 = 位置
        自身.巡回経由 = None
        自身.次ボタンを更新()
        自身.移動先 = 番号
        終了 = 行 + 1
        while 終了 < len(自身.元の行) and 自身.元の行[終了][0] in 変更の種類:
            終了 += 1
        統合位置 = 自身.統合行対応[行]
        自身.コード.差分枠 = 統合位置, 自身.統合行対応[終了 - 1]
        自身.コード.強調行 = 統合位置
        自身.コード.番号欄.update()
        左, 右 = 自身.行対応
        左右の行 = 左.get(行, 右.get(行))
        左右の終了 = 左.get(終了 - 1, 右.get(終了 - 1))
        for コード in 自身.左右コード:
            コード.差分枠 = 左右の行, 左右の終了
            コード.強調行 = 左右の行
            コード.番号欄.update()
        自身.差分枠固定 = True
        自身.差分枠を更新()
        for コード in 自身.表示中のコード():
            コード.検索位置へ移動(統合位置 if コード.側 == "diff" else 左右の行, 0)

    def 案内を表示(自身, 案内, *, 読み込み中=False):
        自身.名前.setText("差分")
        自身.集計内容 = (案内, None, "")
        自身.集計注意 = ""
        自身.集計を描画()
        自身.言語.対象を設定(None)
        自身.行を表示((), {}, 読み込み中=読み込み中)

    def 表示(自身, 項目, コメント, *, 識別子=None, 言語パス=None):
        行一覧 = list(項目.行を列挙())
        自身.名前.setText(項目.パス.as_posix())
        自身.別窓.setWindowTitle(f"{自身.名前.text()} — VBA2SRC 差分")
        自身.集計を設定(項目, 行一覧, コメント)
        本文 = "\n".join(行[3][:512] for 行 in 行一覧[:100])
        自身.言語.対象を設定(言語パス or 項目.パス, 本文, 識別子=識別子,
                       既定=プレーン if 項目.種類 == "バイナリファイル" else None)
        自身.行を表示(行一覧, コメント, 項目)

    def 行を表示(自身, 行一覧, コメント, 項目=None, *, 読み込み中=False):
        自身.元の行 = 行一覧
        自身.表示中の項目 = 項目
        自身.表示コメント = コメント
        自身.表示検索 = {}
        自身.読み込み中 = 読み込み中
        自身.集計.進行を設定(読み込み中)
        自身.行を描画()
        if not 読み込み中 and 自身.巡回経由 is not None:
            自身.巡回タイマー.start(0)

    def 行を描画(自身, *_):
        行一覧 = 自身.元の行
        整列 = 差分を整列(行一覧, 自身.表示中の項目)
        自身.変更位置 = 変更ブロック(行一覧)
        自身.移動先 = -1
        自身.次ボタンを更新()
        自身.表示モードボタン.setEnabled(bool(整列.全行))
        自身.別窓ボタン.setEnabled(bool(整列.全行) or 自身.別窓.isVisible())
        自身.差分枠固定 = 自身.差分枠ホバー = False
        自身.差分枠を更新()
        絞る = 自身.絞り込み and 自身.差分のみ.isChecked()
        番号一覧 = list(差分のみの行番号(整列.全行)) if 絞る else range(len(整列.全行))
        if 自身.絞り込み:
            統合行 = [整列.統合番号[番号] for 番号 in 番号一覧]
            文字差分 = {行: 整列.文字差分[元] for 行, 元 in enumerate(統合行) if 元 in 整列.文字差分}
            自身.コード.内容を設定([整列.全行[番号] for 番号 in 番号一覧], 文字差分, 統合行,
                            (整列.全行, 番号一覧))
        else:
            自身.コード.内容を設定(行一覧, 整列.文字差分)
        自身.統合行対応 = {元: 行 for 行, 元 in enumerate(自身.コード.統合行) if 元 is not None}
        残す行 = set(番号一覧) if 絞る else 番号一覧
        左右番号 = [番号 for 番号, 組 in enumerate(整列.左右) if any(元 in 残す行 for 元 in 組)]
        対応 = []
        for 列, コード in enumerate(自身.左右コード):
            元の統合 = 整列.元の行(列)
            統合行 = [元の統合[番号] for 番号 in 左右番号]
            対応.append({元: 行 for 行, 元 in enumerate(統合行) if 元 is not None})
            文字差分 = {行: 整列.文字差分[元] for 行, 元 in enumerate(統合行) if 元 in 整列.文字差分}
            全行 = list(整列.側の行(列))
            コード.内容を設定([全行[番号] for 番号 in 左右番号], 文字差分, 統合行, (全行, 左右番号))
        自身.行対応 = tuple(対応)
        自身.コメントを表示(自身.表示コメント)
        自身.検索結果を表示(自身.表示検索)

    def コメントを表示(自身, コメント):
        自身.表示コメント = コメント
        対応 = list(コメント範囲を割り当て(自身.元の行, コメント))
        for コード, 行対応 in zip((自身.コード, *自身.左右コード), (自身.統合行対応, *自身.行対応), strict=True):
            コード.コメントを表示(コメント, (
                (位置, 行対応[行 - 1], 左, 右)
                for 位置, 行, 左, 右 in 対応
                if (コード.側 == "diff" or 位置.side in ("diff", コード.側)) and 行 - 1 in 行対応
            ))

    def 検索結果を表示(自身, 範囲):
        自身.表示検索 = 範囲
        for コード, 行対応 in zip((自身.コード, *自身.左右コード), (自身.統合行対応, *自身.行対応), strict=True):
            コード.検索結果を表示({行対応[行]: 一致 for 行, 一致 in 範囲.items() if 行 in 行対応})

    def 検索位置へ移動(自身, 行, 列):
        if 行 not in 自身.統合行対応 and 自身.差分のみ.isChecked():
            自身.差分のみ.setChecked(False)
        if 自身.コード領域.currentIndex() == 0:
            if 行 in 自身.統合行対応:
                自身.コード.検索位置へ移動(自身.統合行対応[行], 列)
        else:
            for コード, 行対応 in zip(自身.左右コード, 自身.行対応, strict=True):
                if 行 in 行対応:
                    コード.検索位置へ移動(行対応[行], 列)

    def 集計を設定(自身, 項目, 行一覧, コメント):
        状態 = "差分なし" if 項目.状態 == "同一" else 項目.状態
        自身.件数の対象 = "コード" if 項目.種類 == "VBAコード" else "行"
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
        自身.集計内容 = (状態, 件数, 補足)
        自身.集計注意 = ""
        自身.集計を描画()

    def 集計に追記(自身, 注意):
        自身.集計注意 = 注意
        自身.集計を描画()

    def 集計を描画(自身):
        状態, 件数, 補足 = 自身.集計内容
        注意 = "\n" + 自身.集計注意 if 自身.集計注意 else ""
        if 件数:
            追加 = 差分数を着色(件数[0], "+", 自身.ダーク, 追加=True)
            削除 = 差分数を着色(件数[1], "−", 自身.ダーク, 追加=False)
            本文 = f"{escape(状態)}  ・  {追加}  {削除}{escape(補足 + 注意)}".replace("\n", "<br>")
            自身.集計.setTextFormat(Qt.TextFormat.RichText)
            判定 = 自身.件数の対象
            自身.集計.setToolTip(f"{判定}の追加：{件数[0]}件\n{判定}の削除：{件数[1]}件")
        else:
            本文 = 状態 + 補足 + 注意
            自身.集計.setToolTip("")
            自身.集計.setTextFormat(Qt.TextFormat.PlainText)
        自身.集計.setText(本文)

    def 配色を反映(自身, ダーク):
        for コード in (自身.コード, *自身.左右コード):
            コード.配色を反映(ダーク)
        自身.ダーク = ダーク
        自身.集計を描画()
