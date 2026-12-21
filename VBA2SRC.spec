# ── 1. Windows配布用の依存収集 ───────────────────────────
import ast
import json
import re
import sys
from pathlib import Path

from PyInstaller.config import CONF
from PyInstaller.utils.hooks import collect_data_files, copy_metadata

if sys.platform != "win32":
    raise SystemExit("Build the Windows executable on Windows.")

# 設定をデータとしてPythonアーカイブに収録し、設定ファイル自体は実行しない。
設定パス = Path(SPECPATH) / "vba2src_config.py"
try:
    設定本文 = 設定パス.read_text(encoding="utf-8-sig")
    ast.parse(設定本文)
except FileNotFoundError:
    設定本文 = None
except (OSError, UnicodeError, SyntaxError):
    raise SystemExit("vba2src_config.py を読み取れません。UTF-8と構文を確認してください。") from None
# ローカルのSQLアドレスだけを組み込み用の設定に反映する。Markdown本文は同梱しない。
手順書 = Path(SPECPATH) / "AGENTS.md"
if 手順書.is_file() and 設定本文 is not None:
    手順 = 手順書.read_text(encoding="utf-8-sig")
    開始 = "```vba2src-sql"
    if 開始 in 手順:
        try:
            if 手順.count(開始) != 1:
                raise ValueError
            ブロック, = re.findall(r"(?ms)^```vba2src-sql[ \t]*\n(.*?)^```[ \t]*$", 手順)
            アドレス一覧 = json.loads(ブロック)
            設定木 = ast.parse(設定本文)
            定義, = [文 for 文 in 設定木.body if isinstance(文, ast.Assign)
                     and any(isinstance(名, ast.Name) and 名.id == "SQLサーバー" for 名 in 文.targets)]
            一覧 = ast.literal_eval(定義.value)
            if not isinstance(アドレス一覧, dict) or not アドレス一覧:
                raise ValueError
            for 接続名, 値 in アドレス一覧.items():
                if not isinstance(値, str) or not 値.strip():
                    raise ValueError
                一覧[接続名]["アドレス"] = 値.strip()
            定義.value = ast.parse(repr(一覧), mode="eval").body
            設定本文 = ast.unparse(設定木)
        except (KeyError, TypeError, ValueError):
            raise SystemExit("AGENTS.md の vba2src-sql ブロックと接続名を確認してください。") from None

生成先 = Path(CONF["workpath"]) / "embedded-config"
生成先.mkdir(parents=True, exist_ok=True)
生成モジュール = 生成先 / "_vba2src_embedded_config.py"
内容 = f"設定本文 = {設定本文!r}\n"
if not 生成モジュール.is_file() or 生成モジュール.read_text(encoding="utf-8") != 内容:
    生成モジュール.write_text(内容, encoding="utf-8")

同梱バイナリ = []
# Python本体とabi3t互換DLLを同梱し、開発PCのPATHに依存させない。
for ディレクトリ in (Path(sys.base_prefix), Path(sys.base_prefix) / "abi3t-compat"):
    if ディレクトリ.is_dir():
        for DLLファイル in sorted(ディレクトリ.glob("python3*.dll")):
            if not any(Path(抽出元).name.lower() == DLLファイル.name.lower() for 抽出元, 未使用 in 同梱バイナリ):
                同梱バイナリ.append((str(DLLファイル), "."))
同梱データ = collect_data_files("oletools")
for 名前 in ("oletools", "olefile", "msoffcrypto-tool", "cryptography", "pyOpenVBA", "Pygments"):
    同梱データ += copy_metadata(名前)
同梱データ += [("vba2src_app/assets/fontawesome/icons.json", "vba2src_app/assets/fontawesome")]
同梱データ += [("vba2src_app/assets/fontawesome/app.ico", "vba2src_app/assets/fontawesome")]
同梱データ += [("vba2src_app/assets/report/*", "vba2src_app/assets/report")]
同梱データ += [("vba2src_app/assets/help/*.png", "vba2src_app/assets/help")]
同梱データ += [("vba2src_app/assets/note/*", "vba2src_app/assets/note")]
# ── 2. ウィンドウ版の単一EXE ──────────────────────────────
# コンソールは起動時の引数に応じてruntime.pyで接続する。
解析定義 = Analysis(["vba2src.py"], pathex=[str(生成先), SPECPATH], binaries=同梱バイナリ, datas=同梱データ,
                    hiddenimports=["_vba2src_embedded_config"],
                    # Widgets版Web EngineではQMLのPythonバインディング・プラグイン群を使わない。
                    # Web Engineが参照するネイティブDLLは依存収集に任せる。
                    hookspath=[], runtime_hooks=[], excludes=["vba2src_config", "tkinter", "PySide6.QtQml",
                        "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtWebEngineQuick"], noarchive=False)
# Release版では使わないDevToolsのデバッグ専用資材（約72MiB）を除外する。
# 通常版DevToolsとChromium/ICU/DPI/スナップショット資材は残す。
解析定義.datas = [項目 for 項目 in 解析定義.datas
                  if Path(項目[0]).name != "qtwebengine_devtools_resources.debug.pak"]
Pythonアーカイブ = PYZ(解析定義.pure)
# リダイレクトされた標準入出力でも、日本語のパスをUTF-8で扱う。
実行オプション = [("X utf8", None, "OPTION")]
実行ファイル = EXE(
    Pythonアーカイブ, 解析定義.scripts, 実行オプション,
    解析定義.binaries, 解析定義.datas,
    name="VBA2SRC",
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=True, icon="vba2src_app/assets/fontawesome/app.ico",
)
