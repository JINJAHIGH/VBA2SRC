"""Gitが生成したテキスト差分から、行単位のステージ操作を作る。"""

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .file_content import 文字コード候補
from .git_operations import 作業を確認
from .git_repository import Gitエラー


@dataclass(frozen=True)
class パッチ行:
    種別: bytes
    内容: bytes
    改行: bool = True


@dataclass(frozen=True)
class 行選択差分:
    パス: str
    ヘッダー: tuple[bytes, ...]
    行: tuple[パッチ行, ...]

    def 選択欄(self):
        内容 = b"\n".join(行.内容 for 行 in self.行)
        文字コード = "utf-8"
        for 候補 in 文字コード候補(内容[:8192]):
            try:
                内容.decode(候補)
            except UnicodeError:
                continue
            文字コード = 候補
            break
        左, 右 = 0, 0
        for 番号, 行 in enumerate(self.行):
            左 += 行.種別 != b"+"
            右 += 行.種別 != b"-"
            if 行.種別 != b" ":
                行番号 = 左 if 行.種別 == b"-" else 右
                yield 番号, 行.種別.decode(), 行番号, 行.内容.decode(文字コード, errors="replace").rstrip("\r")


def 行差分を取得(リポジトリ, 状態, 変更):
    現在 = 作業を確認(リポジトリ, 状態)
    if 変更 not in 現在.未ステージ:
        raise Gitエラー("選択した未ステージの変更が見つかりません。")
    if any(版 and 版.モード in {"120000", "160000"} for 版 in (変更.前, 変更.後)):
        raise Gitエラー("テキストファイルの行差分を選択してください。")
    引数 = ("-c", "core.quotePath=true", "-c", "diff.suppressBlankEmpty=false", "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames",
          "--no-relative", "--src-prefix=a/", "--dst-prefix=b/", "--unified=999999", "--", 変更.パス)
    if 変更.種別 == "?":
        # intent-to-addを一時インデックスに置き、未追跡でもGitの改行変換や属性を適用する。
        with TemporaryDirectory(prefix="VBA2SRC-index-") as 一時:
            インデックス = Path(一時, "index")
            リポジトリ.実行("add", "-N", "--", 変更.パス, リテラルパス=True, 一時インデックス=インデックス)
            データ = リポジトリ.実行(*引数, リテラルパス=True, 一時インデックス=インデックス)
    else:
        データ = リポジトリ.実行(*引数, リテラルパス=True)
    if len(データ) > 2 * 1024 * 1024:
        raise Gitエラー("行差分の表示サイズを超えています。ファイル単位でステージできます。")
    ヘッダー, 区切り, 本体 = データ.partition(b"\n@@ ")
    if not 区切り or b"\nnew file mode 120000\n" in ヘッダー or b"\nnew file mode 160000\n" in ヘッダー:
        raise Gitエラー("選択できるテキストの行差分がありません。")
    行 = []
    for 要素 in 本体.split(b"\n")[1:-1]:
        種別, 内容 = 要素[:1], 要素[1:]
        if 種別 in (b" ", b"+", b"-"):
            行.append(パッチ行(種別, 内容))
        elif 種別 == b"\\" and 行:
            前 = 行[-1]
            行[-1] = パッチ行(前.種別, 前.内容, False)
        else:
            raise Gitエラー("この差分は行単位で扱えません。ファイル単位でステージしてください。")
    if len(行) > 12000:
        raise Gitエラー("行差分の表示行数を超えています。")
    return 行選択差分(変更.パス, tuple(ヘッダー.split(b"\n")), tuple(行))


def 選んだ行のパッチ(差分, 選択):
    番号一覧 = set(選択)
    if not 番号一覧 or not 番号一覧 <= {番号 for 番号, *_ in 差分.選択欄()}:
        raise Gitエラー("ステージする追加行または削除行を選択してください。")
    パッチ, 左, 右 = [], 0, 0
    右の改行 = True
    for 番号, 行 in enumerate(差分.行):
        種別 = 行.種別
        if 番号 not in 番号一覧:
            if 種別 == b"+":
                continue
            種別 = b" "
        左 += 種別 != b"+"
        if 種別 != b"-":
            if not 右の改行:
                raise Gitエラー("末尾改行のない行に続けて追加する場合は、元の削除行も選択してください。")
            右 += 1
            右の改行 = 行.改行
        パッチ.append(種別 + 行.内容)
        if not 行.改行:
            パッチ.append(b"\\ No newline at end of file")
    先頭, *メタデータ, 前, 後 = 差分.ヘッダー
    ファイル操作 = [行 for 行 in メタデータ if 行.startswith(b"new file mode ")
                or (右 == 0 and 行.startswith(b"deleted file mode "))]
    if 後 == b"+++ /dev/null" and 右:
        後 = b"+++ " + 前[4:]
    見出し = f"@@ -{int(bool(左))},{左} +{int(bool(右))},{右} @@".encode("ascii")
    return b"\n".join((先頭, *ファイル操作, 前, 後, 見出し, *パッチ, b""))


def 行をステージ(リポジトリ, 状態, 変更, 表示差分, 選択):
    if 表示差分 != 行差分を取得(リポジトリ, 状態, 変更):
        raise Gitエラー("表示後に差分が変わりました。行を選択し直してください。")
    パッチ = 選んだ行のパッチ(表示差分, 選択)
    リポジトリ.実行("apply", "--cached", "--whitespace=nowarn", "--unidiff-zero", "-", 入力=パッチ)
