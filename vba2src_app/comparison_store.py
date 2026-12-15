"""保存した比較結果と行コメントを読み書きする。"""

import json
import os
import re
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from .batch import 出力内容を読む, 抽出項目
from .file_content import 表示内容を取得, 通常ファイル情報
from .json_output import スキーマバージョン
from .paths import 日本時間

結果ファイル = "比較結果.json"
コメントファイル = "コメント.json"
日時ファイル = "比較日時.txt"
比較形式 = "vba2src.comparison"
コメント形式 = "vba2src.line-comments"
形式バージョン = 1
コメントバージョン = 4
処理状態 = {"成功", "一部成功", "失敗"}


def 比較日時を取得():
    return datetime.now(日本時間).isoformat(timespec="seconds")


def 日本日時を表示(値):
    日時 = datetime.fromisoformat(値).astimezone(日本時間)
    return f"{日時.year:04d}/{日時.month}/{日時.day} {日時:%H:%M:%S}"


@dataclass(frozen=True)
class 行参照:
    base: int
    target: int
    path: str
    side: str
    line: int
    start_column: int | None = None
    end_line: int | None = None
    end_column: int | None = None

    def 行表示(self):
        if self.side == "file":
            return "ファイル全体"
        終了行 = self.end_line or self.line
        return f"{self.line}行" if 終了行 == self.line else f"{self.line}–{終了行}行"


def コメント範囲を割り当て(行一覧, コメント一覧):
    """各コメントの範囲を、差分に表示する行と文字位置に変換する。"""
    if not コメント一覧:
        return
    行位置 = {("diff", 番号): (番号, len(行[3])) for 番号, 行 in enumerate(行一覧, 1)}
    行位置.update({
        (側, 番号): (表示行, len(内容))
        for 表示行, (_, 旧, 新, 内容) in enumerate(行一覧, 1)
        for 側, 番号 in (("old", 旧), ("new", 新))
        if 番号
    })
    for 位置 in コメント一覧:
        if 位置.side == "file":
            continue
        for 番号 in range(位置.line, (位置.end_line or 位置.line) + 1):
            表示行, 長さ = 行位置[位置.side, 番号]
            開始 = (位置.start_column or 0) if 番号 == 位置.line else 0
            終了 = 位置.end_column if 番号 == (位置.end_line or 位置.line) else None
            yield 位置, 表示行, 開始, 長さ if 終了 is None else 終了


@dataclass(frozen=True)
class 行コメント:
    text: str
    user_id: str
    created_at: str
    updated_at: str | None = None
    updated_by: str | None = None


@dataclass
class 比較記録:
    フォルダ: Path | None
    日時: str | None
    モード: str
    結果: list[抽出項目]
    識別子: str = field(default_factory=lambda: str(uuid4()))
    コメント: dict[行参照, 行コメント] = field(default_factory=dict)
    旧版差分: dict | None = None
    ファイル対応: dict = field(default_factory=dict)
    テキスト言語: str | None = None

    def ファイルのコメント(self, 基準, 対象, パス):
        return {
            位置: コメント
            for 位置, コメント in self.コメント.items()
            if (位置.base, 位置.target, 位置.path) == (基準, 対象, パス.as_posix())
        }


@contextmanager
def ファイルを書き出す(パス):
    一時パス = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=パス.parent, delete=False
        ) as ファイル:
            一時パス = Path(ファイル.name)
            yield ファイル
        一時パス.replace(パス)
        一時パス = None
    finally:
        if 一時パス is not None:
            一時パス.unlink(missing_ok=True)


def JSONを書き出す(パス, 内容):
    with ファイルを書き出す(パス) as ファイル:
        json.dump(内容, ファイル, ensure_ascii=False, indent=2)
        ファイル.write("\n")


def 入力を保存形式に変換(項目):
    return {
        "source_path": str(項目.パス),
        "source_modified_at": 項目.更新日時,
        "source_files": [[パス.as_posix(), 日時, サイズ] for パス, (日時, サイズ) in 項目.元ファイル情報.items()],
        "status": 項目.状態,
        "diagnostic": 項目.診断,
        "files": {
            パス.as_posix(): {
                "kind": "file", "size": 内容.バイト数, "sha256": 内容.SHA256,
                "text": 内容.本文, "encoding": 内容.文字コード,
            } if isinstance(内容, 通常ファイル情報)
            else {"kind": "metadata" if isinstance(内容, dict) else "text", "value": 内容}
            for パス, 内容 in 項目.比較内容.items()
        },
        "processing": [[str(パス), 状態, 診断] for パス, 状態, 診断 in 項目.処理明細],
        "excluded_paths": sorted(パス.as_posix() for パス in 項目.比較対象外),
    }


def 比較記録を保存(記録, *, report=None):
    フォルダ = 記録.フォルダ
    with ファイルを書き出す(フォルダ / 日時ファイル) as ファイル:
        ファイル.write(記録.日時 + "\n")
    コメントを書き出す(記録, 記録.コメント)
    # 比較結果を最後に公開し、未完了の出力を新形式として読み込ませない。
    JSONを書き出す(
        フォルダ / 結果ファイル,
        {"schema": 比較形式, "version": 形式バージョン, "id": 記録.識別子,
         "compared_at": 記録.日時, "mode": 記録.モード,
         **({"report_file": report} if report else {}),
         "file_pairs": [[a, b, [[k.as_posix(), v.as_posix()] for k, v in pairs.items()]]
                        for (a, b), pairs in 記録.ファイル対応.items()],
         "targets": [入力を保存形式に変換(項目) for 項目 in 記録.結果]},
    )


def JSONを読み込む(パス, 形式, 対応バージョン=(形式バージョン,)):
    try:
        値 = json.loads(フォルダ内のデータを読む(パス), object_pairs_hook=JSON項目を確認)
        if not isinstance(値, dict) or 値.get("schema") != 形式:
            raise ValueError("ファイル形式が異なります。")
        if type(値.get("version")) is not int or 値["version"] not in 対応バージョン:
            raise ValueError("このバージョンには対応していません。")
        return 値
    except ValueError as 例外:
        raise ValueError(f"{パス.name} を読み込めません。{例外}") from 例外


def フォルダ内のデータを読む(パス):
    if not パス.resolve().is_relative_to(パス.parent.resolve()):
        raise ValueError("結果フォルダの外を指すファイルは読み込めません。")
    return パス.read_bytes()


def JSON項目を確認(項目一覧):
    結果 = {}
    for キー, 値 in 項目一覧:
        if キー in 結果:
            raise ValueError(f"項目が重複しています。 {キー}")
        結果[キー] = 値
    return 結果


def 値を確認(条件):
    if not 条件:
        raise ValueError("必須項目または値の形式が正しくありません。")


def 相対パスを読む(値):
    値を確認(isinstance(値, str) and bool(値) and "\\" not in 値 and "\x00" not in 値)
    パス = Path(値)
    値を確認(not パス.anchor and ".." not in パス.parts and パス != Path(".") and パス.as_posix() == 値)
    return パス


def 日時を確認(値):
    値を確認(isinstance(値, str) and datetime.fromisoformat(値).utcoffset() is not None)


def 入力を読む(行):
    元パス, 状態, 診断 = 行["source_path"], 行["status"], 行["diagnostic"]
    値を確認(isinstance(元パス, str) and bool(元パス) and "\x00" not in 元パス)
    値を確認(isinstance(状態, str) and 状態 in 処理状態 and isinstance(診断, str))
    値を確認(isinstance(行["files"], dict) and isinstance(行["processing"], list) and isinstance(行["excluded_paths"], list))
    比較内容 = {}
    for 名前, データ in 行["files"].items():
        パス = 相対パスを読む(名前)
        値を確認(パス not in 比較内容)
        種類 = データ["kind"]
        if 種類 == "file":
            サイズ, ハッシュ, 本文, 文字コード = (データ[キー] for キー in ("size", "sha256", "text", "encoding"))
            値を確認(type(サイズ) is int and サイズ >= 0 and bool(re.fullmatch("[0-9a-f]{64}", ハッシュ)))
            値を確認((本文 is None and 文字コード is None) or (isinstance(本文, str) and isinstance(文字コード, str)))
            内容 = 通常ファイル情報(サイズ, ハッシュ, 本文, 文字コード)
        else:
            内容 = データ["value"]
            値を確認(
                (種類 == "text" and isinstance(内容, str)) or (
                    種類 == "metadata" and isinstance(内容, dict)
                    and all(isinstance(項目, str) for 項目 in 内容.values())
                )
            )
        比較内容[パス] = 内容
    明細 = []
    for 路, 詳細状態, 理由 in 行["processing"]:
        値を確認(isinstance(路, str) and bool(路) and "\x00" not in 路
                 and 詳細状態 in 処理状態 and isinstance(理由, str))
        明細.append((Path(路), 詳細状態, 理由))
    除外 = frozenset(相対パスを読む(項目) for 項目 in 行["excluded_paths"])
    更新日時 = 行.get("source_modified_at")
    if 更新日時 is not None:
        日時を確認(更新日時)
    元情報 = {}
    保存情報 = 行.get("source_files", [])
    値を確認(isinstance(保存情報, list))
    for 情報 in 保存情報:
        値を確認(isinstance(情報, list) and len(情報) == 3)
        名前, 日時, サイズ = 情報
        パス = 相対パスを読む(名前)
        日時を確認(日時)
        値を確認(type(サイズ) is int and サイズ >= 0 and パス not in 元情報)
        元情報[パス] = (日時, サイズ)
    return 抽出項目(Path(元パス), None, 状態, 診断, 比較内容, {}, tuple(明細), 除外, 更新日時, 元情報)


def 比較記録を読む(フォルダ):
    フォルダ = Path(フォルダ).resolve(strict=True)
    if not フォルダ.is_dir():
        raise ValueError("比較結果フォルダを指定してください。")
    パス = フォルダ / 結果ファイル
    try:
        値 = JSONを読み込む(パス, 比較形式)
    except FileNotFoundError:
        if (フォルダ / 日時ファイル).exists():
            raise ValueError(f"{結果ファイル} が見つかりません。比較の出力が完了したフォルダを選択してください。")
        記録 = 旧版の比較結果を読む(フォルダ)
    else:
        try:
            if "report_file" in 値:
                from .comparison_import import 比較HTMLを読む

                report = フォルダ / 相対パスを読む(値["report_file"])
                値を確認(report.suffix.lower() in (".html", ".htm") and report.resolve().parent == フォルダ)
                記録 = 比較HTMLを読む(report)
                値を確認(記録.識別子 == 値["id"])
                記録.フォルダ = フォルダ
                記録.コメント = コメントを読む(記録)
                return 記録
            日時を確認(値["compared_at"])
            値を確認(値["mode"] in ("自動", "Officeファイル", "通常ファイル"))
            識別子 = str(UUID(値["id"]))
            値を確認(isinstance(値["targets"], list) and len(値["targets"]) >= 2)
            記録 = 比較記録(フォルダ, 値["compared_at"], 値["mode"], [入力を読む(行) for 行 in 値["targets"]], 識別子)
            for a, b, pairs in 値.get("file_pairs", []):
                値を確認(0 <= a < len(記録.結果) and 0 <= b < len(記録.結果))
                記録.ファイル対応[a, b] = {相対パスを読む(k): 相対パスを読む(v) for k, v in pairs}
        except (AttributeError, KeyError, TypeError, ValueError) as 例外:
            raise ValueError(f"{結果ファイル} の項目が正しくありません。") from 例外
    記録.コメント = コメントを読む(記録)
    return 記録


def 旧版の比較結果を読む(フォルダ):
    from .legacy_compare import HTML結果を読む

    # 旧版の自動・通常比較は差分レポートのみを残していた。
    if (フォルダ / "比較結果.html").is_file():
        return HTML結果を読む(フォルダ)
    結果 = []
    for 子 in sorted(フォルダ.iterdir(), key=lambda パス: (パス.stat().st_ctime, パス.name)):
        if not 子.is_dir() or not (子 / "入力情報.json").is_file() or not 子.resolve().is_relative_to(フォルダ):
            continue
        情報 = json.loads(フォルダ内のデータを読む(子 / "入力情報.json"))
        if not isinstance(情報, dict) or 情報.get("スキーマバージョン") != スキーマバージョン:
            raise ValueError(f"{子.name} の入力情報の形式が正しくありません。")
        名前, 状態 = 情報.get("元ファイル名"), 情報.get("取得状態")
        値を確認(isinstance(名前, str) and bool(名前) and isinstance(状態, str) and 状態 in 処理状態)
        比較, _ = 出力内容を読む(子)
        結果.append(抽出項目(Path(名前), 子, 状態, "", 比較, {}))
    if len(結果) < 2:
        raise ValueError(f"{結果ファイル} または旧版の比較結果が見つかりません。")
    識別子 = str(uuid5(NAMESPACE_URL, "\n".join(項目.フォルダ.name for 項目 in 結果)))
    return 比較記録(フォルダ, None, "Officeファイル", 結果, 識別子)


def コメントを読む(記録):
    from .diff_rows import 差分一覧を取得
    from .worksheet_compare import シート差分の種類

    try:
        値 = JSONを読み込む(記録.フォルダ / コメントファイル, コメント形式, (1, 2, 3, コメントバージョン))
    except FileNotFoundError:
        return {}
    try:
        値を確認(値["comparison_id"] == 記録.識別子 and isinstance(値["comments"], list))
        コメント一覧 = {}
        差分一覧 = {}
        番号一覧 = {}
        旧行対応 = {}
        for 項目 in 値["comments"]:
            位置 = 行参照(**項目["location"])
            コメント = 行コメント(**項目["comment"])
            件数 = len(記録.結果)
            値を確認(all(type(番号) is int and 0 <= 番号 < 件数 for 番号 in (位置.base, 位置.target)))
            パス = 相対パスを読む(位置.path)
            側一覧 = ("old", "new")
            if 値["version"] >= 3:
                側一覧 += ("diff",)
            if 値["version"] >= 4:
                側一覧 += ("file",)
            値を確認(位置.side in 側一覧 and type(位置.line) is int and 位置.line > 0)
            値を確認(isinstance(コメント.text, str) and bool(コメント.text.strip())
                     and isinstance(コメント.user_id, str) and bool(コメント.user_id))
            日時を確認(コメント.created_at)
            if コメント.updated_at is not None:
                日時を確認(コメント.updated_at)
                値を確認(isinstance(コメント.updated_by, str) and bool(コメント.updated_by))
            else:
                値を確認(コメント.updated_by is None)
            比較組 = (位置.base, 位置.target)
            if 比較組 not in 差分一覧:
                差分一覧[比較組] = 差分一覧を取得(記録, *比較組)
            番号キー = (*比較組, パス, 位置.side)
            差分 = 差分一覧[比較組][パス]
            if 位置.side == "file":
                値を確認(位置 not in コメント一覧 and 位置.line == 1 and 位置.start_column is 位置.end_line is 位置.end_column is None)
                コメント一覧[位置] = コメント
                continue
            if 値["version"] == 3 and 位置.side == "diff" and 差分.種類 == シート差分の種類 and 差分.既存行 is None:
                # 旧形式は同一セルを行番号に含めていない。
                if 番号キー not in 旧行対応:
                    旧行 = list(差分.行を列挙(シート全行=False))
                    _, 対応 = 差分.全文の行(旧行)
                    旧行対応[番号キー] = {旧 + 1: 新 for 新, 旧 in enumerate(対応, 1) if 旧 is not None}
                対応 = 旧行対応[番号キー]
                位置 = replace(位置, line=対応[位置.line], end_line=対応[位置.end_line] if 位置.end_line else None)
            if 番号キー not in 番号一覧:
                側 = 0 if 位置.side == "old" else 1
                if 位置.side == "diff":
                    番号一覧[番号キー] = {番号: len(行[3]) for 番号, 行 in enumerate(差分.行を列挙(), 1)}
                elif 差分.既存行 is not None:
                    番号一覧[番号キー] = {行[側 + 1]: len(行[3]) for 行 in 差分.既存行 if 行[側 + 1]}
                else:
                    本文 = 表示内容を取得(差分.左, 差分.右)[側]
                    番号一覧[番号キー] = (
                        {番号: len(行) for 番号, 行 in enumerate(本文.splitlines(), 1)}
                        if isinstance(本文, str) else {}
                    )
            値を確認(位置 not in コメント一覧)
            行の長さ = 番号一覧[番号キー]
            値を確認(位置.line in 行の長さ)
            if (位置.start_column, 位置.end_line, 位置.end_column) != (None, None, None):
                値を確認(
                    all(type(値) is int for 値 in (位置.start_column, 位置.end_line, 位置.end_column))
                    and 0 <= 位置.start_column <= 行の長さ[位置.line]
                    and 位置.line <= 位置.end_line
                    and 位置.end_line in 行の長さ
                    and 0 <= 位置.end_column <= 行の長さ[位置.end_line]
                    and (
                        (位置.end_line, 位置.end_column) > (位置.line, 位置.start_column)
                        or 位置.end_line == 位置.line and 行の長さ[位置.line] == 0
                    )
                    and all(番号 in 行の長さ for 番号 in range(位置.line, 位置.end_line + 1))
                )
            コメント一覧[位置] = コメント
        return コメント一覧
    except (AttributeError, KeyError, TypeError, ValueError) as 例外:
        raise ValueError(f"{コメントファイル} の項目が正しくありません。") from 例外


def コメントを書き出す(記録, 一覧):
    JSONを書き出す(
        記録.フォルダ / コメントファイル,
        {"schema": コメント形式, "version": コメントバージョン, "comparison_id": 記録.識別子,
         "coordinates": {"diff": "displayed diff rows including additions and deletions",
                         "old": "original file lines", "new": "revised file lines",
                         "line_base": 1, "column_base": 0, "column_unit": "Unicode code points",
                         "end_column": "exclusive"},
         "comments": [{"location": asdict(位置), "comment": asdict(一覧[位置])}
                      for 位置 in sorted(一覧, key=lambda 行: (
                          行.base, 行.target, 行.path, 行.side, 行.line, 行.start_column or 0
                      ))]},
    )


def コメントを更新(記録, 位置, コメント, 既存):
    def 適用(一覧):
        if コメント is None:
            一覧.pop(位置, None)
        else:
            一覧[位置] = コメント

    if 記録.フォルダ is None:
        適用(記録.コメント)
        return
    ロック = 記録.フォルダ / ".コメント.lock"
    try:
        記述子 = os.open(ロック, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as 例外:
        raise OSError("別の処理がコメントを保存しています。少し待ってから保存してください。") from 例外
    try:
        os.close(記述子)
        一覧 = コメントを読む(記録)
        if 一覧.get(位置) != 既存:
            記録.コメント = 一覧
            raise ValueError("このコメントは別の画面で変更されました。コメントを開き直してください。")
        適用(一覧)
        コメントを書き出す(記録, 一覧)
        記録.コメント = 一覧
    finally:
        ロック.unlink()
