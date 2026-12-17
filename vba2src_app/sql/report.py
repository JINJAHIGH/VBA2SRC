"""SQLの結果をフォルダー・単体HTMLに保存し、オフラインで再表示する。"""

import json
from pathlib import Path

from ..paths import 保存名割当器
from ..report_assets import extraction_report
from .scripter import SQL保存
from .snapshot import ファイル一覧, 本文, 権限項目, 状態, 表示行, 項目

識別子 = "vba2src.sql.1"
開始 = '<script id="sql-data" type="application/json">'
終了 = "</script>"


def 見出し(名, データ):
    基本 = 項目 if 名 == "テーブル定義.json" else 権限項目
    return list(dict.fromkeys([*基本, *(k for r in データ for k in r)]))


def データ化(結果):
    return json.dumps({"schema": 識別子, "objects": 結果}, ensure_ascii=False, indent=2)


def 読込(パス, 比較):
    パス = Path(パス)
    if パス.is_dir():
        パス = パス / "結果.json"
    文字 = パス.read_text("utf-8-sig")
    if 開始 in 文字:
        文字 = 文字.split(開始, 1)[1].split(終了, 1)[0]
    値 = json.loads(文字)
    if not isinstance(値, dict) or 値.get("schema") != 識別子:
        raise ValueError("SQLの出力結果を指定してください。")
    一覧 = 値.get("objects")
    if not isinstance(一覧, list) or not 一覧:
        raise ValueError("オブジェクトがありません。")
    for 組 in 一覧:
        if not isinstance(組, dict) or not isinstance(組.get("入力"), str) or ("比較対象" in 組) != 比較:
            raise ValueError("定義取得・比較のタブとファイルの種類を確認してください。")
        for 側 in ["基準", "比較対象"] if 比較 else ["基準"]:
            資料 = 組[側]
            if not all(isinstance(資料[k], str) for k in ("名前", "種類")) or not 資料["ファイル"]:
                raise ValueError("オブジェクトの形式が不正です。")
            for 名, 中身 in 資料["ファイル"].items():
                if 名 in ("スクリプト.sql", "取得エラー.txt") and isinstance(中身, str):
                    continue
                if (
                    名 in ("テーブル定義.json", "権限.json")
                    and isinstance(中身, list)
                    and all(
                        isinstance(x, dict)
                        and isinstance(x.get("項目名" if 名 == "テーブル定義.json" else "ロール名"), str)
                        for x in 中身
                    )
                ):
                    continue
                raise ValueError("SQLのファイル形式を確認してください。")
    return 一覧


def 全出力(先, 結果):
    先 = Path(先)
    先.mkdir(parents=True, exist_ok=False)
    割当 = 保存名割当器()
    割当.割当("結果.json")
    for 組 in 結果:
        名前 = 割当.割当(組["入力"])
        for 側 in ("基準", "比較対象"):
            if 側 not in 組:
                continue
            場所 = 先 / 名前
            if "比較対象" in 組:
                場所 = 場所 / 側
            場所.mkdir(parents=True, exist_ok=True)
            for 名, 値 in 組[側]["ファイル"].items():
                if 名.endswith(".sql"):
                    SQL保存(場所 / 名, 本文(値))
                else:
                    (場所 / 名).write_text(本文(値), encoding="utf8")
    (先 / "結果.json").write_text(データ化(結果), encoding="utf8")


def HTML出力(先, 結果, 色="#0065ce", 表示既定=(True, False)):
    if "比較対象" not in 結果[0]:
        extraction_report(先, "SQL 定義取得", "SQL 定義取得", 色, 開始, データ化(結果), "sql.js")
        return

    from ..batch import 抽出項目
    from ..comparison_html import 比較HTML情報, 現在の比較をHTML保存
    from ..comparison_store import 比較日時を取得, 比較記録
    from ..diff_rows import 差分項目

    差分 = {}
    索引 = {}
    割当 = 保存名割当器()
    for i, 組 in enumerate(結果):
        左, 右 = 組["基準"], 組["比較対象"]
        種別 = 左["種類"] if 左["種類"] != "?" else 右["種類"]
        親 = Path(割当.割当(組["入力"]))
        for 名 in ファイル一覧(組):
            パス = 親 / 名
            判定 = 状態(組, 名)
            値 = [本文(x["ファイル"][名]) if 名 in x["ファイル"] else None for x in (左, 右)]
            差分[パス] = 差分項目(
                パス, {"同じ": "同一", "エラー": "変更"}.get(判定, 判定), 種別, *値,
                既存行=tuple(表示行(組, 名)), 注記=f'{左["名前"]}  ↔  {右["名前"]}',
            )
            索引[パス.as_posix()] = [i, 名]
    名前 = [結果[0][k].get("接続先") or 結果[0][k]["名前"] for k in ("基準", "比較対象")]
    比較元 = [抽出項目(Path(k), None, "成功", "", {}, {}) for k in ("基準", "比較対象")]
    記録 = 比較記録(None, 比較日時を取得(), "SQL", 比較元)
    データ = {"schema": 識別子, "objects": 結果, "index": 索引}
    情報 = 比較HTML情報("SQL オブジェクト比較", *名前, (("オブジェクト", f"{len(結果)} 件"),), {"sql-data": データ})
    現在の比較をHTML保存(先, 記録, 0, 1, レポート=情報, 差分=差分, accent=色, 表示既定=表示既定)
