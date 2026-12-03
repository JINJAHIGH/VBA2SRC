"""画面とHTMLで共通の順序と行番号で差分を表示する。"""

from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from .batch import 差分行, 情報の種類, 比較に使う内容, 比較対象一覧
from .file_content import 表示内容を取得


@dataclass(frozen=True)
class 差分項目:
    パス: Path
    状態: str
    種類: str
    左: object = None
    右: object = None
    既存行: tuple | None = None
    注記: str = ""

    def 行を列挙(自身):
        if 自身.既存行 is not None:
            yield from 自身.既存行
        else:
            左, 右 = 表示内容を取得(自身.左, 自身.右)
            yield from 表示行(左, 右, 自身.状態)


def 差分一覧を取得(記録, 基準, 対象):
    if 記録.旧版差分 is not None:
        return 記録.旧版差分.get((基準, 対象), {})
    左, 右 = 比較に使う内容(記録.結果[基準], 記録.結果[対象])
    return 内容から差分を作成(左, 右, 同一を含む=True)


def 内容から差分を作成(左, 右, *, 同一を含む=False):
    差分 = {}
    for パス, 状態 in 比較対象一覧(左, 右, 同一を含む=同一を含む):
        旧, 新 = 左.get(パス), 右.get(パス)
        種類 = {情報の種類(パス, 内容) for 内容 in (旧, 新) if 内容 is not None}
        分類 = "バイナリファイル" if "バイナリファイル" in 種類 else 情報の種類(パス, 旧 if 旧 is not None else 新)
        差分[パス] = 差分項目(パス, 状態, 分類, 旧, 新)
    return 差分


def 表示行(左, 右, 状態):
    JSON = isinstance(左, dict) or isinstance(右, dict)
    行一覧 = 差分行(左, 右, 同一の項目を含む=状態 == "同一")
    yield from 明細行を整形(行一覧, 項目表示=JSON)


def 明細行を整形(行一覧, *, 項目表示=False):
    if 項目表示:
        for 種類, 項目, 旧値, _, 新値 in 行一覧:
            yield "項目", "", "", 項目
            if 種類 == "同一":
                for 行 in 旧値.split("\n"):
                    yield 種類, "", "", 行
            else:
                for 差分, 値 in (("削除", 旧値), ("追加", 新値)):
                    if 種類 in (差分, "変更"):
                        for 行 in 値.split("\n"):
                            yield 差分, "", "", 行
        return
    for 種類, グループ in groupby(行一覧, key=lambda 行: 行[0]):
        if 種類 == "同一":
            for _, 旧番号, 内容, 新番号, _ in グループ:
                yield 種類, 旧番号, 新番号, 内容
            continue
        行グループ = list(グループ)
        for _, 旧番号, 内容, _, _ in 行グループ:
            if 旧番号:
                yield "削除", 旧番号, "", 内容
        for _, _, _, 新番号, 内容 in 行グループ:
            if 新番号:
                yield "追加", "", 新番号, 内容
