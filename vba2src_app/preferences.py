"""ユーザーの一時フォルダに保存する利用者ごとの初期値。"""

import ast
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from getpass import getuser
from pathlib import Path
from tempfile import NamedTemporaryFile, gettempdir
from uuid import uuid4

from . import __version__, candidate_config
from .paths import 出力ファイル名, 既定の結果フォルダ名, 日本時間, 結果フォルダ名

設定パス = Path(gettempdir()) / "VBA2SRC" / "settings.json"


def 既定名を読む():
    names = {
        "出力フォルダ名": 既定の結果フォルダ名,
        "比較フォルダ名": "比較結果_{YYYYMMDD}_{HHmmss}",
        "抽出HTML名": "{stem}_抽出_{YYYYMMDD}_{HHmmss}.html",
        "比較HTML名": "比較データ_{YYYYMMDD}_{HHmmss}.html",
        "検索フォルダ名": "検索作業_{YYYYMMDD}_{HHmmss}",
        "GitHTML名": "比較データ_{YYYYMMDD}_{HHmmss}.html",
        "テキスト変更前名": "変更前",
        "テキスト変更後名": "変更後",
        "テキストHTML名": "テキスト比較.html",
        "SQL定義フォルダ名": "SQL定義_{YYYYMMDD}_{HHmmss}",
        "SQL定義HTML名": "SQL定義_{YYYYMMDD}_{HHmmss}.html",
        "SQL比較フォルダ名": "SQL比較_{YYYYMMDD}_{HHmmss}",
        "SQL比較HTML名": "SQL比較_{YYYYMMDD}_{HHmmss}.html",
        "権限ログ名": "権限設定_{YYYYMMDD}_{HHmmss}.md",
        "移行フォルダ名": "{YYYYMMDD}_{HHmmss}",
        "移行Excel名": "移行対象_{YYYYMMDD}.xlsx",
        "移行ひな形名": "移行ひな形.xlsx",
        "実行ログ名": "VBA2SRC-log.txt",
        "設定ファイル名": "個人設定_{user}_{YYYYMMDD}_{HHmmss}.json",
    }
    try:
        config = candidate_config.設定を読む()
    except candidate_config.候補設定エラー:
        return names
    if config:
        for key in names:
            values = candidate_config.リテラル定義(config, key)
            if len(values) == 1 and isinstance(values[0], ast.Constant):
                value = values[0].value
                if isinstance(value, str) and value.strip():
                    try:
                        結果フォルダ名("example.xlsm", value)
                    except ValueError:
                        continue
                    names[key] = value
    return names


既定名 = 既定名を読む()
テーマ一覧 = {"auto": "自動（端末）", "light": "ライトモード", "dark": "ダークモード", "xp": "Windows XP", "win7": "Windows 7"}
季節テーマ一覧 = {"off": "オフ", "snow": "雪"}


@dataclass
class GUI設定:
    保存先: str = ""
    画面フォント: str = ""
    画面サイズ: int = 10
    コードフォント: str = ""
    コードサイズ: int = 10
    VBA候補: list[str] | None = None
    外観: str = "light"
    季節テーマ: str = "off"
    サイドバー固定: bool = True
    履歴を保存: bool = True
    履歴日数: int = 7
    履歴件数: int = 20
    シートを含む: bool = True
    出力フォルダ名: str = 既定名["出力フォルダ名"]
    比較フォルダ名: str = 既定名["比較フォルダ名"]
    抽出HTML名: str = 既定名["抽出HTML名"]
    比較HTML名: str = 既定名["比較HTML名"]
    検索フォルダ名: str = 既定名["検索フォルダ名"]
    GitHTML名: str = 既定名["GitHTML名"]
    テキスト変更前名: str = 既定名["テキスト変更前名"]
    テキスト変更後名: str = 既定名["テキスト変更後名"]
    テキストHTML名: str = 既定名["テキストHTML名"]
    SQL定義フォルダ名: str = 既定名["SQL定義フォルダ名"]
    SQL定義HTML名: str = 既定名["SQL定義HTML名"]
    SQL比較フォルダ名: str = 既定名["SQL比較フォルダ名"]
    SQL比較HTML名: str = 既定名["SQL比較HTML名"]
    権限ログ名: str = 既定名["権限ログ名"]
    移行フォルダ名: str = 既定名["移行フォルダ名"]
    移行Excel名: str = 既定名["移行Excel名"]
    移行ひな形名: str = 既定名["移行ひな形名"]
    実行ログ名: str = 既定名["実行ログ名"]
    設定ファイル名: str = 既定名["設定ファイル名"]
    HTMLを開く: bool = True
    比較フォルダを開く: bool = True
    VBA保存差分を無視: bool = True
    自動更新確認: bool = True
    表の差分のみ: bool = True
    コードの差分のみ: bool = False
    アニメーション: bool = True
    アクセントカラー: str = "#0065ce"
    SQL接続: list | None = None
    SQLスキーマ候補: list | None = None
    SQL権限ロール候補: list | None = None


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
    return 設定を変換(値, GUI設定()), ""


def 設定を変換(値, base):
    if "SQL権限ロール候補" not in 値 and "SQL優先ロール" in 値:
        値 = {**値, "SQL権限ロール候補": 値["SQL優先ロール"]}
    既定値 = asdict(base)
    for 名前, 既定 in 既定値.items():
        設定値 = 値.get(名前)
        if type(設定値) is type(既定):
            既定値[名前] = 設定値
    for key, maximum in (("履歴日数", 365), ("履歴件数", 200)):
        if not 1 <= 既定値[key] <= maximum:
            既定値[key] = getattr(base, key)
    if not 9 <= 既定値["画面サイズ"] <= 14:
        既定値["画面サイズ"] = base.画面サイズ
    if not 8 <= 既定値["コードサイズ"] <= 24:
        既定値["コードサイズ"] = base.コードサイズ
    if 既定値["外観"] not in テーマ一覧:
        既定値["外観"] = base.外観
    if 既定値["季節テーマ"] not in 季節テーマ一覧:
        既定値["季節テーマ"] = base.季節テーマ
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", 既定値["アクセントカラー"]):
        既定値["アクセントカラー"] = base.アクセントカラー
    候補 = 値.get("SQLスキーマ候補")
    if isinstance(候補, list) and all(isinstance(x,str) for x in 候補):
        既定値["SQLスキーマ候補"] = [x.strip() for x in 候補 if x.strip()] or None
    候補 = 値.get("SQL権限ロール候補", base.SQL権限ロール候補)
    if isinstance(候補, list) and all(isinstance(x, str) for x in 候補):
        既定値["SQL権限ロール候補"] = list(dict.fromkeys(x.strip() for x in 候補 if x.strip()))
    elif 候補 is None:
        既定値["SQL権限ロール候補"] = None
    else:
        既定値["SQL権限ロール候補"] = base.SQL権限ロール候補
    if isinstance(値.get("SQL接続"), list):
        from .sql.config import 接続一覧
        try:
            接続一覧(値["SQL接続"])
            既定値["SQL接続"] = 値["SQL接続"]
        except (ValueError, TypeError, KeyError, AttributeError):
            pass
    候補 = 値.get("VBA候補")
    if isinstance(候補, list) and all(isinstance(項目, str) for 項目 in 候補):
        既定値["VBA候補"] = 候補
    if "VBA候補" in 値 and 候補 is None:
        既定値["VBA候補"] = None
    for key in 既定名:
        try:
            結果フォルダ名("example.xlsm", 既定値[key])
        except ValueError:
            既定値[key] = getattr(base, key)
        if not 既定値[key].strip():
            既定値[key] = 既定名[key]
    return GUI設定(**既定値)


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


def 個人設定名(書式=None):
    return 出力ファイル名("個人設定", 書式 or 既定名["設定ファイル名"], ".json")


def 個人設定を書き出す(path, settings, startup=None, include_passwords=False, *, history=None):
    values = asdict(settings)
    if not values["SQLスキーマ候補"]:
        from .sql.config import SQL候補
        values["SQLスキーマ候補"] = SQL候補("SQLスキーマ候補")
    if values["SQL権限ロール候補"] is None:
        from .sql.config import SQL候補
        values["SQL権限ロール候補"] = SQL候補("SQL権限ロール候補")
    if values["SQL接続"] is None:

        from .sql.config import SQL設定
        values["SQL接続"] = [asdict(s) for s in SQL設定()[0]]
    if not include_passwords:
        values.pop("VBA候補")
    if startup is not None:
        values["自動起動"] = startup
    data = {"schema": "vba2src.preferences", "version": 1, "app_version": __version__,
            "exported_at": datetime.now(日本時間).isoformat(timespec="seconds"),
            "user": getuser(), "settings": values}
    if history is not None:
        data["history"] = history
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def 個人設定を読み込む(path, current, *, with_history=False):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("schema", "vba2src.preferences") != "vba2src.preferences":
        raise ValueError("VBA2SRCの個人設定ファイルを指定してください。")
    values = data.get("settings", data)
    if isinstance(values,dict) and values.get("SQL接続") is not None:
        from .sql.config import 接続一覧
        try:
            接続一覧(values["SQL接続"])
        except (TypeError, ValueError, KeyError, AttributeError):
            raise ValueError("SQL接続の設定が不正です。") from None
    if not isinstance(values, dict) or not values.keys() & (asdict(current).keys() | {"SQL優先ロール"}):
        raise ValueError("読み込める設定項目がありません。")
    result = 設定を変換(values, current), values.get("自動起動")
    return (*result, data.get("history")) if with_history else result
