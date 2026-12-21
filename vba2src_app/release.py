"""リリースの構成、配布バージョンの検出、成果物の配置。"""

import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import __version__
from .candidate_config import リテラル定義, 設定を読む

ランチャー名 = "VBA2SRC_START.cmd"
ランチャー表記名 = "VBA2SRC_START.NOTICE.txt"
版の書式 = r"\d+\.\d+\.\d+"


def リリース設定を読む():
    設定 = 設定を読む()
    結果 = []
    for 名前 in ("リリース先フォルダ", "配布用フォルダ"):
        定義 = リテラル定義(設定, 名前) if 設定 else []
        if not 定義 or (len(定義) == 1 and getattr(定義[0], "value", None) == ""):
            結果.append(None)
            continue
        値 = getattr(定義[0], "value", None)
        if (len(定義) != 1 or not isinstance(値, str) or not Path(値).is_absolute()
                or any(ord(字) < 32 or 字 == '"' for 字 in 値)):
            raise ValueError(f"{名前}には絶対パスを指定してください。")
        結果.append(Path(値))
    return tuple(結果)


@dataclass(frozen=True)
class リリース版:
    パス: Path
    バージョン: str


名前を列挙 = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
try {
    foreach ($file in [IO.Directory]::EnumerateFiles($env:VBA2SRC_RELEASE, 'VBA2SRC_v*.exe')) {
        [Console]::WriteLine([IO.Path]::GetFileName($file))
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.GetBaseException().Message)
    exit 1
}
"""


def 更新用PowerShell(命令, 環境, 中断=None):
    # パスはコマンドに埋め込まず、子プロセス専用の環境変数で渡す。
    本体 = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    if 中断 and 中断.is_set():
        return ""
    with subprocess.Popen(
        [str(本体), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", 命令],
        env={**os.environ, **環境}, creationflags=subprocess.CREATE_NO_WINDOW,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as 実行:
        失敗 = None
        期限 = time.monotonic() + 10
        while True:
            try:
                出力, エラー = 実行.communicate(timeout=0.2 if 中断 else 10)
                break
            except subprocess.TimeoutExpired:
                if 中断 and not 中断.is_set() and time.monotonic() < 期限:
                    continue
                実行.kill()
                出力, エラー = 実行.communicate()
                if 中断 and 中断.is_set():
                    return ""
                失敗 = OSError("PowerShellの処理がタイムアウトしました。")
                break
        if 実行.returncode or 失敗:
            例外 = 失敗 or OSError(エラー.decode("utf-8", errors="replace").strip() or "PowerShellの処理に失敗しました。")
            例外.add_note(f"PowerShell exit={実行.returncode}\nstdout:\n{出力.decode('utf-8', 'replace')}\nstderr:\n{エラー.decode('utf-8', 'replace')}")
            raise 例外
        return 出力.decode("utf-8-sig")


def 現在版の日時(フォルダ, 中断):
    if フォルダ is None:
        return ""
    # 定期確認とは分け、起動時に実行中の版だけを対象にする。
    命令 = """
$ErrorActionPreference = 'Stop'
$item = Get-Item -LiteralPath $env:VBA2SRC_CURRENT
[Console]::WriteLine(([DateTimeOffset]$item.CreationTimeUtc).ToUnixTimeSeconds())
"""
    パス = フォルダ / f"VBA2SRC_v{__version__}.exe"
    return 更新用PowerShell(命令, {"VBA2SRC_CURRENT": str(パス)}, 中断).strip()


def 配布状況(フォルダ, 中断=None):
    if フォルダ is None:
        return None, None
    現在 = tuple(map(int, __version__.split(".")))
    現在版, 最新版 = None, None
    最新番号 = 現在
    # 旧版の属性取得権限がなくても確認できるように、共有先では名前だけを列挙する。
    一覧 = 更新用PowerShell(名前を列挙, {"VBA2SRC_RELEASE": str(フォルダ)}, 中断)
    for 名前 in 一覧.splitlines():
        一致 = re.fullmatch(rf"VBA2SRC_v({版の書式})\.exe", 名前, re.IGNORECASE)
        if not 一致:
            continue
        バージョン = 一致[1]
        番号 = tuple(map(int, バージョン.split(".")))
        if 番号 == 現在 or 番号 > 最新番号:
            版 = リリース版(フォルダ / 名前, バージョン)
            if 番号 == 現在:
                現在版 = 版
            else:
                最新版, 最新番号 = 版, 番号
    return 現在版, 最新版


def ランチャー本文(実行先):
    # UTF-8への切り替えを先に行い、空白、Unicode、%を含む共有パスをそのまま渡す。
    パス = str(実行先).replace("%", "%%")
    演出 = (Path(__file__).parent / "assets/launcher.ps1").read_text(encoding="utf-8")
    # 演出をCMD単独で実行できるよう末尾に収録し、自分のパスは環境変数で渡す。
    本文 = (
        '@echo off\nsetlocal DisableDelayedExpansion\n'
        f'rem VBA2SRC-LAUNCHER-VERSION: {__version__}\nchcp 65001 >nul\n'
        'set "VBA2SRC_LAUNCH_ARGUMENT="\n'
        'if /i "%~1"=="--after-update" set "VBA2SRC_LAUNCH_ARGUMENT=--after-update"\n'
        'if /i "%~1"=="--simple-animation" set "VBA2SRC_INTRO_MODE=simple"\n'
        'if /i "%~1"=="--animation" set "VBA2SRC_INTRO_MODE=full"\n'
        '\nrem ── 1. 起動方法の選択 ──────────────────────────────\n'
        'rem --no-animation を指定した場合は、演出を使わず本体を起動する。\n'
        'if /i "%~1"=="--no-animation" goto launch\n'
        '\nrem ── 2. アニメーションと本体を並行して起動 ──────────\n'
        'rem このCMD自身のパスと本体のパスを、環境変数でPowerShellへ渡す。\n'
        'set "VBA2SRC_LAUNCHER=%~f0"\n'
        f'set "VBA2SRC_TARGET={パス}"\n'
        'rem 末尾の専用マーカー以降をUTF-8で読み、PowerShellとして実行する。\n'
        '"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" '
        '-NoLogo -NoProfile -NonInteractive -Command '
        '"try { $s = [IO.File]::ReadAllText($env:VBA2SRC_LAUNCHER, [Text.Encoding]::UTF8); '
        "& ([scriptblock]::Create(($s -split '(?m)^# VBA2SRC-INTRO\\r?$', 2)[1])) } catch { exit 1 }\" 2>nul\n"
        'rem 正常終了なら、本体の二重起動を避けてこのCMDも終了する。\n'
        'if not errorlevel 1 exit /b 0\n'
        '\nrem ── 3. 演出を省略する場合と、演出側で起動できなかった場合 ──\n'
        f':launch\nstart "" "{パス}" %VBA2SRC_LAUNCH_ARGUMENT%\nexit /b %errorlevel%\n\n'
        'rem ここから下はCMDとして実行しない。次のマーカー行は変更しないこと。\n'
        '# VBA2SRC-INTRO\n' + 演出
    )
    return 本文.replace("\n", "\r\n")


def ランチャー表記を読む():
    return (Path(__file__).parent / "assets/launcher-notices.txt").read_bytes()


def ランチャー表記を保存(保存先, 内容):
    # 配布用文書も一時ファイルから置換し、書込み途中の内容を公開しない。
    一時パス = None
    try:
        with NamedTemporaryFile(dir=保存先.parent, suffix=".tmp", delete=False) as 一時:
            一時パス = Path(一時.name)
            一時.write(内容)
        一時パス.replace(保存先)
    finally:
        if 一時パス:
            一時パス.unlink(missing_ok=True)


def 配布する(元, リリース先, 配布先):
    版 = リリース先 / f"VBA2SRC_v{__version__}.exe"
    ランチャー = 配布先 / ランチャー名
    リリース先.mkdir(parents=True, exist_ok=True)
    配布先.mkdir(parents=True, exist_ok=True)
    表記 = 配布先 / ランチャー表記名
    元の表記 = 表記.read_bytes() if 表記.exists() else None
    新しい表記 = ランチャー表記を読む()
    表記を更新済み = False
    一時EXE = 一時CMD = None
    try:
        with NamedTemporaryFile(dir=リリース先, suffix=".tmp", delete=False) as 一時:
            一時EXE = Path(一時.name)
            with 元.open("rb") as 入力:
                shutil.copyfileobj(入力, 一時)
        with NamedTemporaryFile(dir=配布先, suffix=".tmp", delete=False) as 一時:
            一時CMD = Path(一時.name)
            一時.write(ランチャー本文(版).encode("utf-8"))
        # Windowsのrenameは既存の同名EXEを上書きしない。
        一時EXE.rename(版)
        try:
            # 新しいCMDを公開する前に、その配布に必要な文書を揃える。
            if 元の表記 != 新しい表記:
                ランチャー表記を保存(表記, 新しい表記)
                表記を更新済み = True
            for 試行 in range(5):
                try:
                    一時CMD.replace(ランチャー)
                    break
                except OSError:
                    if 試行 == 4:
                        raise
                    time.sleep(1)
        except OSError:
            版.unlink(missing_ok=True)
            if 表記を更新済み:
                if 元の表記 is None:
                    表記.unlink(missing_ok=True)
                else:
                    ランチャー表記を保存(表記, 元の表記)
            raise
    finally:
        for パス in (一時EXE, 一時CMD):
            if パス:
                パス.unlink(missing_ok=True)
    return 版, ランチャー


def メイン(処理, *引数):
    if 処理 == "launcher":
        実行先 = Path(引数[0]).absolute()
        ランチャー = 実行先.parent / ランチャー名
        ランチャー表記を保存(実行先.parent / ランチャー表記名, ランチャー表記を読む())
        ランチャー.write_bytes(ランチャー本文(実行先).encode("utf-8"))
        print(f"ランチャー：{ランチャー}")
        print(f"同梱文書：{実行先.parent / ランチャー表記名}")
        return
    リリース先, 配布先 = リリース設定を読む()
    if リリース先 is None or 配布先 is None:
        raise ValueError("リリースモードでは、リリース先フォルダと配布用フォルダを設定してください。")
    版 = リリース先 / f"VBA2SRC_v{__version__}.exe"
    if 版.exists():
        raise FileExistsError(f"{版.name} は配布済みです。新しいバージョンでビルドしてください。")
    if 処理 == "publish":
        版, ランチャー = 配布する(Path(引数[0]), リリース先, 配布先)
        print(f"リリース：{版}\nランチャー：{ランチャー}")
        from .gui.startup import 自動起動の登録を書き込む, 自動起動の登録を読む

        if 自動起動の登録を読む():
            自動起動の登録を書き込む(True)


if __name__ == "__main__":
    try:
        メイン(*sys.argv[1:])
    except (OSError, ValueError) as 例外:
        print(例外, file=sys.stderr)
        raise SystemExit(1) from None
