"""Excelワークシートの保存データを、ブック単位で読み取る。"""

import json
import re
from collections import defaultdict
from pathlib import Path

from .paths import 保存名割当器
from .runtime import 例外を記録

シート一覧パス = Path("Excelシート", "シート一覧.json")
セル項目 = ("値", "数式", "メモ", "コメント", "リンク")
範囲項目 = ("結合", "入力規則", "条件付き書式")
取得済み = "取得済み"
エスケープ文字 = re.compile(r"_x([0-9a-fA-F]{4})_")


def 関連付けID(要素):
    return next((値 for キー, 値 in 要素.attrib.items() if キー.endswith("}id")), None)


def セル順(番地):
    一致 = re.fullmatch(r"([A-Z]+)([1-9][0-9]*)", 番地)
    if not 一致:
        return 0, 0, 番地
    列, 行 = 一致.groups()
    return int(行), len(列), 列


def テキスト(要素):
    # ふりがなを除き、平文とリッチテキストの本文を連結する。
    return "".join(
        文字列を復元(部分.text or "") for 部分 in [
            *要素.findall("{*}t"), *要素.findall("{*}r/{*}t")
        ]
    )


def 文字列を復元(値):
    復元 = エスケープ文字.sub(lambda 一致: chr(int(一致[1], 16)), 値)
    # 保存時に分割されたサロゲート対をUnicode文字に戻す。
    return 復元.encode("utf-16-le", errors="surrogatepass").decode("utf-16-le", errors="replace")


def セル内容(ルート, 共有文字列, 状態):
    一覧 = {}
    共有数式 = {}
    セル一覧 = ルート.findall("{*}sheetData/{*}row/{*}c")
    for セル in セル一覧:
        式 = セル.find("{*}f")
        if 式 is not None and 式.get("t") == "shared" and 式.text is not None:
            共有数式[式.get("si")] = (セル.attrib["r"], 式.text)
    for セル in セル一覧:
        番地 = セル.attrib["r"]
        式 = セル.find("{*}f")
        値 = セル.find("{*}v")
        インライン = セル.find("{*}is")
        種類 = セル.get("t", "n")
        内容 = {}
        if 式 is not None:
            属性 = {k: v for k, v in 式.attrib.items() if k != "si"}
            if 式.get("t") == "shared" and 式.text is None:
                親 = 共有数式.get(式.get("si"))
                if 親 is None:
                    状態["数式"] = "一部読取失敗"
                else:
                    内容["数式"] = {"共有元": 親[0], "式": "=" + 親[1]}
            elif 属性 and 属性 != {"t": "normal"}:
                内容["数式"] = {"式": "=" + (式.text or ""), "保存属性": 属性}
            else:
                内容["数式"] = "=" + (式.text or "")
        if インライン is not None:
            内容["値"] = {"型": "文字列", "値": テキスト(インライン)}
        elif 値 is not None and (値.text is not None or 種類 == "str"):
            原文 = 値.text or ""
            if 種類 == "s":
                try:
                    番号 = int(原文)
                    if 番号 < 0:
                        raise ValueError
                    内容["値"] = {"型": "文字列", "値": 共有文字列[番号]}
                except (IndexError, ValueError):
                    状態["値"] = "一部読取失敗"
            else:
                型 = {"n": "数値", "b": "真偽値", "e": "エラー", "d": "日付", "str": "文字列"}
                内容["値"] = {"型": 型.get(種類, 種類), "値": 文字列を復元(原文) if 種類 == "str" else 原文}
        if 式 is not None and "値" in 内容:
            # 最終保存時の計算結果は数式と区別し、比較対象には加えない。
            内容["計算結果"] = 内容.pop("値")
        if 内容:
            一覧[番地] = 内容
    return 一覧


def コメントを追加(セル, 種類, ルート, 投稿者):
    if 種類 == "メモ":
        著者 = [項目.text or "" for 項目 in ルート.findall("{*}authors/{*}author")]
        for 項目 in ルート.findall("{*}commentList/{*}comment"):
            本文 = 項目.find("{*}text")
            セル.setdefault(項目.attrib["ref"], {})[種類] = {
                "作成者": 著者[int(項目.attrib["authorId"])],
                "本文": テキスト(本文) if 本文 is not None else "",
            }
    else:
        for 項目 in ルート.findall("{*}ThreadedComment") + ルート.findall("{*}threadedComment"):
            セル.setdefault(項目.attrib["ref"], {}).setdefault(種類, []).append({
                "作成者": 投稿者.get(項目.get("personId"), 項目.get("personId")),
                "本文": 項目.findtext("{*}text", ""),
                "日時": 項目.get("dT"),
                "返信": bool(項目.get("parentId")),
            })


def 範囲内容(ルート):
    for 要素 in ルート.findall("{*}mergeCells/{*}mergeCell"):
        yield {"範囲": 要素.attrib["ref"], "項目": "結合"}
    for 要素 in ルート.findall(".//{*}dataValidations/{*}dataValidation"):
        範囲 = 要素.get("sqref") or 要素.findtext("{*}sqref")
        if not 範囲:
            raise ValueError("DATA_VALIDATION_RANGE_MISSING")
        設定 = {k: v for k, v in 要素.attrib.items() if k != "sqref" and not k.endswith("}uid")}
        for キー in ("formula1", "formula2"):
            式 = 要素.find(f"{{*}}{キー}")
            if 式 is not None:
                設定[キー] = 式.findtext("{*}f", 式.text or "")
        yield {"範囲": " ".join(sorted(範囲.split(), key=lambda s: セル順(s.split(":")[0]))),
               "項目": "入力規則", "設定": 設定}


def 範囲を整列(範囲):
    return " ".join(sorted(set(範囲.split()), key=lambda 値: (セル順(値.split(":")[0]), 値)))


def 書式要素(要素):
    値 = {"要素": 要素.tag.rsplit("}", 1)[-1]}
    if 要素.attrib:
        値["属性"] = dict(要素.attrib)
    if 要素.text and 要素.text.strip():
        値["値"] = 要素.text
    if len(要素):
        値["子要素"] = [書式要素(子) for 子 in 要素]
    return 値


def 条件付き書式を読む(ルート, 書式一覧, 状態):
    範囲別 = defaultdict(list)
    拡張参照 = {}
    拡張ルール = []
    for グループ in ルート.findall(".//{*}conditionalFormatting"):
        範囲 = 範囲を整列(グループ.get("sqref") or グループ.findtext("{*}sqref", ""))
        if not 範囲:
            状態["条件付き書式"] = "一部読取失敗"
            continue
        for 要素 in グループ.findall("{*}cfRule"):
            属性 = {キー: 値 for キー, 値 in 要素.attrib.items() if キー not in ("dxfId", "id")}
            ルール = {"ルール": 属性}
            if グループ.get("pivot") is not None:
                ルール["ピボット"] = グループ.get("pivot")
            数式 = [子.text or "" for 子 in 要素 if 子.tag.rsplit("}", 1)[-1] in ("formula", "f")]
            if 数式:
                ルール["数式"] = 数式
            設定 = [書式要素(子) for 子 in 要素 if 子.tag.rsplit("}", 1)[-1] not in ("formula", "f", "extLst")]
            if 設定:
                ルール["書式設定"] = 設定
            if ID := 要素.get("dxfId"):
                try:
                    番号 = int(ID)
                    if not 0 <= 番号 < len(書式一覧):
                        raise ValueError
                    ルール["差分書式"] = 書式一覧[番号]
                except ValueError:
                    状態["条件付き書式"] = "一部読取失敗"
                    ルール["差分書式"] = {"取得状態": "未取得", "dxfId": ID}
            if ID := 要素.findtext("{*}extLst/{*}ext/{*}id"):
                拡張参照[ID.strip().casefold()] = (範囲, ルール)
            if ID := 要素.get("id"):
                拡張ルール.append((ID.strip().casefold(), 範囲, ルール))
            else:
                範囲別[範囲].append(ルール)
    for ID, 範囲, ルール in 拡張ルール:
        if ID in 拡張参照:
            基準範囲, 基本 = 拡張参照[ID]
            基本["拡張設定"] = ルール if 範囲 == 基準範囲 else {"適用範囲": 範囲, **ルール}
        elif "priority" in ルール["ルール"]:
            範囲別[範囲].append(ルール)
    for 範囲, ルール in 範囲別.items():
        yield {"範囲": 範囲, "項目": "条件付き書式", "設定": sorted(ルール, key=規則の優先順位)}


def 規則の優先順位(ルール):
    値 = ルール["ルール"].get("priority", "")
    return (0, int(値)) if re.fullmatch(r"[0-9]+", 値) and len(値) < 12 else (1, 値)


def 保護設定(要素, 項目, パスワード項目):
    if 要素 is None:
        return {}
    設定 = {名前: 要素.attrib[名前] for 名前 in 項目 if 名前 in 要素.attrib}
    for 表示名, 属性 in パスワード項目:
        設定[表示名] = "不明" if any(要素.get(名前) for 名前 in 属性) else "なし"
    return 設定


def ブックの保護設定(ブック):
    return {
        "ブック保護": 保護設定(
            ブック.find("{*}workbookProtection"),
            ("lockStructure", "lockWindows", "lockRevision"),
            (("ブック保護パスワード", ("workbookPassword", "workbookHashValue")),
             ("変更履歴保護パスワード", ("revisionsPassword", "revisionsHashValue"))),
        ),
        "ファイル共有設定": 保護設定(
            ブック.find("{*}fileSharing"), ("readOnlyRecommended", "userName"),
            (("書き込み予約パスワード", ("reservationPassword", "hashValue")),),
        ),
    }


def シートの保護設定(ルート):
    return {
        "シート保護": 保護設定(
            ルート.find("{*}sheetProtection"),
            ("sheet", "objects", "scenarios", "formatCells", "formatColumns", "formatRows", "insertColumns",
             "insertRows", "insertHyperlinks", "deleteColumns", "deleteRows", "selectLockedCells",
             "sort", "autoFilter", "pivotTables", "selectUnlockedCells"),
            (("パスワード", ("password", "hashValue")),),
        ),
        "編集を許可する範囲": [
            保護設定(要素, ("name", "sqref"), (("パスワード", ("password", "hashValue")),))
            for 要素 in ルート.findall(".//{*}protectedRanges/{*}protectedRange")
        ],
    }


def シート内容を取得(アーカイブ, メイン):
    from .extract import XMLを解析, 参照パーツを解決, 関連付けを取得

    def XML(パーツ):
        return XMLを解析(アーカイブ.read(パーツ))

    def 関連XML(基準, 関係):
        if 関係.get("TargetMode") == "External":
            raise ValueError("SHEET_EXTERNAL_PART")
        return XML(参照パーツを解決(基準, 関係["Target"]))

    ブック = XML(メイン)
    if ブック.tag.rsplit("}", 1)[-1] != "workbook":
        raise ValueError("WORKSHEET_WORKBOOK_INVALID")
    関係一覧 = 関連付けを取得(アーカイブ, メイン)
    関係表 = {r["Id"]: r for r in 関係一覧}
    共有文字列, 投稿者, 書式一覧 = [], {}, []
    共有状態 = {}
    for 関係 in 関係一覧:
        種類 = 関係["Type"].rsplit("/", 1)[-1]
        if 種類 not in {"sharedStrings", "person", "styles"}:
            continue
        try:
            ルート = 関連XML(メイン, 関係)
            if 種類 == "sharedStrings":
                共有文字列 = [テキスト(項目) for 項目 in ルート.findall("{*}si")]
            elif 種類 == "styles":
                書式一覧 = [書式要素(項目) for 項目 in ルート.findall("{*}dxfs/{*}dxf")]
            else:
                投稿者 = {項目.get("id"): 項目.get("displayName") for 項目 in ルート.findall("{*}person")}
        except Exception:
            共有状態[{"sharedStrings": "値", "person": "コメント", "styles": "条件付き書式"}[種類]] = "一部読取失敗"
            例外を記録("SHEET_SHARED_PART_READ_FAILED")

    一覧 = []
    for 順序, 要素 in enumerate(ブック.findall("{*}sheets/{*}sheet"), 1):
        状態 = dict.fromkeys((*セル項目, *範囲項目), 取得済み)
        状態.update(共有状態)
        項目 = {
            "シート名": 要素.attrib["name"], "順序": 順序, "表示状態": 要素.get("state", "visible"),
            "コードネーム": None, "取得状態": 取得済み, "項目別取得状態": 状態,
        }
        セル, 範囲 = {}, []
        try:
            関係 = 関係表[関連付けID(要素)]
            if not 関係["Type"].endswith("/worksheet"):
                項目["取得状態"] = "対象外（ワークシート以外）"
                状態.update(dict.fromkeys(状態, 項目["取得状態"]))
            else:
                ルート = 関連XML(メイン, 関係)
                if ルート.tag.rsplit("}", 1)[-1] != "worksheet":
                    raise ValueError("WORKSHEET_XML_INVALID")
                項目["保護"] = シートの保護設定(ルート)
                パーツ = 参照パーツを解決(メイン, 関係["Target"])
                プロパティ = ルート.find("{*}sheetPr")
                if プロパティ is not None:
                    項目["コードネーム"] = プロパティ.get("codeName")
                セル = セル内容(ルート, 共有文字列, 状態)
                範囲 = sorted((*範囲内容(ルート), *条件付き書式を読む(ルート, 書式一覧, 状態)),
                           key=lambda r: (セル順(r["範囲"].split(":")[0]), JSON行(r)))
                シート関係 = 関連付けを取得(アーカイブ, パーツ)
                シート関係表 = {r["Id"]: r for r in シート関係}
                for リンク in ルート.findall("{*}hyperlinks/{*}hyperlink"):
                    内容 = {k: v for k, v in リンク.attrib.items() if k != "ref" and not k.endswith("}id")}
                    識別子 = 関連付けID(リンク)
                    if 識別子 is not None:
                        対象 = シート関係表.get(識別子, {}).get("Target")
                        if 対象 is None:
                            状態["リンク"] = "一部読取失敗"
                        else:
                            内容["リンク先"] = 対象
                    セル.setdefault(リンク.attrib["ref"], {})["リンク"] = 内容
                for 関係 in シート関係:
                    種類 = {"comments": "メモ", "threadedComment": "コメント"}.get(関係["Type"].rsplit("/", 1)[-1])
                    if 種類:
                        try:
                            コメントを追加(セル, 種類, 関連XML(パーツ, 関係), 投稿者)
                        except Exception:
                            状態[種類] = "一部読取失敗"
                            例外を記録("SHEET_COMMENT_READ_FAILED")
        except Exception:
            項目["取得状態"] = "読取失敗"
            状態.update(dict.fromkeys(状態, "読取失敗"))
            例外を記録("SHEET_CONTENT_READ_FAILED")
        一覧.append((項目, セル, 範囲))
    return 一覧, ブックの保護設定(ブック)


def JSON行(値):
    return json.dumps(値, ensure_ascii=False, sort_keys=True).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def セル値を表示(セル値):
    種類, 値 = セル値["型"], セル値["値"]
    if 種類 == "数値":
        return 値
    if 種類 == "文字列":
        return JSON行(値)
    if 種類 == "真偽値":
        return {"1": "TRUE", "0": "FALSE"}.get(値, f"{値}（{種類}）")
    return f"{値}（{種類}）"


def シート出力を列挙(状態, 一覧, ブック保護=None):
    if 状態 == "オフ":
        return
    割当 = 保存名割当器()
    割当.割当(シート一覧パス.name)
    目次 = []
    for 項目, セル, 範囲 in 一覧:
        保存先 = シート一覧パス.parent / 割当.割当(項目["シート名"], "")
        目次.append({**項目, "保存先": 保存先.as_posix()})
        yield 保存先 / "セル.jsonl", "".join(
            JSON行({"番地": 番地, **セル[番地]}) + "\n" for 番地 in sorted(セル, key=セル順)
        )
        yield 保存先 / "範囲.jsonl", "".join(JSON行(行) + "\n" for 行 in 範囲)
    yield シート一覧パス, json.dumps({
        "スキーマバージョン": 1, "取得状態": 状態, "シート一覧": 目次,
        **({"ブックの保護": ブック保護} if ブック保護 is not None else {}),
    }, ensure_ascii=False, indent=2) + "\n"


def JSONLを読む(本文):
    return [json.loads(行) for 行 in (本文 or "").split("\n") if 行]
