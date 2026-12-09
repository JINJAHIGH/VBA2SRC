"""Windowsの現在のユーザーに対するサインイン時起動を設定する。"""

import os
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from .taskbar import ショートカットを作成

起動キー = r"Software\Microsoft\Windows\CurrentVersion\Run"
登録名 = "VBA2SRC"


def 自動起動のパス():
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup/VBA2SRC.lnk"


def 旧登録を読む():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 起動キー) as キー:
            return winreg.QueryValueEx(キー, 登録名)[0]
    except FileNotFoundError:
        return None


def 自動起動の登録を読む():
    return 自動起動のパス().is_file() or 旧登録を読む() is not None


def 自動起動の登録を書き込む(有効):
    import winreg

    リンク = 自動起動のパス()
    旧登録 = 旧登録を読む()
    if 有効:
        リンク.parent.mkdir(parents=True, exist_ok=True)
    # 完成したリンクを同じボリューム内で置き換える。
    with (TemporaryDirectory(dir=リンク.parent) if 有効 else nullcontext()) as 一時フォルダ:
        if 有効:
            一時リンク = Path(一時フォルダ) / リンク.name
            ショートカットを作成(一時リンク, 一時リンク)
        if 旧登録 is not None:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 起動キー, access=winreg.KEY_SET_VALUE) as キー:
                    winreg.DeleteValue(キー, 登録名)
            except FileNotFoundError:
                旧登録 = None
        try:
            if 有効:
                一時リンク.replace(リンク)
            else:
                リンク.unlink(missing_ok=True)
        except OSError:
            if 旧登録 is not None:
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, 起動キー, access=winreg.KEY_SET_VALUE) as キー:
                    winreg.SetValueEx(キー, 登録名, 0, winreg.REG_SZ, 旧登録)
            raise
