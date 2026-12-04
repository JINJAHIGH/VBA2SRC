"""接続先とPC上の保存場所を同じ画面で指定する。"""

import re
from ntpath import isreserved
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QVBoxLayout

from .widgets import ボタン, ラベル, 横並び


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
    def __init__(自身, 親, 保存先の親, 接続先=""):
        super().__init__(親)
        自身.setWindowTitle("リポジトリをクローン")
        自身.setMinimumWidth(550)
        自身.保存先の親 = Path(保存先の親)
        自身.自動パス = ""
        配置 = QVBoxLayout(自身)
        配置.setContentsMargins(20, 18, 20, 18)
        配置.setSpacing(10)
        配置.addWidget(ラベル("クローンするリポジトリ", "section"))
        自身.接続先 = QLineEdit(接続先)
        自身.接続先.setAccessibleName("接続先")
        自身.接続先.setPlaceholderText("GitのURLまたは共有リポジトリのパス")
        配置.addWidget(自身.接続先)
        配置.addWidget(ラベル("ローカルの保存先", "section"))
        自身.保存先 = QLineEdit()
        自身.保存先.setAccessibleName("クローン先のフォルダ")
        横並び(配置, 自身.保存先, ボタン("参照…", 自身.親を選ぶ))
        自身.案内 = ラベル("", "muted")
        自身.案内.setWordWrap(True)
        配置.addWidget(自身.案内)
        自身.実行 = ボタン("クローン", 自身.accept, 強調=True)
        自身.実行.setDefault(True)
        横並び(配置, None, ボタン("キャンセル", 自身.reject), 自身.実行)
        自身.接続先.textChanged.connect(自身.既定先を更新)
        自身.保存先.textChanged.connect(自身.可否を更新)
        自身.既定先を更新()
        (自身.保存先 if 接続先 else 自身.接続先).setFocus()

    def 既定先を更新(自身):
        以前 = 自身.自動パス
        名前 = クローンフォルダ名(自身.接続先.text())
        自身.自動パス = str(自身.保存先の親 / 名前) if 名前 else ""
        if not 自身.保存先.text().strip() or 自身.保存先.text() == 以前:
            自身.保存先.setText(自身.自動パス)
        自身.可否を更新()

    def 親を選ぶ(自身):
        選択 = QFileDialog.getExistingDirectory(自身, "クローン先を置く親フォルダ", str(自身.保存先の親))
        if 選択:
            自身.保存先の親 = Path(選択)
            自身.保存先.clear()
            自身.既定先を更新()

    def 可否を更新(自身):
        入力 = 自身.保存先.text().strip()
        先 = Path(入力)
        案内 = "フォルダ名まで入力するか、参照から親フォルダを選んでください。"
        有効 = bool(自身.接続先.text().strip() and 入力 and 先.is_absolute() and 先.name
                  and 先.name.casefold() != ".git" and not isreserved(先.name))
        if 有効 and not 先.parent.is_dir():
            有効, 案内 = False, "実在する親フォルダを選んでください。"
        自身.案内.setText(案内)
        自身.実行.setEnabled(有効)

    def accept(自身):
        自身.可否を更新()
        if 自身.実行.isEnabled():
            super().accept()
