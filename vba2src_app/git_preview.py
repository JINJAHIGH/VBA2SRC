"""Gitの版からファイルを取り出し、通常ファイルとOfficeの差分を作る。"""

from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from .batch import Officeを抽出
from .diff_rows import 差分項目, 抽出内容の差分
from .file_content import 内容を読む
from .formats import 対応拡張子

状態名 = {"?": "未追跡", "A": "追加", "M": "変更", "D": "削除", "R": "名前変更", "C": "コピー", "T": "種類変更"}


@dataclass(frozen=True)
class Git差分表示:
    項目: tuple[差分項目, ...] = ()
    注意: str = ""
    Office形式: str = ""


def 変更の表示名(変更):
    if 変更.前 and 変更.後 and 変更.前.パス != 変更.後.パス:
        return f"{変更.前.パス} → {変更.後.パス}"
    return 変更.パス


def Office変更か(変更):
    return all(
        Path(版.パス).suffix.lower() in 対応拡張子 and 版.モード not in {"120000", "160000"}
        for 版 in (変更.前, 変更.後) if 版
    )


def 変更の差分(リポジトリ, 変更, *, シートを含む=True, VBA保存差分を無視=True, 同一を含む=False):
    版一覧 = (変更.前, 変更.後)
    パス = Path(変更.パス)
    Office = Office変更か(変更)
    上限 = (64 if Office else 8) * 1024 * 1024
    with TemporaryDirectory(prefix="VBA2SRC-git-") as 一時:
        取得 = []
        for 側, 版 in zip(("before", "after"), 版一覧, strict=True):
            if 版 is None:
                取得.append(None)
                continue
            保存先 = Path(一時, 側, "内容" + (Path(版.パス).suffix.lower() if Office else ".tmp"))
            保存先.parent.mkdir()
            リポジトリ.ファイルを保存(版, 保存先, 上限)
            取得.append(保存先)
        if Office:
            return Office差分(取得, シートを含む=シートを含む, VBA保存差分を無視=VBA保存差分を無視,
                          同一を含む=同一を含む)
        左, 右 = (内容を読む(場所) if 場所 else None for 場所 in 取得)
    種別 = "バイナリファイル" if any(内容 and 内容.本文 is None for 内容 in (左, 右)) else "テキストファイル"
    案内 = ""
    if 左 == 右 and 変更.前 and 変更.後 and 変更.前.モード != 変更.後.モード:
        案内 = f"Gitファイルモード  {変更.前.モード} → {変更.後.モード}"
    状態 = 状態名.get(変更.種別, "変更") if 左 != 右 else "同一"
    return Git差分表示((差分項目(パス, 状態, 種別, 左, 右),), 案内)


def Office差分(取得, *, シートを含む=True, VBA保存差分を無視=True, 同一を含む=False):
    内容一覧, 注意, 形式 = [], [], []
    for 側, 場所 in zip(("変更前", "変更後"), 取得, strict=True):
        結果 = Officeを抽出(
            場所, None, シートを含む=シートを含む and 場所.suffix.lower().startswith(".xl"),
            VBA保存差分を無視=VBA保存差分を無視,
        ) if 場所 else None
        内容 = dict(結果.比較内容) if 結果 else {}
        if 場所:
            形式.append(Officeアプリ名(場所, 内容.get(Path("入力情報.json"), {}).get("ファイル形式", "")))
        # 元ファイルのハッシュはOffice内の差分と分ける。
        内容.pop(Path("SHA256.txt"), None)
        内容一覧.append(内容)
        if 結果 and 結果.状態 != "成功":
            注意.append(f"{側}のOffice抽出：{結果.状態}  {結果.診断}")
            if 結果.状態 == "失敗":
                return Git差分表示(注意="\n".join(注意))
    項目 = 抽出内容の差分(*内容一覧, 同一を含む=同一を含む, 存在しない版=tuple(場所 is None for 場所 in 取得))
    if not any(差分.状態 != "同一" for 差分 in 項目.values()):
        注意.append("抽出内容に差分はありません。")
    return Git差分表示(tuple(項目.values()), "\n".join(注意), "・".join(dict.fromkeys(形式)))


def Officeアプリ名(パス, 形式):
    アプリ = str(形式).partition(" ")[0]
    if アプリ in ("Excel", "Word", "Access"):
        return アプリ
    # 汎用OLEなどホストを特定できない形式では、選択された拡張子を使う。
    拡張子 = パス.suffix.lower()
    if 拡張子 in (".accdb", ".mdb"):
        return "Access"
    if 拡張子 in (".doc", ".docm", ".docx", ".dot", ".dotm", ".dotx"):
        return "Word"
    return "Excel" if 拡張子 in 対応拡張子 else "Office"


def 表示用の行(項目):
    for 版 in (項目.左, 項目.右):
        本文 = getattr(版, "本文", 版)
        if isinstance(本文, str) and (len(本文) > 1_000_000 or len(本文.splitlines()) > 10_000):
            return None
    return replace(項目, 既存行=tuple(項目.行を列挙()))
