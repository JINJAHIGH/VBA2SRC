"""保存先の規則と、Windows互換の名前・衝突回避を管理する。"""

import re
from datetime import datetime, timedelta, timezone
from getpass import getuser
from pathlib import Path
from string import Formatter

日本時間 = timezone(timedelta(hours=9), "JST")
既定の結果フォルダ名 = "{filename}_{YYYYMMDD}_{HHmmss}"


# ── 1. 保存先の決定 ──────────────────────────
def 入出力パス(値):
    パス = Path(値)
    # UNC共有によっては読み書きできても、Windowsの最終パス取得だけが失敗する。
    return パス if パス.drive.startswith("\\\\") else パス.resolve()


def 保存先の親を決定(対象, 指定先=None):
    """明示された保存先を優先し、省略時は対象ファイルの親を返す。"""
    # 存在確認・作成は後段で行う。共有先の障害時に別の場所へ退避しない。
    return 入出力パス(指定先) if 指定先 is not None else 入出力パス(対象).parent


# ── 2. 保存名と衝突回避 ──────────────────────────
def 安全な保存名(値, 上限=100):
    """Windowsの禁止文字・予約名・長さを調整して単一のパス要素へ変換する。"""
    名前 = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", 値).rstrip(" .")
    if not 名前:
        名前 = "_"
    if 名前.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL"} | {
        f"{種類}{i}" for 種類 in ("COM", "LPT") for i in "123456789¹²³"
    }:
        名前 = "_" + 名前
    # 補助平面の文字もUTF-16コード単位で数え、Windowsの要素長を制限する。
    while len(名前.encode("utf-16-le")) // 2 > 上限:
        名前 = 名前[:-1]
    return 名前.rstrip(" .") or "_"


class 保存名割当器:
    """同じ出力先内の名前をWindows互換の比較規則で予約する。"""

    def __init__(self):
        self.使用済み名 = set()

    def 割当(self, 名前, 拡張子=""):
        """大小文字を区別しない衝突を連番で解消する。呼び出し側で割当順を固定する。"""
        基準名 = 安全な保存名(名前)
        候補 = 基準名 + 拡張子
        連番 = 0
        while 候補.casefold() in self.使用済み名:
            連番 += 1
            候補 = f"{基準名}_{連番:03d}{拡張子}"
        self.使用済み名.add(候補.casefold())
        return 候補


def 結果フォルダ名(ファイル名, 書式=既定の結果フォルダ名, 現在時刻=None):
    時刻 = 現在時刻 or datetime.now(日本時間)
    入力 = Path(ファイル名)
    タグ = {
        "user": getuser() if "{user}" in (書式 or "") else "",
        "filename": 安全な保存名(入力.name), "stem": 安全な保存名(入力.stem), "ext": 入力.suffix.lstrip("."),
        "YYYYMMDD": f"{時刻:%Y%m%d}", "HHmmss": f"{時刻:%H%M%S}",
        "YYYY": f"{時刻:%Y}", "MM": f"{時刻:%m}", "DD": f"{時刻:%d}",
        "HH": f"{時刻:%H}", "mm": f"{時刻:%M}", "ss": f"{時刻:%S}",
    }
    部分 = []
    for 文字列, 名前, 形式, 変換 in Formatter().parse(書式 or 既定の結果フォルダ名):
        部分.append(文字列)
        if 名前 is not None:
            if 名前 not in タグ or 形式 or 変換:
                raise ValueError(f"使用できないフォルダ名のタグです。{{{名前}}}")
            部分.append(タグ[名前])
    return 安全な保存名("".join(部分), 上限=120)


def 結果フォルダを作成(親, ファイル名, 現在時刻=None, *, 書式=既定の結果フォルダ名):
    """ローカル時刻の名前を原子的に確保し、既存結果を上書きしない。"""
    親 = Path(親)
    基準名 = 結果フォルダ名(ファイル名, 書式, 現在時刻)
    親.mkdir(parents=True, exist_ok=True)
    連番 = 0
    while True:
        パス = 親 / (基準名 if 連番 == 0 else f"{基準名}_{連番:03d}")
        try:
            パス.mkdir()  # mkdirの成功を予約とし、競合した既存フォルダへ混在させない。
            return パス
        except FileExistsError:
            連番 += 1


def HTML出力名(source, pattern):
    name = 結果フォルダ名(source, pattern)
    return name if name.lower().endswith((".html", ".htm")) else name + ".html"

def 出力ファイル名(元, 書式, 拡張子):
    名前 = 結果フォルダ名(元, 書式)
    return 名前 if 名前.lower().endswith(拡張子.lower()) else 名前 + 拡張子
