"""Windowsのスタートメニューにタスクバー固定用のショートカットを用意する。"""

import os
import subprocess
import sys
from pathlib import Path

ショートカット作成 = r"""
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$path = $env:VBA2SRC_SHORTCUT_PATH
if (-not $path) {
    $path = Join-Path ($shell.SpecialFolders.Item('Programs')) 'VBA2SRC.lnk'
}
$link = $shell.CreateShortcut($path)
$link.TargetPath = $env:VBA2SRC_SHORTCUT_TARGET
$link.Arguments = $env:VBA2SRC_SHORTCUT_ARGUMENTS
$link.WorkingDirectory = $env:VBA2SRC_SHORTCUT_DIRECTORY
$link.Description = 'VBA2SRC'
$link.Save()
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::WriteLine($path)
"""


def ショートカットを用意(保存先=None):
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
    Windows = Path(os.environ["SystemRoot"])
    PowerShell = Windows / "System32/WindowsPowerShell/v1.0/powershell.exe"
    結果 = subprocess.run(
        [str(PowerShell), "-NoProfile", "-NonInteractive", "-Command", ショートカット作成],
        env={
            **os.environ,
            "VBA2SRC_SHORTCUT_PATH": str(保存先) if 保存先 is not None else "",
            "VBA2SRC_SHORTCUT_TARGET": str(実行先),
            "VBA2SRC_SHORTCUT_ARGUMENTS": 引数,
            "VBA2SRC_SHORTCUT_DIRECTORY": str(作業先),
        },
        creationflags=subprocess.CREATE_NO_WINDOW,
        capture_output=True,
        check=True,
        timeout=15,
    )
    return Path(結果.stdout.decode("utf-8").strip())
