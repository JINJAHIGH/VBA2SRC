"""定義を移行先に反映する。1 オブジェクトの反映を 1 トランザクションで行う。"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import scripter, sqltext
from .catalog import KINDS, Target
from .scripter import ScriptError

_USE_ONLY = re.compile(r"(?is)\A\s*USE\s+(?:\[(?:[^\]]|\]\])*\]|\w+)\s*;?\s*\Z")
_RESET_SET = "SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON;"


@dataclass
class Outcome:
    status: str  # "ok" / "skip" / "error"
    messages: list[tuple[str, str]] = field(default_factory=list)


def _dst_row(dst_conn, t: Target):
    return (
        dst_conn.cursor()
        .execute("SELECT object_id, type FROM sys.objects WHERE object_id = OBJECT_ID(?)", t.dst.two_part())
        .fetchone()
    )


def _write_backup(folder: Path, t: Target, text: str) -> Path:
    path = Path(folder) / "backup" / f"{t.dst.file_stem()}.sql"
    path.parent.mkdir(parents=True, exist_ok=True)
    scripter.SQL保存(path, text)
    return path


def _batched(script: str) -> str:
    """バッチの前後の空行の違いを無視して比べるため、バッチに分けて GO でつなぎ直す。"""
    return "\nGO\n".join(sqltext.split_batches(script))


def _exec(cur, sql: str) -> None:
    cur.execute(sql)
    while cur.nextset():  # 複数文のバッチの後ろの文のエラーも出す
        pass


def _run_batches(cur, script: str) -> None:
    for batch in sqltext.split_batches(script):
        if not _USE_ONLY.match(batch):
            _exec(cur, batch)


@dataclass
class _State:
    """反映するかどうかを決める材料。反映（apply_object）と対象の確認（compare）で同じものを使う。"""

    t: Target
    src_def: str
    row: object  # 移行先の (object_id, type)。無ければ None
    dst: Target | None
    dst_def: str | None

    @property
    def foreign(self) -> bool:
        """移行先に同じ名前の別の種類のオブジェクトがある。"""
        return bool(self.row) and (self.dst is None or self.dst.kind != self.t.kind)

    @property
    def definition_same(self) -> bool:
        return (
            self.dst_def is not None
            and sqltext.compare(_batched(self.src_def), _batched(self.dst_def)) == "同じ"
        )


def comparison_state(src_conn, dst_conn, t: Target) -> _State:
    src_def = scripter.definition_script(src_conn, t)
    row = _dst_row(dst_conn, t)
    dst = None
    if row and row[1].strip() in KINDS:
        code = row[1].strip()
        dst = Target(t.dst, t.dst, KINDS[code], row[0], None, False, False, [], code)
    st = _State(t, src_def, row, dst, None)
    if dst is not None and not st.foreign:
        st.dst_def = scripter.definition_script(dst_conn, dst)
        if t.kind == "表":
            st.src_def = scripter.比較定義(src_conn, t, st.src_def)
            st.dst_def = scripter.比較定義(dst_conn, dst, st.dst_def)
    return st


@dataclass(frozen=True)
class Comparison:
    diff: str  # "新規"・"同じ"・"違う"
    definition_differs: bool  # 移行先に同じ種類であり、定義が違う（表なら反映しない）


def compare(src_conn, dst_conn, t: Target) -> Comparison:
    """反映と同じ決まりで、移行先と比べる。同じなら反映は飛ばす。"""
    st = comparison_state(src_conn, dst_conn, t)
    if st.row is None:
        return Comparison("新規", False)
    if st.foreign:
        return Comparison("違う", False)
    same = st.definition_same
    return Comparison("同じ" if same else "違う", not same)


def compare_object(src_conn, dst_conn, t: Target) -> str:
    return compare(src_conn, dst_conn, t).diff


def apply_object(src_conn, dst_conn, t: Target, folder: Path, dry_run: bool, cancel=None) -> Outcome:
    name = t.dst.display()
    msgs: list[tuple[str, str]] = []
    try:
        return _apply(src_conn, dst_conn, t, folder, dry_run, name, msgs, cancel)
    except ScriptError as e:
        dst_conn.rollback()
        return Outcome("error", msgs + [("ERROR", str(e))])
    except Exception as e:
        dst_conn.rollback()
        return Outcome("error", msgs + [("ERROR", f"{name}：反映に失敗しました（ROLLBACK しました）：{e}")])


def _apply(src_conn, dst_conn, t, folder, dry_run, name, msgs, cancel=None) -> Outcome:
    st = comparison_state(src_conn, dst_conn, t)

    if st.foreign:
        dst_conn.rollback()
        return Outcome(
            "error",
            [
                (
                    "ERROR",
                    f"{name}：移行先に別の種類のオブジェクトがあるため反映しません（{st.row[1].strip()}）",
                )
            ],
        )

    definition_same = st.definition_same
    if st.dst is not None:
        path = _write_backup(folder, t, scripter.script_for(dst_conn, st.dst))
        msgs.append(("INFO", f"{name}：退避しました（{path}）"))
        if t.kind == "表" and not definition_same:
            dst_conn.rollback()
            return Outcome(
                "error", msgs + [("ERROR", f"{name}：表の定義が違うため反映しません（作り直しはしません）")]
            )
    if definition_same:
        dst_conn.rollback()
        return Outcome("skip", msgs + [("INFO", f"{name}：移行元と同じ定義のため飛ばしました")])

    cur = dst_conn.cursor()
    _exec(cur, _RESET_SET)
    _run_batches(cur, st.src_def)
    _exec(cur, _RESET_SET)
    if cur.execute("SELECT XACT_STATE()").fetchone()[0] != 1:
        raise RuntimeError("トランザクションが続けられない状態になりました")
    if cancel is not None and cancel.is_set():
        dst_conn.rollback()
        return Outcome("skip", msgs + [("WARN", f"{name}：中止のためROLLBACKしました")])
    if dry_run:
        dst_conn.rollback()
        msgs.append(("DRY", f"{name}：定義を反映できます（dry-run のため ROLLBACK しました）"))
    else:
        dst_conn.commit()
        msgs.append(("INFO", f"{name}：定義を反映しました"))
    return Outcome("ok", msgs)
