"""テーブルのデータを bcp とグローバル一時テーブルで入れ替える。1 テーブルの入替を 1 トランザクションで行う。"""

import os
import re
import shutil
import tempfile
import threading
from datetime import datetime
from enum import StrEnum
from pathlib import Path

import pyodbc

from . import bcp, db
from .apply import Outcome
from .catalog import Target
from .config import Server
from .names import ObjName, quote


def temp_name(obj: ObjName) -> str:
    safe = re.sub(r"[^0-9A-Za-z]", "_", obj.name)[:60]
    return f"##swap_{safe}_{os.getpid()}_{datetime.now().strftime('%H%M%S%f')[:9]}"


class Mode(StrEnum):
    APPEND = "追記"
    SKIP = "追記（重複スキップ）"
    UPSERT = "追記・更新（UPSERT）"
    REPLACE = "全件入替"


def primary_key(conn, table):
    return [
        row[0]
        for row in conn.cursor().execute(
            "SELECT c.name FROM sys.indexes i JOIN sys.index_columns ic "
            "ON i.object_id=ic.object_id AND i.index_id=ic.index_id "
            "JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id "
            "WHERE i.object_id=OBJECT_ID(?) AND i.is_primary_key=1 AND ic.key_ordinal>0 "
            "ORDER BY ic.key_ordinal",
            table.two_part(),
        )
    ]


def columns_differ(src_cols: list[str], dst_cols: list[str]) -> bool:
    return list(src_cols) != list(dst_cols)


class _Cancel(Exception):
    pass


def _check(cancel: threading.Event) -> None:
    if cancel.is_set():
        raise _Cancel()


def _dst_columns(cur, t: Target) -> list[tuple[str, bool, bool, bool]]:
    """(名前, 計算列か, rowversion か, IDENTITY か) を column_id 順に。計算列と rowversion は INSERT に入れない。"""
    cur.execute(
        "SELECT name, is_computed, CASE WHEN system_type_id = 189 THEN 1 ELSE 0 END, is_identity "
        "FROM sys.columns WHERE object_id = OBJECT_ID(?) ORDER BY column_id",
        t.dst.three_part(),
    )
    return [(r[0], bool(r[1]), bool(r[2]), bool(r[3])) for r in cur.fetchall()]


def _type_text(name: str, max_length: int, precision: int, scale: int) -> str:
    if name in ("decimal", "numeric"):
        return f"{name}({precision},{scale})"
    if name in ("char", "varchar", "binary", "varbinary"):
        return f"{name}({'max' if max_length == -1 else max_length})"
    if name in ("nchar", "nvarchar"):
        return f"{name}({'max' if max_length == -1 else max_length // 2})"
    if name in ("datetime2", "time", "datetimeoffset"):
        return f"{name}({scale})"
    return name


def column_types(cur, table: ObjName) -> list[tuple[str, str, str | None]]:
    """(列名, 型の表記, 照合順序) を column_id 順に。"""
    cur.execute(
        "SELECT c.name, ty.name, c.max_length, c.precision, c.scale, c.collation_name "
        "FROM sys.columns c JOIN sys.types ty ON ty.user_type_id = c.user_type_id "
        "WHERE c.object_id = OBJECT_ID(?) ORDER BY c.column_id",
        table.three_part(),
    )
    return [(r[0], _type_text(r[1], r[2], r[3], r[4]), r[5]) for r in cur.fetchall()]


def first_type_diff(src_types, dst_types) -> tuple[str, str, str] | None:
    """名前・数・順番が同じ列の並びで、型・長さ・精度・位取り・照合順序が最初に違う列。(列名, 移行元の型, 移行先の型)。
    NULL 可かどうかは見ない。"""
    for (n, st, sc), (_, dt, dc) in zip(src_types, dst_types):
        if st != dt or sc != dc:
            if st == dt:
                return n, f"{st} collate {sc}", f"{dt} collate {dc}"
            return n, st, dt
    return None


def _table_missing(cur, t: Target) -> bool:
    return cur.execute("SELECT OBJECT_ID(?, 'U')", t.dst.three_part()).fetchone()[0] is None


def _missing_outcome(t: Target, dry_run: bool) -> Outcome:
    d = t.dst.display()
    if dry_run:  # 反映も dry-run なら、テーブルはまだ作られていない
        return Outcome(
            "skip",
            [("WARN", f"{d}：移行先にテーブルがありません（反映が dry-run のときは入替を確かめられません）")],
        )
    return Outcome("error", [("ERROR", f"{d}：移行先にテーブルがありません")])


def _mismatch(src: Server, cur, t: Target, dst_names: list[str]) -> str | None:
    """列の名前・数・順番、型・照合順序が移行元とそろわなければ、その誤りの文。"""
    d = t.dst.display()
    if columns_differ(t.columns, dst_names):
        return f"{d}：移行元と列が違うため入替しません"
    sconn = db.connect(src, t.src.db, autocommit=True)
    try:
        src_types = column_types(sconn.cursor(), t.src)
    finally:
        sconn.close()
    diff = first_type_diff(src_types, column_types(cur, t.dst))
    if diff:
        return f"{d}：移行元と列の型が違うため入替しません（{diff[0]}：{diff[1]} → {diff[2]}）"
    return None


def _count(cur, table: str) -> int:
    return int(cur.execute(f"SELECT COUNT_BIG(*) FROM {table}").fetchone()[0])


def _drop_temp(conn, name: str) -> None:
    try:
        conn.rollback()
        conn.cursor().execute("SET LOCK_TIMEOUT 5000")
        conn.cursor().execute(f"IF OBJECT_ID('tempdb..{name}') IS NOT NULL DROP TABLE {name}")
        conn.commit()
    except pyodbc.Error:
        pass


def _transfer(cur, table, temp, cols, keys, mode, cancel):
    """一時テーブルから移行先へ書き込む。確定前に移行先の期待件数と照合する。"""
    before = _count(cur, table)
    source = _count(cur, temp)
    insert_cols = [name for name, computed, version, _ in cols if not computed and not version]
    matched = 0
    condition = ""
    if mode == Mode.REPLACE:
        cur.execute(f"DELETE FROM {table}")
    elif mode in (Mode.SKIP, Mode.UPSERT):
        key_list = ", ".join(quote(k) for k in keys)
        if cur.execute(
            f"SELECT TOP (1) 1 FROM {temp} GROUP BY {key_list} HAVING COUNT_BIG(*) > 1"
        ).fetchone():
            raise ValueError("移行先の主キーで照合すると、移行元に重複する行があります。")
        join = " AND ".join(f"d.{quote(k)} = s.{quote(k)}" for k in keys)
        # 判断からINSERTまで、移行先の一致行と未登録キーの範囲を保持する。
        matched = cur.execute(
            f"SELECT COUNT_BIG(*) FROM {temp} AS s JOIN {table} AS d WITH (UPDLOCK, HOLDLOCK) ON {join}"
        ).fetchone()[0]
        condition = f" WHERE NOT EXISTS (SELECT 1 FROM {table} AS d WHERE {join})"
        updates = [
            f"{quote(name)} = s.{quote(name)}"
            for name, computed, version, identity in cols
            if name not in keys and not (computed or version or identity)
        ]
        if mode == Mode.UPSERT and updates and matched:
            cur.execute(f"UPDATE d SET {', '.join(updates)} FROM {table} AS d JOIN {temp} AS s ON {join}")
    _check(cancel)
    if source > matched:
        identity = any(col[3] for col in cols)
        if identity:
            cur.execute(f"SET IDENTITY_INSERT {table} ON")
        columns = ", ".join(quote(c) for c in insert_cols)
        values = ", ".join(f"s.{quote(c)}" for c in insert_cols)
        cur.execute(f"INSERT INTO {table} ({columns}) SELECT {values} FROM {temp} AS s{condition}")
        if identity:
            cur.execute(f"SET IDENTITY_INSERT {table} OFF")
    after = _count(cur, table)
    want = source if mode == Mode.REPLACE else before + source - matched
    if after != want:
        raise ValueError(f"件数が合いません（期待 {want} 行・実際 {after} 行）")
    match_info = f"・主キー一致 {matched:,} 行" if keys else ""
    return f"{mode}　移行元 {source:,} 行{match_info}・移行先 {before:,} 行 → {after:,} 行"


def swap_table(
    src: Server, dst: Server, t: Target, folder: Path, mode: Mode, dry_run: bool, cancel: threading.Event, *, backup=True
) -> Outcome:
    d = t.dst.display()
    msgs: list[tuple[str, str]] = []

    def err(text: str) -> Outcome:
        msgs.append(("ERROR", text))
        return Outcome("error", msgs)

    tmpdir = Path(tempfile.mkdtemp(prefix="vba2src_swap_"))
    temp = temp_name(t.dst)
    conn = None
    try:
        mode = Mode(mode)
        conn = db.connect(dst, t.dst.db)
        cur = conn.cursor()
        if _table_missing(cur, t):
            return _missing_outcome(t, dry_run)
        cols = _dst_columns(cur, t)
        bad = _mismatch(src, cur, t, [c[0] for c in cols])
        if bad:
            return err(bad)
        if dry_run and dst.production:
            危険 = (
                any(c[3] for c in cols)
                or cur.execute(
                    "SELECT 1 FROM sys.triggers WHERE parent_id=OBJECT_ID(?)", t.dst.two_part()
                ).fetchone()
            )
            if 危険:
                conn.rollback()
                return check_table(src, dst, t)
        keys = []
        if mode in (Mode.SKIP, Mode.UPSERT):
            keys = primary_key(conn, t.dst)
            if not keys:
                return err(f"{d}：{mode}には移行先の主キーが必要です。")
            if any(name in keys and (computed or version) for name, computed, version, _ in cols):
                return err(f"{d}：計算列・rowversionを含む主キーでは{mode}を実行できません。")
        conn.rollback()
        cur.execute("SET XACT_ABORT ON; SET NOCOUNT ON;")
        _check(cancel)

        if backup and not dry_run:
            backup_path = Path(folder) / "backup" / f"{t.dst.file_stem()}.bcp"
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            bcp.run(bcp.out_cmd(dst, t.dst, backup_path), cancel)
            msgs.append(("INFO", f"{d}：退避しました（{backup_path}）"))
        _check(cancel)

        data = tmpdir / "src.bcp"
        bcp.run(bcp.out_cmd(src, t.src, data), cancel)
        _check(cancel)

        cur.execute(f"SELECT TOP 0 * INTO {temp} FROM {t.dst.three_part()}")
        conn.commit()  # 一時テーブルの作成を先に確定し、別接続の bcp が待たされないようにする
        bcp.run(bcp.in_cmd(dst, temp, data), cancel)
        _check(cancel)

        detail = _transfer(cur, t.dst.three_part(), temp, cols, keys, mode, cancel)
        msgs.append(("INFO", f"{d}：件数の照合 OK（{detail}）"))
        _check(cancel)
        if dry_run:
            conn.rollback()
            msgs.append(("DRY", f"{d}：入替できます（dry-run のため ROLLBACK しました）"))
        else:
            conn.commit()
            msgs.append(("INFO", f"{d}：入替しました"))
        return Outcome("ok", msgs)
    except (_Cancel, bcp.Cancelled):
        _rollback(conn)
        return err(f"{d}：中止しました（ROLLBACK 済み）")
    except bcp.BcpNotFound:
        _rollback(conn)
        return err(f"{d}：bcp が見つかりません（SQL Server のコマンドラインツールを入れてください）")
    except Exception as e:  # noqa: BLE001 - どんな失敗でもそのテーブルだけ戻して次へ
        _rollback(conn)
        return err(f"{d}：入替に失敗しました（ROLLBACK しました）：{e}")
    finally:
        if conn is not None:
            _drop_temp(conn, temp)
            try:
                conn.close()
            except pyodbc.Error:
                pass
        shutil.rmtree(tmpdir, ignore_errors=True)


def check_table(src: Server, dst: Server, t: Target) -> Outcome:
    """本番の dry-run で、IDENTITY・トリガーのあるテーブルの入替の代わりに行う確認。列（名前・数・順番・型）と件数だけを見る。
    bcp も DML も退避もしない。"""
    d = t.dst.display()
    conn = sconn = None
    try:
        conn = db.connect(dst, t.dst.db, autocommit=True)
        cur = conn.cursor()
        if _table_missing(cur, t):
            return _missing_outcome(t, True)
        bad = _mismatch(src, cur, t, [c[0] for c in _dst_columns(cur, t)])
        if bad:
            return Outcome("error", [("ERROR", bad)])
        m = _count(cur, t.dst.three_part())
        sconn = db.connect(src, t.src.db, autocommit=True)
        n = _count(sconn.cursor(), t.src.three_part())
        return Outcome(
            "skip",
            [
                (
                    "INFO",
                    f"{d}：確認だけ行いました（移行元 {n} 行・移行先 {m} 行。"
                    "本番の dry-run のため入替は流しません）",
                )
            ],
        )
    except Exception as e:  # noqa: BLE001 - そのテーブルだけ誤りにして次へ
        return Outcome("error", [("ERROR", f"{d}：確認に失敗しました：{e}")])
    finally:
        for c in (sconn, conn):
            if c is not None:
                try:
                    c.close()
                except pyodbc.Error:
                    pass


def _rollback(conn) -> None:
    if conn is not None:
        try:
            conn.rollback()
        except pyodbc.Error:
            pass
