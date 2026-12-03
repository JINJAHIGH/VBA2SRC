"""外部ファイルをGitの作業ツリー内に取り込む。"""

import filecmp
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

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


def 構成を読む(フォルダ):
    構成 = {}
    for 現在, 子フォルダ, ファイル in フォルダ.walk(on_error=読込みエラー):
        for 名前 in (*子フォルダ, *ファイル):
            子 = 現在 / 名前
            通常のパスを確認(子)
            if not (子.is_file() or 子.is_dir()):
                raise Gitエラー("通常のファイルとフォルダだけを置き換えられます。")
            構成[子.relative_to(フォルダ)] = ファイルの状態(子)
    return 構成


def 読込みエラー(例外):
    raise 例外


def 取り込む(指定, *, 書込みを確認=None):
    """中間ファイルを保存先と同じボリュームに用意し、未完了の結果を公開しない。"""
    現在 = 保存先を決める(指定.ルート, 指定.元ファイル, 指定.保存先.parent)
    if 現在.保存先 != 指定.保存先 or 現在.既存 != 指定.既存:
        raise Gitエラー("保存先の状態が変わりました。選び直してください。")
    if 指定.Office:
        return Officeを取り込む(指定, 書込みを確認)
    保存先 = 指定.保存先
    以前 = ファイルの状態(保存先) if 指定.既存 else None
    with TemporaryDirectory(prefix=".vba2src-upload-", dir=保存先.parent) as 一時:
        準備 = Path(一時, "file")
        shutil.copy2(指定.元ファイル, 準備)
        通常のパスを確認(保存先)
        if 以前 != (ファイルの状態(保存先) if 保存先.exists() else None):
            raise Gitエラー("保存先のファイルが変更されました。選び直してください。")
        if 指定.既存 and filecmp.cmp(準備, 保存先, shallow=False):
            return "差分がないため、ファイルはそのままです。"
        if 書込みを確認:
            書込みを確認()
        if 指定.既存:
            準備.replace(保存先)
        elif os.name == "nt":
            準備.rename(保存先)
        else:
            os.link(準備, 保存先)
    return f"{保存先.name} を保存しました。"


def 読み取り専用を外して削除(削除, パス, 例外):
    if not isinstance(例外, PermissionError):
        raise 例外
    os.chmod(パス, stat.S_IWRITE)
    削除(パス)


def Officeを取り込む(指定, 書込みを確認):
    保存先 = 指定.保存先
    以前 = 構成を読む(保存先) if 指定.既存 else {}
    元の状態 = ファイルの状態(指定.元ファイル)
    実行 = 抽出を実行(指定.元ファイル, 保存=False)
    if 実行.終了コード != 0 or 実行.結果 is None or 実行.メッセージ:
        raise Gitエラー(実行.メッセージ or "Officeファイルを完全に抽出できませんでした。保存先は更新していません。")
    if ファイルの状態(指定.元ファイル) != 元の状態:
        raise Gitエラー("抽出中にOfficeファイルが変更されました。アップロードし直してください。")
    一時 = Path(mkdtemp(prefix=".vba2src-upload-", dir=保存先.parent))
    準備, 元 = 一時 / "new", 一時 / "previous"
    復旧が必要 = False
    try:
        準備.mkdir()
        抽出結果を保存(準備, 実行.結果)
        今回 = 構成を読む(準備)
        追加 = 削除 = 更新 = 0
        for 相対 in 今回:
            新, 旧 = 準備 / 相対, 保存先 / 相対
            if not 新.is_file():
                continue
            if 相対 not in 以前 or not 旧.is_file():
                追加 += 1
            elif filecmp.cmp(新, 旧, shallow=False):
                新.unlink()
                if os.name == "nt" and not 旧.stat().st_mode & stat.S_IWRITE:
                    shutil.copy2(旧, 新)
                else:
                    try:
                        os.link(旧, 新)
                    except OSError:
                        shutil.copy2(旧, 新)
            else:
                更新 += 1
        for 相対 in 以前.keys() - 今回.keys():
            削除 += (保存先 / 相対).is_file()
        通常のパスを確認(保存先)
        if 保存先.exists() != 指定.既存 or (指定.既存 and 構成を読む(保存先) != 以前):
            raise Gitエラー("抽出中に保存先が変更されました。内容を確認してやり直してください。")
        if 指定.既存 and not (追加 or 削除 or 更新 or 以前.keys() != 今回.keys()):
            return "抽出結果に差分がありませんでした。"
        if 書込みを確認:
            書込みを確認()
        if 指定.既存:
            保存先.rename(元)
            復旧が必要 = True
        try:
            準備.rename(保存先)
        except OSError:
            if 復旧が必要:
                try:
                    元.rename(保存先)
                except OSError as 例外:
                    raise Gitエラー(f"元のフォルダを復元できません。退避先：{元}") from 例外
                復旧が必要 = False
            raise
        復旧が必要 = False
        return f"{保存先.name} の抽出結果を保存しました。追加 {追加}、更新 {更新}、削除 {削除}。"
    finally:
        if not 復旧が必要:
            shutil.rmtree(一時, onexc=読み取り専用を外して削除 if os.name == "nt" else None)
