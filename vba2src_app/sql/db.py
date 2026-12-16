"""SQL Server への接続。"""

import os

import pyodbc

from .config import Server

DRIVERS = ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server")


def pick_driver(available: list[str]) -> str:
    for d in DRIVERS:
        if d in available:
            return d
    raise RuntimeError("SQL Server の ODBC ドライバーが見つかりません")


def _brace(value: str) -> str:
    """ODBC の接続文字列の値を {} で囲む（} は }} にする）。; などで別のキーを足されないため。"""
    return "{" + value.replace("}", "}}") + "}"


def conn_str(server: Server, database: str, driver: str) -> str:
    parts = [
        f"DRIVER={{{driver}}}",
        f"SERVER={_brace(server.server)}",
        f"DATABASE={_brace(database)}",
        "Trusted_Connection=yes",
    ]
    if server.認証 == "SQL":
        user, password = 資格情報(server)
        if not user or not password:
            raise ValueError("設定のSQLタブでユーザー名とパスワードを入力してください。")
        if driver == DRIVERS[-1]:
            raise ValueError("SQL認証にはODBC Driver 17以降が必要です。")
        parts[-1:] = [f"UID={_brace(user)}", f"PWD={_brace(password)}"]
    if driver == DRIVERS[0] or server.認証 == "SQL":
        parts.append("Encrypt=yes")
        if server.trust_server_certificate:
            parts.append("TrustServerCertificate=yes")
    return ";".join(parts) + ";"


def connect(server: Server, database: str, autocommit: bool = False) -> pyodbc.Connection:
    """読むだけの接続は autocommit=True（トランザクションを開いたままにしない）。反映・入替の移行先は False。"""
    if server.server.endswith(".invalid"):
        raise ValueError("サンプル接続先です。設定のSQLタブでアドレスを変更してください。")
    driver = pick_driver(pyodbc.drivers())
    return pyodbc.connect(conn_str(server, database, driver), autocommit=autocommit)


def 資格情報(server):
    from .config import 保護

    if server.ユーザー or server.保護値:
        return server.ユーザー, 保護(server.保護値, True)
    key = f"VBA2SRC_SQL_{server.接続名}_"
    return os.getenv(key + "USER"), os.getenv(key + "PASSWORD")
