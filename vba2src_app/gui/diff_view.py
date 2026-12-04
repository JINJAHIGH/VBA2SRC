"""コードとの差分行番号を揃え、コメントとミニマップを表示する。"""

from collections import defaultdict
from html import escape

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QColor, QKeySequence, QPainter, QShortcut, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMenu,
    QPlainTextEdit,
    QStyle,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..comparison_store import コメント範囲を割り当て
from .code_navigation import コード先頭ボタン
from .line_comment import コメントプレビュー
from .minimap import ミニマップ
from .style import コード書体, 差分数を着色
from .widgets import コメント印, ラベル


def UTF16長(文字列):
    # QtのカーソルはUTF-16単位。保存済みのコメント列はPythonの文字数で管理する。
    return len(文字列.encode("utf-16-le", errors="surrogatepass")) // 2


class 行番号欄(QWidget):
    def __init__(自身, コード):
        super().__init__(コード)
        自身.コード = コード
        自身.setMouseTracking(True)
        自身.setAccessibleName("変更前と変更後の行番号")

    def paintEvent(自身, イベント):
        コード = 自身.コード
        筆 = QPainter(自身)
        筆.fillRect(自身.rect(), コード.palette().alternateBase())
        筆.setFont(コード.font())
        for 行, 上, 高さ in コード.表示行():
            種類, 旧, 新, _ = コード.差分行[行]
            if 種類 in コード.色:
                筆.fillRect(0, 上, 自身.width(), 高さ, コード.色[種類])
            筆.setPen(コード.palette().text().color())
            幅 = コード.番号幅
            右寄せ = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
            筆.drawText(QRect(0, 上, 幅 - 6, 高さ), 右寄せ, str(旧))
            筆.drawText(QRect(幅, 上, 幅 - 6, 高さ), 右寄せ, str(新))
            記号 = {"追加": "+", "削除": "−"}.get(種類, "")
            筆.drawText(QRect(幅 * 2, 上, 16, 高さ), Qt.AlignmentFlag.AlignCenter, 記号)
            if コード.行のコメント.get(行) and not コード.印を隠す:
                筆.setPen(QColor("#8c6000"))
                筆.setBrush(QColor("#ffdc36"))
                筆.drawEllipse(幅 * 2 + 22, 上 + (高さ - 8) // 2, 8, 8)

    def 位置(自身, イベント):
        y = イベント.position().y()
        return next((行 for 行, 上, 高さ in 自身.コード.表示行() if 上 <= y < 上 + 高さ), None)

    def 印の位置(自身, x):
        return x >= 自身.コード.番号幅 * 2 + 16 and not 自身.コード.印を隠す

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
        elif コード.コメントを開く and 左クリック and x < コード.番号幅 * 2:
            _, 旧, 新, 本文 = コード.差分行[行]
            番号 = 旧 if x < コード.番号幅 else 新
            if 番号:
                コード.コメントを開く("diff", 行 + 1, 0, 行 + 1, len(本文))


class 差分コード(QPlainTextEdit):
    def __init__(自身, 設定, コメントを開く):
        super().__init__()
        自身.setObjectName("diffCode")
        自身.setReadOnly(True)
        自身.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        自身.setProperty("code", True)
        自身.setFont(コード書体(設定))
        自身.setAccessibleName("差分コード")
        自身.コメントを開く = コメントを開く
        自身.差分行 = ()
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
        自身.ミニマップ = ミニマップ()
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
        自身.表示位置を更新()

    def 番号欄を配置(自身):
        自身.番号幅 = max(28, 自身.fontMetrics().horizontalAdvance("0" * 自身.桁数) + 10)
        幅 = 自身.番号幅 * 2 + 36
        自身.setViewportMargins(幅, 0, 0, 0)
        枠 = 自身.viewport().geometry()
        自身.番号欄.setGeometry(枠.x() - 幅, 枠.y(), 幅, 枠.height())

    def resizeEvent(自身, イベント):
        super().resizeEvent(イベント)
        if hasattr(自身, "番号欄"):
            自身.番号欄を配置()
            自身.表示位置を更新()

    def changeEvent(自身, イベント):
        super().changeEvent(イベント)
        if イベント.type() == QEvent.Type.FontChange and hasattr(自身, "番号欄"):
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

    def 内容を設定(自身, 行一覧):
        自身.プレビューを片付ける()
        自身.コメント, 自身.範囲, 自身.行のコメント = {}, {}, {}
        自身.ホバー位置 = None
        自身.一時表示 = None
        自身.検索範囲 = {}
        自身.差分行 = 行一覧
        最大番号 = max((番号 or 0 for 行 in 行一覧 for 番号 in 行[1:3]), default=0)
        自身.桁数 = len(str(最大番号))
        # QtはUnicodeの行区切りを改行扱いする。1差分行を必ず1ブロックに保つ。
        本文 = "\n".join(行[3].translate({0x0D: 32, 0x2028: 32, 0x2029: 32}) for 行 in 行一覧)
        自身.setPlainText(本文)
        自身.番号欄を配置()
        自身.ミニマップ.行を設定(行一覧)
        最初 = next((行 for 行, 内容 in enumerate(行一覧) if 内容[0] != "同一"), 0)
        自身.verticalScrollBar().setValue(max(0, 最初 - 2))
        自身.表示位置を更新()

    def コメントを表示(自身, コメント):
        自身.プレビューを片付ける()
        自身.固定.difference_update(set(自身.コメント) - set(コメント))
        自身.コメント = コメント
        自身.ホバー位置 = 自身.一時表示 = None
        自身.範囲 = defaultdict(list)
        自身.行のコメント = defaultdict(list)
        for 位置, 行, 開始, 終了 in コメント範囲を割り当て(自身.差分行, コメント):
            本文 = 自身.差分行[行 - 1][3]
            if 位置 not in 自身.範囲:
                自身.行のコメント[行 - 1].append(位置)
            自身.範囲[位置].append((行 - 1, UTF16長(本文[:開始]), UTF16長(本文[:終了])))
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

    def 選択範囲(自身, 側="diff"):
        選択 = 自身.textCursor()
        if not 自身.差分行 or not 選択.hasSelection():
            return None
        始点, 終点 = 選択.selectionStart(), 選択.selectionEnd()
        最初 = 自身.document().findBlock(始点)
        最後 = 自身.document().findBlock(終点)
        if 側 == "diff":
            開始行, 終了行 = 最初.blockNumber() + 1, 最後.blockNumber() + 1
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
                範囲 = "diff", 行 + 1, 0, 行 + 1, len(自身.差分行[行][3])
        if 範囲 and 自身.コメントを開く:
            メニュー.addAction(コメント印(), "コメントを追加", lambda: 自身.コメントを開く(*範囲))
        メニュー.exec(イベント.globalPos())
        メニュー.deleteLater()

    def 選択範囲を開く(自身):
        範囲 = 自身.選択範囲()
        if 範囲 and 自身.コメントを開く:
            自身.コメントを開く(*範囲)


class 差分ビュー(QWidget):
    def __init__(自身, 設定, コメントを開く, *, 数を着色=False, ミニマップ分割=None):
        super().__init__()
        配置 = QVBoxLayout(自身)
        配置.setContentsMargins(0, 0, 0, 0)
        自身.名前 = ラベル("差分", "section")
        自身.名前.setWordWrap(True)
        配置.addWidget(自身.名前)
        自身.集計 = ラベル("", "muted")
        自身.数を着色 = 数を着色
        自身.ダーク = 設定.外観 == "dark"
        自身.集計内容 = ("", None, "")
        自身.集計注意 = ""
        配置.addWidget(自身.集計)
        自身.コード = 差分コード(設定, コメントを開く)
        自身.先頭ボタン = コード先頭ボタン(自身.コード)
        if ミニマップ分割 is None:
            行 = QHBoxLayout()
            行.setSpacing(4)
            配置.addLayout(行, 1)
            行.addWidget(自身.コード, 1)
            行.addWidget(自身.コード.ミニマップ)
        else:
            自身.コード.ミニマップ.setMinimumWidth(40)
            自身.コード.ミニマップ.setMaximumWidth(250)
            ミニマップ分割.addWidget(自身.コード)
            ミニマップ分割.addWidget(自身.コード.ミニマップ)
            ミニマップ分割.setSizes([500, 98])
            ミニマップ分割.setStretchFactor(0, 1)
            配置.addWidget(ミニマップ分割, 1)

    def 案内を表示(自身, 案内):
        自身.名前.setText("差分")
        自身.集計内容 = (案内, None, "")
        自身.集計注意 = ""
        自身.集計を描画()
        自身.コード.内容を設定(())

    def 表示(自身, 項目, コメント):
        行一覧 = list(項目.行を列挙())
        自身.名前.setText(項目.パス.as_posix())
        自身.集計を設定(項目, 行一覧, コメント)
        自身.コード.内容を設定(行一覧)
        自身.コード.コメントを表示(コメント)

    def 集計を設定(自身, 項目, 行一覧, コメント):
        状態 = "差分なし" if 項目.状態 == "同一" else 項目.状態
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
        if 自身.数を着色 and 件数:
            追加 = 差分数を着色(件数[0], "+", 自身.ダーク, 追加=True)
            削除 = 差分数を着色(件数[1], "−", 自身.ダーク, 追加=False)
            本文 = f"{escape(状態)}  ・  {追加}  {削除}{escape(補足 + 注意)}".replace("\n", "<br>")
            自身.集計.setTextFormat(Qt.TextFormat.RichText)
        else:
            個数 = f"  ・  +{件数[0]}  −{件数[1]}" if 件数 else ""
            本文 = 状態 + 個数 + 補足 + 注意
            自身.集計.setTextFormat(Qt.TextFormat.PlainText)
        自身.集計.setText(本文)

    def 配色を反映(自身, ダーク):
        自身.コード.配色を反映(ダーク)
        自身.ダーク = ダーク
        自身.集計を描画()
