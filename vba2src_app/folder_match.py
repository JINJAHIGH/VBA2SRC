"""フォルダ比較で実ファイル単位に対応を決め、抽出したモジュールにも適用する。"""

from dataclasses import replace
from pathlib import Path

from .formats import 対応拡張子


def 名前を対応付ける(left, right, choose):
    candidates = {}
    reverse = {}
    groups = {}
    for b in sorted(right - left):
        groups.setdefault((b.parent, b.suffix.lower()), []).append(b)
    for a in sorted(left - right):
        for b in groups.get((a.parent, a.suffix.lower()), ()):
            short, long = sorted((a.stem.lower(), b.stem.lower()), key=len)
            backup = a.suffix.lower() in 対応拡張子 and long == short + "_bk"
            if backup or (len(short) >= 4 and short in long):
                candidates.setdefault(a, []).append(b)
                reverse.setdefault(b, []).append(a)
    result = {}
    for a, options in candidates.items():
        if len(options) == 1 and len(reverse[options[0]]) == 1:
            result[options[0]] = a
        elif len(options) > 1:
            available = [b for b in options if b not in result]
            if available and (b := choose(a, available)):
                result[b] = a
    for b, options in reverse.items():
        available = [a for a in options if len(candidates[a]) == 1]
        if b not in result and len(options) > 1 and available and (a := choose(b, available)):
            result[b] = a
    return result


def 対応を設定(record, base, target, choose):
    if base == target or (base, target) in record.ファイル対応:
        return
    left, right = record.結果[base], record.結果[target]
    if not left.処理明細 or not right.処理明細:
        return

    def paths(item):
        return {p.relative_to(item.パス) for p, *_ in item.処理明細}

    mapping = 名前を対応付ける(paths(left), paths(right), choose)
    record.ファイル対応[base, target] = mapping
    record.ファイル対応[target, base] = {v: k for k, v in mapping.items()}


def 対応を反映(record, base, target):
    item = record.結果[target]
    mapping = record.ファイル対応.get((base, target))
    if not mapping:
        return item

    def rename(path):
        prefix = Path(path.parts[0]) if record.モード == "自動" else Path()
        relative = path.relative_to(prefix)
        # 突合の対象は入力時に列挙したファイルだけ。抽出後の相対パスはそのまま残す。
        for source in (relative, *relative.parents):
            if source in mapping:
                return prefix / mapping[source] / relative.relative_to(source)
        return path

    return replace(item, 比較内容={rename(k): v for k, v in item.比較内容.items()},
                   比較対象外=frozenset(map(rename, item.比較対象外)))
