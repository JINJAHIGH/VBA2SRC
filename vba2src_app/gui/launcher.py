"""画面の表示を、この起動を待っているランチャーだけへ通知する。"""

import ctypes
import os
import re
from ctypes import wintypes


def 起動完了を通知():
    名前 = os.environ.pop("VBA2SRC_READY_EVENT", "")
    if os.name != "nt" or not re.fullmatch(r"Local\\VBA2SRC-Ready-[0-9a-f]{32}", 名前):
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.OpenEventW.restype = wintypes.HANDLE
    kernel.SetEvent.argtypes = [wintypes.HANDLE]
    kernel.SetEvent.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    # Escで演出が閉じられていればイベントは存在しないので、そのまま続ける。
    handle = kernel.OpenEventW(0x0002, False, 名前)  # EVENT_MODIFY_STATE
    if handle:
        try:
            kernel.SetEvent(handle)
        finally:
            kernel.CloseHandle(handle)
