"""定義取得と比較で共有する、オブジェクトごとのファイル。"""

import json
import re
from contextlib import closing
from difflib import SequenceMatcher

from . import catalog, db, jobs, scripter
from .config import SQL候補
from .names import _split, quote
from .rows import TargetRow

種類名 = {
    "U": "テーブル",
    "P": "ストアドプロシージャ",
    "V": "ビュー",
    "IF": "インラインテーブル値関数",
    "TF": "テーブル値関数",
    "FN": "スカラー値関数",
    "TR": "トリガー",
}
適用権限 = {
    "P": ["EXECUTE", "VIEW DEFINITION"],
    "FN": ["EXECUTE", "VIEW DEFINITION"],
    "IF": ["SELECT", "VIEW DEFINITION"],
    "TF": ["SELECT", "VIEW DEFINITION"],
    "U": ["SELECT", "INSERT", "DELETE", "UPDATE", "VIEW DEFINITION"],
    "V": ["SELECT", "INSERT", "DELETE", "UPDATE", "VIEW DEFINITION"],
}
項目 = ["項目名", "型", "桁数", "整数桁", "小数部", "既定値", "計算式", "NULL許可", "PK"]
権限項目 = ["ロール名", "タイプ", "EXECUTE", "SELECT", "INSERT", "DELETE", "UPDATE", "VIEW DEFINITION"]


def 一括変換(本文, スキーマ=None, 環境=None):
    if スキーマ is not None:
        先頭 = スキーマ.strip().removesuffix(".").strip()
        部分 = _split(先頭)
        if len(部分) != 2 or not all(部分):
            raise ValueError("DB.スキーマ の形式で入力してください。")
    結果 = []
    for 行 in 本文.split("\n"):
        if not 行.strip():
            結果.append(行)
            continue
        値 = 行.strip()
        部分 = _split(値)
        if len(部分) > 3 or not 部分[-1]:
            raise ValueError("名前を確認してください。 " + 値)
        末尾 = re.search(r"(?:\[(?:[^\]]|\]\])*\]|[^.\[\]]+)$", 値)
        if not 末尾:
            raise ValueError(値)
        名前 = 末尾[0].strip()
        if スキーマ is not None:
            結果.append(先頭 + "." + 名前)
        else:
            本体 = re.sub("^(開発_|UAT_)", "", 部分[-1], count=1, flags=re.I)
            if not 本体:
                raise ValueError(値)
            新名 = 環境 + 本体
            結果.append(値[: 末尾.start()] + (quote(新名) if 名前.startswith("[") else 新名))
    return "\n".join(結果)


def 列定義(接続, 対象):
    主キー = {
        r[0]
        for r in 接続.cursor().execute(
            "SELECT c.column_id FROM sys.indexes i JOIN sys.index_columns c "
            "ON i.object_id=c.object_id AND i.index_id=c.index_id "
            "WHERE i.object_id=? AND i.is_primary_key=1 AND c.key_ordinal>0",
            対象.object_id,
        )
    }
    結果 = []
    for r in 接続.cursor().execute(scripter._COLUMNS, 対象.object_id):
        型 = r.type_name
        長さ = ""
        if 型 in ("char", "varchar", "nchar", "nvarchar", "binary", "varbinary"):
            長さ = "MAX" if r.max_length < 0 else r.max_length // (2 if 型.startswith("n") else 1)
        数値 = 型 in ("bigint", "int", "smallint", "tinyint", "numeric", "decimal", "money", "smallmoney")
        整数 = r.precision - r.scale if 数値 else ""
        小数 = (
            r.scale
            if 型 in ("numeric", "decimal", "money", "smallmoney", "time", "datetime2", "datetimeoffset")
            else ""
        )
        結果.append(
            dict(
                zip(
                    項目,
                    [
                        r.name,
                        型,
                        長さ,
                        整数,
                        小数,
                        r.df_def or "",
                        r.comp_def or "",
                        "可" if r.is_nullable else "不可",
                        "〇" if r.column_id in 主キー else "",
                    ],
                )
            )
        )
    return 結果


def 権限表(接続, 対象, 種別):
    ロール = [
        r[0]
        for r in 接続.cursor().execute(
            "SELECT name FROM sys.database_principals WHERE type IN ('R','A') AND is_fixed_role=0 "
            "AND name<>N'public' ORDER BY name"
        )
    ]
    権限 = scripter.permissions(接続, 対象)
    結果 = []
    優先 = SQL候補("SQL権限ロール候補")
    一覧 = set(ロール) | {p.grantee for p in 権限}
    for 名前 in [x for x in 優先 if x in 一覧] + sorted(一覧.difference(優先)):
        値 = {"ロール名": 名前, "タイプ": 種類名[種別]}
        for 操作 in 権限項目[2:]:
            状態 = []
            for p in 権限:
                if p.grantee == 名前 and p.permission == 操作:
                    印 = {"GRANT": "〇", "DENY": "拒否", "GRANT_WITH_GRANT_OPTION": "〇（付与可）"}[p.state]
                    状態.append(印 + (" " + ",".join(p.columns) if p.columns else ""))
            値[操作] = " / ".join(状態) or ("×" if 操作 in 適用権限.get(種別, []) else "-")
        他 = [
            scripter.grant_sql(p, 対象.src.two_part())
            for p in 権限
            if p.grantee == 名前 and p.permission not in 権限項目
        ]
        if 他:
            値["その他"] = " ".join(他)
        結果.append(値)
    return 結果


def 読む(接続, 名前):
    一覧, 失敗 = catalog.resolve(lambda _: 接続, [TargetRow(名前.three_part())])
    if not 一覧:
        raise ValueError(" / ".join(失敗))
    対象 = 一覧[0]
    種別, 日時 = (
        接続.cursor()
        .execute("SELECT type, modify_date FROM sys.objects WHERE object_id=?", 対象.object_id)
        .fetchone()
    )
    種別 = 種別.strip()
    内容 = {"スクリプト.sql": "", "権限.json": 権限表(接続, 対象, 種別)}
    if 種別 == "U":
        内容["テーブル定義.json"] = 列定義(接続, 対象)
    try:
        文 = scripter.definition_script(接続, 対象).replace("CREATE OR ALTER ", "CREATE ", 1)
        内容["スクリプト.sql"] = "USE " + quote(対象.src.db) + "\nGO\n" + 文
    except Exception as e:
        内容["取得エラー.txt"] = str(e)
    return {
        "名前": 対象.src.three_part(),
        "種類": 種別,
        "ファイル": 内容,
        "変更日時": str(日時),
        "サイズ": len(内容["スクリプト.sql"].encode("utf8")),
    }


def 収集(基準, 相手, 入力, 左, 右, 中止, 進捗, ログ):
    from .inspection import 環境名

    条件 = [("基準", "src", 基準, 左)]
    if 相手:
        条件.append(("比較対象", "dst", 相手, 右))
    一覧 = [{"入力": 行} for 行 in 入力]
    with closing(jobs.Conns(db.connect, 基準, 相手)) as 接続群:
        for 側, 記号, サーバー, 環境 in 条件:
            for i, 組 in enumerate(一覧):
                if 中止.is_set():
                    return []
                行 = 組["入力"]
                進捗(i + 1, len(入力), 行)
                try:
                    名前 = 環境名(行, 環境)
                    接続 = 接続群.get(記号, 名前.db)
                    資料 = 読む(接続, 名前)
                    資料["接続先"] = f"{サーバー.表示名}（{環境}）"
                    組[側] = 資料
                    if "取得エラー.txt" in 資料["ファイル"]:
                        ログ("ERROR", 行 + "  " + 資料["ファイル"]["取得エラー.txt"])
                    ログ(
                        "INFO",
                        f"{側} {サーバー.表示名} {資料['名前']} {資料['種類']}  権限 {len(資料['ファイル']['権限.json'])}件",
                    )
                except Exception as e:
                    組[側] = {"名前": 行, "種類": "?", "ファイル": {"取得エラー.txt": str(e)}}
                    ログ("ERROR", f"{側} {行}  {e}")
    return 一覧


def 本文(値):
    return 値 if isinstance(値, str) else json.dumps(値, ensure_ascii=False, indent=2)


def ファイル一覧(組):
    return list(dict.fromkeys(k for 側 in ("基準", "比較対象") for k in 組.get(側, {}).get("ファイル", {})))


def 比較行(組, ファイル):
    行 = []
    for 側 in ("基準", "比較対象"):
        資料 = 組.get(側, {})
        値 = 本文(資料.get("ファイル", {}).get(ファイル, ""))
        行.append(値.splitlines())
    a, b = 行

    def 正規化(行):
        return [
            re.sub(
                r"(?i)^(\s*CREATE\s+(?:OR ALTER\s+)?(?:PROC(?:EDURE)?|TABLE|VIEW|FUNCTION|TRIGGER)\s+)(?:\[(?:[^\]]|\]\])+\]|[\w]+)(?:\.(?:\[(?:[^\]]|\]\])+\]|[\w]+))?",
                r"\1<対象>",
                s.rstrip(),
            )
            if ファイル.endswith(".sql")
            else s
            for s in 行
        ]

    for 種別, i, j, k, end in SequenceMatcher(None, 正規化(a), 正規化(b), autojunk=False).get_opcodes():
        for n in range(max(j - i, end - k)):
            旧 = i + n + 1 if i + n < j else None
            新 = k + n + 1 if k + n < end else None
            yield 種別, 旧, 新, a[旧 - 1] if 旧 else "", b[新 - 1] if 新 else ""


def 差分行(組, ファイル):
    for 種別, _, _, 左, 右 in 比較行(組, ファイル):
        yield 種別, 左, 右


def 表示行(組, 名):
    for 種別, 旧, 新, 左, 右 in 比較行(組, 名):
        if 種別 == "equal":
            yield "同一", 旧, 新, 左
        else:
            if 旧:
                yield "削除", 旧, "", 左
            if 新:
                yield "追加", "", 新, 右


def 状態(組, 名):
    if 名 == "取得エラー.txt":
        return "エラー"
    if "比較対象" not in 組:
        return ""
    for 側, 判定 in (("基準", "追加"), ("比較対象", "削除")):
        if 名 not in 組[側]["ファイル"]:
            return 判定
    return "変更" if any(t != "equal" for t, _, _ in 差分行(組, 名)) else "同じ"
