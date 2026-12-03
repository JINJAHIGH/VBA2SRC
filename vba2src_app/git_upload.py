"""外部ファイルをGitの作業ツリー内に取り込む。"""

import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from time import sleep

from .formats import 対応拡張子
from .git_repository import Gitエラー
from .output import 抽出結果を保存
from .run import 抽出を実行


@dataclass(frozen=True)
class アップロード:
    ルート: Path
    元ファイル: Path
    保存先: Path
    Office: bool
    既存: bool


def 通常のパスを確認(パス):
    if パス.is_symlink() or パス.is_junction() or パス.name.casefold() == ".git":
        raise Gitエラー("リンクやGitの管理領域には保存できません。")


def 保存先を決める(ルート, 元ファイル, 親):
    ルート, 親 = Path(ルート).resolve(strict=True), Path(親).resolve(strict=True)
    if not 親.is_dir() or not 親.is_relative_to(ルート):
        raise Gitエラー("リポジトリ内のフォルダを指定してください。")
    for ディレクトリ in (親, *親.parents):
        if ディレクトリ == ルート:
            break
        管理 = ディレクトリ / ".git"
        if ディレクトリ.name.casefold() == ".git" or 管理.exists() or 管理.is_symlink():
            raise Gitエラー("Gitの管理領域や別のリポジトリには保存できません。")
    元ファイル = Path(元ファイル)
    通常のパスを確認(元ファイル)
    元ファイル = 元ファイル.resolve(strict=True)
    名前 = 元ファイル.name
    if not 元ファイル.is_file():
        raise Gitエラー("アップロードするファイルを1件指定してください。")
    Office = Path(名前).suffix.lower() in 対応拡張子
    保存先 = 親 / 名前
    通常のパスを確認(保存先)
    if 元ファイル == 保存先 or (Office and 元ファイル.is_relative_to(保存先)):
        raise Gitエラー("アップロード元と重ならない保存先を選んでください。")
    if 保存先.exists() and (not 保存先.is_dir() if Office else not 保存先.is_file()):
        raise Gitエラー("保存先に同じ名前の別の種類の項目があります。")
    return アップロード(ルート, 元ファイル, 保存先, Office, 保存先.exists())


def ファイルの状態(パス):
    情報 = パス.stat()
    return 情報.st_ino, 情報.st_size, 情報.st_mtime_ns, 情報.st_mode


def 保存状態(ルート, パス):
    for 親 in パス.parents:
        if 親 == ルート:
            break
        通常のパスを確認(親)
        管理 = 親 / ".git"
        if 管理.exists() or 管理.is_symlink() or (親.exists() and not 親.is_dir()):
            raise Gitエラー(f"保存先のフォルダを確認できません。{親}")
    通常のパスを確認(パス)
    if not パス.exists():
        return None
    if not パス.is_file():
        raise Gitエラー(f"同名のフォルダなどがあり、ファイルを保存できません。{パス}")
    return ファイルの状態(パス)


def 内容が同じ(左, 右):
    if 左.stat().st_size != 右.stat().st_size:
        return False
    with 左.open("rb") as 元, 右.open("rb") as 保存済み:
        while データ := 元.read(1024 * 1024):
            if データ != 保存済み.read(len(データ)):
                return False
        return not 保存済み.read(1)


def 取り込む(指定, *, 書込みを確認=None):
    """作業ツリーと内容を比較し、変更のあったファイルだけを保存する。"""
    現在 = 保存先を決める(指定.ルート, 指定.元ファイル, 指定.保存先.parent)
    if 現在.保存先 != 指定.保存先 or 現在.既存 != 指定.既存:
        raise Gitエラー("保存先の状態が変わりました。選び直してください。")
    if 指定.Office:
        return Officeを取り込む(指定, 書込みを確認)
    追加, 更新 = 差分を保存(指定, [(指定.元ファイル, 指定.保存先)], 書込みを確認)
    return f"{指定.保存先.name} を保存しました。" if 追加 or 更新 else "差分がありませんでした。"


def 読み取り専用を外して削除(削除, パス, 例外):
    if not isinstance(例外, PermissionError):
        raise 例外
    os.chmod(パス, stat.S_IWRITE)
    削除(パス)


def Officeを取り込む(指定, 書込みを確認):
    元の状態 = ファイルの状態(指定.元ファイル)
    実行 = 抽出を実行(指定.元ファイル, 保存=False)
    if 実行.終了コード != 0 or 実行.結果 is None or 実行.メッセージ:
        raise Gitエラー(実行.メッセージ or "Officeファイルを完全に抽出できませんでした。保存先は更新していません。")
    if ファイルの状態(指定.元ファイル) != 元の状態:
        raise Gitエラー("抽出中にOfficeファイルが変更されました。アップロードし直してください。")
    with TemporaryDirectory(prefix="vba2src-extract-") as 一時:
        抽出先 = Path(一時)
        抽出結果を保存(抽出先, 実行.結果)
        ファイル一覧 = [(パス, 指定.保存先 / パス.relative_to(抽出先))
                   for パス in 抽出先.rglob("*") if パス.is_file()]
        追加, 更新 = 差分を保存(指定, ファイル一覧, 書込みを確認)
    if not (追加 or 更新):
        return "差分がありませんでした。"
    return f"{指定.保存先.name} の抽出結果を保存しました。追加 {追加}、更新 {更新}。"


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


def 差分を保存(指定, ファイル一覧, 書込みを確認):
    参照した状態, 変更 = {}, []
    for 元, 先 in ファイル一覧:
        元状態 = ファイルの状態(元)
        旧状態 = 保存状態(指定.ルート, 先)
        参照した状態[先] = 旧状態
        if 旧状態 is None or not 内容が同じ(元, 先):
            変更.append((元, 元状態, 先, 旧状態))
        elif ファイルの状態(元) != 元状態 or 保存状態(指定.ルート, 先) != 旧状態:
            raise Gitエラー("比較中にファイルが変更されました。アップロードし直してください。")
    if not 変更:
        return 0, 0

    # 作業ツリーに置く中間ファイルは差分のみ。失敗時は適用済みのファイルから戻す。
    一時 = Path(mkdtemp(prefix=".vba2src-upload-", dir=指定.保存先.parent))
    準備済み, 適用済み, 作成済み = [], [], []
    復旧先を残す = False
    try:
        for 番号, (元, 元状態, 先, 旧状態) in enumerate(変更):
            新 = 一時 / f"new-{番号}"
            shutil.copy2(元, 新)
            if ファイルの状態(元) != 元状態:
                raise Gitエラー("アップロード元が変更されました。アップロードし直してください。")
            退避 = 一時 / f"previous-{番号}" if 旧状態 is not None else None
            if 退避 is not None:
                shutil.copy2(先, 退避)
            準備済み.append((新, 先, 退避))
        for 先, 旧状態 in 参照した状態.items():
            if 保存状態(指定.ルート, 先) != 旧状態:
                raise Gitエラー("比較後に保存先が変更されました。内容を確認してやり直してください。")
        if 書込みを確認:
            書込みを確認()
        for 新, 先, 退避 in 準備済み:
            if 保存状態(指定.ルート, 先) != 参照した状態[先]:
                raise Gitエラー("書き込み前に保存先が変更されました。内容を確認してやり直してください。")
            親一覧 = []
            for 親 in 先.parents:
                if 親.exists():
                    break
                親一覧.append(親)
            for 親 in reversed(親一覧):
                親.mkdir()
                作成済み.append(親)
            ファイルを配置(新, 先, 退避 is not None)
            適用済み.append((先, 退避))
    except (OSError, Gitエラー):
        復旧エラー = None
        for 先, 退避 in reversed(適用済み):
            try:
                if 退避 is not None:
                    ファイルを配置(退避, 先, True)
                else:
                    先.unlink()
            except OSError as 例外:
                復旧エラー = 例外
        for 親 in reversed(作成済み):
            try:
                親.rmdir()
            except OSError:
                # 外部で追加された内容があればそのフォルダを残す。
                pass
        if 復旧エラー is not None:
            復旧先を残す = True
            raise Gitエラー(f"一部のファイルを復元できません。退避先：{一時}") from 復旧エラー
        raise
    finally:
        if not 復旧先を残す:
            shutil.rmtree(一時, onexc=読み取り専用を外して削除 if os.name == "nt" else None)
    更新 = sum(退避 is not None for _, _, 退避 in 準備済み)
    return len(準備済み) - 更新, 更新
