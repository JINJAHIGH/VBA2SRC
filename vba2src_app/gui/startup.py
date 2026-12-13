"""Windowsの現在のユーザーに対するサインイン時起動を設定する。"""

import os
from pathlib import Path
from subprocess import CalledProcessError, TimeoutExpired

from ..release import ランチャー名, リリース設定を読む
from .taskbar import PowerShellを実行, 起動先を取得

起動キー = r"Software\Microsoft\Windows\CurrentVersion\Run"
登録名 = "VBA2SRC"


スタートアップ操作 = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
try {
    $shell = New-Object -ComObject WScript.Shell
    $folder = $shell.SpecialFolders.Item('Startup')
    if (-not $folder) { throw 'Windows did not return the Startup folder.' }
    $path = [IO.Path]::Combine($folder, 'VBA2SRC.lnk')
    switch ($env:VBA2SRC_STARTUP_ACTION) {
        'read' {
            if (Test-Path -LiteralPath $path -PathType Leaf) { '1' } else { '0' }
        }
        'remove' {
            try { [IO.File]::Delete($path) } catch [IO.DirectoryNotFoundException] {}
        }
        'write' {
            if (-not (Test-Path -LiteralPath $folder -PathType Container)) {
                [void][IO.Directory]::CreateDirectory($folder)
            }
            $stage = [IO.Path]::Combine($folder, 'VBA2SRC-' + [Guid]::NewGuid() + '.lnk')
            try {
                $link = $shell.CreateShortcut($stage)
                $link.TargetPath = $env:VBA2SRC_SHORTCUT_TARGET
                $link.Arguments = [string]$env:VBA2SRC_SHORTCUT_ARGUMENTS
                $link.WorkingDirectory = $env:VBA2SRC_SHORTCUT_DIRECTORY
                $link.Description = 'VBA2SRC'
                $link.Save()
                if (Test-Path -LiteralPath $path -PathType Leaf) {
                    [IO.File]::Replace($stage, $path, [NullString]::Value)
                } else {
                    [IO.File]::Move($stage, $path)
                }
            } finally {
                if (Test-Path -LiteralPath $stage -PathType Leaf) {
                    Remove-Item -LiteralPath $stage -Force
                }
            }
        }
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
exit 0
"""


def ショートカットを操作(操作, 起動先=None):
    環境 = {"VBA2SRC_STARTUP_ACTION": 操作}
    if 起動先 is not None:
        実行先, 引数, 作業先 = 起動先
        環境.update(VBA2SRC_SHORTCUT_TARGET=str(実行先), VBA2SRC_SHORTCUT_ARGUMENTS=引数,
                  VBA2SRC_SHORTCUT_DIRECTORY=str(作業先))
    try:
        return PowerShellを実行(スタートアップ操作, 環境).stdout.decode("utf-8").strip()
    except CalledProcessError as 例外:
        詳細 = 例外.stderr.decode("utf-8", errors="replace").strip()
        raise OSError(詳細 or f"Startup ({操作}): PowerShell exited with code {例外.returncode}.") from 例外
    except TimeoutExpired as 例外:
        raise OSError(f"Startup ({操作}): PowerShell timed out.") from 例外


def 旧登録を読む():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 起動キー) as キー:
            return winreg.QueryValueEx(キー, 登録名)[0]
    except FileNotFoundError:
        return None


def 自動起動の登録を読む():
    import winreg

    if 旧登録を読む() is not None:
        return True
    # Windows のリダイレクトされたスタートアップにも対応する。
    try:
        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            folder = os.path.expandvars(winreg.QueryValueEx(handle, "Startup")[0])
        if Path(folder).is_absolute():
            return (Path(folder) / "VBA2SRC.lnk").is_file()
    except OSError:
        pass
    return ショートカットを操作("read") == "1"


def 自動起動の登録を書き込む(有効):
    import winreg

    旧登録 = 旧登録を読む()
    起動先 = None
    if 有効:
        _, 配布先 = リリース設定を読む()
        起動先 = (配布先 / ランチャー名, "", Path(os.environ["SystemRoot"])) if 配布先 is not None else 起動先を取得()
    if 旧登録 is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 起動キー, access=winreg.KEY_SET_VALUE) as キー:
                winreg.DeleteValue(キー, 登録名)
        except FileNotFoundError:
            旧登録 = None
    try:
        ショートカットを操作("write" if 有効 else "remove", 起動先)
    except OSError:
        if 旧登録 is not None:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, 起動キー, access=winreg.KEY_SET_VALUE) as キー:
                winreg.SetValueEx(キー, 登録名, 0, winreg.REG_SZ, 旧登録)
        raise
