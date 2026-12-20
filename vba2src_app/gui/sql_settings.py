"""接続名を維持して個人設定のSQLサーバーを編集する。"""

from dataclasses import asdict
from getpass import getuser

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..sql.config import SQL候補, SQL設定, Server, 保護, 接続一覧
from .animated_widgets import チェックボックス
from .color_picker import 接続色, 色を表示, 色候補
from .confirmation import 実行確認
from .widgets import パネル, ヘルプボタン, ボタン, ラベル, 横並び


class SQL設定欄(QWidget):
    def __init__(self):
        super().__init__()
        枠 = QVBoxLayout(self)
        self.一覧 = QComboBox()
        self.一覧.setMinimumWidth(205)
        self.削除ボタン = ボタン("削除", self.削除)
        self.削除ボタン.setObjectName("deleteServer")
        横並び(枠, self.一覧, ボタン("新規追加", self.追加), self.削除ボタン, None)
        入力 = QFormLayout()
        枠.addLayout(入力)
        self.名前 = QLineEdit()
        self.住所 = QLineEdit()
        self.認証 = QComboBox()
        self.認証.addItems(["Windows 認証", "SQL Server 認証"])
        self.利用者 = QLineEdit()
        self.秘密 = QLineEdit()
        self.秘密.setEchoMode(QLineEdit.Password)
        self.本番 = チェックボックス("本番サーバー")
        本番欄, 横 = パネル(余白=0)
        横並び(横, self.本番, ヘルプボタン("本番サーバー",
            "本番サーバーと表示し、移行先の候補から除きます。\n\n権限設定では、試行時に確認します。\n変更の確定にはサーバーアドレスの入力が必要です。"), None)
        for 名, 欄 in (
            ("表示名", self.名前),
            ("アドレス", self.住所),
            ("", 本番欄),
            ("認証方法", self.認証),
            ("User Name", self.利用者),
            ("Password", self.秘密),
        ):
            入力.addRow(名, 欄)
        色欄, 横 = パネル(余白=0)
        self.色ボタン = 色候補((
            ("赤", "#ff2438"), ("オレンジ", "#ff8714"), ("黄", "#ffe600"), ("緑", "#25f565"),
            ("シアン", "#00ebff"), ("青", "#234bff"), ("紫", "#973aff"), ("ピンク", "#ff33bf"),
        ), self.色を選ぶ)
        self.カスタム = ボタン("カスタム…", self.色を指定)
        self.色コード = ラベル("")
        横並び(横, *self.色ボタン.values(), self.カスタム, self.色コード, None)
        入力.addRow("色", 色欄)
        self.信頼 = チェックボックス("サーバー証明書を信頼する")
        入力.addRow("", self.信頼)
        説明 = ラベル(
            "接続先は個人設定に保存されます。SQLパスワードはWindowsユーザーごとに暗号化して出力します。別のPCやユーザーで読み込んだ場合は再入力してください。",
            "muted",
        )
        説明.setWordWrap(True)
        枠.addWidget(説明)
        枠.addWidget(ラベル("db.スキーマ候補", "section"))
        self.候補 = QPlainTextEdit()
        self.候補.setPlaceholderText("DB.スキーマを1行に1件入力（空欄で既定値）")
        self.候補.setFixedHeight(90)
        枠.addWidget(self.候補)
        枠.addWidget(ラベル("権限ロール候補", "section"))
        self.ロール候補 = QPlainTextEdit()
        self.ロール候補.setPlaceholderText("権限ロール名を1行に1件入力")
        self.ロール候補.setFixedHeight(90)
        枠.addWidget(self.ロール候補)
        枠.addStretch()
        self.認証.currentIndexChanged.connect(self.認証を変更)
        self.一覧.currentIndexChanged.connect(self.選ぶ)
        self.名前.textEdited.connect(lambda 名: self.一覧.setItemText(self.番号, 名))
        self.番号 = -1
        self.行 = []

    def 色を指定(self):
        色 = QColorDialog.getColor(QColor(self.色), self, "サーバーの色を選択")
        if 色.isValid():
            self.色を選ぶ(色.name())

    def 色を選ぶ(self, value):
        self.色 = value.lower()
        色を表示(self.色ボタン, self.カスタム, self.色コード, self.色)
        接続色(self.一覧, self.番号, self.色)

    def 認証を変更(self):
        for 欄 in (self.利用者, self.秘密):
            欄.setEnabled(self.認証.currentIndex() == 1)

    def スキーマ一覧(self):
        return (
            list(dict.fromkeys(x.strip() for x in self.候補.toPlainText().splitlines() if x.strip())) or None
        )

    def ロール一覧(self):
        return list(dict.fromkeys(x.strip() for x in self.ロール候補.toPlainText().splitlines() if x.strip()))

    def 表示(self, 値, 候補=None, ロール候補=None):
        self.候補.setPlainText("\n".join(候補 or SQL候補("SQLスキーマ候補")))
        self.ロール候補.setPlainText("\n".join(SQL候補("SQL権限ロール候補") if ロール候補 is None else ロール候補))
        self.番号 = -1
        self.行 = [dict(x) for x in 値] if 値 else [asdict(s) for s in SQL設定()[0]]
        self.元 = [dict(x) for x in self.行]
        self.既定 = 値 is None
        self.一覧.clear()
        self.一覧.addItems([x["表示名"] for x in self.行])
        for i, x in enumerate(self.行):
            接続色(self.一覧, i, Server(**x).色)

    def 編集を反映(self):
        if self.番号 < 0:
            return
        前 = Server(**self.行[self.番号])
        SQL = self.認証.currentIndex() == 1
        利用者 = self.利用者.text().strip() if SQL else ""
        秘密 = 前.保護値 if SQL else ""
        if SQL and self.秘密.isModified():
            秘密 = 保護(self.秘密.text())
            self.秘密.setModified(False)
        elif SQL and (前.server != self.住所.text().strip() or 前.ユーザー != 利用者):
            秘密 = ""
        self.行[self.番号] = asdict(
            Server(
                self.住所.text().strip(),
                self.本番.isChecked(),
                self.信頼.isChecked(),
                "SQL" if SQL else "Windows",
                前.接続名,
                self.名前.text().strip(),
                利用者,
                秘密,
                self.色,
            )
        )

    def 選ぶ(self, i):
        if i < 0:
            return
        self.編集を反映()
        self.番号 = i
        s = Server(**self.行[i])
        self.削除ボタン.setEnabled(len(self.行) > 1)
        self.色を選ぶ(s.色)
        self.名前.setText(s.表示名)
        self.住所.setText(s.server)
        self.認証.setCurrentIndex(int(s.認証 == "SQL"))
        self.利用者.setText(s.ユーザー or "OAD\\" + getuser())
        self.秘密.clear()
        self.秘密.setModified(False)
        self.秘密.setPlaceholderText("保存済み（変更時のみ入力）" if s.保護値 else "")
        self.本番.setChecked(s.production)
        self.信頼.setChecked(s.trust_server_certificate)
        self.認証を変更()

    def 追加(self):
        n = 1
        while any(x["接続名"] == f"UserServer-{n}" for x in self.行):
            n += 1
        名前 = f"新しい接続 {n}"
        self.行.append(asdict(Server("", 接続名=f"UserServer-{n}", 表示名=名前)))
        self.一覧.addItem(名前)
        self.一覧.setCurrentIndex(len(self.行) - 1)
        self.名前.setFocus()
        self.名前.selectAll()

    def 削除(self):
        if len(self.行) <= 1:
            return
        i = self.番号
        説明 = (f"表示名　{self.名前.text()}\nアドレス　{self.住所.text()}\n"
              f"認証方法　{self.認証.currentText()}\n本番サーバー　{'はい' if self.本番.isChecked() else 'いいえ'}")
        if not 実行確認(self, "接続設定の削除", f"この接続設定を削除しますか？\n\n{説明}", 実行名="削除する"):
            return
        self.番号 = -1
        self.行.pop(i)
        self.一覧.removeItem(i)
        if self.番号 < 0:
            self.選ぶ(self.一覧.currentIndex())

    def 値(self):
        self.編集を反映()
        if self.既定 and self.元 == self.行:
            return None
        接続一覧(self.行)
        return [dict(x) for x in self.行]
