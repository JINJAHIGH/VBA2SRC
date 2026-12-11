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
    def __init__(自身, 親, 検索, *, 比較=True):
        super().__init__(親)
        自身.setWindowTitle("比較内を検索" if 比較 else "抽出結果を検索")
        自身.setMinimumWidth(420)
        自身.検索を実行 = 検索
        自身.位置 = -1
        自身.件数 = 0
        自身.finished.connect(自身.条件変更)
        配置 = QVBoxLayout(自身)
        自身.語句 = QLineEdit()
        自身.語句.setPlaceholderText("検索する文字列")
        自身.語句.setAccessibleName("検索する文字列")
        配置.addWidget(自身.語句)
        自身.範囲 = QComboBox()
        自身.範囲.addItems(("現在のファイル", "全ファイル"))
        自身.範囲.setCurrentIndex(1)
        自身.対象 = QComboBox()
        自身.対象.addItems(("すべて", "変更前", "変更後"))
        詳細 = チェックボックス("詳細モード")
        横並び(配置, ラベル("範囲"), 自身.範囲, None, 詳細)
        設定, 欄 = パネル(余白=0)
        自身.ワイルドカード = チェックボックス("ワイルドカード（*、?）")
        自身.ワイルドカード.setChecked(True)
        自身.大小文字 = チェックボックス("大文字と小文字を区別")
        自身.単語 = チェックボックス("単語単位")
        if 比較:
            横並び(欄, ラベル("対象"), 自身.対象, None, 自身.ワイルドカード)
        else:
            自身.対象.hide()
            横並び(欄, 自身.ワイルドカード, None)
        横並び(欄, 自身.大小文字, 自身.単語, None)
        配置.addWidget(設定)
        設定.hide()
        詳細.toggled.connect(設定.setVisible)
        自身.案内 = ラベル("", "muted")
        自身.前 = ボタン("前を検索", lambda: 自身.移動(-1))
        自身.次 = ボタン("検索", lambda: 自身.移動(1), 強調=True)
        自身.次.setAutoDefault(False)
        自身.前.setAutoDefault(False)
        横並び(配置, 自身.案内, None, 自身.前, 自身.次)
        自身.語句.returnPressed.connect(lambda: 自身.移動(1))
        自身.語句.textChanged.connect(自身.条件変更)
        for 選択 in (自身.範囲, 自身.対象):
            選択.currentIndexChanged.connect(自身.条件変更)
        for 選択 in (詳細, 自身.ワイルドカード, 自身.大小文字, 自身.単語):
            選択.toggled.connect(自身.条件変更)
        自身.詳細 = 詳細
        自身.条件変更()

    def 条件変更(自身, *_):
        自身.位置, 自身.件数 = -1, 0
        自身.案内.clear()
        自身.前.setEnabled(False)
        自身.次.setText("検索")
        自身.次.setEnabled(bool(自身.語句.text()))
        自身.親を更新()

    def 親を更新(自身):
        自身.検索を実行(None, -1)

    def 移動(自身, 方向):
        if not 自身.次.isEnabled():
            return
        条件 = None
        if 自身.位置 < 0:
            詳細 = 自身.詳細.isChecked()
            条件 = (
                検索パターン(自身.語句.text(), not 詳細 or 自身.ワイルドカード.isChecked(),
                      詳細 and 自身.大小文字.isChecked(), 詳細 and 自身.単語.isChecked()),
                自身.範囲.currentIndex() == 1, 自身.対象.currentText() if 詳細 else "すべて",
            )
        位置 = 0 if 条件 else (自身.位置 + 方向) % 自身.件数
        件数 = 自身.検索を実行(条件, 位置)
        if 件数 is None:
            自身.案内.setText("検索中…")
            自身.次.setEnabled(False)
            自身.前.setEnabled(False)
            return
        自身.結果を反映(件数, 位置)

    def 結果を反映(自身, 件数, 位置=0):
        自身.件数 = 件数
        自身.次.setEnabled(bool(自身.語句.text()))
        自身.位置 = 位置 if 自身.件数 else -1
        自身.案内.setText(f"{位置 + 1} / {自身.件数} 件" if 自身.件数 else "0 件")
        自身.前.setEnabled(自身.件数 > 1)
        自身.次.setText("次を検索" if 自身.件数 > 1 else "検索")
