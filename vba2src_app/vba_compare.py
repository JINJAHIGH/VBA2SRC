"""Office抽出結果の比較から、VBAの保存順と格納位置の違いを除く。"""

import re

_値 = r'(?:"(?:[^"\r\n]|"")*"|True|False|[+-]?\d+)'
_属性 = re.compile(
    rf'[ \t]*Attribute[ \t]+(\w+(?:\.\w+)*)[ \t]*='
    rf'[ \t]*{_値}(?:[ \t]*,[ \t]*{_値})*[ \t]*',
    re.IGNORECASE,
)
_VB_Base = re.compile(r"[ \t]*Attribute[ \t]+VB_Base(?=[ \t=]|$)", re.IGNORECASE)


def 属性を整列(行一覧):
    一致 = [_属性.fullmatch(行.rstrip("\r\n")) for 行 in 行一覧]
    if all(一致) and len({項目[1].casefold() for 項目 in 一致}) == len(行一覧):
        return sorted(行一覧)
    return 行一覧


def VBAソースを比較用に整える(本文, *, 整列):
    # 同じ連続ブロック内だけを扱い、手続きや条件付きコンパイルの境界を越えない。
    行一覧 = 本文.splitlines(keepends=True)
    出力, 属性一覧 = [], []
    継続中 = False
    for 行 in 行一覧:
        内容 = 行.rstrip("\r\n")
        if not 継続中 and _VB_Base.match(内容):
            continue
        if 整列 and not 継続中 and 行.endswith("\n") and _属性.fullmatch(内容):
            属性一覧.append(行)
        else:
            出力.extend(属性を整列(属性一覧))
            属性一覧.clear()
            出力.append(行)
        継続中 = 内容.rstrip().endswith((" _", "\t_"))
    出力.extend(属性を整列(属性一覧))
    return "".join(出力)


def モジュール情報を比較用に整える(情報, *, 整列):
    for モジュール in 情報.get("モジュール一覧", ()):
        if 整列:
            内部 = モジュール.get("内部保存情報", {})
            for 項目 in ("ソース開始位置（バイト）", "元の順序（0始まり）"):
                if type(内部.get(項目)) is int:
                    内部.pop(項目)
        属性 = モジュール.get("Attribute情報")
        if isinstance(属性, list) and all(isinstance(行, str) for 行 in 属性):
            属性 = [行 for 行 in 属性 if not _VB_Base.match(行)]
            モジュール["Attribute情報"] = 属性を整列(属性) if 整列 else 属性
