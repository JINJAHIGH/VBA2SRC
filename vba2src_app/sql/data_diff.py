"""移行先から移行元への行差分。読み取り順やサーバーの照合順序には依存しない。"""

from contextlib import closing
from dataclasses import dataclass, field

from .names import quote

DETAIL_LIMIT = 500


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

    @property
    def total(self):
        return self.added + self.removed + self.changed

    def record(self, before, after):
        if before is None:
            self.added += 1
        elif after is None:
            self.removed += 1
        elif before != after:
            self.changed += 1
        else:
            return
        if len(self.details) < DETAIL_LIMIT:
            self.details.append((before, after))


def _primary_key(conn, table):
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


def _rows(cursor, table, types, keys, cancel):
    values = {name: _expression(name, kind) for name, kind, _ in types}
    # 両側で同じバイト順にする。主キーがなければ全列で整列し、重複も1行ずつ消し込む。
    order = [f"CONVERT(varbinary(max), {values[k]})" for k in keys or values]
    # SQL Server では末尾の 0x00 だけが異なるバイト列が同順位になる。長さも使って順序を一意にする。
    positions = ", ".join(f"{i}, DATALENGTH({expr})" for i, expr in enumerate(order, 1))
    cursor.execute(
        f"SELECT {', '.join([*order, *values.values()])} FROM {table.two_part()} ORDER BY {positions}"
    )
    for row in cursor:
        if cancel and cancel.is_set():
            return
        key = tuple((v is not None, v) for v in row[: len(order)])
        yield key, tuple(row[len(order) :])


def _compare(result, source, destination, cancel):
    src, dst = next(source, None), next(destination, None)
    while src or dst:
        if cancel and cancel.is_set():
            return
        use_src = src and (not dst or src[0] <= dst[0])
        use_dst = dst and (not src or dst[0] <= src[0])
        result.record(dst[1] if use_dst else None, src[1] if use_src else None)
        if use_src:
            result.source += 1
            src = next(source, None)
        if use_dst:
            result.destination += 1
            dst = next(destination, None)


def compare(sconn, dconn, target, types, exists, cancel=None):
    keys = _primary_key(sconn, target.src)
    if exists and keys and set(keys) != set(_primary_key(dconn, target.dst)):
        keys = []
    result = DataDiff([name for name, _, _ in types], keys)
    with closing(sconn.cursor()) as sc, closing(dconn.cursor()) as dc:
        source = _rows(sc, target.src, types, keys, cancel)
        destination = _rows(dc, target.dst, types, keys, cancel) if exists else iter(())
        _compare(result, source, destination, cancel)
    return result
