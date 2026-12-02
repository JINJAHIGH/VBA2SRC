"""Office入力の拡張子と、比較条件で使用する選択肢。"""

対応拡張子 = frozenset(
    ".xlsx .xlsm .xls .xla .xlsb .xltm .xlam .xltx .docx .docm .dotx .dotm .doc .dot .accdb .mdb".split()
)
比較モード一覧 = ("自動", "Officeファイル", "通常ファイル")
