"""移行先から移行元への行差分。読み取り順やサーバーの照合順序には依存しない。"""

from collections import Counter
from contextlib import closing
from dataclasses import dataclass, field
from heapq import merge
from itertools import groupby
from operator import itemgetter

from .names import quote
from .swap import primary_key

DETAIL_LIMIT = 100


@dataclass
class DataDiff:
    columns: list[str]
    keys: list[str]
    source: int = 0
    destination: int = 0
    added: int = 0
    removed: int = 0
    changed: int = 0
    details: list[tuple] = field(default_factory=list)
    truncated: bool = False

    @property
    def total(self):
        return self.added + self.removed + self.changed

    def record(self, before, after):
        if before == after:
            return
        if self.total >= DETAIL_LIMIT:
            self.truncated = True
            return
        if before is None:
            self.added += 1
        elif after is None:
            self.removed += 1
        else:
            self.changed += 1
        self.details.append((before, after))


def _expression(name, kind):
    column = quote(name)
    # Python の時刻型では小数秒の第7桁やオフセットが失われる場合がある。
    if kind.partition("(")[0] in ("datetime2", "datetimeoffset", "time"):
        return f"CONVERT(nvarchar(48), {column}, 126)"
    if kind in ("text", "ntext", "xml"):
        return f"CONVERT(nvarchar(max), {column})"
    if kind == "image":
        return f"CONVERT(varbinary(max), {column})"
    return column


def _rows(cursor, table, types, keys, cancel, *, new_table=False):
    values = {name: _expression(name, kind) for name, kind, _ in types}
    # メモリに全行を保持せずに済むよう、照合する行を同じグループに集める。
    # ハッシュは振り分け専用。衝突やグループ内の行順は判定に影響しない。
    parts = [f"ISNULL(CONVERT(varbinary(max), {values[k]}), 0x)" for k in keys or values]
    binary = " + ".join(parts) or "0x"
    group = f"CONVERT(binary(2), HASHBYTES('SHA2_256', {binary}))"
    if new_table:
        # 移行先にテーブルがなければ、すべて追加なので全件の整列は不要。
        group = f"TOP ({DETAIL_LIMIT + 1}) 0"
    order = "" if new_table else " ORDER BY 1"
    cursor.execute(f"SELECT {', '.join([group, *values.values()])} FROM {table.two_part()}{order}")
    for row in cursor:
        if cancel and cancel.is_set():
            return
        yield row[0], tuple(row[1:])


def _compare(result, source, destination, cancel):
    # 同じグループでは移行先を先に読み、主キーで対応付ける。主キーなしなら全列と出現回数を使う。
    indices = [result.columns.index(k) for k in result.keys]
    rows = merge(
        ((g, False, row) for g, row in destination),
        ((g, True, row) for g, row in source),
        key=itemgetter(0, 1),
    )
    for _, group in groupby(rows, itemgetter(0)):
        remaining = Counter()
        old = {}
        for _, is_source, row in group:
            if cancel and cancel.is_set():
                return
            key = tuple(row[i] for i in indices) if indices else row
            if not is_source:
                result.destination += 1
                remaining[key] += 1
                old[key] = row
                continue
            result.source += 1
            if remaining[key]:
                remaining[key] -= 1
                result.record(old[key], row)
            else:
                result.record(None, row)
            if result.truncated:
                return
        for key in remaining.elements():
            result.record(old[key], None)
            if result.truncated:
                return


def compare(sconn, dconn, target, types, exists, cancel=None):
    keys = primary_key(sconn, target.src)
    if exists and keys and set(keys) != set(primary_key(dconn, target.dst)):
        keys = []
    # DBごとに自動採番され、入替でも書き込まない rowversion は比較から外す。
    types = [t for t in types if t[1].lower() not in ("timestamp", "rowversion")]
    columns = [name for name, _, _ in types]
    if not set(keys).issubset(columns):
        keys = []
    result = DataDiff(columns, keys)
    with closing(sconn.cursor()) as sc, closing(dconn.cursor()) as dc:
        source = _rows(sc, target.src, types, keys, cancel, new_table=not exists)
        destination = _rows(dc, target.dst, types, keys, cancel) if exists else iter(())
        _compare(result, source, destination, cancel)
    return result
