"""定義取得・両方向の差分・選択した付与先への権限設定。"""

from contextlib import closing
from dataclasses import dataclass, replace

from . import apply, catalog, db, jobs, scripter, snapshot
from .names import parse_name, quote
from .rows import TargetRow

環境 = {"入力どおり": None, "開発": "開発_", "UAT": "UAT_", "本番": ""}
操作一覧 = ("GRANT", "DENY", "REVOKE")
権限一覧 = ("自動", "標準一括", "SELECT", "EXECUTE", "INSERT", "UPDATE", "DELETE", "VIEW DEFINITION")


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
    if not 付与先 or 操作 not in 操作一覧 or 権限 not in 権限一覧:
        raise ValueError("付与先・操作・権限を確認してください。")
    if 対象.kind == "トリガー":
        raise ValueError("トリガーは直接の権限設定対象外です。")
    if 権限 in ("自動", "標準一括"):
        種類 = (
            接続.cursor()
            .execute("SELECT type FROM sys.objects WHERE object_id=?", 対象.object_id)
            .fetchone()[0]
        )
        from .snapshot import 標準権限

        候補 = 標準権限[種類.strip()]
        権限 = ", ".join(候補) if 権限 == "標準一括" else 候補[0]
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


def 権限を設定(サーバー, 入力, 付与先, 操作, 権限, 試行, 保存先, ログ, 中止, 進捗):
    フォルダ = jobs.runner._run_folder(保存先)
    結果 = []
    for 番号, 行 in enumerate(入力, 1):
        if 中止.is_set():
            break
        項目 = 権限結果(行)
        結果.append(項目)
        進捗(番号, len(入力), 行)
        try:
            名前 = parse_name(行)
            with closing(db.connect(サーバー, 名前.db)) as 接続:
                一覧, 失敗 = catalog.resolve(lambda _: 接続, [TargetRow(行)])
                if not 一覧:
                    raise ValueError(" / ".join(失敗))
                対象 = 一覧[0]
                項目.種別 = 接続.cursor().execute(
                    "SELECT type FROM sys.objects WHERE object_id=?", 対象.object_id
                ).fetchone()[0].strip()
                項目.変更前 = snapshot.権限表(接続, 対象, 項目.種別)
                文 = 権限文(接続, 対象, 付与先, 操作, 権限)
                退避文 = scripter.script_for(接続, 対象) + scripter.grants_script(
                    scripter.permissions(接続, 対象), 対象.src.two_part()
                )
                退避 = apply._write_backup(フォルダ, 対象, 退避文)
                ログ("INFO", f"{サーバー.server}  {行}  {文}  退避先 {退避}")
                if 中止.is_set():
                    項目.判定 = "中止"
                    break
                接続.cursor().execute(文)
                # 試行時も同じトランザクションで変更後を読み、取得に失敗した変更は確定しない。
                変更後 = snapshot.権限表(接続, 対象, 項目.種別)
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
    return 結果
