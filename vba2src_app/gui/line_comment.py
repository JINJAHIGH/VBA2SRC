"""行コメントの編集と、固定したコメントの表示。"""

from dataclasses import replace
from getpass import getuser

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QTextDocument, QTextOption
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from ..comparison_store import 日本日時を表示, 比較日時を取得, 行コメント
from .widgets import ボタン, ラベル, 横並び, 読み取り欄


def 作者と日時(コメント):
    名前 = f"{コメント.user_id}  ・  {日本日時を表示(コメント.created_at)}"
    if コメント.updated_at:
        名前 += f"\n更新  {コメント.updated_by}  ・  {日本日時を表示(コメント.updated_at)}"
    return 名前


class コメントプレビュー(QFrame):
    """対象の上下に、テーマに左右されない配色でコメントを表示する。"""

    def __init__(self, 親, コメント):
        super().__init__(親)
        self.setObjectName("commentCard")
        self.計測条件 = None
        self.本文高さ = 0
        self.矢印 = 24
        self.下側 = True
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        配置 = QVBoxLayout(self)
        配置.setContentsMargins(12, 17, 12, 17)
        配置.setSpacing(3)
        self.作者 = ラベル(作者と日時(コメント), "muted")
        self.作者.setWordWrap(True)
        self.作者.setTextFormat(Qt.TextFormat.PlainText)
        self.作者.setStyleSheet("color:#6c5017; background:transparent;")
        配置.addWidget(self.作者)
        self.本文 = 読み取り欄()
        self.本文.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.本文.viewport().setAutoFillBackground(False)
        self.本文.setStyleSheet("color:#241b09; background:transparent; border:none; padding:0;")
        self.本文.setPlainText(コメント.text)
        配置.addWidget(self.本文)

    def paintEvent(self, event):
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(1, 10, self.width() - 2, self.height() - 20), 9, 9)
        tip = QPainterPath()
        y = 11 if self.下側 else self.height() - 11
        tip.moveTo(self.矢印 - 9, y)
        tip.lineTo(self.矢印, 1 if self.下側 else self.height() - 1)
        tip.lineTo(self.矢印 + 9, y)
        tip.closeSubpath()
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QColor("#c99c35"))
            painter.setBrush(QColor("#fff6d9"))
            painter.drawPath(shape.united(tip))

    def 行に配置(self, 対象, 固定=False):
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not 固定)
        親幅 = self.parentWidget().width()
        幅 = max(1, min(360, 親幅 - 24))
        self.setFixedWidth(幅)
        # 文量に応じた高さにし、長文は同じカードの中でスクロールできるようにする。
        本文幅 = max(1, 幅 - 26)
        設定 = (本文幅, self.本文.font().key())
        if 設定 != self.計測条件:
            self.計測条件 = 設定
            測定用 = QTextDocument()
            測定用.setDefaultFont(self.本文.font())
            折返し = QTextOption()
            折返し.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
            測定用.setDefaultTextOption(折返し)
            測定用.setPlainText(self.本文.toPlainText())
            測定用.setTextWidth(本文幅)
            self.本文高さ = min(148, round(測定用.size().height()) + 6)
            self.作者.setFixedHeight(self.作者.heightForWidth(本文幅))
        # 複数行を選んだときも範囲全体の外側に置き、空きが少ない場合は本文をスクロールする。
        親高 = self.parentWidget().height()
        上 = max(0, 対象.top() - 4)
        下 = max(0, 親高 - 対象.bottom() - 5)
        余白 = self.作者.height() + 37
        self.下側 = 下 >= self.本文高さ + 余白 or 下 >= 上
        self.本文.setFixedHeight(min(self.本文高さ, max(28, max(上, 下) - 余白)))
        self.adjustSize()
        x = 対象.center().x()
        left = max(0, min(x - 55, 親幅 - 幅))
        self.矢印 = max(18, min(x - left, 幅 - 18))
        y = 対象.bottom() + 1 if self.下側 else 対象.top() - self.height()
        self.move(left, max(0, min(y, 親高 - self.height())))
        self.update()
        self.show()
        self.raise_()


class ファイル吹き出し(QObject):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.tree = page.差分一覧
        self.title = page.差分.名前
        self.card = None
        self.path = None
        for widget in (self.tree.viewport(), self.title):
            widget.setMouseTracking(True)
            widget.installEventFilter(self)
        self.tree.verticalScrollBar().valueChanged.connect(self.hide)

    def hide(self, *_):
        if self.card:
            self.card.hide()
            self.card.deleteLater()
            self.card = None

    def 名前に表示(self):
        self.hide()
        path = self.page.表示パス
        comment = self.page.本体コメント(path)
        if comment:
            parent = self.title.window()
            self.card = コメントプレビュー(parent, comment)
            self.path = path
            self.card.行に配置(QRect(self.title.mapTo(parent, QPoint()), self.title.size()))

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind in (QEvent.Type.Leave, QEvent.Type.Hide, QEvent.Type.MouseButtonPress):
            self.hide()
        if kind == QEvent.Type.ToolTip and self.card:
            return True
        if kind not in (QEvent.Type.Enter, QEvent.Type.MouseMove):
            return False
        if obj is self.title:
            path = self.page.表示パス
            rect = obj.rect()
        else:
            from .comparison_list import パス役割
            item = self.tree.itemAt(event.position().toPoint())
            path = item.data(0, パス役割) if item and not item.childCount() else None
            rect = self.tree.visualItemRect(item) if path else QRect()
            if path:
                rect.setWidth(min(rect.width(), 46 + self.tree.fontMetrics().horizontalAdvance(item.text(0))))
        if self.card and self.path == path:
            return False
        self.hide()
        if path:
            comment = self.page.本体コメント(path)
            if comment:
                parent = obj.window()
                self.card = コメントプレビュー(parent, comment)
                self.path = path
                point = obj.mapTo(parent, rect.topLeft())
                self.card.行に配置(QRect(point, rect.size()))
        return False


class コメント一覧行(QFrame):
    def __init__(self, 本文, ファイル名, 記入者, 日時, 移動, 管理=None):
        super().__init__()
        self.setObjectName("commentRow")
        self.本文, self.ファイル名, self.記入者, self.日時 = 本文, ファイル名, 記入者, 日時
        配置 = QVBoxLayout(self)
        配置.setContentsMargins(8, 9, 8, 9)
        配置.setSpacing(3)
        self.リンク = QPushButton()
        self.リンク.setObjectName("commentLink")
        self.リンク.setCursor(Qt.CursorShape.PointingHandCursor)
        self.リンク.setAccessibleName(本文)
        self.リンク.setToolTip(本文)
        if 管理:
            self.リンク.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.リンク.customContextMenuRequested.connect(lambda point: self.管理メニュー(point, 管理))
        self.リンク.clicked.connect(移動)
        self.明細 = ラベル("", "commentMeta")
        self.明細.setToolTip(f"{ファイル名} · {記入者} · {日時}")
        for 欄 in (self.リンク, self.明細):
            欄.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            配置.addWidget(欄)

    def 管理メニュー(self, point, 管理):
        menu = QMenu(self)
        edit = menu.addAction("コメントを編集")
        delete = menu.addAction("コメントを削除")
        action = menu.exec(self.リンク.mapToGlobal(point))
        menu.deleteLater()
        if action is edit or action is delete:
            管理(action is delete)

    def resizeEvent(self, イベント):
        super().resizeEvent(イベント)
        self.省略を更新()

    def changeEvent(self, イベント):
        super().changeEvent(イベント)
        if hasattr(self, "明細"):
            self.省略を更新()

    def 省略を更新(self):
        幅 = max(0, self.width() - 20)
        本文 = self.幅内に収める(self.本文, self.リンク.fontMetrics(), 幅)
        # QPushButtonは&をアクセスキーと解釈するため、コメントの文字として表示する。
        self.リンク.setText(本文.replace("&", "&&"))
        計測 = self.明細.fontMetrics()
        末尾 = f" · {self.記入者} · {self.日時}"
        ファイル幅 = 幅 - 計測.horizontalAdvance(末尾)
        if ファイル幅 > 計測.horizontalAdvance("..."):
            ファイル名 = self.幅内に収める(self.ファイル名, 計測, ファイル幅)
            self.明細.setText(ファイル名 + 末尾)
        else:
            self.明細.setText(self.幅内に収める(f"{self.ファイル名}{末尾}", 計測, 幅))

    @staticmethod
    def 幅内に収める(本文, 計測, 幅):
        if 計測.horizontalAdvance(本文) <= 幅:
            return 本文
        if 幅 < 計測.horizontalAdvance("..."):
            return ""
        差 = max(0, 計測.horizontalAdvance("...") - 計測.horizontalAdvance("…"))
        return 計測.elidedText(本文, Qt.TextElideMode.ElideRight, 幅 - 差).removesuffix("…") + "..."



def 削除確認(親):
    message = QMessageBox(QMessageBox.Icon.Question, "コメントを削除", "このコメントを削除しますか？", parent=親)
    delete = message.addButton("削除", QMessageBox.ButtonRole.DestructiveRole)
    cancel = message.addButton("キャンセル", QMessageBox.ButtonRole.RejectRole)
    message.setDefaultButton(cancel)
    message.exec()
    return message.clickedButton() is delete


class コメント画面(QDialog):
    def __init__(self, 親, 位置, 既存, 確定):
        super().__init__(親)
        self.setWindowTitle("コメント")
        self.resize(470, 295)
        self.既存 = 既存
        self.確定 = 確定
        配置 = QVBoxLayout(self)
        側 = {"old": "変更前", "new": "変更後", "diff": "差分", "file": ""}.get(位置.side, "差分")
        配置.addWidget(ラベル(f"{側}  {位置.行表示()}", "section"))
        パス = ラベル(位置.path, "muted")
        パス.setWordWrap(True)
        配置.addWidget(パス)
        配置.addWidget(ラベル(作者と日時(既存) if 既存 else f"ユーザーID  {getuser()}", "muted"))
        self.本文 = QPlainTextEdit()
        if 既存:
            self.本文.setPlainText(既存.text)
        配置.addWidget(self.本文, 1)
        self.エラー = ラベル("", "muted")
        self.エラー.setWordWrap(True)
        配置.addWidget(self.エラー)
        削除 = ボタン("削除", lambda: 削除確認(self) and self.保存(None))
        削除.setEnabled(既存 is not None)
        閉じる = ボタン("閉じる", self.reject)
        登録 = ボタン("変更" if 既存 else "追加", self.入力を保存, 強調=True)
        削除.setToolTip("このコメントを削除します。")
        閉じる.setToolTip("入力内容を保存せずに閉じます。")
        登録.setToolTip("コメントを保存します（Ctrl+Enter）。")
        横並び(配置, 削除, None, 閉じる, 登録)
        配置.addWidget(ラベル("Ctrl + Enter でコメントを送信", "hint"))
        self.本文.installEventFilter(self)
        self.本文.setFocus()

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            if not event.isAutoRepeat():
                self.入力を保存()
            return True
        return super().eventFilter(obj, event)

    def 入力を保存(self):
        本文 = self.本文.toPlainText()
        if not 本文.strip():
            self.エラー.setText("コメントを入力してください。")
            return
        日時, ユーザー = 比較日時を取得(), getuser()
        コメント = replace(self.既存, text=本文, updated_at=日時, updated_by=ユーザー) if self.既存 else (
            行コメント(本文, ユーザー, 日時)
        )
        self.保存(コメント)

    def 保存(self, コメント):
        try:
            self.確定(コメント)
        except (OSError, ValueError) as 例外:
            self.エラー.setText(str(例外))
            return
        self.accept()
