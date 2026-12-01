"""既存の候補設定を同じ順序と保存形式で編集する。"""

from PySide6.QtWidgets import QLineEdit, QListWidget, QVBoxLayout, QWidget

from ..candidate_config import 候補設定エラー, 既定候補を読む
from ..console import 表示値
from .widgets import ボタン, ラベル, 横並び


class 候補設定(QWidget):
    def __init__(自身, 保存済み候補):
        super().__init__()
        配置 = QVBoxLayout(自身)
        配置.addWidget(ラベル("パスワード候補", "section"))
        自身.案内 = ラベル("", "muted")
        自身.案内.setWordWrap(True)
        配置.addWidget(自身.案内)
        自身.一覧 = QListWidget()
        配置.addWidget(自身.一覧, 1)
        自身.入力 = QLineEdit()
        自身.入力.setPlaceholderText("候補の入力・編集")
        配置.addWidget(自身.入力)
        自身.一覧.currentRowChanged.connect(自身.選択を反映)
        横並び(配置, ボタン("追加", 自身.追加), ボタン("更新", 自身.更新),
             ボタン("削除", 自身.削除), ボタン("リセット", 自身.初期化), None)
        自身.既定を読む()
        自身.候補 = list(自身.既定 if 保存済み候補 is None else 保存済み候補)
        自身.一覧を更新()

    def 既定を読む(自身):
        try:
            自身.既定 = list(既定候補を読む())
        except 候補設定エラー as 例外:
            自身.既定 = []
            自身.案内.setText(str(例外))
        else:
            自身.案内.setText("一覧の上から順に照合します。")

    def 一覧を更新(自身):
        自身.一覧.clear()
        自身.一覧.addItems([f"{番号}.  {表示値(値)}" for 番号, 値 in enumerate(自身.候補, 1)])
        自身.入力.clear()

    def 選択を反映(自身, 行):
        if 0 <= 行 < len(自身.候補):
            自身.入力.setText(自身.候補[行])

    def 追加(自身):
        if 自身.入力.text():
            自身.候補.append(自身.入力.text())
            自身.一覧を更新()
            自身.一覧.scrollToBottom()
        else:
            自身.案内.setText("候補を入力してから追加してください。")

    def 更新(自身):
        行 = 自身.一覧.currentRow()
        if 行 >= 0 and 自身.入力.text():
            自身.候補[行] = 自身.入力.text()
            自身.一覧を更新()
        else:
            自身.案内.setText("行を選択し、新しい値を入力してから更新してください。")

    def 削除(自身):
        行 = 自身.一覧.currentRow()
        if 行 >= 0:
            del 自身.候補[行]
            自身.一覧を更新()
        else:
            自身.案内.setText("削除する候補の行を選択してください。")

    def 初期化(自身):
        自身.既定を読む()
        自身.候補 = list(自身.既定)
        自身.一覧を更新()

    def 設定値(自身):
        return None if 自身.候補 == 自身.既定 else list(自身.候補)
