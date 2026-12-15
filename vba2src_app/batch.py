"""通常の抽出結果を使った比較と検索。"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher
from io import StringIO
from pathlib import Path

from .file_content import 通常ファイル情報
from .formats import 対応拡張子 as 対応拡張子
from .model import 抽出結果
from .output import 抽出出力を列挙
from .paths import 安全な保存名, 日本時間
from .run import 抽出を実行
from .vba_compare import VBAソースを比較用に整える, モジュール情報を比較用に整える

状態名 = {"insert": "追加", "delete": "削除", "replace": "変更", "equal": "同一"}


@dataclass
class 抽出項目:
    パス: Path
    フォルダ: Path | None
    状態: str
    診断: str
    比較内容: dict
    検索内容: dict
    処理明細: tuple = ()
    比較対象外: frozenset = frozenset()
    更新日時: str | None = None
    元ファイル情報: dict[Path, tuple[str, int]] = field(default_factory=dict)
    保存用抽出: list[tuple[Path, 抽出結果 | None, str]] = field(default_factory=list, repr=False)


def パス一覧を読む(本文, *, フォルダを許可=False):
    パス一覧 = [Path(行.strip().strip('"')) for 行 in 本文.splitlines() if 行.strip()]
    if not パス一覧 or any(not パス.is_absolute() for パス in パス一覧):
        種類 = "ファイルまたはフォルダ" if フォルダを許可 else "Officeファイル"
        raise ValueError(f"{種類}のフルパスを1行に1件ずつ入力してください。")
    return list(dict.fromkeys(パス一覧))


def フォルダを検索(親, 再帰, 除外フォルダ, 除外ファイル):
    if not 親.is_dir():
        raise ValueError("検索するフォルダを指定してください。")
    除外フォルダ = {名前.strip().casefold() for 名前 in 除外フォルダ}
    除外ファイル = {名前.strip().casefold() for 名前 in 除外ファイル}
    for 現在地, フォルダ一覧, ファイル一覧 in 親.walk():
        フォルダ一覧[:] = sorted(
            名前 for 名前 in フォルダ一覧 if 再帰 and 名前.casefold() not in 除外フォルダ
        )
        yield from (
            現在地 / 名前
            for 名前 in sorted(ファイル一覧)
            if 名前.casefold() not in 除外ファイル and Path(名前).suffix.lower() in 対応拡張子
        )


def 作業フォルダを作成(親, 名前, モード):
    if 名前 and (名前 != 安全な保存名(名前) or 名前 in (".", "..")):
        raise ValueError("フォルダ名にはWindowsで使用できる名前を入力してください。")
    名前 = 名前 or f"{モード}_{datetime.now(日本時間):%Y%m%d_%H%M%S}"
    親.mkdir(parents=True, exist_ok=True)
    番号 = 0
    while True:
        フォルダ = 親 / (f"{名前}_{番号:03d}" if 番号 else 名前)
        try:
            フォルダ.mkdir()
            return フォルダ
        except FileExistsError:
            番号 += 1


def JSON項目を列挙(値, 場所=""):
    if isinstance(値, dict):
        for 名前, 内容 in 値.items():
            yield from JSON項目を列挙(内容, f"{場所} / {名前}" if 場所 else 名前)
    elif isinstance(値, list) and 値:
        識別子の件数 = {}
        for 番号, 内容 in enumerate(値, 1):
            if isinstance(内容, dict):
                識別子 = " / ".join(
                    str(内容[キー])
                    for キー in ("名前", "識別子", "スコープ", "シート名")
                    if 内容.get(キー) is not None
                )
            else:
                識別子 = ""
            識別子 = 識別子 or str(番号)
            件数 = 識別子の件数.get(識別子, 0) + 1
            識別子の件数[識別子] = 件数
            yield from JSON項目を列挙(内容, f"{場所} / {識別子}" + (f" ({件数})" if 件数 > 1 else ""))
    else:
        yield 場所, 値 if isinstance(値, str) else json.dumps(値, ensure_ascii=False)


def 出力内容を読む(フォルダ, *, VBA保存差分を無視=False):
    if フォルダ is None:
        return {}, {}
    return 出力を分類(出力ファイルを列挙(フォルダ), VBA保存差分を無視=VBA保存差分を無視)


def 出力ファイルを列挙(フォルダ):
    フォルダ = フォルダ.resolve()
    for パス in sorted(フォルダ.rglob("*")):
        if (
            パス.is_file() and パス.suffix.lower() in {".bas", ".cls", ".vba", ".txt", ".json", ".jsonl"}
            and パス.resolve().is_relative_to(フォルダ)
        ):
            yield パス.relative_to(フォルダ), パス.read_text(encoding="utf-8-sig")


def 出力を分類(出力, *, VBA保存差分を無視=False):
    比較, 検索 = {}, {}
    for 相対, 本文 in 出力:
        if 相対.parts[0] == "Excelシート":
            比較[相対] = 本文
        elif 相対.suffix.lower() == ".json":
            情報 = json.loads(本文)
            項目 = 検索[相対] = dict(JSON項目を列挙(情報))
            if 相対.name == "モジュール一覧.json":
                モジュール情報を比較用に整える(情報, 整列=VBA保存差分を無視)
                項目 = dict(JSON項目を列挙(情報))
            比較[相対] = {
                場所: 値
                for 場所, 値 in 項目.items()
                if 場所 not in {"元ファイル名", "保存用ファイル名"}
                and 場所.rsplit(" / ", 1)[-1] != "保存先接頭辞"
            }
        else:
            検索[相対] = 本文
            if VBA保存差分を無視:
                if 相対 == Path("SHA256.txt") or 相対.parts[0] == "VBAまとめ":
                    continue
            if ("VBAソース" in 相対.parts or 相対.parts[0] == "VBAまとめ") and 相対.suffix in {".bas", ".cls", ".vba", ".txt"}:
                本文 = VBAソースを比較用に整える(本文, 整列=VBA保存差分を無視)
            比較[相対] = 本文
    return 比較, 検索


def 一括抽出(パス一覧, フォルダ, 進捗, *, まとめ=False, 詳細ログ=False, シートを含む=False, VBA保存差分を無視=False):
    結果一覧 = []
    for 番号, パス in enumerate(パス一覧, 1):
        進捗(f"抽出中  {番号 - 1} / {len(パス一覧)} 件  ・  {パス.name}")
        結果一覧.append(Officeを抽出(パス, フォルダ, まとめ=まとめ, 詳細ログ=詳細ログ,
                              シートを含む=シートを含む, VBA保存差分を無視=VBA保存差分を無視))
    return 結果一覧


def Officeを抽出(パス, フォルダ, *, まとめ=False, 詳細ログ=False, シートを含む=False, VBA保存差分を無視=False):
    log = StringIO() if フォルダ is None else None
    実行 = 抽出を実行(パス, フォルダ, 種類別出力=まとめ, 詳細ログ=詳細ログ or log is not None,
                 ログ出力=log, 保存=フォルダ is not None,
                 シートを含む=シートを含む)
    診断 = 実行.メッセージ
    if 実行.結果:
        コード = set(実行.結果.失敗一覧)
        for プロジェクト in 実行.結果.プロジェクト一覧:
            コード.update(プロジェクト.失敗一覧)
        診断 = 診断 or " / ".join(sorted(コード))
    状態 = 実行.結果.状態 if 実行.結果 and not 実行.メッセージ else "失敗"
    try:
        if フォルダ is None and 実行.結果 is not None:
            比較, 検索 = 出力を分類(抽出出力を列挙(実行.結果, 種類別出力=まとめ),
                              VBA保存差分を無視=VBA保存差分を無視)
        else:
            比較, 検索 = 出力内容を読む(実行.フォルダ, VBA保存差分を無視=VBA保存差分を無視)
    except (OSError, ValueError) as 例外:
        from .runtime import 例外を記録
        例外を記録("EXTRACT_READ_FAILED")
        比較, 検索 = {}, {}
        状態, 診断 = "失敗", f"抽出内容を読み込めませんでした。{例外}"
    data = [(パス, 実行.結果, log.getvalue())] if log is not None else []
    return 抽出項目(パス, 実行.フォルダ, 状態, 診断, 比較, 検索, 保存用抽出=data)


def 比較に使う内容(基準, 対象):
    左, 右 = 基準.比較内容, 対象.比較内容
    除外 = 基準.比較対象外 | 対象.比較対象外
    if not 除外:
        return 左, 右
    return (
        {パス: 内容 for パス, 内容 in 左.items() if not any(パス.is_relative_to(親) for 親 in 除外)},
        {パス: 内容 for パス, 内容 in 右.items() if not any(パス.is_relative_to(親) for 親 in 除外)},
    )


def 比較対象一覧(基準, 対象, *, 同一を含む=False):
    一覧 = []
    for パス in sorted(基準.keys() | 対象.keys()):
        if パス not in 基準:
            状態 = "追加"
        elif パス not in 対象:
            状態 = "削除"
        elif 基準[パス] != 対象[パス]:
            状態 = "変更"
        elif 同一を含む:
            状態 = "同一"
        else:
            continue
        一覧.append((パス, 状態))
    return 一覧


def 差分行(左, 右, *, 同一の項目を含む=False):
    if isinstance(左, dict) or isinstance(右, dict):
        左, 右 = 左 or {}, 右 or {}
        for キー in sorted(左.keys() | 右.keys()):
            if 左.get(キー) == 右.get(キー):
                if 同一の項目を含む:
                    yield "同一", キー, 左[キー], "", 右[キー]
            else:
                状態 = "変更" if キー in 左 and キー in 右 else "追加" if キー in 右 else "削除"
                yield 状態, キー, 左.get(キー, ""), "", 右.get(キー, "")
        return
    左, 右 = (左 or "").splitlines(), (右 or "").splitlines()
    for 種類, 開始左, 終了左, 開始右, 終了右 in SequenceMatcher(None, 左, 右).get_opcodes():
        for 番号 in range(max(終了左 - 開始左, 終了右 - 開始右)):
            左番号, 右番号 = 開始左 + 番号, 開始右 + 番号
            yield (
                状態名[種類],
                左番号 + 1 if 左番号 < 終了左 else "",
                左[左番号] if 左番号 < 終了左 else "",
                右番号 + 1 if 右番号 < 終了右 else "",
                右[右番号] if 右番号 < 終了右 else "",
            )


def 情報の種類(パス, 内容=None):
    if isinstance(内容, 通常ファイル情報):
        return "バイナリファイル" if 内容.本文 is None else "テキストファイル"
    if "VBAソース" in パス.parts or "VBAまとめ" in パス.parts:
        return "フォーム情報" if パス.suffix == ".json" else "VBAコード"
    return パス.stem


def 一致箇所を検索(結果, キーワード, 種類, 進捗):
    一致 = []
    検索語 = キーワード.casefold()
    for 番号, 項目 in enumerate(結果, 1):
        進捗(f"検索中  {番号 - 1} / {len(結果)} 件  ・  {項目.パス.name}")
        for パス, 内容 in 項目.検索内容.items():
            分類 = 情報の種類(パス)
            if 種類 != "すべて" and 分類 != 種類:
                continue
            行一覧 = 内容.items() if isinstance(内容, dict) else enumerate(内容.splitlines(), 1)
            for 場所, 値 in 行一覧:
                検索値 = f"{場所} {値}" if isinstance(内容, dict) else 値
                if 検索語 in 検索値.casefold():
                    一致.append((str(項目.パス), 分類, f"{パス.as_posix()} / {場所}", 値))
    return 一致
