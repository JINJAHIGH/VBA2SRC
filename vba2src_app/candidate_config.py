"""設定のトップレベルのリテラル定義を実行せずに読む。"""

import ast
import re
import sys
from functools import cache
from importlib import import_module
from pathlib import Path

候補設定名 = "VBA保護パスワード候補"
Gitドメイン設定名 = "Gitメールドメイン"
Git実行ファイル設定名 = "Git実行ファイル"
既定Gitドメイン = "jinjadevelopment.net"


class 候補設定エラー(ValueError):
    """候補設定の読み取りに失敗したことを案内する。"""


@cache
def 組み込み設定を読む():
    try:
        設定 = import_module("_vba2src_embedded_config").設定本文
    except (ImportError, AttributeError):
        raise 候補設定エラー("EXEの組み込み設定を読めません。VBA2SRCを再ビルドしてください。") from None
    return ast.parse(設定) if 設定 is not None else None


def 設定を読む():
    if getattr(sys, "frozen", False):
        return 組み込み設定を読む()
    パス = Path(__file__).resolve().parent.parent / "vba2src_config.py"
    try:
        return ast.parse(パス.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, SyntaxError):
        raise 候補設定エラー(
            "vba2src_config.py を読めません。UTF-8で保存し、ファイルの構文を確認してください。"
        ) from None


def リテラル定義(設定, 設定名):
    return [
        文.value
        for 文 in 設定.body
        if isinstance(文, ast.Assign)
        and any(isinstance(名前, ast.Name) and 名前.id == 設定名 for 名前 in 文.targets)
    ]


def 既定候補を読む():
    """文字列の候補リストを読み取る。設定ファイルがない場合は候補なし。"""
    設定 = 設定を読む()
    if 設定 is None:
        return ()
    候補定義 = リテラル定義(設定, 候補設定名)
    if len(候補定義) == 1 and isinstance(候補定義[0], (ast.List, ast.Tuple)):
        値一覧 = 候補定義[0].elts
        if all(isinstance(値, ast.Constant) and isinstance(値.value, str) for 値 in 値一覧):
            return tuple(値.value for 値 in 値一覧)
    raise 候補設定エラー(
        "vba2src_config.py の VBA保護パスワード候補 を文字列のリストまたはタプルで1件定義してください。"
    )


def Gitメールドメインを読む():
    設定 = 設定を読む()
    定義 = リテラル定義(設定, Gitドメイン設定名) if 設定 else []
    if not 定義:
        return 既定Gitドメイン
    if len(定義) == 1 and isinstance(定義[0], ast.Constant) and isinstance(定義[0].value, str):
        ドメイン = 定義[0].value.strip()
        ラベル = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
        if len(ドメイン) <= 253 and re.fullmatch(rf"{ラベル}(?:\.{ラベル})*", ドメイン):
            return ドメイン.lower()
    raise 候補設定エラー("vba2src_config.py の Gitメールドメイン に有効なドメイン名を文字列で1件定義してください。")


def 同梱Gitの絶対パス():
    if getattr(sys, "frozen", False):
        配布先 = Path(sys.executable).resolve().parent
    else:
        配布先 = Path(__file__).resolve().parents[1] / "dist" / "VBA2SRC-fast"
    return 配布先 / "git" / "cmd" / "git.exe"


def Git実行ファイルを読む():
    設定 = 設定を読む()
    定義 = リテラル定義(設定, Git実行ファイル設定名) if 設定 else []
    if not 定義:
        return None
    if len(定義) == 1:
        match 定義[0]:
            # 設定ファイルを実行せず、既定の呼び出しだけを解釈する。
            case ast.Call(func=ast.Name(id="同梱Gitの絶対パス"), args=[], keywords=[]):
                return 同梱Gitの絶対パス()
            case ast.Constant(value=str() as 値):
                入力 = 値.strip()
                if not 入力:
                    return None
                パス = Path(入力)
                if "\x00" not in 入力 and パス.is_absolute():
                    return パス
    raise 候補設定エラー("vba2src_config.py の Git実行ファイル に絶対パスの文字列か同梱Gitの絶対パス()を1件指定してください。")
