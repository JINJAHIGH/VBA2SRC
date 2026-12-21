"""変更前の移行先を保存する。失敗時には呼び出し元で変更を停止する。"""

from contextlib import closing
from dataclasses import replace
from datetime import datetime

from . import apply, bcp, db, scripter
from .catalog import KINDS, Target
from .names import ObjName


def create(server, target, folder, mode, cancel, log):
    if cancel.is_set():
        raise RuntimeError("BK作成を中止しました。")
    with closing(db.connect(server, target.dst.db, autocommit=False)) as conn:
        try:
            row = apply._dst_row(conn, target)
            if not row:
                log("INFO", f"{target.dst.display()}：移行先が未作成のためBK不要")
                return
            code = row[1].strip()
            if code not in KINDS:
                raise ValueError(f"BK未対応のオブジェクトです：{code}")
            original = Target(target.dst, target.dst, KINDS[code], row[0], None, False, False, [], code)
            # SQL Server上のデータコピーで引き継がれない制約等も定義SQLに残す。
            path = apply._write_backup(folder, target, scripter.script_for(conn, original))
            conn.rollback()
            if mode == "フォルダに出力":
                if code == "U":
                    if server.認証 != "Windows":
                        raise ValueError("フォルダへのテーブルBKはWindows認証が必要です。")
                    data = path.with_suffix(".bcp")
                    bcp.run(bcp.out_cmd(server, target.dst, data), cancel)
                log("INFO", f"{target.dst.display()}：BKを保存しました（{path}）")
                return
            with closing(db.connect(server, target.src.db, autocommit=False)) as dest:
                try:
                    cur = dest.cursor()
                    base = target.src.name + f"_bk{datetime.now():%Y%m%d}"
                    n = 0
                    while True:
                        name = base + (f"_{n}" if n else "")
                        if len(name) > 128:
                            raise ValueError("BK名がSQL Serverの128文字制限を超えています。")
                        backup = ObjName(target.src.db, target.src.schema, name)
                        if not cur.execute("SELECT OBJECT_ID(?)", backup.two_part()).fetchone()[0]:
                            break
                        n += 1
                    if code == "U":
                        apply._exec(cur, f"SELECT * INTO {backup.three_part()} FROM {target.dst.three_part()} WITH (TABLOCK, HOLDLOCK)")
                    else:
                        text = scripter.definition_script(conn, replace(original, dst=backup))
                        parent = None
                        if code == "TR":
                            parent = conn.cursor().execute("SELECT OBJECT_SCHEMA_NAME(parent_id), OBJECT_NAME(parent_id) FROM sys.triggers WHERE object_id=?", original.object_id).fetchone()
                        conn.rollback()
                        # 競合しても既存BKを書き換えない。
                        text = text.replace("CREATE OR ALTER ", "CREATE ", 1)
                        apply._run_batches(cur, text)
                        if code == "TR":
                            parent_name = ObjName(backup.db, parent[0], parent[1])
                            apply._exec(cur, f"DISABLE TRIGGER {backup.two_part()} ON {parent_name.three_part()}")
                    if cancel.is_set():
                        raise RuntimeError("BK作成を中止しました。")
                    dest.commit()
                    log("INFO", f"{target.dst.display()}：BKを作成しました（{backup.display()}）")
                except Exception:
                    dest.rollback()
                    raise
        finally:
            conn.rollback()
