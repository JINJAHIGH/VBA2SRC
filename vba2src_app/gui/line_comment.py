"""行コメントの編集と、固定したコメントの表示。"""

from dataclasses import replace
from getpass import getuser

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument, QTextOption
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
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
    """ホバーと固定で共有し、コードのビューポート内で描画する。"""

    def __init__(自身, 親, コメント):
        super().__init__(親)
        自身.setObjectName("commentCard")
        自身.計測条件 = None
        自身.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        配置 = QVBoxLayout(自身)
        配置.setContentsMargins(12, 8, 12, 8)
        配置.setSpacing(3)
        自身.作者 = ラベル(作者と日時(コメント), "muted")
        自身.作者.setWordWrap(True)
        配置.addWidget(自身.作者)
        自身.本文 = 読み取り欄()
        自身.本文.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        自身.本文.viewport().setAutoFillBackground(False)
        自身.本文.setPlainText(コメント.text)
        配置.addWidget(自身.本文)

    def 行に配置(自身, 上, 固定):
        自身.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not 固定)
        親幅 = 自身.parentWidget().width()
        幅 = max(1, min(360, 親幅 - 24))
        自身.setFixedWidth(幅)
        # 文量に応じた高さにし、長文は同じカードの中でスクロールできるようにする。
        本文幅 = max(1, 幅 - 26)
        設定 = (本文幅, 自身.本文.font().key())
        if 設定 != 自身.計測条件:
            自身.計測条件 = 設定
            測定用 = QTextDocument()
            測定用.setDefaultFont(自身.本文.font())
            折返し = QTextOption()
            折返し.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
            測定用.setDefaultTextOption(折返し)
            測定用.setPlainText(自身.本文.toPlainText())
            測定用.setTextWidth(本文幅)
            自身.本文.setFixedHeight(min(128, round(測定用.size().height()) + 4))
            自身.作者.setFixedHeight(自身.作者.heightForWidth(本文幅))
        自身.adjustSize()
        自身.move(min(16, max(0, 親幅 - 幅)), 上)
        自身.show()
        自身.raise_()


class コメント一覧行(QFrame):
    def __init__(自身, 本文, ファイル名, 記入者, 日時, 移動):
        super().__init__()
        自身.setObjectName("commentRow")
        自身.本文, 自身.ファイル名, 自身.記入者, 自身.日時 = 本文, ファイル名, 記入者, 日時
        配置 = QVBoxLayout(自身)
        配置.setContentsMargins(8, 9, 8, 9)
        配置.setSpacing(3)
        自身.リンク = QPushButton()
        自身.リンク.setObjectName("commentLink")
        自身.リンク.setCursor(Qt.CursorShape.PointingHandCursor)
        自身.リンク.setAccessibleName(本文)
        自身.リンク.setToolTip(本文)
        自身.リンク.clicked.connect(移動)
        自身.明細 = ラベル("", "commentMeta")
        自身.明細.setToolTip(f"{ファイル名} · {記入者} · {日時}")
        for 欄 in (自身.リンク, 自身.明細):
            欄.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            配置.addWidget(欄)

    def resizeEvent(自身, イベント):
        super().resizeEvent(イベント)
        自身.省略を更新()

    def changeEvent(自身, イベント):
        super().changeEvent(イベント)
        if hasattr(自身, "明細"):
            自身.省略を更新()

    def 省略を更新(自身):
        幅 = max(0, 自身.width() - 20)
        本文 = 自身.幅内に収める(自身.本文, 自身.リンク.fontMetrics(), 幅)
        # QPushButtonは&をアクセスキーと解釈するため、コメントの文字として表示する。
        自身.リンク.setText(本文.replace("&", "&&"))
        計測 = 自身.明細.fontMetrics()
        末尾 = f" · {自身.記入者} · {自身.日時}"
        ファイル幅 = 幅 - 計測.horizontalAdvance(末尾)
        if ファイル幅 > 計測.horizontalAdvance("..."):
            ファイル名 = 自身.幅内に収める(自身.ファイル名, 計測, ファイル幅)
            自身.明細.setText(ファイル名 + 末尾)
        else:
            自身.明細.setText(自身.幅内に収める(f"{自身.ファイル名}{末尾}", 計測, 幅))

    @staticmethod
    def 幅内に収める(本文, 計測, 幅):
        if 計測.horizontalAdvance(本文) <= 幅:
            return 本文
        if 幅 < 計測.horizontalAdvance("..."):
            return ""
        差 = max(0, 計測.horizontalAdvance("...") - 計測.horizontalAdvance("…"))
        return 計測.elidedText(本文, Qt.TextElideMode.ElideRight, 幅 - 差).removesuffix("…") + "..."



class コメント画面(QDialog):
    def __init__(自身, 親, 位置, 既存, 確定):
        super().__init__(親)
        自身.setWindowTitle("コメント")
        自身.resize(470, 295)
        自身.既存 = 既存
        自身.確定 = 確定
        配置 = QVBoxLayout(自身)
        側 = {"old": "変更前", "new": "変更後", "diff": "差分"}.get(位置.side, "差分")
        配置.addWidget(ラベル(f"{側}  {位置.行表示()}", "section"))
        パス = ラベル(位置.path, "muted")
        パス.setWordWrap(True)
        配置.addWidget(パス)
        配置.addWidget(ラベル(作者と日時(既存) if 既存 else f"ユーザーID  {getuser()}", "muted"))
        自身.本文 = QPlainTextEdit()
        if 既存:
            自身.本文.setPlainText(既存.text)
        配置.addWidget(自身.本文, 1)
        自身.エラー = ラベル("", "muted")
        自身.エラー.setWordWrap(True)
        配置.addWidget(自身.エラー)
        削除 = ボタン("削除", lambda: 自身.保存(None))
        削除.setEnabled(既存 is not None)
        横並び(配置, 削除, None, ボタン("閉じる", 自身.reject),
             ボタン("変更" if 既存 else "追加", 自身.入力を保存, 強調=True))
        自身.本文.setFocus()

    def 入力を保存(自身):
        本文 = 自身.本文.toPlainText()
        if not 本文.strip():
            自身.エラー.setText("コメントを入力してください。")
            return
        日時, ユーザー = 比較日時を取得(), getuser()
        コメント = replace(自身.既存, text=本文, updated_at=日時, updated_by=ユーザー) if 自身.既存 else (
            行コメント(本文, ユーザー, 日時)
        )
        自身.保存(コメント)

    def 保存(自身, コメント):
        try:
            自身.確定(コメント)
        except (OSError, ValueError) as 例外:
            自身.エラー.setText(str(例外))
            return
        自身.accept()
