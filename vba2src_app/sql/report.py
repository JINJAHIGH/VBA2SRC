"""SQLの結果をフォルダー・単体HTMLに保存し、オフラインで再表示する。"""

import json
import re
from html import escape
from pathlib import Path

from .snapshot import ファイル一覧, 差分行, 本文, 権限項目, 状態, 項目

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
                    and all(isinstance(x, dict) for x in 中身)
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


def 表HTML(名, 行):
    列 = 見出し(名, 行)
    return (
        "<table><tr>"
        + "".join(f"<th>{escape(k)}</th>" for k in 列)
        + "</tr>"
        + "".join("<tr>" + "".join(f"<td>{escape(str(r.get(k, '')))}</td>" for k in 列) + "</tr>" for r in 行)
        + "</table>"
    )


def HTML出力(先, 結果):
    比較 = "比較対象" in 結果[0]
    題 = "SQL 比較" if 比較 else "SQL 定義取得"
    html = [
        """<!doctype html><html lang="ja"><meta charset="utf-8"><title>"""
        + 題
        + """</title>
<style>body{font:14px/1.65 "Yu Gothic UI",sans-serif;margin:3vw;background:#f3f6fa;color:#26334b}
a,summary{color:#2058a4;cursor:pointer}article{border:1px solid #dae2ef;border-radius:12px;padding:1em 2em;margin:1em 0;background:white}
h1,h2{letter-spacing:.04em}summary{font-weight:600;padding:9px}table{border-collapse:collapse;width:100%}
td,th{border:1px solid #dce3ed;padding:5px 9px;white-space:pre-wrap;vertical-align:top}th{background:#edf3fb}
div,pre{overflow:auto}pre{padding:1em;background:#f6f8fb}.diff{table-layout:fixed;font-family:Consolas,monospace;overflow-wrap:anywhere}
.diff td{padding:1px 8px}.replace td:first-child,.delete td:first-child{background:#ffe4df}
.replace td:last-child,.insert td:last-child{background:#d9f7e9}</style>""",
        f'<h1 id="top">{題} · {len(結果)}件</h1>',
    ]
    for i, 組 in enumerate(結果):
        html.append(f'<a href="#o{i}">{escape(組["入力"])}</a>　')
    for i, 組 in enumerate(結果):
        html.append(f'<article id="o{i}"><a href="#top">一覧へ</a><h2>{escape(組["入力"])}</h2>')
        for 名 in ファイル一覧(組):
            html.append(f"<details open><summary>{名}　{状態(組, 名)}</summary>")
            if 比較:
                html.append(
                    '<table class="diff"><tr>'
                    + "".join(f"<th>{k}　{escape(組[k]['名前'])}</th>" for k in ("基準", "比較対象"))
                    + "</tr>"
                )
                html.extend(
                    f'<tr class="{t}"><td>{escape(a)}</td><td>{escape(b)}</td></tr>'
                    for t, a, b in 差分行(組, 名)
                )
                html.append("</table>")
            for 側 in ("基準", "比較対象"):
                if 側 not in 組:
                    continue
                値 = 組[側]["ファイル"].get(名)
                if isinstance(値, list):
                    if 比較:
                        html.append(f"<b>{側}</b>")
                    html.append("<div>" + 表HTML(名, 値) + "</div>")
                elif not 比較:
                    html.append("<pre>" + escape(値) + "</pre>")
            html.append("</details>")
        html.append("</article>")
    html.append(開始 + データ化(結果).replace("<", r"\u003c") + 終了 + "</html>")
    Path(先).write_text("\n".join(html), encoding="utf8")
