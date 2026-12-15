"""画面とHTMLで共通の順序と行番号で差分を表示する。"""

from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import groupby, takewhile, zip_longest
from pathlib import Path

from .batch import 差分行, 情報の種類, 比較に使う内容, 比較対象一覧
from .file_content import 表示内容を取得, 通常ファイル情報
from .worksheet import シート一覧パス
from .worksheet_compare import シート差分の種類, シート差分を列挙, シート項目順

タブ桁数 = 4
変更の種類 = {"追加", "削除"}
空き行 = ("空き", "", "", "")


def 変更ブロック(行一覧):
    return [
        番号 for 番号, 行 in enumerate(行一覧)
        if 行[0] in 変更の種類 and (番号 == 0 or 行一覧[番号 - 1][0] not in 変更の種類)
    ]


def 差分のみの行番号(行一覧):
    見出し = None
    for 番号, (種類, *_) in enumerate(行一覧):
        if 種類 == "項目":
            見出し = 番号
            if 番号 + 1 == len(行一覧) or 行一覧[番号 + 1][0] == "項目":
                # 比較不可などの注記には値の行がない。
                yield 番号
                見出し = None
        elif 種類 in 変更の種類:
            if 見出し is not None:
                yield 見出し
                見出し = None
            yield 番号


def 変更文字の範囲(旧, 新):
    開始 = 0
    while 開始 < min(len(旧), len(新)) and 旧[開始] == 新[開始]:
        開始 += 1
    終端 = 0
    while 終端 < min(len(旧), len(新)) - 開始 and 旧[-1 - 終端] == 新[-1 - 終端]:
        終端 += 1
    旧終了, 新終了 = len(旧) - 終端, len(新) - 終端
    旧中間, 新中間 = 旧[開始:旧終了], 新[開始:新終了]
    # 巨大な1行でも比較画面を長時間止めない。共通する先頭と末尾は強調から除く。
    if len(旧中間) * len(新中間) > 4_000_000:
        yield 開始, 旧終了, 開始, 新終了
        return
    for 種類, 旧開始, 旧終了, 新開始, 新終了 in SequenceMatcher(
        None, 旧中間, 新中間, autojunk=False,
    ).get_opcodes():
        if 種類 != "equal":
            yield 旧開始 + 開始, 旧終了 + 開始, 新開始 + 開始, 新終了 + 開始


@dataclass(frozen=True)
class 差分表示行:
    # 左右の各セルは全文表示の行番号（0起点）を持つ。空きセルは None。
    全行: list
    統合番号: list[int | None]
    左右: list[tuple[int | None, int | None]]
    文字差分: dict[int, list[tuple[int, int]]]

    def 元の行(self, 列):
        return [self.統合番号[組[列]] if 組[列] is not None else None for 組 in self.左右]

    def 側の行(self, 列):
        for 組 in self.左右:
            番号 = 組[列]
            if 番号 is None:
                yield 空き行
                continue
            種類, 旧, 新, 本文 = self.全行[番号]
            yield (種類, 旧, "", 本文) if 列 == 0 else (種類, "", 新, 本文)


def 差分を整列(行一覧, 項目=None):
    全行, 統合番号 = 項目.全文の行(行一覧) if 項目 else (行一覧, list(range(len(行一覧))))
    左右 = []
    文字差分 = {}
    for 変更, グループ in groupby(enumerate(全行), key=lambda 項目: 項目[1][0] in 変更の種類):
        if not 変更:
            for 番号, 行 in グループ:
                次の種類 = 全行[番号 + 1][0] if 番号 + 1 < len(全行) else ""
                左, 右 = 番号, 番号
                if 行[0] == "項目" and 次の種類 in 変更の種類:
                    # 項目全体の追加・削除では、見出しも存在する側だけに置く。
                    終了 = 番号 + 1
                    while 終了 < len(全行) and 全行[終了][0] == 次の種類:
                        終了 += 1
                    if 終了 == len(全行) or 全行[終了][0] == "項目":
                        左, 右 = (番号, None) if 次の種類 == "削除" else (None, 番号)
                左右.append((左, 右))
            continue
        削除, 追加 = [], []
        for 番号, 行 in グループ:
            (削除 if 行[0] == "削除" else 追加).append(番号)
        for 左, 右 in zip_longest(削除, 追加):
            左右.append((左, 右))
            if 左 is None or 右 is None:
                continue
            旧, 新 = 全行[左][3], 全行[右][3]
            左, 右 = 統合番号[左], 統合番号[右]
            for 旧開始, 旧終了, 新開始, 新終了 in 変更文字の範囲(旧, 新):
                if 旧開始 < 旧終了:
                    文字差分.setdefault(左, []).append((旧開始, 旧終了))
                if 新開始 < 新終了:
                    文字差分.setdefault(右, []).append((新開始, 新終了))
    return 差分表示行(全行, 統合番号, 左右, 文字差分)


@dataclass(frozen=True)
class 差分項目:
    パス: Path
    状態: str
    種類: str
    左: object = None
    右: object = None
    既存行: tuple | None = None
    注記: str = ""

    def 行を列挙(self, *, シート全行=True):
        if self.既存行 is not None:
            yield from self.既存行
        elif self.種類 == シート差分の種類:
            if self.注記:
                for 行 in self.注記.splitlines():
                    yield "項目", "", "", 行
            行一覧 = sorted(差分行(self.左 or {}, self.右 or {}, 同一の項目を含む=シート全行), key=lambda 行: シート項目順(行[1]))
            yield from 明細行を整形(行一覧, 項目表示=True)
        else:
            左, 右 = 表示内容を取得(self.左, self.右)
            yield from 表示行(左, 右, self.状態)

    def 全文の行(self, 行一覧):
        左, 右 = 表示内容を取得(self.左, self.右)
        統合番号 = list(range(len(行一覧)))
        シート = self.種類 == シート差分の種類
        if (self.状態 == "同一" and not シート) or not (isinstance(左, dict) or isinstance(右, dict)):
            return 行一覧, 統合番号
        項目番号 = {行[3]: 番号 for 番号, 行 in enumerate(行一覧) if 行[0] == "項目"}
        明細 = 差分行(左, 右, 同一の項目を含む=True)
        注記 = []
        if シート:
            明細 = sorted(明細, key=lambda 行: シート項目順(行[1]))
            見出し = {キー for _, キー, *_ in 明細}
            注記 = list(takewhile(lambda 行: 行[0] == "項目" and 行[3] not in 見出し, 行一覧))
        内容 = list(明細行を整形(明細, 項目表示=True))
        全行 = [*注記, *内容]
        対応 = list(range(len(注記)))
        元 = None
        for 行 in 内容:
            if 行[0] == "項目":
                元 = 項目番号.get(行[3])
            対応.append(元)
            if 元 is not None:
                元 += 1
        # 改行コードやBOMだけが異なるテキストでは、ハッシュに加えて本文も左右に表示する。
        if all(isinstance(版, 通常ファイル情報) and 版.本文 is not None for 版 in (self.左, self.右)):
            全行.append(("項目", "", "", "ファイル内容"))
            対応.append(None)
            for 番号, 本文 in enumerate(self.左.本文.splitlines(), 1):
                全行.append(("同一", 番号, 番号, 本文))
                対応.append(None)
        return 全行, 対応


def 差分一覧を取得(記録, 基準, 対象):
    if 記録.旧版差分 is not None:
        return 記録.旧版差分.get((基準, 対象), {})
    from .folder_match import 対応を反映

    左, 右 = 比較に使う内容(記録.結果[基準], 対応を反映(記録, 基準, 対象))
    return 抽出内容の差分(左, 右, 同一を含む=True, シート=記録.モード != "通常ファイル")


def 抽出内容の差分(左, 右, *, 同一を含む=False, シート=True, 存在しない版=(False, False)):
    目次一覧 = sorted(
        パス for パス in 左.keys() | 右.keys()
        if シート and パス.parts[-2:] == シート一覧パス.parts
        and isinstance(左.get(パス, 右.get(パス)), str)
    )
    if not 目次一覧:
        return 内容から差分を作成(左, 右, 同一を含む=同一を含む)
    除外 = {パス.parent for パス in 目次一覧}
    差分 = 内容から差分を作成(
        {パス: 内容 for パス, 内容 in 左.items() if 除外.isdisjoint(パス.parents)},
        {パス: 内容 for パス, 内容 in 右.items() if 除外.isdisjoint(パス.parents)},
        同一を含む=同一を含む,
    )
    for 目次 in 目次一覧:
        try:
            シート一覧 = list(シート差分を列挙(左, 右, 目次, 存在しない版))
        except (KeyError, ValueError, TypeError, AttributeError):
            シート一覧 = [(目次, None, None, "シート一覧を読み込めません。")]
        for パス, 旧, 新, 注記 in シート一覧:
            状態 = (
                "同一" if 旧 == 新 and not 注記 else "追加" if 旧 is None and 新 is not None
                else "削除" if 新 is None and 旧 is not None else "変更"
            )
            if 同一を含む or 状態 != "同一":
                差分[パス] = 差分項目(パス, 状態, シート差分の種類, 旧, 新, 注記=注記)
    return 差分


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
