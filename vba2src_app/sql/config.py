"""ビルド時に取り込んだ接続先と確認条件。"""

import ast
from dataclasses import dataclass

from ..candidate_config import リテラル定義, 設定を読む


@dataclass(frozen=True)
class Server:
    server: str
    production: bool = False
    trust_server_certificate: bool = False
    認証: str = "Windows"
    接続名: str = ""
    表示名: str = ""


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
        接続 = Server(値["アドレス"].strip(), 本番, 値["証明書を信頼"], 値["認証"], 名前, 表示名)
        if (
            not 接続.server
            or not 名前.isidentifier()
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
