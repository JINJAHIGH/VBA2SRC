"""外部ファイルとフォルダを変更分だけGitの作業ツリーに反映する。"""

import os
import shutil
import stat
from dataclasses import dataclass
from ntpath import isreserved
from pathlib import Path
from tempfile import mkdtemp
from time import sleep

from .git_repository import Gitエラー


@dataclass(frozen=True)
class アップロード:
    ルート: Path
    元: Path
    保存先: Path
    フォルダ: bool


@dataclass(frozen=True)
class 取り込み差分:
    指定: アップロード
    元の状態: dict
    保存先の状態: dict
    追加: tuple[Path, ...]
    更新: tuple[Path, ...]
    削除: tuple[Path, ...]
    作成フォルダ: tuple[Path, ...]
    削除フォルダ: tuple[Path, ...]

    @property
    def 差分あり(self):
        return bool(self.追加 or self.更新 or self.削除 or self.作成フォルダ or self.削除フォルダ)

    def 件数を表示(self):
        件数 = f"追加 {len(self.追加)}、変更 {len(self.更新)}、削除 {len(self.削除)}"
        if self.作成フォルダ or self.削除フォルダ:
            件数 += f"（フォルダ追加 {len(self.作成フォルダ)}、削除 {len(self.削除フォルダ)}）"
        return 件数


def 通常のパスを確認(パス):
    if パス.is_symlink() or パス.is_junction() or パス.name.casefold() == ".git" or isreserved(パス.name):
        raise Gitエラー(f"リンク、予約名、Gitの管理領域は取り込めません。{パス}")


def 保存できる親(ルート, 親):
    通常のパスを確認(ルート)
    if not 親.is_relative_to(ルート):
        raise Gitエラー("リポジトリ内のフォルダを指定してください。")
    for ディレクトリ in (親, *親.parents):
        if ディレクトリ == ルート:
            break
        通常のパスを確認(ディレクトリ)
        管理 = ディレクトリ / ".git"
        if 管理.exists() or 管理.is_symlink():
            raise Gitエラー("Gitの管理領域や別のリポジトリには保存できません。")


def 保存先を決める(ルート, 元, 親):
    ルート, 親 = Path(ルート).resolve(strict=True), Path(親).resolve(strict=True)
    保存できる親(ルート, 親)
    if not 親.is_dir():
        raise Gitエラー("リポジトリ内のフォルダを指定してください。")
    元 = Path(元)
    通常のパスを確認(元)
    元 = 元.resolve(strict=True)
    フォルダ = 元.is_dir()
    if not フォルダ and not 元.is_file():
        raise Gitエラー("アップロードするファイルまたはフォルダを指定してください。")
    保存先 = 親 / 元.name
    通常のパスを確認(保存先)
    if 元 == 保存先 or (フォルダ and (元.is_relative_to(保存先) or 保存先.is_relative_to(元))):
        raise Gitエラー("アップロード元と重ならない保存先を選んでください。")
    if 保存先.exists() and (not 保存先.is_dir() if フォルダ else not 保存先.is_file()):
        raise Gitエラー("保存先に同じ名前の別の種類の項目があります。")
    return アップロード(ルート, 元, 保存先, フォルダ)


def ファイルの状態(パス):
    情報 = パス.lstat()
    return 情報.st_dev, 情報.st_ino, 情報.st_size, 情報.st_mtime_ns, 情報.st_ctime_ns, 情報.st_mode


def 状態を採取(ルート):
    """名前と状態を集める。読めないフォルダは空として扱わない。"""
    def 走査エラー(例外):
        raise 例外

    通常のパスを確認(ルート)
    try:
        情報 = ルート.lstat()
    except FileNotFoundError:
        return {}
    if stat.S_ISREG(情報.st_mode):
        return {Path(): ファイルの状態(ルート)}
    if not stat.S_ISDIR(情報.st_mode):
        raise Gitエラー(f"通常のファイルまたはフォルダを指定してください。{ルート}")
    一覧 = {Path(): None}
    for 親, フォルダ, ファイル in os.walk(ルート, onerror=走査エラー):
        for 名前 in フォルダ + ファイル:
            パス = Path(親) / 名前
            通常のパスを確認(パス)
            状態 = ファイルの状態(パス)
            モード = 状態[-1]
            if not (stat.S_ISREG(モード) or stat.S_ISDIR(モード)):
                raise Gitエラー(f"通常のファイルまたはフォルダを指定してください。{パス}")
            一覧[パス.relative_to(ルート)] = None if stat.S_ISDIR(モード) else 状態
    return 一覧


def 内容が同じ(左, 右):
    if 左.stat().st_size != 右.stat().st_size:
        return False
    with 左.open("rb") as 元, 右.open("rb") as 保存済み:
        while データ := 元.read(1024 * 1024):
            if データ != 保存済み.read(len(データ)):
                return False
        return not 保存済み.read(1)


def 差分を調べる(指定):
    if 指定 != 保存先を決める(指定.ルート, 指定.元, 指定.保存先.parent):
        raise Gitエラー("アップロードする場所の状態が変わりました。選び直してください。")
    元 = 状態を採取(指定.元)
    先 = 状態を採取(指定.保存先)
    if not 元:
        raise Gitエラー("アップロード元が見つかりません。")
    元ファイル = {パス for パス, 状態 in 元.items() if 状態 is not None}
    先ファイル = {パス for パス, 状態 in 先.items() if 状態 is not None}
    更新 = tuple(
        パス for パス in sorted(元ファイル & 先ファイル)
        if not 内容が同じ(指定.元 / パス, 指定.保存先 / パス)
    )
    元フォルダ, 先フォルダ = 元.keys() - 元ファイル, 先.keys() - 先ファイル
    計画 = 取り込み差分(
        指定, 元, 先, tuple(sorted(元ファイル - 先ファイル)), 更新, tuple(sorted(先ファイル - 元ファイル)),
        tuple(sorted(元フォルダ - 先フォルダ, key=lambda パス: (len(パス.parts), パス))),
        tuple(sorted(先フォルダ - 元フォルダ, key=lambda パス: (-len(パス.parts), パス))),
    )
    比較結果を確認(計画)
    return 計画


def 比較結果を確認(計画):
    指定 = 計画.指定
    保存できる親(指定.ルート, 指定.保存先.parent)
    if 状態を採取(指定.元) != 計画.元の状態 or 状態を採取(指定.保存先) != 計画.保存先の状態:
        raise Gitエラー("比較後にファイルやフォルダが変更されました。アップロードし直してください。")


def 読み取り専用を外して削除(削除, パス, 例外):
    if not isinstance(例外, PermissionError):
        raise 例外
    os.chmod(パス, stat.S_IWRITE)
    削除(パス)


def ファイルを配置(準備, 保存先, 上書き):
    for 試行 in range(4):
        try:
            if 上書き:
                準備.replace(保存先)
            elif os.name == "nt":
                準備.rename(保存先)
            else:
                os.link(準備, 保存先)
            return
        except PermissionError as 例外:
            # Windowsでスキャン等の共有ロックが解けるまで短時間だけ待つ。
            if 試行 == 3 or getattr(例外, "winerror", None) not in (5, 32, 33):
                raise
            sleep(0.05 * (試行 + 1))


def 取り込む(指定, *, 計画=None, 削除を許可=False, 書込みを確認=None):
    計画 = 計画 or 差分を調べる(指定)
    if 計画.指定 != 指定:
        raise Gitエラー("アップロード先が変わりました。選び直してください。")
    if (計画.削除 or 計画.削除フォルダ) and not 削除を許可:
        raise Gitエラー("保存先から削除する項目を確認してください。")
    if not 計画.差分あり:
        return "差分がありませんでした。"
    比較結果を確認(計画)

    一時 = Path(mkdtemp(prefix=".vba2src-upload-", dir=指定.保存先.parent))
    復元手順 = []
    復旧先を残す = False
    try:
        反映する(計画, 一時, 復元手順, 書込みを確認)
    except (OSError, Gitエラー):
        復旧エラー = None
        for 復元 in reversed(復元手順):
            try:
                復元()
            except OSError as 例外:
                復旧エラー = 例外
        if 復旧エラー is not None:
            復旧先を残す = True
            raise Gitエラー(f"一部の項目を復元できません。退避先：{一時}") from 復旧エラー
        raise
    finally:
        if not 復旧先を残す:
            shutil.rmtree(一時, onexc=読み取り専用を外して削除 if os.name == "nt" else None)
    return f"{指定.保存先.name} を保存しました。{計画.件数を表示()}。"


def 反映する(計画, 一時, 復元手順, 書込みを確認):
    指定 = 計画.指定
    準備, 退避 = {}, {}
    for 番号, パス in enumerate((*計画.追加, *計画.更新)):
        準備[パス] = 一時 / f"new-{番号}"
        shutil.copy2(指定.元 / パス, 準備[パス])
    for 番号, パス in enumerate((*計画.更新, *計画.削除)):
        退避[パス] = 一時 / f"previous-{番号}"
        shutil.copy2(指定.保存先 / パス, 退避[パス])
    比較結果を確認(計画)
    if 書込みを確認:
        書込みを確認()

    def 確認済みの先(パス):
        先 = 指定.保存先 / パス
        保存できる親(指定.ルート, 先.parent)
        通常のパスを確認(先)
        return 先

    for パス in 計画.削除:
        先 = 確認済みの先(パス)
        if ファイルの状態(先) != 計画.保存先の状態[パス]:
            raise Gitエラー(f"削除前にファイルが変更されました。{先}")
        先.unlink()
        復元手順.append(lambda 先=先, 控え=退避[パス]: ファイルを配置(控え, 先, False))
    for パス in 計画.削除フォルダ:
        先 = 確認済みの先(パス)
        先.rmdir()
        復元手順.append(先.mkdir)
    for パス in 計画.作成フォルダ:
        先 = 確認済みの先(パス)
        先.mkdir()
        復元手順.append(先.rmdir)
    for パス in (*計画.追加, *計画.更新):
        先 = 確認済みの先(パス)
        控え = 退避.get(パス)
        if 控え is not None and ファイルの状態(先) != 計画.保存先の状態[パス]:
            raise Gitエラー(f"上書き前にファイルが変更されました。{先}")
        ファイルを配置(準備[パス], 先, 控え is not None)
        復元手順.append(先.unlink if 控え is None else lambda 先=先, 控え=控え: ファイルを配置(控え, 先, True))
