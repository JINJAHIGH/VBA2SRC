"""既存の候補設定を同じ順序と保存形式で編集する。"""

from PySide6.QtWidgets import QLineEdit, QListWidget, QVBoxLayout, QWidget

from ..candidate_config import 候補設定エラー, 既定候補を読む
from ..console import 表示値
from .widgets import ボタン, ラベル, 実行キー, 横並び


class 候補設定(QWidget):
    def __init__(self, 保存済み候補):
        super().__init__()
        配置 = QVBoxLayout(self)
        配置.addWidget(ラベル("パスワード候補", "section"))
        self.案内 = ラベル("", "muted")
        self.案内.setWordWrap(True)
        配置.addWidget(self.案内)
        self.一覧 = QListWidget()
        配置.addWidget(self.一覧, 1)
        self.入力 = QLineEdit()
        self.入力.setPlaceholderText("候補の入力・編集")
        配置.addWidget(self.入力)
        実行キー(self.入力, lambda: self.更新() if self.一覧.currentRow() >= 0 else self.追加())
        self.一覧.currentRowChanged.connect(self.選択を反映)
        横並び(配置, ボタン("追加", self.追加), ボタン("更新", self.更新),
             ボタン("削除", self.削除), ボタン("リセット", self.初期化), None)
        self.既定を読む()
        self.候補 = list(self.既定 if 保存済み候補 is None else 保存済み候補)
        self.一覧を更新()

    def 既定を読む(self):
        try:
            self.既定 = list(既定候補を読む())
        except 候補設定エラー as 例外:
            self.既定 = []
            self.案内.setText(str(例外))
        else:
            self.案内.setText("一覧の上から順に照合します。")

    def 一覧を更新(self):
        self.一覧.clear()
        self.一覧.addItems([f"{番号}.  {表示値(値)}" for 番号, 値 in enumerate(self.候補, 1)])
        self.入力.clear()

    def 選択を反映(self, 行):
        if 0 <= 行 < len(self.候補):
            self.入力.setText(self.候補[行])

    def 追加(self):
        if self.入力.text():
            self.候補.append(self.入力.text())
            self.一覧を更新()
            self.一覧.scrollToBottom()
        else:
            self.案内.setText("候補を入力してから追加してください。")

    def 更新(self):
        行 = self.一覧.currentRow()
        if 行 >= 0 and self.入力.text():
            self.候補[行] = self.入力.text()
            self.一覧を更新()
        else:
            self.案内.setText("行を選択し、新しい値を入力してから更新してください。")

    def 削除(self):
        行 = self.一覧.currentRow()
        if 行 >= 0:
            del self.候補[行]
            self.一覧を更新()
        else:
            self.案内.setText("削除する候補の行を選択してください。")

    def 初期化(self):
        self.既定を読む()
        self.候補 = list(self.既定)
        self.一覧を更新()

    def 設定値(self):
        return None if self.候補 == self.既定 else list(self.候補)
