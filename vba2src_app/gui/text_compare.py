"""編集内容とコメントをメモリ内だけで扱う分割比較。"""

from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QMessageBox, QVBoxLayout, QWidget

from ..batch import 抽出項目
from ..comparison_store import 比較日時を取得, 比較記録
from ..diff_rows import 差分一覧を取得
from ..output import テキストを保存
from ..paths import HTML出力名, 出力ファイル名
from .batch_window import 一括画面
from .output_dialog import run_export
from .syntax import 言語の拡張子
from .widgets import ボタン


class テキスト比較(一括画面):
    パス = Path("テキスト比較")

    def __init__(self, app):
        QWidget.__init__(self)
        self.アプリ = app
        self.比較組 = (0, 1)
        self.表示パス = None
        self.比較ファイル = {}
        self.検索表示パス = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.クリアボタン = ボタン("クリア", self.クリア)
        self.比較画面を作成(layout, 一時=True, テキスト出力=self.ファイルを出力)
        self.差分一覧.hide()
        self.全件.setChecked(False)
        self.差分.表示を切り替える()
        self.差分.巡回を設定(lambda: self.パス, lambda: False)
        self.表示区切り.hide()
        self.差分.表示モードボタン.hide()
        self.差分.操作バー.layout().addWidget(self.クリアボタン)
        self.クリアボタン.setToolTip("入力とコメントをすべて消去します。")
        self.更新待ち = QTimer(self, interval=180, singleShot=True)
        self.更新待ち.timeout.connect(self.更新)
        self.ファイルコメント.hide()
        self.入力 = self.差分.左右コード
        self.差分.編集時更新 = self.更新確定
        for editor, label in zip(self.入力, ("変更前", "変更後"), strict=True):
            editor.setReadOnly(False)
            editor.setPlaceholderText(label + "のテキストを入力または貼り付け")
            editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            editor.編集時更新 = self.更新確定
            editor.document().contentsChange.connect(self.変更予約)
        self.クリア()

    def 変更予約(self, position, removed, added):
        if removed or added:
            self.更新待ち.start()

    def 更新確定(self):
        if self.更新待ち.isActive():
            self.更新()

    def クリア(self):
        for editor in self.入力:
            editor.clear()
        self.差分.コード.固定.clear()
        self.結果 = [抽出項目(Path(name), None, "成功", "", {}, {}) for name in ("変更前", "変更後")]
        self.記録 = 比較記録(None, None, "テキスト比較", self.結果)
        self.更新()

    def 更新(self):
        self.更新待ち.stop()
        self.検索窓.条件変更()
        for item, editor in zip(self.結果, self.入力, strict=True):
            text = editor.toPlainText()
            old = item.比較内容.get(self.パス, "")
            if text != old and self.記録.コメント:
                self.コメントを移動(editor.側, old.splitlines(), text.splitlines())
            item.比較内容 = {self.パス: text}
        self.記録.日時 = 比較日時を取得()
        self.比較ファイル = 差分一覧を取得(self.記録, *self.比較組)
        self.元ファイル = {self.パス: ((0, self.パス), None, None)}
        self.ファイル絞り込み.対象を設定(self.元ファイル)
        self.表示パス = None
        self.一覧を表示()
        self.差分.表示モードボタン.hide()

        for editor in self.入力:
            editor.構文強調.rehighlight()
        self.更新待ち.stop()

    def コメントを移動(self, side, before, after):
        # 挿入・削除に追従し、削除された行への参照を残さない。
        mapping = {}
        for tag, start, end, dest, stop in SequenceMatcher(None, before, after).get_opcodes():
            if tag in ("equal", "replace"):
                mapping.update(zip(range(start + 1, end + 1), range(dest + 1, stop + 1)))
        comments = {}
        for ref, comment in self.記録.コメント.items():
            if ref.side == side:
                end = ref.end_line or ref.line
                if ref.line not in mapping or end not in mapping:
                    continue
                start, stop = mapping[ref.line], mapping[end]
                ref = replace(ref, line=start, end_line=stop if ref.end_line else None,
                              start_column=min(ref.start_column, len(after[start-1])) if ref.start_column else ref.start_column,
                              end_column=min(ref.end_column, len(after[stop-1])) if ref.end_column else ref.end_column)
            comments[ref] = comment
        self.記録.コメント = comments

    def 一覧を表示(self, *_):
        self.表示ファイル = [self.パス]
        self.差分一覧.更新([(self.パス, self.パス.name, self.比較ファイル[self.パス].状態, None)])
        self.差分を表示(self.パス)
        self.コメント一覧を更新()

    def ファイルを出力(self, folder=None):
        self.更新確定()
        拡張子 = 言語の拡張子(self.差分.言語.text())
        本文 = [欄.toPlainText() for 欄 in self.入力]
        if folder is None:
            folder = QFileDialog.getExistingDirectory(self, "出力先フォルダを選択", self.アプリ.設定.保存先 or "")
        if not folder:
            return
        出力先 = Path(folder)
        設定 = self.アプリ.設定
        一覧 = [出力先 / 出力ファイル名(名前, 書式, 拡張子)
              for 名前, 書式 in (("変更前", 設定.テキスト変更前名), ("変更後", 設定.テキスト変更後名))]
        if 一覧[0] == 一覧[1]:
            return self.アプリ.状態を表示("変更前と変更後の出力名を別々に設定してください。", 水準="ERROR")
        if any(p.is_dir() for p in 一覧):
            self.アプリ.状態を表示("同じ名前のフォルダがあるため出力できません。", 水準="ERROR")
            return
        既存 = [p for p in 一覧 if p.exists()]
        if 既存:
            名前 = "\n".join(p.name for p in 既存)
            if QMessageBox.question(self, "上書きの確認", f"次のファイルを上書きしますか？\n{名前}",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return

        def 保存():
            # 両方の書き込みが終わってから配置。確認後に作られたファイルは上書きしない。
            with TemporaryDirectory(dir=出力先) as 作業:
                for パス, 内容 in zip(一覧, 本文, strict=True):
                    テキストを保存(Path(作業) / パス.name, 内容)
                for パス in 一覧:
                    一時 = Path(作業) / パス.name
                    if パス in 既存:
                        一時.replace(パス)
                    else:
                        一時.rename(パス)
            return 出力先

        self.アプリ.処理を開始("テキストを出力しています…", 保存,
                         lambda path: self.アプリ.状態を表示(f"出力しました。 {path}", 通知=True))

    def HTMLを出力(self, folder=None):
        from ..comparison_export import export_html

        self.更新()
        settings = self.アプリ.設定
        record = 比較記録(None, self.記録.日時, "テキスト比較",
                      [抽出項目(i.パス, None, "成功", "", i.比較内容.copy(), {}) for i in self.結果],
                      コメント=self.記録.コメント.copy(), テキスト言語=self.差分.言語.text())

        def write(root, modules, logs):
            return export_html(root, settings, record, self.比較組, True, self.パス)

        run_export(self.アプリ, True, folder, settings.保存先 or "", HTML出力名(record.結果[0].パス.name, settings.テキストHTML名), False, write, save_file=True)
