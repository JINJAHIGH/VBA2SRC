"""コード欄の構文色と、検索付きの表示言語選択を提供する。"""

import re

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QListWidgetItem, QToolButton, QVBoxLayout

from .syntax import (
    JSONを色分け,
    SQL差分の構文,
    SQL差分行を色分け,
    VBAを色分け,
    コードを色分け,
    ダーク,
    プレーン,
    ライト,
    言語を判定,
    言語一覧,
    追加言語,
    追加言語の差分を色分け,
)

補助面文字 = re.compile(r"[\U00010000-\U0010ffff]")
状態ビット数 = 15
状態マスク = (1 << 状態ビット数) - 1


def UTF16長(文字列):
    return len(文字列.encode("utf-16-le", errors="surrogatepass")) // 2


class 構文強調(QSyntaxHighlighter):
    def __init__(self, コード):
        super().__init__(コード.document())
        self.コード = コード
        self.言語 = プレーン
        self.ダーク = None
        self.文字形式 = {}
        self.解析キー = None
        self.解析済み = []
        self.配色を反映(コード.palette().base().color().lightness() < 128)

    def 配色を反映(self, 暗い):
        if self.ダーク == 暗い:
            return
        self.ダーク = 暗い
        self.文字形式 = {}
        for 分類, 色 in (ダーク if 暗い else ライト).items():
            形式 = QTextCharFormat()
            形式.setForeground(QColor(色))
            self.文字形式[分類] = 形式
        if self.言語 != プレーン:
            self.rehighlight()

    def highlightBlock(self, 行):
        if self.言語 == プレーン:
            return
        差分 = getattr(self.コード, "差分行", ())
        番号 = self.currentBlock().blockNumber()
        種類 = 差分[番号][0] if 番号 < len(差分) else "同一"
        元の行 = getattr(self.コード, "構文元", None)
        SQL絞り込み = self.言語 == "SQL" and 元の行 is not None and len(元の行[0]) != len(元の行[1])
        if self.言語 in 追加言語 or SQL絞り込み:
            文書 = self.document()
            キー = (self.言語, 文書.revision())
            if self.解析キー != キー:
                self.解析キー = キー
                if 元の行 is not None:
                    行一覧, 表示番号 = 元の行
                    if SQL絞り込み:
                        全体 = list(SQL差分の構文(行一覧, self.コード.側))
                    else:
                        全体 = 追加言語の差分を色分け(行一覧, self.言語, self.コード.側)
                    self.解析済み = [全体[行番号] for 行番号 in 表示番号]
                elif 差分:
                    self.解析済み = 追加言語の差分を色分け(差分, self.言語, self.コード.側)
                else:
                    self.解析済み = コードを色分け(self.言語, 文書.toPlainText().split("\n"))
            範囲 = self.解析済み[番号] if 番号 < len(self.解析済み) else ()
        elif self.言語 == "SQL":
            範囲 = self.SQL行を強調(行, 種類)
        elif 種類 in {"空き", "項目"}:
            return
        else:
            範囲 = VBAを色分け(行) if self.言語 == "VBA" else JSONを色分け(行)
        if 補助面文字.search(行):
            # Qtの列はUTF-16単位。絵文字が先にあっても後続の構文色を揃える。
            位置 = [0]
            for 文字 in 行:
                位置.append(位置[-1] + 1 + (ord(文字) > 0xFFFF))
            for 左, 右, 分類 in 範囲:
                self.setFormat(位置[左], 位置[右] - 位置[左], self.文字形式[分類])
        else:
            for 左, 右, 分類 in 範囲:
                self.setFormat(左, 右 - 左, self.文字形式[分類])

    def SQL行を強調(self, 行, 種類):
        状態 = max(0, self.previousBlockState())
        左, 右 = 状態 >> 状態ビット数, 状態 & 状態マスク
        範囲, 左, 右 = SQL差分行を色分け(行, 種類, getattr(self.コード, "側", "diff"), 左, 右)
        self.setCurrentBlockState((min(左, 状態マスク) << 状態ビット数) | min(右, 状態マスク))
        return 範囲


class 言語の検索窓(QDialog):
    def __init__(self, 親, 自動言語, 選択言語):
        super().__init__(親)
        self.setWindowTitle("コードの言語を選択")
        self.resize(350, 218)
        配置 = QVBoxLayout(self)
        self.検索 = QLineEdit()
        self.検索.setPlaceholderText("言語を検索")
        self.検索.setAccessibleName("表示言語の検索")
        self.検索.installEventFilter(self)
        self.候補 = QListWidget()
        self.候補.setAccessibleName("表示言語の候補")
        配置.addWidget(self.検索)
        配置.addWidget(self.候補)
        self.検索.textChanged.connect(self.絞り込む)
        self.検索.returnPressed.connect(self.現在の項目を確定)
        self.候補.itemClicked.connect(lambda _: self.現在の項目を確定())
        self.候補.itemActivated.connect(lambda _: self.現在の項目を確定())
        選択行 = 0
        for 行, 言語 in enumerate((None, *言語一覧)):
            項目 = QListWidgetItem(言語 if 言語 is not None else f"(自動){自動言語}")
            項目.setData(Qt.ItemDataRole.UserRole, 言語)
            self.候補.addItem(項目)
            if 言語 == 選択言語:
                選択行 = 行
        self.候補.setCurrentRow(選択行)
        self.検索.setFocus()

    def 絞り込む(self, 語句):
        検索 = 語句.strip().casefold()
        別名 = {"VBA": "visual basic", "SQL": "sql server t-sql tsql", プレーン: "plain text plaintext",
               **{言語: " ".join(値) for 言語, 値 in 追加言語.items()}}
        表示行 = []
        for 行 in range(self.候補.count()):
            項目 = self.候補.item(行)
            名前 = 項目.text().removeprefix("(自動)")
            表示 = 検索 in (項目.text() + " " + 別名.get(名前, "")).casefold()
            項目.setHidden(not 表示)
            if 表示:
                表示行.append(行)
        self.候補.setCurrentRow(表示行[0] if 表示行 else -1)

    def eventFilter(self, 部品, イベント):
        if 部品 is self.検索 and イベント.type() == QEvent.Type.KeyPress:
            キー = イベント.key()
            if キー in {Qt.Key.Key_Up, Qt.Key.Key_Down}:
                向き = 1 if キー == Qt.Key.Key_Down else -1
                行 = self.候補.currentRow() + 向き
                while 0 <= 行 < self.候補.count():
                    if not self.候補.item(行).isHidden():
                        self.候補.setCurrentRow(行)
                        break
                    行 += 向き
                return True
        return super().eventFilter(部品, イベント)

    def 現在の項目を確定(self):
        項目 = self.候補.currentItem()
        if 項目 is not None and not 項目.isHidden():
            self.accept()


class コードの言語(QToolButton):
    def __init__(self, *コード一覧):
        super().__init__()
        self.setObjectName("codeLanguage")
        self.setToolTip("構文ハイライトの言語を選択")
        self.clicked.connect(self.選択を開く)
        self.ボタン一覧 = [self]
        self.強調一覧 = []
        for コード in コード一覧:
            コード.構文強調 = 構文強調(コード)
            self.強調一覧.append(コード.構文強調)
        self.選択済み = {}
        self.対象を設定(None)

    def 同じ操作を作る(self):
        ボタン = QToolButton()
        ボタン.setObjectName("codeLanguage")
        ボタン.setToolTip(self.toolTip())
        ボタン.clicked.connect(self.選択を開く)
        self.ボタン一覧.append(ボタン)
        self.反映(更新=False)
        return ボタン

    def 対象を設定(self, パス, 本文="", *, 識別子=None, 既定=None):
        self.対象 = (識別子, パス) if パス else None
        self.選択 = self.選択済み.get(self.対象)
        self.自動 = 既定 or 言語を判定(パス, 本文)
        self.対象あり = bool(パス or 本文)
        self.反映(更新=False)

    def 反映(self, *, 更新=True):
        言語 = self.選択 or self.自動
        for ボタン in self.ボタン一覧:
            ボタン.setEnabled(self.対象あり)
            ボタン.setText(言語)
            ボタン.setAccessibleName(f"コードの言語を変更（現在は{言語}）")
        for 強調 in self.強調一覧:
            if 強調.言語 != 言語:
                強調.言語 = 言語
                if 更新:
                    強調.rehighlight()

    def 選択を開く(self):
        窓 = 言語の検索窓(self.window(), self.自動, self.選択)
        try:
            if 窓.exec() == QDialog.DialogCode.Accepted:
                self.選択 = 窓.候補.currentItem().data(Qt.ItemDataRole.UserRole)
                if self.選択 is None:
                    self.選択済み.pop(self.対象, None)
                elif self.対象 is not None:
                    self.選択済み[self.対象] = self.選択
                self.反映()
        finally:
            窓.deleteLater()
