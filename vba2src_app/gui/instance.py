"""同じユーザーとWindowsセッションの起動を既存画面へ送る。"""

import ctypes
import os
from hashlib import sha256
from pathlib import Path
from tempfile import gettempdir

from PySide6.QtCore import QLockFile
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class 起動受付(QLocalServer):
    def __init__(自身, 親):
        super().__init__(親)
        セッション = ctypes.c_ulong()
        if os.name == "nt":
            ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(セッション))
        領域 = Path(gettempdir(), "VBA2SRC")
        領域.mkdir(parents=True, exist_ok=True)
        識別子 = sha256(f"{領域}:{セッション.value}".encode()).hexdigest()[:24]
        自身.名前 = f"VBA2SRC-{識別子}"
        自身.鍵 = QLockFile(str(領域 / f"{自身.名前}.lock"))
        自身.鍵.setStaleLockTime(0)
        自身.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)

    def 開始(自身, *, 再起動=False):
        if not 自身.鍵.tryLock(15000 if 再起動 else 0):
            if 再起動:
                return False
            接続 = QLocalSocket()
            接続.connectToServer(自身.名前)
            if 接続.waitForConnected(2500):
                PID, *_ = 自身.鍵.getLockInfo() or (0,)
                if os.name == "nt" and PID > 0:
                    ctypes.windll.user32.AllowSetForegroundWindow(PID)
                接続.write(b"show")
                接続.waitForBytesWritten(1000)
            return False
        QLocalServer.removeServer(自身.名前)
        if not 自身.listen(自身.名前):
            自身.鍵.unlock()
            raise OSError(自身.errorString())
        return True

    def 表示要求を受ける(自身, 表示):
        def 接続を読む():
            while 接続 := 自身.nextPendingConnection():
                def 読む(接続=接続):
                    if 接続.bytesAvailable() >= 4:
                        if 接続.read(4) == b"show":
                            表示()
                        接続.disconnectFromServer()
                接続.disconnected.connect(接続.deleteLater)
                接続.readyRead.connect(読む)
                読む()

        自身.newConnection.connect(接続を読む)
        接続を読む()

    def 終了(自身):
        自身.close()
        自身.鍵.unlock()
