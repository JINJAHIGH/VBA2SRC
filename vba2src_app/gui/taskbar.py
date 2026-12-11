"""一時ドライブを使い、Windowsのタスクバー固定用ショートカットを用意する。"""

import os
import subprocess
import sys
from pathlib import Path
from string import ascii_uppercase
from tempfile import TemporaryDirectory

ショートカット作成 = r"""
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($env:VBA2SRC_SHORTCUT_STAGING)
$link.TargetPath = $env:VBA2SRC_SHORTCUT_TARGET
$link.Arguments = $env:VBA2SRC_SHORTCUT_ARGUMENTS
$link.WorkingDirectory = $env:VBA2SRC_SHORTCUT_DIRECTORY
$link.Description = 'VBA2SRC'
$link.Save()
$path = $env:VBA2SRC_SHORTCUT_PATH
if ($path) {
    if ($path -ne $env:VBA2SRC_SHORTCUT_STAGING) {
        Copy-Item -LiteralPath $env:VBA2SRC_SHORTCUT_STAGING -Destination $path -Force
    }
} else {
    $appPath = Join-Path $env:VBA2SRC_SHORTCUT_DIRECTORY 'VBA2SRC.lnk'
    $programsPath = Join-Path ($shell.SpecialFolders.Item('Programs')) 'VBA2SRC.lnk'
    $path = $programsPath
    $fallback = $appPath
    if ([IO.Path]::GetPathRoot($appPath).TrimEnd('\') -ne $env:SystemDrive) {
        $path = $appPath
        $fallback = $programsPath
    }
    try {
        Copy-Item -LiteralPath $env:VBA2SRC_SHORTCUT_STAGING -Destination $path -Force
    } catch {
        $path = $fallback
        Copy-Item -LiteralPath $env:VBA2SRC_SHORTCUT_STAGING -Destination $path -Force
    }
}
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::WriteLine($path)
"""


def 通知領域設定を開く():
    os.startfile("ms-settings:taskbar")


def 起動先を取得():
    実行先 = Path(sys.executable).resolve()
    引数 = ""
    作業先 = 実行先.parent
    if not getattr(sys, "frozen", False):
        スクリプト = Path(__file__).resolve().parents[2] / "vba2src.py"
        作業先 = スクリプト.parent
        ウィンドウ版 = 実行先.with_name("pythonw.exe")
        if ウィンドウ版.is_file():
            実行先 = ウィンドウ版
        引数 = subprocess.list2cmdline([str(スクリプト)])
    return 実行先, 引数, 作業先


def PowerShellを実行(スクリプト, 環境):
    システム = Path(os.environ["SystemRoot"]) / "System32"
    PowerShell = システム / "WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.run(
        [str(PowerShell), "-NoProfile", "-NonInteractive", "-Command", スクリプト],
        env={**os.environ, **環境},
        check=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True,
    )


def ショートカットを作成(作成先, 保存先, *, 起動先=None):
    実行先, 引数, 作業先 = 起動先 or 起動先を取得()
    結果 = PowerShellを実行(
        ショートカット作成, {
            "VBA2SRC_SHORTCUT_STAGING": str(作成先),
            "VBA2SRC_SHORTCUT_PATH": str(Path(保存先).absolute()) if 保存先 is not None else "",
            "VBA2SRC_SHORTCUT_TARGET": str(実行先),
            "VBA2SRC_SHORTCUT_ARGUMENTS": 引数,
            "VBA2SRC_SHORTCUT_DIRECTORY": str(作業先),
        },
    )
    return Path(結果.stdout.decode("utf-8").strip())


def ショートカットを用意(保存先=None):
    _, _, 作業先 = 起動先を取得()
    システム = Path(os.environ["SystemRoot"]) / "System32"
    subst = システム / "subst.exe"
    非表示 = dict(creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)
    try:
        一時フォルダ = TemporaryDirectory(prefix="VBA2SRC-", dir=作業先 if len(作業先.drive) == 2 else None)
    except OSError:
        一時フォルダ = TemporaryDirectory(prefix="VBA2SRC-")
    with 一時フォルダ as 作成先:
        使用中 = {パス[:2].upper() for パス in os.listdrives()}
        for 文字 in reversed(ascii_uppercase[3:]):
            ドライブ = f"{文字}:"
            if ドライブ not in 使用中:
                割当 = subprocess.run([str(subst), ドライブ, 作成先], **非表示)
                if 割当.returncode == 0:
                    break
        else:
            raise OSError("ショートカット作成用の一時ドライブを割り当てられません。")
        try:
            # ピン留めで使うリンクとリンク先は、割り当て解除後も有効なパスを保存する。
            return ショートカットを作成(f"{ドライブ}\\VBA2SRC.lnk", 保存先)
        finally:
            subprocess.run([str(subst), ドライブ, "/d"], check=True, **非表示)
