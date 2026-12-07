"""同じ利用者のGUIを一つだけ起動し、再起動要求を既存ウィンドウへ届ける。"""

import ctypes
import json
import os
from ctypes import wintypes
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep

from PySide6.QtCore import QLockFile, QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

最大要求サイズ = 1024 * 1024
FILE_ATTRIBUTE_DIRECTORY = 0x10
INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF


@dataclass(frozen=True)
class 起動要求:
    ページ: str
    パス一覧: tuple[str, ...]
    比較フォルダ: str | None
    モード: str
    実行: bool

    @classmethod
    def 読む(cls, データ):
        値 = json.loads(データ)
        if not isinstance(値, dict):
            raise ValueError("不正な起動要求です。")
        要求 = cls(**値)
        if not (
            要求.ページ in ("extract", "compare", "search")
            and isinstance(要求.パス一覧, list)
            and all(isinstance(パス, str) for パス in 要求.パス一覧)
            and (要求.比較フォルダ is None or isinstance(要求.比較フォルダ, str))
            and 要求.モード in ("自動", "Officeファイル", "通常ファイル")
            and isinstance(要求.実行, bool)
        ):
            raise ValueError("不正な起動要求です。")
        return cls(要求.ページ, tuple(要求.パス一覧), 要求.比較フォルダ, 要求.モード, 要求.実行)


def ログオンセッション():
    if os.name == "nt":
        番号 = ctypes.c_uint32()
        if ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(番号)):
            return str(番号.value)
    return os.environ.get("XDG_SESSION_ID", "")


def Windowsでフォルダを確認(パス):
    属性を取得 = ctypes.WinDLL("kernel32", use_last_error=True).GetFileAttributesW
    属性を取得.argtypes = [wintypes.LPCWSTR]
    属性を取得.restype = wintypes.DWORD
    属性 = 属性を取得(str(パス))
    if 属性 != INVALID_FILE_ATTRIBUTES:
        return bool(属性 & FILE_ATTRIBUTE_DIRECTORY)
    # 一部のプロファイル環境では個別の属性取得に失敗しても親の列挙結果を取得できる。
    try:
        with os.scandir(パス.parent) as 項目一覧:
            名前 = os.path.normcase(パス.name)
            return any(項目.is_dir(follow_symlinks=False) for 項目 in 項目一覧
                       if os.path.normcase(項目.name) == 名前)
    except OSError:
        return False


def 起動フォルダを準備(パス):
    try:
        パス.mkdir(parents=True, exist_ok=True)
    except FileExistsError:
        # 既存フォルダの判定だけが失敗した場合は、Windowsの別の経路で確認する。
        if os.name != "nt" or not Windowsでフォルダを確認(パス):
            raise


class 起動受付(QObject):
    要求受信 = Signal(object)

    def __init__(自身, 保存先, 親=None):
        super().__init__(親)
        保存先 = Path(保存先).resolve()
        起動フォルダを準備(保存先)
        セッション = ログオンセッション()
        キー = sha256(f"{os.path.normcase(保存先)}\n{セッション}".encode("utf-8")).hexdigest()[:24]
        自身.名前 = f"VBA2SRC-{キー}"
        自身.ロックパス = 保存先 / f"{自身.名前}.lock"
        自身.ロック = QLockFile(str(自身.ロックパス))
        自身.ロック.setStaleLockTime(0)
        自身.受信口 = QLocalServer(自身)
        自身.受信口.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        自身.受信口.newConnection.connect(自身.接続を受ける)

    def 起動する(自身, 要求):
        """このプロセスが主GUIならTrue、既存GUIへ渡した場合はFalse。"""
        データ = json.dumps(asdict(要求), ensure_ascii=False).encode("utf-8") + b"\n"
        if len(データ) > 最大要求サイズ:
            raise RuntimeError("起動時に指定されたパスが長すぎます。")
        期限 = monotonic() + 5
        while True:
            if 自身.ロック.tryLock(0):
                QLocalServer.removeServer(自身.名前)
                if not 自身.受信口.listen(自身.名前):
                    自身.ロック.unlock()
                    raise RuntimeError(f"起動受付を開始できませんでした。{自身.受信口.errorString()}")
                return True
            if 自身.ロック.error() != QLockFile.LockError.LockFailedError:
                raise RuntimeError(f"起動状態を保存できませんでした（{自身.ロック.error().name}）。")
            接続 = QLocalSocket()
            接続.connectToServer(自身.名前)
            if 接続.waitForConnected(200):
                if os.name == "nt":
                    PID, *_ = 自身.ロック.getLockInfo()
                    if PID > 0:
                        ctypes.windll.user32.AllowSetForegroundWindow(PID)
                接続.write(データ)
                if 接続.bytesToWrite() and not 接続.waitForBytesWritten(1000):
                    raise RuntimeError("実行中のVBA2SRCに再表示を依頼できませんでした。")
                if (接続.bytesAvailable() or 接続.waitForReadyRead(4000)) and bytes(接続.read(1)) == b"1":
                    return False
                raise RuntimeError("実行中のVBA2SRCから応答がありません。")
            if monotonic() >= 期限:
                raise RuntimeError("実行中のVBA2SRCに接続できませんでした。")
            sleep(0.04)

    def 接続を受ける(自身):
        while 自身.受信口.hasPendingConnections():
            接続 = 自身.受信口.nextPendingConnection()
            接続.setReadBufferSize(最大要求サイズ + 1)
            接続.disconnected.connect(接続.deleteLater)
            接続.readyRead.connect(lambda 接続=接続: 自身.要求を読む(接続))
            締め切り = QTimer(接続)
            締め切り.setSingleShot(True)
            締め切り.timeout.connect(接続.abort)
            締め切り.start(5000)
            自身.要求を読む(接続)

    def 要求を読む(自身, 接続):
        if 接続.bytesAvailable() > 最大要求サイズ:
            接続.abort()
            return
        if not 接続.canReadLine():
            return
        try:
            要求 = 起動要求.読む(bytes(接続.readLine()))
        except (TypeError, ValueError):
            接続.abort()
            return
        接続.write(b"1")
        接続.disconnectFromServer()
        自身.要求受信.emit(要求)

    def 閉じる(自身):
        自身.受信口.close()
        自身.ロック.unlock()
