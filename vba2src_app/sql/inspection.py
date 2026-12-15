"""定義取得・両方向の差分・選択した付与先への権限設定。"""

from contextlib import closing
from dataclasses import dataclass, replace

from . import apply, catalog, db, jobs, scripter, sqltext
from .names import parse_name, quote
from .rows import TargetRow

環境 = {"入力どおり": None, "開発": "開発_", "UAT": "UAT_", "本番": ""}
操作一覧 = ("GRANT", "DENY", "REVOKE")
権限一覧 = ("自動", "SELECT", "EXECUTE", "INSERT", "UPDATE", "DELETE", "VIEW DEFINITION")


def 環境名(入力, 選択):
    名前 = parse_name(入力)
    接頭辞 = 環境[選択]
    if 接頭辞 is None:
        return 名前
    本体 = 名前.name
    for 候補 in ("開発_", "UAT_"):
        if 本体.upper().startswith(候補):
            本体 = 本体[len(候補) :]
            break
    if not 本体 or len(接頭辞 + 本体) > 128:
        raise ValueError("環境名以外のオブジェクト名を確認してください。")
    return replace(名前, name=接頭辞 + 本体)


@dataclass
class 表示結果:
    名前: str
    種類: str
    判定: str
    内容: dict[str, str]
    列: tuple = ()


def 定義表(接続, 対象):
    if 対象.kind != "表":
        return ()
    return tuple(
        (
            行.name,
            scripter._type_sql(行),
            "可" if 行.is_nullable else "不可",
            "○" if 行.is_identity else "",
            行.df_def or "",
            行.comp_def or "",
            行.collation_name or "",
        )
        for 行 in 接続.cursor().execute(scripter._COLUMNS, 対象.object_id).fetchall()
    )


def 権限文(接続, 対象, 付与先, 操作, 権限):
    if not 付与先 or 操作 not in 操作一覧 or 権限 not in 権限一覧:
        raise ValueError("付与先・操作・権限を確認してください。")
    if 対象.kind == "トリガー":
        raise ValueError("トリガーは直接の権限設定対象外です。")
    if 権限 == "自動":
        種類 = (
            接続.cursor()
            .execute("SELECT type FROM sys.objects WHERE object_id=?", 対象.object_id)
            .fetchone()[0]
        )
        権限 = "EXECUTE" if 種類.strip() in ("P", "FN") else "SELECT"
    前置詞 = "FROM" if 操作 == "REVOKE" else "TO"
    return f"{操作} {権限} ON OBJECT::{対象.src.two_part()} {前置詞} {quote(付与先)};"


def 読み取る(接続群, 側, 名前, 共通名):
    接続 = 接続群.get(側, 名前.db)
    一覧, 失敗 = catalog.resolve(lambda _: 接続, [TargetRow(名前.three_part())])
    if not 一覧:
        raise ValueError(" / ".join(失敗))
    対象 = 一覧[0]
    権限 = scripter.permissions(接続, 対象)
    SQL = scripter.definition_script(接続, 対象)
    設定 = scripter.grants_script(権限, 対象.src.two_part())
    比較用 = replace(対象, dst=共通名)
    正規化 = scripter.definition_script(接続, 比較用) if 対象.dst != 共通名 else SQL
    正規化 = scripter.比較定義(接続, 対象, 正規化)
    return (
        対象,
        SQL if 対象.kind == "表" else SQL.replace("CREATE OR ALTER ", "CREATE ", 1),
        設定,
        正規化 if 対象.kind == "表" else 正規化.replace("CREATE OR ALTER ", "CREATE ", 1),
        scripter.grants_script(権限, 共通名.two_part()),
    )


def 調べる(基準, 相手, 入力, 左, 右, 中止, 進捗):
    結果 = []
    with closing(jobs.Conns(db.connect, 基準, 相手)) as 接続群:
        for 番号, 行 in enumerate(入力, 1):
            if 中止.is_set():
                break
            進捗(番号, len(入力), 行)
            try:
                名前 = 環境名(行, 左)
                if 相手 is None:
                    対象, SQL, 設定, *_ = 読み取る(接続群, "src", 名前, 名前)
                    列 = 定義表(接続群.get("src", 名前.db), 対象)
                    結果.append(
                        表示結果(名前.display(), 対象.kind, "取得", {"CREATE": SQL, "権限": 設定}, 列)
                    )
                    continue
                比較名 = 環境名(行, 右)
                内容 = {}
                取得 = []
                for 側, 表示, 実名 in (("src", "基準", 名前), ("dst", "比較対象", 比較名)):
                    try:
                        値 = 読み取る(接続群, 側, 実名, 名前)
                        取得.append(値)
                        内容[表示] = 実名.three_part() + "\n\n" + 値[1] + "\n" + 値[2]
                    except Exception as 例外:
                        内容[表示] = str(例外).replace("移行元", 表示)
                状態 = []
                if len(取得) == 2:
                    for 添字, 項目 in ((3, "定義"), (4, "権限")):
                        a, b = 取得[0][添字], 取得[1][添字]
                        if sqltext.compare(a, b) != "同じ":
                            状態.append(項目)
                            内容[項目 + "差分"] = "− 基準 / ＋ 比較対象\n" + "\n".join(
                                sqltext.diff_lines(a, b)
                            )
                        else:
                            内容[項目 + "差分"] = "差分なし"
                    内容 = {
                        k: 内容[k]
                        for k in dict.fromkeys(
                            [s + "差分" for s in 状態] + ["定義差分", "権限差分", "基準", "比較対象"]
                        )
                    }
                else:
                    状態.append("取得不可")
                    内容 = {"確認": "\n\n".join(k + "\n" + v for k, v in 内容.items()), **内容}
                結果.append(
                    表示結果(
                        名前.display() + " → " + 比較名.name,
                        取得[0][0].kind if 取得 else "",
                        ("・".join(状態) + "差分" if 状態 and len(取得) == 2 else "・".join(状態) or "同じ"),
                        内容,
                    )
                )
            except Exception as 例外:
                結果.append(表示結果(行, "", "エラー", {"詳細": str(例外)}))
    return 結果


def 権限を設定(サーバー, 入力, 付与先, 操作, 権限, 試行, 保存先, ログ, 中止, 進捗):
    フォルダ = jobs.runner._run_folder(保存先)
    結果 = []
    for 番号, 行 in enumerate(入力, 1):
        if 中止.is_set():
            break
        進捗(番号, len(入力), 行)
        try:
            名前 = parse_name(行)
            with closing(db.connect(サーバー, 名前.db)) as 接続:
                一覧, 失敗 = catalog.resolve(lambda _: 接続, [TargetRow(行)])
                if not 一覧:
                    raise ValueError(" / ".join(失敗))
                対象 = 一覧[0]
                文 = 権限文(接続, 対象, 付与先, 操作, 権限)
                退避 = apply._write_backup(フォルダ, 対象, scripter.script_for(接続, 対象))
                ログ("INFO", f"{サーバー.server}  {行}  {文}  退避先 {退避}")
                接続.cursor().execute(文)
                if 試行 or 中止.is_set():
                    接続.rollback()
                    判定 = "ROLLBACK"
                else:
                    接続.commit()
                    判定 = "反映済み"
                ログ("INFO", 行 + " " + 判定)
                結果.append(表示結果(行, 対象.kind, 判定, {"権限SQL": 文}))
        except Exception as 例外:
            ログ("ERROR", f"{行}  {例外}")
            結果.append(表示結果(行, "", "エラー", {"詳細": str(例外)}))
    return 結果
