"""旧版のHTML出力に記録された差分行を読み込む。"""

import re
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .batch import 情報の種類, 抽出項目
from .comparison_store import フォルダ内のデータを読む, 値を確認, 比較記録, 相対パスを読む
from .diff_rows import 差分項目, 明細行を整形


class 旧版パーサー(HTMLParser):
    def __init__(self):
        super().__init__()
        self.タイトル = None
        self.セクション = []
        self.領域 = None
        self.ファイル = None
        self.行 = None
        self.要素 = None
        self.本文 = []

    def handle_starttag(self, タグ, 属性):
        if タグ == "section":
            値を確認(self.領域 is None)
            self.領域 = {"title": None, "sources": [], "files": []}
        elif タグ == "details" and self.領域 is not None:
            値を確認(self.ファイル is None)
            self.ファイル = {"name": None, "rows": []}
        elif タグ == "tr" and self.ファイル is not None:
            self.行 = []
        if タグ in {"title", "h2", "p", "summary", "td"}:
            self.要素 = タグ
            self.本文 = []

    def handle_data(self, 内容):
        if self.要素 is not None:
            self.本文.append(内容)

    def handle_endtag(self, タグ):
        if タグ == self.要素:
            内容 = "".join(self.本文)
            self.要素 = None
            if タグ == "title":
                self.タイトル = 内容
            elif タグ == "h2" and self.領域 is not None:
                self.領域["title"] = 内容
            elif タグ == "p" and self.領域 is not None and self.ファイル is None:
                if len(self.領域["sources"]) < 2:
                    self.領域["sources"].append(内容)
            elif タグ == "summary" and self.ファイル is not None:
                self.ファイル["name"] = 内容
            elif タグ == "td" and self.行 is not None:
                self.行.append(内容)
        if タグ == "tr" and self.行 is not None:
            if self.行:
                値を確認(len(self.行) == 5 and self.行[0] in {"同一", "変更", "追加", "削除"})
                self.ファイル["rows"].append(self.行)
            self.行 = None
        elif タグ == "details" and self.ファイル is not None:
            self.領域["files"].append(self.ファイル)
            self.ファイル = None
        elif タグ == "section" and self.領域 is not None:
            値を確認(self.ファイル is None)
            self.セクション.append(self.領域)
            self.領域 = None


def 旧版項目を読む(パス, 内容):
    行 = re.fullmatch(r".*?　(成功|一部成功|失敗)　(.*)", 内容, flags=re.DOTALL)
    値を確認(行 is not None and bool(パス) and "\x00" not in パス)
    return 抽出項目(Path(パス), None, 行[1], 行[2], {}, {})


def 旧版ファイルを読む(項目):
    見出し = re.fullmatch(r"(変更|追加|削除)(（バイナリ）)?　(.+)", 項目["name"])
    値を確認(見出し is not None)
    状態, バイナリ, 名前 = 見出し.groups()
    パス = 相対パスを読む(名前)
    生データ = 項目["rows"]
    項目表示 = bool(バイナリ) or any(
        (旧 and not 旧.isdecimal()) or (種類 in {"追加", "変更"} and not 新)
        for 種類, 旧, _, 新, _ in 生データ
    )
    if not 項目表示:
        読取行 = ((種類, int(旧) if 旧 else "", 値, int(新) if 新 else "", 新値)
                    for 種類, 旧, 値, 新, 新値 in 生データ)
    else:
        読取行 = iter(生データ)
    分類 = "バイナリファイル" if バイナリ else 情報の種類(パス)
    return 差分項目(パス, 状態, 分類, 既存行=tuple(明細行を整形(読取行, 項目表示=項目表示)))


def HTML結果を読む(フォルダ):
    return 旧版HTMLを読む(フォルダ / "比較結果.html", フォルダ)


def 旧版HTMLを読む(パス, フォルダ=None):
    try:
        データ = フォルダ内のデータを読む(パス)
        パーサー = 旧版パーサー()
        パーサー.feed(データ.decode("utf-8-sig"))
        パーサー.close()
        値を確認(パーサー.タイトル == "VBA2SRC 比較結果" and パーサー.セクション and パーサー.領域 is None)
        基準 = None
        対象一覧, 差分 = [], {}
        for 番号, 領域 in enumerate(パーサー.セクション, 1):
            左, 右 = 領域["title"].split(" ⇄ ", 1)
            左状態, 右状態 = 領域["sources"]
            項目 = 旧版項目を読む(左, 左状態)
            if 基準 is None:
                基準 = 項目
            値を確認(基準 == 項目)
            対象一覧.append(旧版項目を読む(右, 右状態))
            ファイル = [旧版ファイルを読む(行) for 行 in 領域["files"]]
            差分[0, 番号] = {項目.パス: 項目 for 項目 in ファイル}
            値を確認(len(差分[0, 番号]) == len(ファイル))
        識別子 = str(uuid5(NAMESPACE_URL, sha256(データ).hexdigest()))
        return 比較記録(フォルダ, None, "旧版", [基準, *対象一覧], 識別子, 旧版差分=差分)
    except (AttributeError, KeyError, TypeError, ValueError) as 例外:
        raise ValueError(f"{パス.name} は対応する旧版の比較レポートではありません。") from 例外
