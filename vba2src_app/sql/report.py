"""SQLの結果をフォルダー・単体HTMLに保存し、オフラインで再表示する。"""

import json
import re
from pathlib import Path

from ..report_assets import asset, style
from .snapshot import ファイル一覧, 差分行, 本文, 権限項目, 項目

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
    for i, 組 in enumerate(結果, 1):
        名前 = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", 組["入力"])[:90].rstrip(". ")
        for 側 in ("基準", "比較対象"):
            if 側 not in 組:
                continue
            場所 = 先 / f"{i:03d}_{名前}"
            if "比較対象" in 組:
                場所 = 場所 / 側
            場所.mkdir(parents=True, exist_ok=True)
            for 名, 値 in 組[側]["ファイル"].items():
                (場所 / 名).write_text(本文(値), encoding="utf-8-sig" if 名.endswith(".sql") else "utf8")
    (先 / "結果.json").write_text(データ化(結果), encoding="utf8")


def HTML出力(先, 結果, 色="#0065ce"):
    比較 = "比較対象" in 結果[0]
    題 = "SQL オブジェクト比較" if 比較 else "SQL 定義取得"
    差分 = (
        [{名: [r for r in 差分行(組, 名) if r[0] != "equal"] for 名 in ファイル一覧(組)} for 組 in 結果]
        if 比較
        else []
    )
    本文 = f"""<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VBA2SRC｜{題}</title><style>:root{{color-scheme:light dark}}{style(色)}</style>
<body class="rv rv-extract"><h1>{題}</h1><div id="extract"></div>"""
    本文 += 開始 + データ化(結果).replace("<", r"\u003c") + 終了
    本文 += (
        '<script id="sql-diff" type="application/json">'
        + json.dumps(差分, ensure_ascii=False).replace("<", r"\u003c")
        + 終了
    )
    本文 += "<script>" + asset("grid.js") + "\n" + asset("sql.js") + "</script></body></html>"
    Path(先).write_text(本文, encoding="utf8")
