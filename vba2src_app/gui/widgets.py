"""ファイル選択、表、ページ配置を各画面で共有する。"""

from functools import cache
from html import escape
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, QSignalBlocker, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter, QPainterPath, QPalette, QPen, QTextOption
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .style import コード書体

対応形式 = (
    "Excel (*.xlsx *.xlsm *.xls *.xla *.xlsb *.xltm *.xlam *.xltx);;"
    "Word (*.docx *.docm *.dotx *.dotm *.doc *.dot);;Access (*.accdb *.mdb)"
)
全形式 = "すべてのファイル (*)"


@cache
def コメント印():
    from .icon_button import icon

    return icon("comment", "#bd8400")


def パス入力値(入力):
    return 入力.text().strip().strip('"')


def 比較HTML保存先を選ぶ(親, フォルダ, タイトル="比較をHTMLに保存", 名前=None):
    from ..comparison_html import 比較HTMLファイル名

    選択, _ = QFileDialog.getSaveFileName(親, タイトル, str(フォルダ / (名前 or 比較HTMLファイル名())), "HTML (*.html *.htm)")
    if 選択:
        パス = Path(選択)
        return パス if パス.suffix else パス.with_suffix(".html")


class 実行キー(QObject):
    """入力欄ごとに登録し、改行や候補確定を入力コントロールに任せる。"""

    def __init__(self, 入力, 操作):
        super().__init__(入力)
        self.操作 = 操作
        入力.installEventFilter(self)

    def eventFilter(self, 欄, event):
        if (event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier == Qt.KeyboardModifier.ControlModifier
                and 欄.isEnabled() and 欄.isVisible()):
            event.accept()
            if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                self.操作()
            return True
        return False


def ボタン(名前, 処理, *, 強調=False, 説明=""):
    部品 = QPushButton(名前)
    部品.setAutoDefault(False)
    if 説明:
        部品.setToolTip(説明)
    部品.clicked.connect(処理)
    if 強調:
        部品.setObjectName("accent")
    return 部品


class ツールロゴ(QWidget):
    """テーマのアクセント色に合わせて、書類とコード記号を描く。"""

    def paintEvent(self, イベント):
        if getattr(self, "classic", None):
            from .classic_icons import 描く
            with QPainter(self) as painter:
                描く(painter, self.classic, "logo", QRectF(self.rect()))
            return
        背景 = self.palette().color(QPalette.ColorRole.Accent)
        前景 = Qt.GlobalColor.white if 背景.lightness() < 160 else Qt.GlobalColor.black
        with QPainter(self) as 筆:
            筆.setRenderHint(QPainter.RenderHint.Antialiasing)
            筆.scale(self.width() / 32, self.height() / 32)
            筆.setPen(Qt.PenStyle.NoPen)
            筆.setBrush(背景)
            筆.drawRoundedRect(QRectF(0, 0, 32, 32), 6, 6)
            書類 = QPainterPath()
            書類.moveTo(11, 5.5)
            書類.lineTo(17.5, 5.5)
            書類.lineTo(17.5, 10.5)
            書類.quadTo(17.5, 12.5, 19.5, 12.5)
            書類.lineTo(24, 12.5)
            書類.lineTo(24, 23.5)
            書類.quadTo(24, 26.5, 21, 26.5)
            書類.lineTo(11, 26.5)
            書類.quadTo(8, 26.5, 8, 23.5)
            書類.lineTo(8, 8.5)
            書類.quadTo(8, 5.5, 11, 5.5)
            書類.moveTo(19, 5.5)
            書類.lineTo(24, 11)
            書類.lineTo(19, 11)
            書類.closeSubpath()
            筆.fillPath(書類, 前景)
            筆.setPen(QPen(背景, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            記号 = QPainterPath()
            for 向き in (-1, 1):
                記号.moveTo(16 + 2 * 向き, 16.5)
                記号.lineTo(16 + 4.25 * 向き, 18.75)
                記号.lineTo(16 + 2 * 向き, 21)
            筆.setBrush(Qt.BrushStyle.NoBrush)
            筆.drawPath(記号)


class ページ見出し(QLabel):
    def __init__(self, 名前, アイコン):
        super().__init__(名前)
        self.アイコン = アイコン
        self.setObjectName("heading")
        self.余白を更新()

    def 余白を更新(self):
        self.辺 = self.fontMetrics().ascent()
        self.setContentsMargins(self.辺 + 9, 0, 0, 0)

    def changeEvent(self, イベント):
        super().changeEvent(イベント)
        if イベント.type() == QEvent.Type.FontChange:
            self.余白を更新()

    def paintEvent(self, イベント):
        from .icon_button import draw_icon

        super().paintEvent(イベント)
        枠 = QRectF(0, (self.height() - self.辺) / 2, self.辺, self.辺)
        with QPainter(self) as 筆:
            draw_icon(筆, self.アイコン, self.palette().color(QPalette.ColorRole.Accent), 枠)


def ラベル(本文, 種類=""):
    部品 = QLabel(本文)
    部品.setTextFormat(Qt.TextFormat.PlainText)
    部品.setObjectName(種類)
    return 部品


def パネル(*, 余白=12, 種類=""):
    部品 = QFrame() if 種類 else QWidget()
    部品.setObjectName(種類)
    配置 = QVBoxLayout(部品)
    配置.setContentsMargins(余白, 余白, 余白, 余白)
    配置.setSpacing(9)
    return 部品, 配置


def 横並び(配置, *部品):
    行 = QHBoxLayout()
    for 項目 in 部品:
        if 項目 is None:
            行.addStretch()
        else:
            行.addWidget(項目, 1 if isinstance(項目, QLineEdit) else 0)
    配置.addLayout(行)
    return 行


def スクロール欄(部品):
    欄 = QScrollArea()
    欄.setFrameShape(QFrame.Shape.NoFrame)
    欄.setWidgetResizable(True)
    欄.setWidget(部品)
    return 欄


def パス欄(配置, 名前, 初期値="", *, ファイル=False, 選択形式=全形式, 見出し=True, フォルダドロップ=False, 出力先=False):
    if 出力先:
        入力 = 出力先入力(初期値)
    else:
        入力 = フォルダ入力(初期値) if フォルダドロップ else QLineEdit(初期値)
        入力.setClearButtonEnabled(True)
    入力.setAccessibleName(名前)
    if 見出し:
        配置.addWidget(ラベル(名前, "section"))

    def 参照():
        現在値 = パス入力値(入力)
        if ファイル:
            選択, _ = QFileDialog.getOpenFileName(入力, 名前, 現在値, 選択形式)
        else:
            選択 = QFileDialog.getExistingDirectory(入力, 名前, 現在値)
        if 選択:
            入力.setText(選択)

    横並び(配置, 入力, ボタン("参照…", 参照))
    return 入力


def 読み込み欄(配置, 名前, 読み込む, *, 初期値="", title="保存した結果を読み込む", heading="section"):
    カード, 内容 = パネル(余白=16, 種類="card")
    配置.addWidget(カード)
    内容.setContentsMargins(22, 20, 22, 20)
    内容.setSpacing(14)
    入力 = 結果入力("")
    入力.setAccessibleName(名前)
    入力.setPlaceholderText(名前 + "を入力またはドロップ")

    def browse(html):
        if html:
            path, _ = QFileDialog.getOpenFileName(カード, "HTMLを選択", 初期値, "HTML (*.html *.htm)")
        else:
            path = QFileDialog.getExistingDirectory(カード, "結果フォルダを選択", 初期値)
        if path:
            入力.setText(path)

    def 操作():
        読み込む(パス入力値(入力))

    横並び(内容, ラベル(title, heading), None, ボタン("フォルダを追加…", lambda: browse(False)),
        ボタン("HTMLを追加…", lambda: browse(True)))
    内容.addWidget(入力)
    横並び(内容, None, ボタン("読み込む", 操作, 強調=True))
    実行キー(入力, 操作)
    return 入力


class ヘルプ本文(QWidget):
    """説明の原文は読み上げに残し、段落と小見出しを整えて表示する。"""

    def __init__(self, 説明):
        super().__init__()
        self.原文 = 説明
        配置 = QVBoxLayout(self)
        配置.setContentsMargins(0, 0, 0, 0)
        配置.setSpacing(9)
        for 段落 in 説明.split("\n\n"):
            行 = escape(段落).splitlines()
            if not 行:
                continue
            if 行[0].startswith("● ") or 行[0] == "注意":
                行[0] = f"<b>{行[0]}</b>"
            本文 = QLabel()
            本文.setTextFormat(Qt.RichText)
            本文.setWordWrap(True)
            本文.setText('<p style="margin:0; line-height:135%">' + "<br>".join(行) + "</p>")
            配置.addWidget(本文)

    def text(self):
        return self.原文


class ヘルプボタン(QToolButton):
    def __init__(self, 項目, 説明):
        super().__init__()
        from .icon_button import icon

        self.setIcon(icon("circle-question", "#818894"))
        self.setObjectName("helpIcon")
        self.setFixedSize(20, 20)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(f"{項目}のヘルプ")
        self.setAccessibleDescription(説明)

        self.吹き出し = QFrame(
            self, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput,
        )
        self.吹き出し.setObjectName("helpBubble")
        self.吹き出し.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        配置 = QVBoxLayout(self.吹き出し)
        配置.setContentsMargins(12, 9, 12, 9)
        配置.setSpacing(6)
        self.見出し = ラベル(項目, "section")
        self.見出し.setWordWrap(True)
        配置.addWidget(self.見出し)
        self.説明 = ヘルプ本文(説明)
        配置.addWidget(self.説明)

    def enterEvent(self, イベント):
        super().enterEvent(イベント)
        画面 = self.screen().availableGeometry()
        起点 = self.mapToGlobal(QPoint(0, 0))
        self.説明.ensurePolished()
        文字幅 = self.説明.fontMetrics().horizontalAdvance
        self.見出し.ensurePolished()
        自然幅 = max(文字幅(行) for 行 in self.説明.text().split("\n"))
        題幅 = self.見出し.fontMetrics().horizontalAdvance(self.見出し.text())
        本文幅 = min(max(自然幅, 題幅, 140) + 6, 文字幅("あ") * 26, 画面.width() - 32)
        幅 = 本文幅 + 28
        高さ = self.見出し.heightForWidth(本文幅) + self.説明.heightForWidth(本文幅) + 30
        X = min(max(起点.x(), 画面.left()), 画面.right() + 1 - 幅)
        Y = 起点.y() + self.height() + 6
        if Y + 高さ > 画面.bottom() + 1:
            Y = max(画面.top(), 起点.y() - 高さ - 6)
        self.吹き出し.setGeometry(X, Y, 幅, 高さ)
        self.吹き出し.show()

    def leaveEvent(self, イベント):
        self.吹き出し.hide()
        super().leaveEvent(イベント)

    def hideEvent(self, イベント):
        self.吹き出し.hide()
        super().hideEvent(イベント)


def 出力オプションを配置(配置, まとめ, ログ):
    まとめヘルプ = ヘルプボタン(
        まとめ.text(), "出力先の「VBAまとめ」に、取得したコードを種類ごとにまとめます。\n\n"
        "・標準モジュール.txt\n・クラスモジュール.txt\n・ドキュメントモジュール.txt\n・フォーム.txt\n\n"
        "取得できた種類のファイルが作成されます。",
    )
    ログヘルプ = ヘルプボタン(ログ.text(), "抽出結果の「ログ」に「実行ログ.txt」を保存します。")
    横並び(配置, まとめ, まとめヘルプ, ログ, ログヘルプ, None).setSpacing(5)


def パスを開く(パス):
    return bool(パス) and QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(パス).absolute())))


def 表(見出し):
    from .result_table import ResultTable, ResultWidget

    欄 = ResultWidget(0, len(見出し))
    欄.setHorizontalHeaderLabels(見出し)
    欄.verticalHeader().hide()
    欄.verticalHeader().setDefaultSectionSize(27)
    欄.setAlternatingRowColors(True)
    欄.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    ResultTable(欄)
    return 欄


def 表を更新(欄, 行一覧):
    行一覧 = list(行一覧)
    欄.setUpdatesEnabled(False)
    try:
        with QSignalBlocker(欄):
            欄.grid.reset()
        欄.clearContents()
        欄.clearSelection()
        欄.setCurrentCell(-1, -1)
        欄.setRowCount(len(行一覧))
        for 番号, 行 in enumerate(行一覧):
            for 列, 値 in enumerate(行):
                本文 = "" if 値 is None else str(値)
                項目 = QTableWidgetItem(本文)
                項目.setToolTip(本文)
                欄.setItem(番号, 列, 項目)
    finally:
        欄.setUpdatesEnabled(True)


def 読み取り欄(設定=None):
    from .code_navigation import コード欄

    欄 = コード欄() if 設定 is not None else QPlainTextEdit()
    欄.setReadOnly(True)
    if 設定 is not None:
        欄.setProperty("code", True)
        欄.setFont(コード書体(設定))
        欄.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    return 欄


def ローカルパス(イベント):
    """ファイルマネージャーから渡されたローカルファイルだけを受け取る。"""
    return [URL.toLocalFile() for URL in イベント.mimeData().urls() if URL.isLocalFile()]


class FolderDrop:
    @staticmethod
    def ドロップ先(イベント, html=False):
        data = イベント.mimeData()
        urls = data.urls()
        if urls:
            value = urls[0].toLocalFile() if len(urls) == 1 and urls[0].isLocalFile() else ""
        else:
            value = data.text().strip().strip('"')
            if value.lower().startswith("file:"):
                value = QUrl(value).toLocalFile()
        if value and Path(value).is_absolute() and (Path(value).is_dir() or (
            html and Path(value).suffix.lower() in (".html", ".htm") and Path(value).is_file()
        )):
            return str(Path(value))
        return None

    def dragEnterEvent(self, イベント):
        if not イベント.mimeData().hasUrls() and not self.ドロップ先(イベント):
            super().dragEnterEvent(イベント)
        elif self.ドロップ先(イベント):
            イベント.setDropAction(Qt.DropAction.CopyAction)
            イベント.accept()
        else:
            イベント.ignore()

    def dragMoveEvent(self, イベント):
        if self.ドロップ先(イベント):
            イベント.setDropAction(Qt.DropAction.CopyAction)
            イベント.accept()
        else:
            super().dragMoveEvent(イベント)

    def dropEvent(self, イベント):
        if not イベント.mimeData().hasUrls() and not self.ドロップ先(イベント):
            super().dropEvent(イベント)
        elif パス := self.ドロップ先(イベント):
            self.setText(パス)
            イベント.setDropAction(Qt.DropAction.CopyAction)
            イベント.accept()
        else:
            イベント.ignore()


class フォルダ入力(FolderDrop, QLineEdit):
    pass


class 出力先入力(FolderDrop, QPlainTextEdit):
    """長いフォルダパスを3行で折り返し、入力値は1件に保つ。"""

    lines = 3

    def __init__(self, value):
        super().__init__()
        self.setTabChangesFocus(True)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setText(value)
        self.adjust_height()

    def adjust_height(self):
        self.setFixedHeight(self.lines * self.fontMetrics().lineSpacing() + 2 * self.frameWidth() + 10)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.adjust_height()

    def text(self):
        return self.toPlainText()

    def setText(self, value):
        self.setPlainText("".join(value.splitlines()))

    def insertFromMimeData(self, data):
        if data.hasUrls() and len(data.urls()) == 1 and data.urls()[0].isLocalFile():
            self.setText(data.urls()[0].toLocalFile())
        elif data.hasText():
            self.insertPlainText("".join(data.text().strip().splitlines()))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            event.ignore()
            return
        super().keyPressEvent(event)


class 結果入力(出力先入力):
    lines = 2

    @staticmethod
    def ドロップ先(event):
        return FolderDrop.ドロップ先(event, html=True)


class ドロップ枠(QFrame):
    ドロップ = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("drop")
        self.setAcceptDrops(True)

    def dragEnterEvent(self, イベント):
        if ローカルパス(イベント):
            イベント.acceptProposedAction()

    def dropEvent(self, イベント):
        self.ドロップ.emit(ローカルパス(イベント))
        イベント.acceptProposedAction()


class パス一覧入力(QPlainTextEdit):
    ドロップ = Signal(list)

    def insertFromMimeData(self, データ):
        if データ.hasUrls():
            パス一覧 = [URL.toLocalFile() for URL in データ.urls() if URL.isLocalFile()]
            if パス一覧:
                self.ドロップ.emit(パス一覧)
                return
        super().insertFromMimeData(データ)

    def 追加(self, 一覧):
        # 手入力した最後の行に追加分が連結しないよう、改行を補う。
        本文 = self.toPlainText()
        self.moveCursor(self.textCursor().MoveOperation.End)
        self.insertPlainText(("\n" if 本文 and not 本文.endswith("\n") else "") + "\n".join(一覧) + "\n")
        self.setFocus()
