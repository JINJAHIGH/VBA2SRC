"""ユーザーの一時フォルダに保存する利用者ごとの初期値。"""

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile, gettempdir
from uuid import uuid4

from .paths import 既定の結果フォルダ名

設定パス = Path(gettempdir()) / "VBA2SRC" / "settings.json"


@dataclass
class GUI設定:
    保存先: str = ""
    画面フォント: str = ""
    画面サイズ: int = 10
    コードフォント: str = ""
    コードサイズ: int = 10
    VBA候補: list[str] | None = None
    外観: str = "light"
    シートを含む: bool = True
    出力フォルダ名: str = 既定の結果フォルダ名
    VBA保存差分を無視: bool = True
    アニメーション: bool = True
    アクセントカラー: str = "#0065ce"


def 設定を読む():
    return 設定を診断()[0]


def 設定を診断():
    try:
        値 = json.loads(設定パス.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        return GUI設定(), ""
    except OSError as 例外:
        番号 = getattr(例外, "winerror", None) or 例外.errno
        return GUI設定(), f"設定ファイルを読み取れませんでした（エラー番号 {番号}）。"
    except ValueError:
        return GUI設定(), "設定ファイルを UTF-8 の JSON として解釈できませんでした。"
    if not isinstance(値, dict):
        return GUI設定(), "設定ファイルの最上位が JSON オブジェクトではありません。"
    既定値 = asdict(GUI設定())
    for 名前, 既定 in 既定値.items():
        設定値 = 値.get(名前)
        if type(設定値) is type(既定):
            既定値[名前] = 設定値
    if not 9 <= 既定値["画面サイズ"] <= 14:
        既定値["画面サイズ"] = 10
    if not 8 <= 既定値["コードサイズ"] <= 24:
        既定値["コードサイズ"] = 10
    if 既定値["外観"] not in ("light", "dark"):
        既定値["外観"] = "light"
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", 既定値["アクセントカラー"]):
        既定値["アクセントカラー"] = GUI設定().アクセントカラー
    候補 = 値.get("VBA候補")
    if isinstance(候補, list) and all(isinstance(項目, str) for 項目 in 候補):
        既定値["VBA候補"] = 候補
    return GUI設定(**既定値), ""


def 設定を復旧(*, 再作成):
    """問題のある設定を退避し、指定された場合は既定値を書き込む。"""
    if not 設定を診断()[1]:
        raise OSError("設定ファイルの状態が変わりました。VBA2SRC を再起動してください。")
    退避先 = 設定パス.with_name(f"{設定パス.name}.{uuid4().hex}.bak")
    if not 設定パス.is_file():
        raise OSError("設定ファイルを退避できません。保存先とアクセス権を確認してください。")
    設定パス.rename(退避先)
    if 再作成:
        try:
            設定を保存(GUI設定())
        except OSError as 例外:
            raise OSError(f"設定を再作成できませんでした。元のファイルは {退避先} に退避済みです。") from 例外
    return 退避先


def 設定を保存(設定):
    """書き込み途中の内容が次回起動で読まれないよう同じフォルダで置き換える。"""
    if 設定を診断()[1]:
        raise OSError("設定ファイルを読み取れません。設定画面から復旧してください。")
    設定パス.parent.mkdir(parents=True, exist_ok=True)
    一時パス = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=設定パス.parent, delete=False
        ) as ファイル:
            一時パス = Path(ファイル.name)
            ファイル.write(json.dumps(asdict(設定), ensure_ascii=False, indent=2) + "\n")
        os.replace(一時パス, 設定パス)
        一時パス = None
    finally:
        if 一時パス is not None:
            一時パス.unlink(missing_ok=True)
