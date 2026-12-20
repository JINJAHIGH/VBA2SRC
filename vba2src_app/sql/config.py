"""ビルド時に取り込んだ接続先と確認条件。"""

import ast
import re
from dataclasses import dataclass, field

from ..candidate_config import リテラル定義, 設定を読む


@dataclass(frozen=True)
class Server:
    server: str
    production: bool = False
    trust_server_certificate: bool = False
    認証: str = "Windows"
    接続名: str = ""
    表示名: str = ""
    ユーザー: str = ""
    保護値: str = field(default="", repr=False)
    色: str = ""

    def __post_init__(self):
        if self.色 == "":
            object.__setattr__(self, "色", "#ff2438" if self.production else "#234bff")
        elif not isinstance(self.色, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", self.色):
            raise ValueError("SQLサーバーの色を #RRGGBB 形式で指定してください。")


def SQL候補(名前):
    木 = 設定を読む()
    if 名前 == "SQL優先ロール":
        名前 = "SQL権限ロール候補"
    候補 = リテラル定義(木, 名前) if 木 else []
    if not 候補 and 名前 == "SQL権限ロール候補":
        # 旧設定ファイルも読み込めるようにし、新しい名前の定義を優先する。
        候補 = リテラル定義(木, "SQL優先ロール") if 木 else []
        if not 候補:
            return ["SampleReader", "SampleEditor"]
    値 = ast.literal_eval(候補[0]) if 候補 else []
    return list(dict.fromkeys(x.strip() for x in 値 if isinstance(x, str) and x.strip()))


def SQL設定():
    設定 = 設定を読む()
    if 設定 is None:
        raise ValueError("vba2src_config.py がありません。")
    (定義,) = リテラル定義(設定, "SQLサーバー")
    (件数,) = リテラル定義(設定, "SQL大容量行数")
    上限 = ast.literal_eval(件数)
    一覧 = []
    for 名前, 値 in ast.literal_eval(定義).items():
        本番 = 値.get("本番", False)
        表示名 = 値.get("表示名", "").strip() or f"{名前} {'本番' if 本番 else '開発'}"
        接続 = Server(値["アドレス"].strip(), 本番, 値["証明書を信頼"], 値["認証"], 名前, 表示名, 色=値.get("色", ""))
        if (
            not 接続.server
            or not 名前.replace("-", "_").isidentifier()
            or 接続.認証 not in ("Windows", "SQL")
            or type(接続.production) is not bool
            or type(接続.trust_server_certificate) is not bool
            or any(s.server.casefold() == 接続.server.casefold() or s.表示名 == 表示名 for s in 一覧)
        ):
            raise ValueError(f"SQLサーバーの設定が不正または重複しています（{名前}）。")
        一覧.append(接続)
    if not 一覧 or type(上限) is not int or 上限 < 1:
        raise ValueError("SQLサーバーとSQL大容量行数を確認してください。")
    return 一覧, 上限


def 接続一覧(行):
    if not isinstance(行, list) or not 行:
        raise ValueError("接続先を1件以上登録してください。")
    一覧 = []
    for 項目 in 行:
        s = Server(**項目)
        if (
            not all(isinstance(x, str) for x in (s.接続名, s.server, s.表示名, s.ユーザー, s.保護値))
            or not s.server.strip()
            or not s.表示名.strip()
            or not s.接続名.replace("-", "_").isidentifier()
            or s.認証 not in ("Windows", "SQL")
            or type(s.production) is not bool
            or type(s.trust_server_certificate) is not bool
            or any(
                a.接続名 == s.接続名 or a.表示名 == s.表示名 or a.server.casefold() == s.server.casefold()
                for a in 一覧
            )
        ):
            raise ValueError("SQLの表示名・アドレスを重複なく入力してください。")
        一覧.append(s)
    return 一覧


def 保護(値, 復号=False):
    """SQLの秘密情報はWindowsの現在のユーザーに結び付ける。"""
    import base64
    import ctypes as c

    class Blob(c.Structure):
        _fields_ = [("長さ", c.c_uint32), ("先頭", c.c_void_p)]

    if not 値:
        return ""
    元 = base64.b64decode(値, validate=True) if 復号 else 値.encode()
    バッファ = c.create_string_buffer(元)
    入力 = Blob(len(元), c.addressof(バッファ))
    出力 = Blob()
    API = c.windll.crypt32.CryptUnprotectData if 復号 else c.windll.crypt32.CryptProtectData
    if not API(c.byref(入力), None, None, None, None, 1, c.byref(出力)):
        raise ValueError("SQLパスワードを処理できません。設定のSQLタブで再入力してください。")
    try:
        結果 = c.string_at(出力.先頭, 出力.長さ)
        return 結果.decode() if 復号 else base64.b64encode(結果).decode()
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(出力.先頭))
