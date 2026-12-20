"""定義取得・両方向の差分・選択した付与先への権限設定。"""

import getpass
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import datetime

from . import apply, catalog, db, jobs, scripter, snapshot
from .names import parse_name, quote
from .rows import TargetRow

環境 = {"入力どおり": None, "開発": "開発_", "UAT": "UAT_", "本番": ""}
操作一覧 = ("GRANT", "DENY", "REVOKE")
権限一覧 = ("自動", "SELECT", "EXECUTE", "INSERT", "UPDATE", "DELETE", "VIEW DEFINITION")


def 権限選択(権限):
    値 = [x.strip() for x in 権限.split(",")] if isinstance(権限, str) else list(権限)
    値 = list(dict.fromkeys(値))
    if not 値 or any(x not in 権限一覧 for x in 値) or ("自動" in 値 and len(値) != 1):
        raise ValueError("権限を選択してください。自動はほかの権限と同時に選択できません。")
    return 値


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


def 権限文(接続, 対象, 付与先, 操作, 権限):
    候補 = 権限選択(権限)
    if not 付与先 or 操作 not in 操作一覧:
        raise ValueError("付与先・操作・権限を確認してください。")
    if 対象.kind == "トリガー":
        raise ValueError("トリガーは直接の権限設定対象外です。")
    if 候補 == ["自動"]:
        種類 = (
            接続.cursor()
            .execute("SELECT type FROM sys.objects WHERE object_id=?", 対象.object_id)
            .fetchone()[0]
        )
        種類 = 種類.strip()
        if 種類 in ("IF", "TF", "FT"):
            候補 = ["SELECT", "EXECUTE"]
        elif 種類 in ("P", "PC", "FN", "FS"):
            候補 = ["EXECUTE"]
        elif 種類 in ("U", "V"):
            候補 = ["SELECT", "INSERT", "UPDATE", "VIEW DEFINITION"]
        else:
            raise ValueError("自動の権限設定に対応していないオブジェクトです。")
    権限 = ", ".join(候補)
    前置詞 = "FROM" if 操作 == "REVOKE" else "TO"
    相手 = [quote(x.strip()) for x in 付与先.split(",") if x.strip()]
    if not 相手:
        raise ValueError("ロール名を入力してください。")
    return f"{操作} {権限} ON OBJECT::{対象.src.two_part()} {前置詞} {', '.join(相手)};"


@dataclass
class 権限結果:
    名前: str
    種別: str = "?"
    判定: str = "エラー"
    変更前: list | None = None
    変更後: list | None = None
    詳細: str = ""
    証跡: dict = field(default_factory=dict)


def 実行証跡(サーバー, 行, 付与先, 操作, 権限, 試行):
    return {"実行日時": datetime.now().astimezone().isoformat(timespec="seconds"),
            "実行者": getpass.getuser(), "接続名": サーバー.表示名 or サーバー.接続名,
            "サーバー": サーバー.server, "認証": サーバー.認証,
            "オブジェクト": 行, "権限ロール": 付与先, "操作": 操作,
            "選択権限": 権限, "dry-run": str(試行)}


def 接続証跡(接続, 項目):
    try:
        ログイン = 接続.cursor().execute("SELECT ORIGINAL_LOGIN(), SUSER_SNAME()").fetchone()
        項目.証跡.update({"SQLログイン": str(ログイン[0]), "SQL実行者": str(ログイン[1])})
    except Exception:
        項目.証跡["SQL実行者"] = "取得不可"


def 現在の権限(サーバー, 入力, 付与先, ログ, 中止, 進捗):
    結果 = []
    for 番号, 行 in enumerate(入力, 1):
        if 中止.is_set():
            break
        項目 = 権限結果(行, 証跡=実行証跡(サーバー, 行, 付与先, "権限確認", "", False))
        結果.append(項目)
        進捗(番号, len(入力), 行)
        try:
            名前 = parse_name(行)
            with closing(db.connect(サーバー, 名前.db)) as 接続:
                接続証跡(接続, 項目)
                一覧, 失敗 = catalog.resolve(lambda _: 接続, [TargetRow(行)])
                if not 一覧:
                    raise ValueError(" / ".join(失敗))
                対象 = 一覧[0]
                項目.種別 = 接続.cursor().execute("SELECT type FROM sys.objects WHERE object_id=?", 対象.object_id).fetchone()[0].strip()
                項目.変更前 = snapshot.権限表(接続, 対象, 項目.種別)
                項目.判定 = "確認済み"
                ログ("INFO", f"{行} 現在の権限を取得しました。")
        except Exception as 例外:
            項目.詳細 = str(例外)
            ログ("ERROR", f"{行}  {例外}")
        項目.証跡["完了日時"] = datetime.now().astimezone().isoformat(timespec="seconds")
    return 結果


def 権限監査Markdown(結果, ログ=()):
    def 値(x):
        return str(x).replace("|", "\\|").replace("\r", "").replace("\n", "<br>")
    行 = ["# SQL権限 操作記録", "", "対象ごとの実行情報と取得した権限の証跡です。", ""]
    for 項目 in 結果:
        行.extend([f"## {値(項目.名前)}", "", "| 項目 | 内容 |", "| --- | --- |"])
        for 名, 内容 in {**項目.証跡, "種別": 項目.種別, "結果": 項目.判定, "詳細": 項目.詳細 or "―"}.items():
            行.append(f"| {値(名)} | {値(内容)} |")
        for 名, データ in (("変更前", 項目.変更前), ("変更後（試行・未反映）" if 項目.判定 == "ROLLBACK" else "変更後", 項目.変更後)):
            行.extend(["", f"### {名}", ""])
            if データ is None:
                行.append("対象外（読み取りのみ）" if 項目.判定 == "確認済み" else "未取得")
            elif not データ:
                行.append("権限の記録はありません。")
            else:
                列 = list(dict.fromkeys(k for r in データ for k in r))
                行.extend(["| " + " | ".join(map(値, 列)) + " |", "| " + " | ".join("---" for _ in 列) + " |"])
                行.extend("| " + " | ".join(値(r.get(k, "")) for k in 列) + " |" for r in データ)
        行.append("")
    if ログ:
        行.extend(["## 実行メッセージ", ""])
        行.extend(f"- {値(x)}" for x in ログ)
    return "\n".join(行).rstrip() + "\n"


def 権限を設定(サーバー, 入力, 付与先, 操作, 権限, 試行, 保存先, ログ, 中止, 進捗):
    フォルダ = jobs.runner._run_folder(保存先)
    結果 = []
    for 番号, 行 in enumerate(入力, 1):
        if 中止.is_set():
            break
        項目 = 権限結果(行, 証跡=実行証跡(サーバー, 行, 付与先, 操作, 権限, 試行))
        結果.append(項目)
        進捗(番号, len(入力), 行)
        try:
            名前 = parse_name(行)
            with closing(db.connect(サーバー, 名前.db)) as 接続:
                接続証跡(接続, 項目)
                一覧, 失敗 = catalog.resolve(lambda _: 接続, [TargetRow(行)])
                if not 一覧:
                    raise ValueError(" / ".join(失敗))
                対象 = 一覧[0]
                項目.種別 = 接続.cursor().execute(
                    "SELECT type FROM sys.objects WHERE object_id=?", 対象.object_id
                ).fetchone()[0].strip()
                項目.変更前 = snapshot.権限表(接続, 対象, 項目.種別)
                文 = 権限文(接続, 対象, 付与先, 操作, 権限)
                項目.証跡["実行SQL"] = 文
                退避文 = scripter.script_for(接続, 対象) + scripter.grants_script(
                    scripter.permissions(接続, 対象), 対象.src.two_part()
                )
                退避 = apply._write_backup(フォルダ, 対象, 退避文)
                項目.証跡["退避先"] = str(退避)
                ログ("INFO", f"{サーバー.server}  {行}  {文}  退避先 {退避}")
                if 中止.is_set():
                    項目.判定 = "中止"
                    break
                try:
                    接続.cursor().execute(文)
                    # 試行時も同じトランザクションで読み、拒否された権限を含む変更は確定しない。
                    変更後 = snapshot.権限表(接続, 対象, 項目.種別)
                except Exception:
                    接続.rollback()
                    raise
                if 試行 or 中止.is_set():
                    接続.rollback()
                    判定 = "ROLLBACK"
                else:
                    接続.commit()
                    判定 = "反映済み"
                項目.判定 = 判定
                項目.変更後 = 変更後
                ログ("INFO", 行 + " " + 判定)
        except Exception as 例外:
            ログ("ERROR", f"{行}  {例外}")
            項目.詳細 = str(例外)
        項目.証跡["完了日時"] = datetime.now().astimezone().isoformat(timespec="seconds")
    return 結果
