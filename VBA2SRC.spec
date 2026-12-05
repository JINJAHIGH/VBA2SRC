# ── 1. Windows配布用の依存収集 ───────────────────────────
import ast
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
for 名前 in ("oletools", "olefile", "msoffcrypto-tool", "cryptography", "pyOpenVBA"):
    同梱データ += copy_metadata(名前)
同梱データ += [("LICENSE", ".")]
同梱データ += [("vba2src_app/assets/fontawesome/app.ico", "vba2src_app/assets/fontawesome")]
ライセンス通知 = Path(SPECPATH) / "build/THIRD_PARTY_NOTICES.txt"
if ライセンス通知.is_file():
    同梱データ += [(str(ライセンス通知), ".")]
# ── 2. ウィンドウ版の単一EXE ──────────────────────────────
# コンソールは起動時の引数に応じてruntime.pyで接続する。
解析定義 = Analysis(["vba2src.py"], pathex=[str(生成先), SPECPATH], binaries=同梱バイナリ, datas=同梱データ,
                    hiddenimports=["_vba2src_embedded_config"],
                    hookspath=[], runtime_hooks=[], excludes=["vba2src_config", "tkinter"], noarchive=False)
Pythonアーカイブ = PYZ(解析定義.pure)
# リダイレクトされた標準入出力でも、日本語のパスをUTF-8で扱う。
実行オプション = [("X utf8", None, "OPTION")]
フォルダ版 = "--folder" in sys.argv[1:]
# フォルダ配布ではQtなどのDLLを起動時に一時フォルダへ展開しない。
実行ファイル = EXE(
    Pythonアーカイブ, 解析定義.scripts, 実行オプション,
    *([] if フォルダ版 else [解析定義.binaries, 解析定義.datas]),
    name="VBA2SRC", exclude_binaries=フォルダ版,
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=True, icon="vba2src_app/assets/fontawesome/app.ico",
)
if フォルダ版:
    配布 = COLLECT(実行ファイル, 解析定義.binaries, 解析定義.datas, strip=False, upx=False, name="VBA2SRC-fast")
