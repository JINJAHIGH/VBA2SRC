"""Windowsの現在のユーザーに対するサインイン時起動を設定する。"""

from .taskbar import 起動先を取得

起動キー = r"Software\Microsoft\Windows\CurrentVersion\Run"
登録名 = "VBA2SRC"


def 自動起動の登録を読む():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 起動キー) as キー:
            return winreg.QueryValueEx(キー, 登録名)[0]
    except FileNotFoundError:
        return None


def 自動起動の登録を書き込む(コマンド):
    import winreg

    if コマンド is None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 起動キー, access=winreg.KEY_SET_VALUE) as キー:
                winreg.DeleteValue(キー, 登録名)
        except FileNotFoundError:
            pass
    else:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, 起動キー, access=winreg.KEY_SET_VALUE) as キー:
            winreg.SetValueEx(キー, 登録名, 0, winreg.REG_SZ, コマンド)


def 自動起動コマンド():
    実行先, 引数, _ = 起動先を取得()
    コマンド = f'"{実行先}"' + (f" {引数}" if 引数 else "")
    if len(コマンド.encode("utf-16-le")) // 2 > 260:
        raise OSError("自動起動に登録できる長さを超えています。")
    return コマンド
