"""検証済みの公式MinGitをビルド用フォルダに展開する。"""

import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZipFile

配布タグ = "v2.56.1.windows.2"
配布名 = "MinGit-2.56.1.2-64-bit.zip"
配布URL = f"https://github.com/git-for-windows/git/releases/download/{配布タグ}/{配布名}"
配布SHA256 = "e9a9cad9be796c049d2bf709aadb728d85615011675b8e0c67548bda66f30d28"
キャッシュ = Path(__file__).resolve().parents[1] / "build" / "mingit" / 配布名


def 配布ZIPを読む():
    if キャッシュ.is_file():
        データ = キャッシュ.read_bytes()
        if hashlib.sha256(データ).hexdigest() == 配布SHA256:
            return データ
    print(f"公式 {配布名} をダウンロードしています。", flush=True)
    with urlopen(配布URL, timeout=60) as 応答:
        データ = 応答.read()
    if hashlib.sha256(データ).hexdigest() != 配布SHA256:
        raise ValueError("MinGitのSHA-256が公式配布と一致しません。")
    キャッシュ.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=キャッシュ.parent, delete_on_close=False) as 一時:
        一時.write(データ)
        一時.close()
        Path(一時.name).replace(キャッシュ)
    return データ


def MinGitを展開(展開先):
    with ZipFile(BytesIO(配布ZIPを読む())) as ZIP:
        if "cmd/git.exe" not in ZIP.namelist():
            raise FileNotFoundError("MinGitのcmd/git.exeが見つかりません。")
        ZIP.extractall(展開先)
    print(f"{配布名} をEXEに同梱します。")
