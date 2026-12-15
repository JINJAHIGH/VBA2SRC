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
