"""ブックの取得状態を考慮して、ワークシートを構造化差分に変換する。"""

import json
from collections import Counter, defaultdict
from pathlib import Path

from .paths import 保存名割当器
from .worksheet import JSONLを読む, JSON行, シート一覧パス, セル値を表示, セル順, 取得済み

シート差分の種類 = "Excelシート"


def 目次を読む(本文):
    if 本文 is None:
        return {"取得状態": "未取得（オプションがオフ、または旧版の結果）", "シート一覧": []}
    目次 = json.loads(本文)
    if 目次.get("スキーマバージョン") != 1:
        raise ValueError("シート一覧の形式に対応していません。")
    return 目次


def シート内容を読む(本文を読む, 保存先, 種類):
    パス = Path(保存先)
    if パス.parent != シート一覧パス.parent or パス.name in {"", "..", "."} or パス.drive:
        raise ValueError("シートの保存先が不正です。")
    return JSONLを読む(本文を読む(パス / f"{種類}.jsonl"))


def シートを対応付ける(左, 右):
    右名前 = {行["シート名"].casefold(): 行 for 行 in 右}
    残り左 = []
    for 行 in 左:
        対応 = 右名前.pop(行["シート名"].casefold(), None)
        if 対応 is not None:
            yield 行, 対応
        else:
            残り左.append(行)
    左コード = Counter(行["コードネーム"] for 行 in 左)
    右コード = Counter(行["コードネーム"] for 行 in 右)
    右候補 = {
        行["コードネーム"]: 行 for 行 in 右名前.values()
        if 行["コードネーム"] and 右コード[行["コードネーム"]] == 1
    }
    for 行 in 残り左:
        コード = 行["コードネーム"]
        対応 = 右候補.get(コード) if 左コード[コード] == 1 else None
        if 対応 is not None:
            del 右名前[対応["シート名"].casefold()]
        yield 行, 対応
    for 行 in 右名前.values():
        yield None, 行


def 項目を比較用に変換(内容, 親, 行, 取得項目):
    if 行 is None:
        return None

    def 本文を読む(パス):
        return 内容[親 / パス]

    比較 = {f"シート / {項目}": str(行[項目]) for 項目 in ("シート名", "順序", "表示状態")}
    for セル in シート内容を読む(本文を読む, 行["保存先"], "セル"):
        for 項目 in セル.keys() & 取得項目:
            値 = セル[項目]
            比較[f'{セル["番地"]} / {項目}'] = (
                セル値を表示(値) if 項目 == "値" else 値 if isinstance(値, str) else JSON行(値)
            )
    同じ範囲 = defaultdict(list)
    for 範囲 in シート内容を読む(本文を読む, 行["保存先"], "範囲"):
        項目 = 範囲["項目"]
        if 項目 in 取得項目:
            番地 = 範囲["範囲"]
            # 結合は開始セルで対応付けると終端の変更を一行で表示できる。
            キー = 番地.split(":")[0] if 項目 == "結合" else 番地
            同じ範囲[f"{キー} / {項目}"].append(範囲.get("設定", 番地))
    比較.update((キー, JSON行(値 if len(値) > 1 else 値[0])) for キー, 値 in 同じ範囲.items())
    return 比較


def シート差分を列挙(左, 右, 目次パス, 存在しない版):
    親 = 目次パス.parent.parent
    左目次, 右目次 = (
        {"取得状態": 取得済み, "シート一覧": []} if 版なし else 目次を読む(内容.get(目次パス))
        for 内容, 版なし in zip((左, 右), 存在しない版, strict=True)
    )
    状態一覧 = [行["取得状態"] for 行 in (左目次, 右目次)]
    if any(状態 not in {取得済み, "一部成功"} for 状態 in 状態一覧):
        yield 目次パス, None, None, "基準：" + 状態一覧[0] + "\n比較対象：" + 状態一覧[1]
        return
    割当 = 保存名割当器()
    割当.割当(シート一覧パス.name)
    ブック = [目次.get("ブックの保護") for 目次 in (左目次, 右目次)]
    if any(ブック) and (all(ブック) or any(存在しない版)):
        パス = 目次パス.parent / 割当.割当("ブックの保護")
        旧保護, 新保護 = (
            {f"ブック / {名前}": JSON行(値) for 名前, 値 in 設定.items()} if 設定 else None
            for 設定 in ブック
        )
        yield パス, 旧保護, 新保護, ""
    for 旧, 新 in シートを対応付ける(左目次["シート一覧"], 右目次["シート一覧"]):
        シート = 旧 or 新
        パス = 目次パス.parent / 割当.割当(シート["シート名"])
        状態 = defaultdict(list)
        for 側, 行 in (("基準", 旧), ("比較対象", 新)):
            if 行 is not None:
                for 項目, 結果 in 行["項目別取得状態"].items():
                    状態[項目].append((側, 結果))
                if "条件付き書式" not in 行["項目別取得状態"] and any(
                    版 and "条件付き書式" in 版["項目別取得状態"] for 版 in (旧, 新)
                ):
                    状態["条件付き書式"].append((側, "未取得（旧版の結果）"))
        取得項目 = {項目 for 項目, 値 in 状態.items() if all(結果 == 取得済み for _, 結果 in 値)}
        注記 = "、".join(
            f"{項目}（{側}：{結果}）" for 項目, 値 in 状態.items()
            for 側, 結果 in 値 if 結果 != 取得済み
        )
        if 注記:
            注記 = "比較不可の項目 " + 注記
        try:
            基準 = 項目を比較用に変換(左, 親, 旧, 取得項目)
            比較対象 = 項目を比較用に変換(右, 親, 新, 取得項目)
            両方読取済み = all(行 is None or "保護" in 行 for 行 in (旧, 新))
            if 両方読取済み:
                for 行, 版 in ((旧, 基準), (新, 比較対象)):
                    if 行 is not None:
                        版.update((f"シート / {名前}", JSON行(値)) for 名前, 値 in 行["保護"].items())
        except (KeyError, ValueError, TypeError):
            yield パス, None, None, "シートの保存データを読み込めません。"
        else:
            yield パス, 基準, 比較対象, 注記


def シート項目順(キー):
    番地, _, 項目 = キー.partition(" / ")
    return セル順(番地.split(":")[0]), 項目, キー
