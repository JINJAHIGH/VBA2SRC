"""GUIとHTMLで共通の元ファイル情報。"""

from datetime import datetime
from pathlib import Path

from .file_content import 通常ファイル情報
from .formats import 対応拡張子


def 元ファイルの一覧(比較ファイル, 基準, 対象, モード, 対応=None):
    対応表 = []
    for 結果 in (基準, 対象):
        親 = 結果.パス
        元パス一覧 = set(結果.元ファイル情報)
        元パス一覧.update(明細[0].relative_to(親) for 明細 in 結果.処理明細 if 明細[0].is_relative_to(親))
        接頭辞 = {
            Path("Office抽出" if パス.suffix.lower() in 対応拡張子 else "通常ファイル") / パス: パス
            for パス in 元パス一覧
        } if モード == "自動" else {p: p for p in 元パス一覧}
        if 結果 is 対象 and 対応:
            for actual, alias in 対応.items():
                prefix = Path("Office抽出" if actual.suffix.lower() in 対応拡張子 else "通常ファイル") if モード == "自動" else Path()
                接頭辞[prefix / alias] = actual
        対応表.append((結果, 接頭辞))
    一覧 = {}
    for パス, 差分 in 比較ファイル.items():
        結果, 接頭辞 = 対応表[int(差分.右 is not None or 差分.左 is None and 差分.状態 != "削除")]
        if 結果.処理明細:
            元パス = パス
            if 接頭辞:
                元パス = next((接頭辞[候補] for 候補 in (パス, *パス.parents) if 候補 in 接頭辞), パス)
            日時, サイズ = 結果.元ファイル情報.get(元パス, (None, None))
        else:
            元パス = Path(対象.パス.name if 差分.左 is not None and 差分.右 is not None else 結果.パス.name)
            日時, サイズ = 結果.元ファイル情報.get(Path(結果.パス.name), (結果.更新日時, None))
        内容 = 差分.右 if 差分.右 is not None else 差分.左
        if サイズ is None and isinstance(内容, 通常ファイル情報):
            サイズ = 内容.バイト数
        分類 = int(元パス.suffix.lower() in 対応拡張子)
        一覧[パス] = ((分類, 元パス), datetime.fromisoformat(日時) if 日時 else None, サイズ)
    return 一覧


def ファイル種別(パス):
    拡張子 = パス.suffix.lower()
    if "Excelシート" in パス.parts or 拡張子 in (".xls", ".xlsx", ".xlsm", ".xlsb"):
        return "X", "#188356"
    if "VBAソース" in パス.parts or 拡張子 in (".bas", ".cls", ".frm", ".vba"):
        return "VB", "#6855b7"
    return {
        ".py": ("Py", "#3372a8"), ".pyw": ("Py", "#3372a8"),
        ".sql": ("SQL", "#0e7995"), ".json": ("{}", "#a56113"),
        ".js": ("JS", "#a56113"), ".ts": ("TS", "#2665bb"),
        ".ps1": (">_", "#2367b5"), ".csv": ("CSV", "#168067"),
        ".xml": ("<>", "#a84c29"), ".html": ("<>", "#bc4728"),
        ".md": ("M↓", "#596677"), ".txt": ("T", "#69788b"),
        ".docm": ("W", "#245da6"), ".accdb": ("A", "#a72b48"),
    }.get(拡張子, ("", ""))


def 一覧の表示名(項目):
    from .worksheet_compare import シート差分の種類

    表示名 = 項目.パス.name
    if 項目.種類 == シート差分の種類 and (項目.既存行 is None or 項目.左 is not None or 項目.右 is not None):
        左, 右 = 項目.左 or {}, 項目.右 or {}
        変更数 = sum(左.get(キー) != 右.get(キー) for キー in 左.keys() | 右.keys())
        名前 = 右.get("シート / シート名") or 左.get("シート / シート名")
        if 名前:
            表示名 = f"{名前}  {変更数}件"
        if 項目.注記:
            表示名 += "  比較不可あり" if 左 or 右 else "  比較不可"
    return 表示名
