"""接続先とPC上の保存場所を同じ画面で指定する。"""

import re
from ntpath import isreserved
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QVBoxLayout

from .widgets import ボタン, ラベル, 実行キー, 横並び


def クローンフォルダ名(接続先):
    接続先 = 接続先.strip()
    if "://" in 接続先:
        try:
            接続先 = unquote(urlsplit(接続先).path)
        except ValueError:
            return ""
    名前 = 接続先.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    if 名前.lower().endswith(".git"):
        名前 = 名前[:-4]
    名前 = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", 名前).rstrip(" .")
    return 名前 if 名前 and not isreserved(名前) else ""


class クローン画面(QDialog):
    def __init__(self, 親, 保存先の親, 接続先=""):
        super().__init__(親)
        self.setWindowTitle("リポジトリをクローン")
        self.setMinimumWidth(550)
        self.保存先の親 = Path(保存先の親)
        self.自動パス = ""
        配置 = QVBoxLayout(self)
        配置.setContentsMargins(20, 18, 20, 18)
        配置.setSpacing(10)
        配置.addWidget(ラベル("クローンするリポジトリ", "section"))
        self.接続先 = QLineEdit(接続先)
        self.接続先.setAccessibleName("接続先")
        self.接続先.setPlaceholderText("GitのURLまたは共有リポジトリのパス")
        配置.addWidget(self.接続先)
        配置.addWidget(ラベル("ローカルの保存先", "section"))
        self.保存先 = QLineEdit()
        self.保存先.setAccessibleName("クローン先のフォルダ")
        横並び(配置, self.保存先, ボタン("参照…", self.親を選ぶ))
        self.案内 = ラベル("", "muted")
        self.案内.setWordWrap(True)
        配置.addWidget(self.案内)
        self.実行 = ボタン("クローン", self.accept, 強調=True)
        for 欄 in (self.接続先, self.保存先):
            実行キー(欄, self.実行.click)
        横並び(配置, None, ボタン("キャンセル", self.reject), self.実行)
        self.接続先.textChanged.connect(self.既定先を更新)
        self.保存先.textChanged.connect(self.可否を更新)
        self.既定先を更新()
        (self.保存先 if 接続先 else self.接続先).setFocus()

    def 既定先を更新(self):
        以前 = self.自動パス
        名前 = クローンフォルダ名(self.接続先.text())
        self.自動パス = str(self.保存先の親 / 名前) if 名前 else ""
        if not self.保存先.text().strip() or self.保存先.text() == 以前:
            self.保存先.setText(self.自動パス)
        self.可否を更新()

    def 親を選ぶ(self):
        選択 = QFileDialog.getExistingDirectory(self, "クローン先を置く親フォルダ", str(self.保存先の親))
        if 選択:
            self.保存先の親 = Path(選択)
            self.保存先.clear()
            self.既定先を更新()

    def 可否を更新(self):
        入力 = self.保存先.text().strip()
        先 = Path(入力)
        案内 = "フォルダ名まで入力するか、参照から親フォルダを選んでください。"
        有効 = bool(self.接続先.text().strip() and 入力 and 先.is_absolute() and 先.name
                  and 先.name.casefold() != ".git" and not isreserved(先.name))
        if 有効 and not 先.parent.is_dir():
            有効, 案内 = False, "実在する親フォルダを選んでください。"
        self.案内.setText(案内)
        self.実行.setEnabled(有効)

    def accept(self):
        self.可否を更新()
        if self.実行.isEnabled():
            super().accept()
