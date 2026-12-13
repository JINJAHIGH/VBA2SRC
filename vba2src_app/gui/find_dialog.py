"""比較結果を対象とする行内検索と、モデルレスの検索ウィンドウ。"""

import re

from PySide6.QtWidgets import QComboBox, QDialog, QLineEdit, QVBoxLayout

from .animated_widgets import チェックボックス
from .widgets import パネル, ボタン, ラベル, 横並び


def 一致範囲(行一覧, パターン, 対象):
    for 番号, (_, 旧, 新, 本文) in enumerate(行一覧):
        if (対象 == "変更前" and not 旧) or (対象 == "変更後" and not 新):
            continue
        for 一致 in パターン.finditer(本文):
            if 一致.end() > 一致.start():
                yield 番号, 一致.start(), 一致.end()


def 検索パターン(語句, ワイルドカード, 大小文字, 単語):
    # * と ? だけを展開し、入力された正規表現のメタ文字は文字どおり検索する。
    表現 = re.escape(語句)
    if ワイルドカード:
        記号 = {"*": ".*?", "?": "."}
        表現 = "".join(記号.get(文字, re.escape(文字)) for 文字 in re.sub(r"\*+", "*", 語句))
        if 表現 == ".*?":
            表現 = ".+"
    if 単語:
        表現 = rf"(?<!\w)(?:{表現})(?!\w)"
    return re.compile(表現, 0 if 大小文字 else re.IGNORECASE)


class 比較検索(QDialog):
    def __init__(self, 親, 検索, *, 比較=True):
        super().__init__(親)
        self.setWindowTitle("比較内を検索" if 比較 else "抽出結果を検索")
        self.setMinimumWidth(420)
        self.検索を実行 = 検索
        self.位置 = -1
        self.件数 = 0
        self.finished.connect(self.条件変更)
        配置 = QVBoxLayout(self)
        self.語句 = QLineEdit()
        self.語句.setPlaceholderText("検索する文字列")
        self.語句.setAccessibleName("検索する文字列")
        配置.addWidget(self.語句)
        self.範囲 = QComboBox()
        self.範囲.addItems(("現在のファイル", "全ファイル"))
        self.範囲.setCurrentIndex(1)
        self.対象 = QComboBox()
        self.対象.addItems(("すべて", "変更前", "変更後"))
        詳細 = チェックボックス("詳細モード")
        横並び(配置, ラベル("範囲"), self.範囲, None, 詳細)
        設定, 欄 = パネル(余白=0)
        self.ワイルドカード = チェックボックス("ワイルドカード（*、?）")
        self.ワイルドカード.setChecked(True)
        self.大小文字 = チェックボックス("大文字と小文字を区別")
        self.単語 = チェックボックス("単語単位")
        if 比較:
            横並び(欄, ラベル("対象"), self.対象, None, self.ワイルドカード)
        else:
            self.対象.hide()
            横並び(欄, self.ワイルドカード, None)
        横並び(欄, self.大小文字, self.単語, None)
        配置.addWidget(設定)
        設定.hide()
        詳細.toggled.connect(設定.setVisible)
        self.案内 = ラベル("", "muted")
        self.前 = ボタン("前を検索", lambda: self.移動(-1))
        self.次 = ボタン("検索", lambda: self.移動(1), 強調=True)
        self.次.setAutoDefault(False)
        self.前.setAutoDefault(False)
        横並び(配置, self.案内, None, self.前, self.次)
        self.語句.returnPressed.connect(lambda: self.移動(1))
        self.語句.textChanged.connect(self.条件変更)
        for 選択 in (self.範囲, self.対象):
            選択.currentIndexChanged.connect(self.条件変更)
        for 選択 in (詳細, self.ワイルドカード, self.大小文字, self.単語):
            選択.toggled.connect(self.条件変更)
        self.詳細 = 詳細
        self.条件変更()

    def 条件変更(self, *_):
        self.位置, self.件数 = -1, 0
        self.案内.clear()
        self.前.setEnabled(False)
        self.次.setText("検索")
        self.次.setEnabled(bool(self.語句.text()))
        self.親を更新()

    def 親を更新(self):
        self.検索を実行(None, -1)

    def 移動(self, 方向):
        if not self.次.isEnabled():
            return
        条件 = None
        if self.位置 < 0:
            詳細 = self.詳細.isChecked()
            条件 = (
                検索パターン(self.語句.text(), not 詳細 or self.ワイルドカード.isChecked(),
                      詳細 and self.大小文字.isChecked(), 詳細 and self.単語.isChecked()),
                self.範囲.currentIndex() == 1, self.対象.currentText() if 詳細 else "すべて",
            )
        位置 = 0 if 条件 else (self.位置 + 方向) % self.件数
        件数 = self.検索を実行(条件, 位置)
        if 件数 is None:
            self.案内.setText("検索中…")
            self.次.setEnabled(False)
            self.前.setEnabled(False)
            return
        self.結果を反映(件数, 位置)

    def 結果を反映(self, 件数, 位置=0):
        self.件数 = 件数
        self.次.setEnabled(bool(self.語句.text()))
        self.位置 = 位置 if self.件数 else -1
        self.案内.setText(f"{位置 + 1} / {self.件数} 件" if self.件数 else "0 件")
        self.前.setEnabled(self.件数 > 1)
        self.次.setText("次を検索" if self.件数 > 1 else "検索")
