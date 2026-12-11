"""Git画面で使う同期表示とファイル状態のアイコン。"""

from functools import cache
from html import escape

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QRectF,
    QSignalBlocker,
    QSize,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QSplitter,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QWidget,
)

from .animated_widgets import チェックボックス
from .motion import 動きを開始
from .widgets import パネル, ラベル


class コミットショートカット(QObject):
    def __init__(自身, 画面, ボタン, 有効):
        super().__init__(画面)
        自身.画面, 自身.ボタン, 自身.有効 = 画面, ボタン, 有効
        画面.installEventFilter(自身)

    def eventFilter(自身, 部品, イベント):
        種類 = イベント.type()
        if 部品 is 自身.画面:
            if 種類 == QEvent.Type.Show:
                QApplication.instance().installEventFilter(自身)
            elif 種類 == QEvent.Type.Hide:
                QApplication.instance().removeEventFilter(自身)
        if not (種類 in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and イベント.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and (イベント.modifiers() & ~Qt.KeyboardModifier.KeypadModifier) == Qt.KeyboardModifier.ControlModifier
                and 自身.ボタン.isVisible() and 自身.ボタン.isEnabled() and 自身.有効()
                and isinstance(部品, QWidget) and 部品.window() is 自身.画面.window()
                and (部品 is 自身.画面 or 自身.画面.isAncestorOf(部品))):
            return False
        # 説明欄などのキー処理より先に受け取り、長押しでの連続実行を防ぐ。
        イベント.accept()
        if 種類 == QEvent.Type.KeyPress and not イベント.isAutoRepeat():
            自身.ボタン.click()
        return True


class 右側のアイコン(QStyledItemDelegate):
    def initStyleOption(自身, オプション, 位置):
        super().initStyleOption(オプション, 位置)
        オプション.decorationPosition = QStyleOptionViewItem.Position.Right


class 差分ファイル一覧(QListWidget):
    def __init__(自身):
        super().__init__()
        自身.setItemDelegate(右側のアイコン(自身))
        自身.setIconSize(QSize(16, 16))
        自身.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        自身.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        自身.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)


class Git分割(QSplitter):
    def __init__(自身, 方向=Qt.Orientation.Horizontal):
        super().__init__(方向)
        自身.setObjectName("gitPaneSplitter")
        自身.setHandleWidth(8)
        自身.setChildrenCollapsible(False)

    def 取っ手を設定(自身, 案内):
        自身.handle(1).setToolTip(案内)


class Office内ファイル欄(Git分割):
    def __init__(自身, ファイル一覧, 選ぶ):
        super().__init__()
        自身.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        ファイル一覧.setMinimumWidth(72)
        自身.addWidget(ファイル一覧)
        自身.欄, 内容 = パネル(余白=0)
        自身.欄.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        内容.setSpacing(3)
        自身.見出し = ラベル("Office内ファイル", "muted")
        内容.addWidget(自身.見出し)
        自身.差分のみ = チェックボックス("差分のみ表示")
        自身.差分のみ.toggled.connect(自身.表示行を更新)
        内容.addWidget(自身.差分のみ)
        自身.一覧 = 差分ファイル一覧()
        自身.一覧.setAccessibleName("Office内ファイル")
        自身.一覧.currentItemChanged.connect(選ぶ)
        内容.addWidget(自身.一覧, 1)
        自身.addWidget(自身.欄)
        自身.setStretchFactor(0, 1)
        自身.setStretchFactor(1, 1)
        自身.取っ手を設定("左右にドラッグしてファイル一覧の幅を調整")
        自身.最大幅 = 自身.欄.maximumWidth()
        自身.欄.setMaximumWidth(0)
        自身.欄.hide()
        自身.展開 = False
        自身.比率 = 0.55
        自身.splitterMoved.connect(自身.幅を記録)
        自身.動き = QVariantAnimation(自身)
        自身.動き.setDuration(175)
        自身.動き.setEasingCurve(QEasingCurve.Type.InOutCubic)
        自身.動き.valueChanged.connect(自身.途中の幅を表示)
        自身.動き.finished.connect(自身.表示を確定)

    def 一覧を表示(自身, 項目一覧, 形式=""):
        if 項目一覧:
            見出し = f"{形式 or 'Office'}内ファイル"
            自身.見出し.setText(見出し)
            自身.一覧.setAccessibleName(見出し)
        with QSignalBlocker(自身.一覧):
            自身.一覧.clear()
            for 内容, 種別, アイコン in 項目一覧:
                名前 = 内容.パス.as_posix()
                表示名 = f"Excelシート / {内容.パス.name}" if 内容.種類 == "Excelシート" else 内容.パス.name
                行 = QListWidgetItem(アイコン, 表示名)
                行.setData(Qt.ItemDataRole.UserRole, 内容)
                行.setData(Qt.ItemDataRole.AccessibleTextRole, f"{名前}、{種別}")
                行.setToolTip(f"{名前}\n{種別}")
                自身.一覧.addItem(行)
            自身.表示行を更新()
        自身.展開を切り替える(bool(項目一覧))
        return 自身.一覧.currentItem()

    def 表示行を更新(自身):
        先頭, 最初の差分 = None, None
        for 番号 in range(自身.一覧.count()):
            行 = 自身.一覧.item(番号)
            同一 = 行.data(Qt.ItemDataRole.UserRole).状態 == "同一"
            隠す = 同一 and 自身.差分のみ.isChecked()
            行.setHidden(隠す)
            if not 隠す and 先頭 is None:
                先頭 = 行
            if not 同一 and 最初の差分 is None:
                最初の差分 = 行
        選択 = 自身.一覧.currentItem()
        if 選択 is None or 選択.isHidden():
            自身.一覧.setCurrentRow(自身.一覧.row(最初の差分 or 先頭))

    def 表示行(自身):
        return [行 for 番号 in range(自身.一覧.count()) if not (行 := 自身.一覧.item(番号)).isHidden()]

    def 展開を切り替える(自身, 開く):
        if 自身.展開 == 開く:
            return
        開始幅 = 自身.sizes()[1]
        自身.展開 = 開く
        自身.動き.stop()
        自身.欄.setEnabled(開く)
        自身.欄.setMinimumWidth(0)
        自身.欄.show()
        自身.handle(1).setEnabled(False)
        自身.動き.setStartValue(開始幅)
        自身.動き.setEndValue(round(自身.列の領域() * 自身.比率) if 開く else 0)
        動きを開始(自身.動き)

    def 列の領域(自身):
        return max(0, 自身.width() - 自身.handleWidth())

    def 途中の幅を表示(自身, 幅):
        自身.欄.setMaximumWidth(幅)
        自身.setSizes([max(0, 自身.列の領域() - 幅), 幅])

    def 表示を確定(自身):
        自身.欄.setVisible(自身.展開)
        if 自身.展開:
            自身.欄.setMaximumWidth(自身.最大幅)
            自身.欄.setMinimumWidth(90)
            右 = round(自身.列の領域() * 自身.比率)
            自身.setSizes([自身.列の領域() - 右, 右])
        自身.handle(1).setEnabled(自身.展開)

    def 幅を記録(自身, *_):
        左, 右 = 自身.sizes()
        if 自身.展開 and 左 + 右:
            自身.比率 = 右 / (左 + 右)


class 履歴の文面(QLabel):
    選択 = Signal()
    詳細 = Signal()

    def mousePressEvent(自身, イベント):
        if イベント.button() == Qt.MouseButton.LeftButton:
            自身.選択.emit()
        super().mousePressEvent(イベント)

    def mouseDoubleClickEvent(自身, イベント):
        if イベント.button() == Qt.MouseButton.LeftButton:
            自身.詳細.emit()
            イベント.accept()
        else:
            super().mouseDoubleClickEvent(イベント)


class 履歴一覧(QListWidget):
    def __init__(自身):
        super().__init__()
        自身.setObjectName("gitCommitHistory")
        自身.setSpacing(3)

    def 項目を追加(自身, 項目):
        本文 = 項目.text()
        件名, 詳細, 日時 = 本文.split("\n", 2)
        詳細 = escape(詳細).replace("  ·  ", "&nbsp; · &nbsp;")
        文面 = 履歴の文面(f"{escape(件名)}<br><small>{詳細}<br>{escape(日時)}</small>")
        文面.setTextFormat(Qt.TextFormat.RichText)
        文面.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        文面.setContentsMargins(8, 6, 8, 6)
        文面.setToolTip(項目.toolTip())
        文面.選択.connect(lambda: 自身.setCurrentItem(項目))
        文面.詳細.connect(lambda: 自身.itemDoubleClicked.emit(項目))
        項目.setSizeHint(文面.sizeHint())
        項目.setText("")
        項目.setData(Qt.ItemDataRole.AccessibleTextRole, 本文)
        自身.addItem(項目)
        自身.setItemWidget(項目, 文面)


class Gitドロップ(QObject):
    def __init__(自身, ウィンドウ, 画面, 一覧, 表示, 受信, 使用可能):
        super().__init__(画面)
        自身.画面, 自身.一覧, 自身.表示 = 画面, 一覧, 表示
        自身.受信, 自身.使用可能 = 受信, 使用可能
        for 部品 in (ウィンドウ, 画面):
            部品.setAcceptDrops(True)
            部品.installEventFilter(自身)

    def eventFilter(自身, 部品, イベント):
        種類 = イベント.type()
        if 種類 in (QEvent.Type.DragLeave, QEvent.Type.Hide):
            自身.表示.hide()
        if 種類 not in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            return False
        URL一覧 = イベント.mimeData().urls()
        if not (自身.画面.isVisible() and 自身.使用可能() and URL一覧
                and all(URL.isLocalFile() for URL in URL一覧)):
            自身.表示.hide()
            return False
        if 種類 != QEvent.Type.Drop:
            自身.表示.show()
            自身.表示.raise_()
        else:
            自身.表示.hide()
            位置 = 自身.一覧.mapFromGlobal(部品.mapToGlobal(イベント.position().toPoint()))
            if not 自身.一覧.rect().contains(位置):
                イベント.ignore()
                return True
        イベント.setDropAction(Qt.DropAction.CopyAction)
        イベント.accept()
        if 種類 == QEvent.Type.Drop:
            自身.受信([URL.toLocalFile() for URL in URL一覧])
        return True


class ファイルのチェック(チェックボックス):
    def nextCheckState(自身):
        自身.setCheckState(
            Qt.CheckState.Unchecked if 自身.checkState() == Qt.CheckState.Checked else Qt.CheckState.Checked
        )


class ファイル名の描画(QStyledItemDelegate):
    def initStyleOption(自身, オプション, 位置):
        super().initStyleOption(オプション, 位置)
        # チェック状態は一覧のモデルで保持し、見た目は隣のチェックボックスが描画する。
        オプション.features &= ~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator


class 変更ファイル一覧(QTreeWidget):
    チェック列 = 2

    def __init__(自身):
        super().__init__()
        自身.setColumnCount(3)
        自身.setItemDelegateForColumn(0, ファイル名の描画(自身))
        見出し = 自身.header()
        見出し.setStretchLastSection(False)
        見出し.moveSection(自身.チェック列, 0)
        見出し.setSectionResizeMode(自身.チェック列, QHeaderView.ResizeMode.ResizeToContents)
        自身.itemChanged.connect(自身.チェックを反映)

    def チェックを取り付ける(自身, 項目):
        チェック = ファイルのチェック()
        チェック.setAccessibleName(f"{項目.text(0)}をコミット対象に含める")
        チェック.setToolTip(自身.toolTip())
        チェック.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        チェック.setContentsMargins(4, 0, 0, 0)
        チェック.setCheckState(項目.checkState(0))
        チェック.checkStateChanged.connect(lambda 状態: 項目.setCheckState(0, 状態))
        サイズ = チェック.sizeHint()
        項目.setSizeHint(自身.チェック列, QSize(サイズ.width() + 4, サイズ.height()))
        自身.setItemWidget(項目, 自身.チェック列, チェック)

    def チェックを反映(自身, 項目, 列):
        if 列 == 0 and (チェック := 自身.itemWidget(項目, 自身.チェック列)):
            with QSignalBlocker(チェック):
                チェック.setCheckState(項目.checkState(0))

    def keyPressEvent(自身, イベント):
        if イベント.key() == Qt.Key.Key_Space and (項目 := 自身.currentItem()):
            チェック = 自身.itemWidget(項目, 自身.チェック列)
            if チェック and チェック.isEnabled():
                チェック.click()
                イベント.accept()
                return
        super().keyPressEvent(イベント)


def 同期先(状態):
    if not 状態:
        return ""
    return リモートを選ぶ(状態.リモート一覧, 状態.追跡リモート)


def リモートを選ぶ(リモート一覧, 追跡リモート):
    if 追跡リモート in リモート一覧:
        return 追跡リモート
    if "origin" in リモート一覧:
        return "origin"
    return next(iter(リモート一覧), "")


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
def 絞り込みアイコン(ダーク):
    アイコン = QIcon()
    形 = QPainterPath()
    形.moveTo(1, 2)
    形.lineTo(11, 2)
    形.lineTo(7, 6.5)
    形.lineTo(7, 9.5)
    形.lineTo(5, 10.5)
    形.lineTo(5, 6.5)
    形.closeSubpath()
    色一覧 = ("#f1f1f5", "#14171d") if ダーク else ("#202128", "#ffffff")
    for 状態, 色 in zip((QIcon.State.Off, QIcon.State.On), 色一覧, strict=True):
        画像 = QPixmap(24, 24)
        画像.setDevicePixelRatio(2)
        画像.fill(Qt.GlobalColor.transparent)
        筆 = QPainter(画像)
        筆.setRenderHint(QPainter.RenderHint.Antialiasing)
        ペン = QPen(QColor(色))
        ペン.setWidthF(1.2)
        ペン.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        筆.setPen(ペン)
        筆.drawPath(形)
        筆.end()
        アイコン.addPixmap(画像, QIcon.Mode.Normal, 状態)
    return アイコン


@cache
def ファイルアイコン(種類, ダーク):
    再生 = {"=": ("=", "#5e6270", "#b1b3be"), "?": ("+", "#20803a", "#76db96"), "A": ("+", "#20803a", "#76db96"),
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
