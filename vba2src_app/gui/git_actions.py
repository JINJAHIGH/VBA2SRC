"""Git画面の履歴操作、ブランチ、タグ、行単位のステージ用のダイアログ。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QVBoxLayout,
)

from .. import git_operations as Git
from ..git_patch import 行をステージ, 行差分を取得
from ..git_repository import Gitエラー
from .widgets import ラベル, 実行キー


def コミット表示(指定):
    return 指定[:8] if len(指定) in (40, 64) and all(字 in "0123456789abcdefABCDEF" for 字 in 指定) else 指定


def コミット選択値(入力, 初期値):
    # 選択済みのコミットは、表示用の接頭辞が重複していても完全IDで実行する。
    return 初期値 if 入力 == コミット表示(初期値) else 入力


def 入力ダイアログ(親, タイトル, 入力一覧):
    画面 = QDialog(親)
    画面.setWindowTitle(タイトル)
    配置 = QFormLayout(画面)
    欄一覧 = []
    for 名前, 初期値, 複数行 in 入力一覧:
        if 複数行:
            欄 = QPlainTextEdit(初期値)
            欄.setFixedHeight(96)
        else:
            欄 = QLineEdit(初期値)
        配置.addRow(名前, 欄)
        欄一覧.append(欄)
    ボタン = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    ボタン.accepted.connect(画面.accept)
    ボタン.rejected.connect(画面.reject)
    配置.addRow(ボタン)
    for 欄 in 欄一覧:
        実行キー(欄, ボタン.button(QDialogButtonBox.StandardButton.Ok).click)
    画面.resize(500, 画面.sizeHint().height())
    if 画面.exec():
        return tuple(欄.toPlainText().strip() if isinstance(欄, QPlainTextEdit) else 欄.text().strip() for 欄 in 欄一覧)
    return None


class Git追加操作:
    def __init__(self, ページ, メニュー):
        self.ページ = ページ
        self.操作 = {}
        for 項目名, 処理 in (
            ("ファイル履歴…", self.ファイル履歴), ("2コミットを比較…", self.コミット比較),
            ("行を選んでステージ…", self.行を選ぶ), ("選択した変更を破棄…", self.破棄),
            ("", None), ("ローカルブランチ名を変更…", self.ブランチ名を変更),
            ("ローカルブランチを削除…", self.ブランチを削除),
            ("リモートブランチをチェックアウト…", self.リモートをチェックアウト),
            ("リモートブランチを削除…", self.リモートブランチを削除),
            ("タグを作成…", self.タグを作成), ("タグをPush…", self.タグを送信),
            ("", None), ("Revert…", lambda: self.コミットを適用("revert")),
            ("Cherry-pick…", lambda: self.コミットを適用("cherry-pick")),
            ("Amend…", self.Amend), ("Rebase…", self.Rebase),
            ("Squash…", self.Squash), ("Reset…", self.Reset),
        ):
            if 処理:
                self.操作[項目名] = メニュー.addAction(項目名, 処理)
            else:
                メニュー.addSeparator()

    def 利用状態を反映(self):
        ページ = self.ページ
        状態 = ページ.状態
        開始可能 = bool(状態 and not (状態.継続操作 or 状態.マージ中 or 状態.競合))
        履歴あり = bool(状態 and 状態.HEAD)
        ブランチ上 = bool(開始可能 and 履歴あり and 状態.ブランチ)
        変更 = ページ.選択したファイル() if ページ.タブ.currentIndex() == 0 else []
        リモートあり = 開始可能 and any(枝.参照.startswith("refs/remotes/") for 枝 in 状態.参照一覧)
        for 名前, 有効 in {
            "ファイル履歴…": 履歴あり, "2コミットを比較…": 履歴あり,
            "行を選んでステージ…": 開始可能 and len(変更) == 1 and 変更[0].未ステージ is not None,
            "選択した変更を破棄…": 開始可能 and bool(変更),
            "ローカルブランチ名を変更…": 開始可能 and 履歴あり,
            "ローカルブランチを削除…": bool(開始可能 and Git.ローカル削除候補(状態)),
            "リモートブランチをチェックアウト…": リモートあり, "リモートブランチを削除…": リモートあり,
            "タグを作成…": 履歴あり, "タグをPush…": bool(状態 and 状態.リモート一覧),
            "Revert…": ブランチ上, "Cherry-pick…": ブランチ上, "Amend…": ブランチ上,
            "Rebase…": ブランチ上, "Squash…": ブランチ上, "Reset…": ブランチ上,
        }.items():
            self.操作[名前].setEnabled(有効)

    def 操作する(self, 名前, 処理, *, 変更へ=False, 取得する=False):
        self.ページ.リポジトリを操作(f"{名前}を実行しています…", 処理, 変更タブへ=変更へ,
                          成功案内=f"{名前}が完了しました。", 取得する=取得する)

    def コミットの初期値(self, 代替="HEAD"):
        ページ = self.ページ
        項目 = ページ.履歴一覧.currentItem() if ページ.タブ.currentIndex() == 1 else None
        return 項目.data(Qt.ItemDataRole.UserRole).ID if 項目 else 代替

    def 枝を選ぶ(self, 名前, 枝一覧):
        if not 枝一覧:
            self.ページ.通知する("選択できるブランチがありません。")
            return None
        表示 = {枝.表示名: 枝 for 枝 in 枝一覧}
        値, OK = QInputDialog.getItem(self.ページ.画面, 名前, "対象ブランチ", tuple(表示), editable=False)
        return 表示[値] if OK else None

    def ローカル枝を選ぶ(self, 名前, *, 変更対象=False):
        状態 = self.ページ.状態
        枝一覧 = Git.ローカル削除候補(状態) if 変更対象 else (
            枝 for 枝 in 状態.参照一覧 if 枝.参照.startswith("refs/heads/")
        )
        return self.枝を選ぶ(名前, tuple(枝一覧))

    def ファイル履歴(self):
        ページ = self.ページ
        初期値 = ""
        if ページ.タブ.currentIndex() == 0:
            選択 = ページ.選択したファイル()
            if len(選択) == 1:
                初期値 = 選択[0].パス
        elif ページ.タブ.currentIndex() == 1 and ページ.履歴ファイル.currentItem():
            初期値 = ページ.履歴ファイル.currentItem().data(Qt.ItemDataRole.UserRole).パス
        値 = 入力ダイアログ(ページ.画面, "ファイル履歴", (("ファイルの相対パス", 初期値, False), ("履歴の開始点", "HEAD", False)))
        if 値:
            パス, 開始 = 値
            リポジトリ = ページ.リポジトリ
            ページ.処理する("ファイル履歴を読んでいます…", lambda: Git.ファイル履歴(リポジトリ, 開始, パス),
                         lambda 履歴: ページ.検索履歴を表示(履歴, f"{開始} · {パス}"))

    def コミット比較(self):
        ページ = self.ページ
        初期値 = self.コミットの初期値()
        値 = 入力ダイアログ(ページ.画面, "2コミットを比較", (
            ("比較元のコミット", "HEAD^", False), ("比較先のコミット", コミット表示(初期値), False),
        ))
        if 値:
            リポジトリ = ページ.リポジトリ
            左, 右 = 値[0], コミット選択値(値[1], 初期値)
            ページ.処理する("2コミットを比較しています…", lambda: Git.コミットを比較(リポジトリ, 左, 右),
                         lambda 比較: ページ.任意の比較を表示(*比較))

    def 行を選ぶ(self):
        ページ = self.ページ
        状態, リポジトリ = ページ.状態, ページ.リポジトリ
        変更 = ページ.選択したファイル()[0].未ステージ

        def 完了(差分):
            画面 = QDialog(ページ.画面)
            画面.setWindowTitle("行を選んでステージ")
            配置 = QVBoxLayout(画面)
            配置.addWidget(ラベル(差分.パス, "section"))
            一覧 = QListWidget()
            一覧.setAccessibleName("ステージする行")
            for 番号, 記号, 行番号, 内容 in 差分.選択欄():
                項目 = QListWidgetItem(f"{記号}  {行番号:>5}  {内容}")
                項目.setData(Qt.ItemDataRole.UserRole, 番号)
                項目.setCheckState(Qt.CheckState.Unchecked)
                一覧.addItem(項目)
            配置.addWidget(一覧)
            ボタン = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            実行 = ボタン.button(QDialogButtonBox.StandardButton.Ok)
            実行.setText("選択した行をステージ")
            実行.setEnabled(False)
            ボタン.accepted.connect(画面.accept)
            ボタン.rejected.connect(画面.reject)
            配置.addWidget(ボタン)

            def 選択行():
                return [一覧.item(i).data(Qt.ItemDataRole.UserRole) for i in range(一覧.count())
                        if 一覧.item(i).checkState() == Qt.CheckState.Checked]

            一覧.itemChanged.connect(lambda _: 実行.setEnabled(bool(選択行())))
            画面.resize(760, 450)
            if 画面.exec():
                選択 = 選択行()
                self.操作する("行単位のステージ", lambda r: 行をステージ(r, 状態, 変更, 差分, 選択), 変更へ=True)

        ページ.処理する("ステージできる行を読み込んでいます…", lambda: 行差分を取得(リポジトリ, 状態, 変更), 完了)

    def 破棄(self):
        ページ = self.ページ
        選択, 状態 = ページ.選択した変更(), ページ.状態
        種類 = ("作業ツリーの変更のみ", "ステージも含めてHEADに戻す")
        if not any(分類 == "未ステージ" for 分類, _ in 選択):
            種類 = 種類[1:]
        値, OK = QInputDialog.getItem(ページ.画面, "変更の破棄", "破棄する範囲", 種類, editable=False)
        if not OK:
            return
        ステージも = 値.startswith("ステージ")
        パス = list(dict.fromkeys(パス for 分類, 変更 in 選択 if ステージも or 分類 == "未ステージ"
                               for パス in 変更.操作パス))
        対象 = "\n".join(パス[:12]) + (f"\nほか {len(パス) - 12} 件" if len(パス) > 12 else "")
        if パス and ページ.確認する("変更を破棄", f"{値}\n\n{対象}\n\n未追跡の対象ファイルは削除されます。実行しますか？"):
            self.操作する("変更の破棄", lambda r: Git.変更を破棄(r, 状態, 選択, ステージも), 変更へ=True)

    def ブランチ名を変更(self):
        ページ = self.ページ
        枝 = self.ローカル枝を選ぶ("ブランチ名の変更")
        if 枝:
            名前, OK = QInputDialog.getText(ページ.画面, "ブランチ名の変更", "新しい名前", text=枝.参照.removeprefix("refs/heads/"))
            状態 = ページ.状態
            if OK and 名前.strip():
                self.操作する("ブランチ名の変更", lambda r: Git.ローカルブランチを変更(r, 状態, 枝, 名前.strip()))

    def ブランチを削除(self):
        ページ = self.ページ
        枝 = self.ローカル枝を選ぶ("ブランチの削除", 変更対象=True)
        if not 枝:
            return
        選択 = ("追跡先（未設定時はHEAD）にマージ済みなら削除", "未マージでも強制削除")
        値, OK = QInputDialog.getItem(ページ.画面, "ブランチの削除", "削除方法", 選択, editable=False)
        状態 = ページ.状態
        if OK and ページ.確認する("ローカルブランチを削除", f"{枝.表示名}\n{値}を実行しますか？"):
            self.操作する("ブランチの削除", lambda r: Git.ローカルブランチを変更(r, 状態, 枝, 強制=値 == 選択[1]))

    def リモートをチェックアウト(self):
        ページ = self.ページ
        状態 = ページ.状態
        枝 = self.枝を選ぶ("リモートブランチをチェックアウト", [b for b in 状態.参照一覧 if b.参照.startswith("refs/remotes/")])
        if 枝:
            _, 既定 = Git.リモート参照の内訳(枝, 状態.リモート一覧)
            名前, OK = QInputDialog.getText(ページ.画面, "リモートブランチをチェックアウト", "ローカルブランチ名", text=既定)
            if OK and 名前.strip():
                self.操作する("リモートブランチのチェックアウト",
                        lambda r: Git.リモートをチェックアウト(r, 状態, 枝, 名前.strip()), 取得する=True)

    def リモートブランチを削除(self):
        ページ = self.ページ
        状態 = ページ.状態
        枝 = self.枝を選ぶ("リモートブランチの削除", [b for b in 状態.参照一覧 if b.参照.startswith("refs/remotes/")])
        if not 枝 or not ページ.リポジトリの場所が有効():
            return
        try:
            削除先 = Git.リモート削除先を読む(ページ.リポジトリ, 状態, 枝)
        except Gitエラー as 例外:
            ページ.通知する(str(例外), 水準="ERROR")
            return
        名前 = 削除先.参照.removeprefix("refs/heads/")
        if ページ.確認する("リモートブランチを削除", f"共有リモート「{削除先.リモート}」のブランチ「{名前}」を削除しますか？"):
            ページ.リポジトリを操作("リモートブランチを削除しています…",
                               lambda r: Git.リモートブランチを削除(r, 状態, 枝, 確認した削除先=削除先),
                               失敗案内="リモートブランチの削除に失敗しました。")

    def タグを作成(self, 対象=None):
        ページ = self.ページ
        初期値 = 対象 or self.コミットの初期値()
        値 = 入力ダイアログ(ページ.画面, "タグを作成", (
            ("タグ名", "", False), ("対象コミット", コミット表示(初期値), False), ("注釈（任意）", "", True),
        ))
        if 値:
            名前, 入力, 注釈 = 値
            self.操作する("タグ作成", lambda r: Git.タグを作成(r, 名前, コミット選択値(入力, 初期値), 注釈))

    def タグを送信(self):
        ページ = self.ページ
        リポジトリ = ページ.リポジトリ

        def 完了(一覧):
            if not 一覧:
                ページ.通知する("Pushできるタグがありません。")
                return
            名前 = {f"{タグ.名前}  ·  {タグ.ID[:8]}  {タグ.件名}": タグ for タグ in 一覧}
            値, OK = QInputDialog.getItem(ページ.画面, "タグをPush", "タグ", tuple(名前), editable=False)
            if not OK:
                return
            送信先, OK = QInputDialog.getItem(ページ.画面, "タグをPush", "送信先", ページ.状態.リモート一覧, editable=False)
            if OK:
                self.操作する("タグのPush", lambda r: Git.タグを送信(r, 名前[値], 送信先))

        ページ.処理する("タグを読み込んでいます…", lambda: Git.タグ一覧(リポジトリ), 完了)

    def コミットを適用(self, 操作, 対象=None):
        ページ = self.ページ
        状態, リポジトリ = ページ.状態, ページ.リポジトリ
        名前 = Git.継続できる操作[操作]
        指定 = 対象
        if 指定 is None:
            初期値 = self.コミットの初期値()
            入力, OK = QInputDialog.getText(ページ.画面, 名前, "対象コミット", text=コミット表示(初期値))
            if not OK or not 入力.strip():
                return
            指定 = コミット選択値(入力.strip(), 初期値)

        def 読む():
            ID = Git.コミットを解決(リポジトリ, 指定)
            return ID, Git.親を読む(リポジトリ, ID)

        def 完了(応答):
            ID, 親 = 応答
            親番号 = None
            if len(親) > 1:
                選択肢 = [f"親 {番号}　{値[:8]}" for 番号, 値 in enumerate(親, 1)]
                選択, OK = QInputDialog.getItem(ページ.画面, 名前, "変更の基準にする親", 選択肢, editable=False)
                if not OK:
                    return
                親番号 = 選択肢.index(選択) + 1
            if ページ.確認する(名前, f"コミット {ID[:8]} を対象に、現在のブランチで {名前} を実行しますか？"):
                self.操作する(名前, lambda r: Git.選択コミットを適用(r, 状態, ID, 操作, 親番号), 変更へ=True)

        ページ.処理する("コミットを確認しています…", 読む, 完了)

    def Amend(self):
        ページ = self.ページ
        状態 = ページ.状態
        値 = 入力ダイアログ(ページ.画面, "Amend", (("新しいメッセージ（空欄は元のまま）", "", True),))
        if 値 and ページ.確認する("直前のコミットを修正", f"{状態.HEAD[:8]} を書き換え、現在ステージ済みの変更も含めますか？"):
            self.操作する("Amend", lambda r: Git.直前のコミットを修正(r, 状態, 値[0]), 変更へ=True)

    def Rebase(self):
        ページ = self.ページ
        状態 = ページ.状態
        枝 = self.枝を選ぶ("Rebase", [枝 for 枝 in 状態.参照一覧 if 枝.参照 != f"refs/heads/{状態.ブランチ}"])
        if 枝 and ページ.確認する("Rebase", f"{状態.ブランチ} のコミットを {枝.表示名} の上に積み直しますか？"):
            self.操作する("Rebase", lambda r: Git.リベース(r, 状態, 枝), 変更へ=True)

    def Squash(self):
        ページ = self.ページ
        状態 = ページ.状態
        開始 = self.コミットの初期値("HEAD^")
        初期値 = "HEAD^" if 開始 == 状態.HEAD else 開始
        値 = 入力ダイアログ(ページ.画面, "Squash", (
            ("まとめる最初のコミット", コミット表示(初期値), False), ("新しいコミットメッセージ", "", True),
        ))
        if 値 and ページ.確認する("Squash", f"{値[0]} から現在のHEADまでのコミットをまとめますか？"):
            self.操作する("Squash", lambda r: Git.コミットをまとめる(r, 状態, コミット選択値(値[0], 初期値), 値[1]), 変更へ=True)

    def Reset(self, 対象=None):
        ページ = self.ページ
        状態 = ページ.状態
        if 対象 is None:
            初期値 = self.コミットの初期値()
            入力, OK = QInputDialog.getText(ページ.画面, "Reset", "戻す先のコミット", text=コミット表示(初期値))
            if not OK or not 入力.strip():
                return
            対象 = コミット選択値(入力.strip(), 初期値)
        選択肢 = ("Soft（HEADのみ）", "Mixed（HEADとステージ）", "Hard（HEAD、ステージ、作業ファイル）")
        値, OK = QInputDialog.getItem(ページ.画面, "Reset", "変更する範囲", 選択肢, editable=False)
        if OK and ページ.確認する("Reset", f"{コミット表示(対象)} に {値} で戻しますか？\nHardでは対象と衝突する未追跡ファイルも失われます。"):
            self.操作する("Reset", lambda r: Git.リセット(r, 状態, 対象, 値.partition("（")[0].lower()), 変更へ=True)
