"""通常ファイルの内容をテキストまたはバイナリとして比較する。"""

import codecs
import re
from dataclasses import dataclass
from hashlib import sha256

バイト制御文字 = re.compile(rb"[\x00-\x08\x0b\x0e-\x1f\x7f]")
テキスト制御文字 = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f]")


@dataclass(frozen=True)
class 通常ファイル情報:
    バイト数: int
    SHA256: str
    本文: str | None
    文字コード: str | None

    def 比較情報(self):
        return {
            "形式": self.文字コード or "バイナリ",
            "サイズ（バイト）": str(self.バイト数),
            "SHA-256": self.SHA256,
        }


def 文字コード候補(先頭):
    for BOM, 文字コード in (
        (codecs.BOM_UTF32_LE, "utf-32"), (codecs.BOM_UTF32_BE, "utf-32"),
        (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16"),
        (codecs.BOM_UTF8, "utf-8-sig"),
    ):
        if 先頭.startswith(BOM):
            return (文字コード,)
    return () if バイト制御文字.search(先頭) else ("utf-8", "cp932")


def 内容を読む(パス, *, バイナリ=False):
    with パス.open("rb") as ファイル:
        候補 = () if バイナリ else 文字コード候補(ファイル.read(8192))
        # バイナリはハッシュとサイズだけを保持する。テキストのハッシュは本文と同じ読み取りから得る。
        for 文字コード in (*候補, None):
            ファイル.seek(0)
            ハッシュ = sha256()
            サイズ = 0
            テキスト = []
            復号 = codecs.getincrementaldecoder(文字コード)() if 文字コード else None
            try:
                for データ in iter(lambda: ファイル.read(65536), b""):
                    ハッシュ.update(データ)
                    サイズ += len(データ)
                    if 復号:
                        行 = 復号.decode(データ)
                        if テキスト制御文字.search(行):
                            raise UnicodeError
                        テキスト.append(行)
                if 復号:
                    テキスト.append(復号.decode(b"", final=True))
            except UnicodeError:
                continue
            本文 = "".join(テキスト) if 復号 else None
            return 通常ファイル情報(サイズ, ハッシュ.hexdigest(), 本文, 文字コード)


def 表示内容を取得(左, 右):
    """バイナリや行に現れないバイト差分は、サイズとハッシュで表示する。"""
    選択内容 = [項目 for 項目 in (左, 右) if 項目 is not None]
    if not 選択内容 or not isinstance(選択内容[0], 通常ファイル情報):
        return 左, 右
    バイナリ = any(項目.本文 is None for 項目 in 選択内容)
    バイト差分のみ = (
        not バイナリ and 左 is not None and 右 is not None and 左 != 右
        and 左.本文.splitlines() == 右.本文.splitlines()
    )
    if バイナリ or バイト差分のみ:
        return 左.比較情報() if 左 is not None else None, 右.比較情報() if 右 is not None else None
    return 左.本文 if 左 is not None else None, 右.本文 if 右 is not None else None
