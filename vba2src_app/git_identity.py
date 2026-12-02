"""Git操作の作成者をWindowsアカウントと外部設定から決める。"""

import ctypes
import getpass
import os
from ctypes import wintypes

from .candidate_config import Gitメールドメインを読む


def PCユーザー名():
    if os.name != "nt":
        return getpass.getuser()
    名前 = ctypes.create_unicode_buffer(257)
    長さ = wintypes.DWORD(len(名前))
    取得 = ctypes.WinDLL("advapi32", use_last_error=True).GetUserNameW
    if not 取得(名前, ctypes.byref(長さ)) or not 名前.value:
        raise OSError("Windowsのユーザー名を取得できませんでした。")
    return 名前.value


def Git作成者の環境():
    名前 = PCユーザー名()
    メール = f"{名前}@{Gitメールドメインを読む()}"
    return {
        "GIT_AUTHOR_NAME": 名前, "GIT_AUTHOR_EMAIL": メール,
        "GIT_COMMITTER_NAME": 名前, "GIT_COMMITTER_EMAIL": メール,
    }
