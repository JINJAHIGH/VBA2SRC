"""Git for Windowsを使い、作業ツリー、インデックス、履歴を扱う。"""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from itertools import batched
from pathlib import Path


class Gitエラー(RuntimeError):
    pass


def Gitを実行(実行ファイル, フォルダ, *引数, 入力=None, ネットワーク=False, 許容=(0,), 親探索=True):
    環境 = os.environ.copy()
    for 名前 in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX",
               "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH"):
        環境.pop(名前, None)
    if not 親探索:
        環境["GIT_CEILING_DIRECTORIES"] = str(フォルダ.parent)
    環境["GIT_TERMINAL_PROMPT"] = "0"
    コマンド = [実行ファイル, "--no-pager", "--literal-pathspecs", "-C", str(フォルダ), *引数]
    try:
        結果 = subprocess.run(
            コマンド, input=入力 if 入力 is not None else b"", capture_output=True, env=環境,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=120 if ネットワーク else 45,
        )
    except subprocess.TimeoutExpired as 例外:
        raise Gitエラー("Gitの処理がタイムアウトしました。現在の状態を再取得してください。") from 例外
    except OSError as 例外:
        raise Gitエラー(f"Gitを起動できませんでした。{例外}") from 例外
    if 結果.returncode not in 許容:
        診断 = (結果.stderr or 結果.stdout).decode("utf-8", errors="replace").strip()
        # 認証情報を含むURLをGitのエラーから画面に出さない。
        診断 = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)[^/\s]+@", r"\1", 診断)
        raise Gitエラー(診断 or f"Gitが終了コード {結果.returncode} を返しました。")
    return 結果.stdout


def Gitの場所():
    名前 = "git.exe" if os.name == "nt" else "git"
    for 項目 in os.get_exec_path():
        フォルダ = Path(項目.strip('"'))
        # 作業フォルダに置かれた同名ファイルを実行しない。
        if フォルダ.is_absolute() and (実行ファイル := shutil.which(str(フォルダ / 名前))):
            return 実行ファイル
    raise Gitエラー("Gitが見つかりません。Git for Windowsをインストールし、PATHを設定してください。")


@dataclass(frozen=True)
class Git版:
    パス: str
    モード: str
    オブジェクト: str = ""


@dataclass(frozen=True)
class Git変更:
    種別: str
    前: Git版 | None
    後: Git版 | None

    @property
    def パス(自身):
        return (自身.後 or 自身.前).パス

    @property
    def 操作パス(自身):
        if 自身.種別 == "R":
            return (自身.前.パス, 自身.後.パス)
        return (自身.パス,)


@dataclass(frozen=True)
class コミット情報:
    ID: str
    親: str
    作成者: str
    日時: str
    件名: str


@dataclass(frozen=True)
class Git状態:
    ブランチ: str
    HEAD: str
    追跡先: str
    送信待ち: int
    取得待ち: int
    未ステージ: tuple[Git変更, ...]
    ステージ済み: tuple[Git変更, ...]
    競合: tuple[str, ...]
    ブランチ一覧: tuple[str, ...]
    リモート一覧: tuple[str, ...]


def 版(パス, モード, オブジェクト=""):
    return Git版(パス, モード, オブジェクト) if モード != "000000" else None


def 作業状態を読む(データ):
    ヘッダー, 未ステージ, ステージ済み, 競合 = {}, [], [], []
    レコード = iter(データ.decode("utf-8", errors="surrogateescape").split("\0"))
    for 行 in レコード:
        if 行.startswith("# "):
            名前, _, 値 = 行[2:].partition(" ")
            ヘッダー[名前] = 値
        elif 行.startswith("? "):
            未ステージ.append(Git変更("?", None, Git版(行[2:], "")))
        elif 行.startswith("u "):
            競合.append(行.split(" ", 10)[10])
        elif 行.startswith(("1 ", "2 ")):
            種類, XY, _, HEAD, index, worktree, HEAD_ID, index_ID, 残り = 行.split(" ", 8)
            パス = 残り if 種類 == "1" else 残り.partition(" ")[2]
            旧パス = パス if 種類 == "1" else next(レコード)
            if XY[0] != ".":
                ステージ済み.append(Git変更(
                    XY[0], 版(旧パス if XY[0] in "RC" else パス, HEAD, HEAD_ID), 版(パス, index, index_ID),
                ))
            if XY[1] != ".":
                未ステージ.append(Git変更(
                    XY[1], 版(旧パス if XY[1] in "RC" else パス, index, index_ID), 版(パス, worktree),
                ))
    先行, 遅延 = map(int, ヘッダー.get("branch.ab", "+0 -0").split())
    ブランチ = ヘッダー["branch.head"]
    HEAD = ヘッダー["branch.oid"]
    return (
        "" if ブランチ == "(detached)" else ブランチ, "" if HEAD == "(initial)" else HEAD,
        ヘッダー.get("branch.upstream", ""), 先行, -遅延, tuple(未ステージ), tuple(ステージ済み), tuple(競合),
    )


class Gitリポジトリ:
    def __init__(自身, フォルダ):
        自身.実行ファイル = Gitの場所()
        ルート = Gitを実行(自身.実行ファイル, Path(フォルダ), "rev-parse", "--show-toplevel")
        自身.パス = Path(ルート.decode("utf-8").rstrip("\r\n"))

    @classmethod
    def クローン(cls, 接続先, 保存先):
        Gitを実行(Gitの場所(), 保存先.parent, "clone", "--", 接続先, str(保存先), ネットワーク=True)
        return cls(保存先)

    def 実行(自身, *引数, **設定):
        return Gitを実行(自身.実行ファイル, 自身.パス, *引数, 親探索=False, **設定)

    def 状態(自身):
        状態 = 作業状態を読む(自身.実行("--no-optional-locks", "status", "--porcelain=v2", "--branch",
                                          "--untracked-files=all", "--ignore-submodules=none", "-z"))
        ブランチ一覧 = 自身.実行("for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads/")
        リモート一覧 = 自身.実行("remote")
        return Git状態(*状態, tuple(ブランチ一覧.decode().splitlines()), tuple(リモート一覧.decode().splitlines()))

    def 履歴(自身, HEAD):
        if not HEAD:
            return ()
        データ = 自身.実行("log", "-150", "-z", "--encoding=UTF-8", "--format=%H%x00%P%x00%an%x00%ai%x00%s", HEAD)
        項目 = データ.decode("utf-8", errors="replace").removesuffix("\0").split("\0")
        return tuple(コミット情報(ID, 親.partition(" ")[0], *詳細) for ID, 親, *詳細 in batched(項目, 5, strict=True))

    def コミットの変更(自身, コミット):
        版指定 = (コミット.親, コミット.ID) if コミット.親 else (コミット.ID,)
        データ = 自身.実行("diff-tree", "--root", "--no-commit-id", "-r", "--raw", "--no-abbrev", "-M", "-z",
                         *版指定, "--")
        項目 = iter(データ.decode("utf-8", errors="surrogateescape").split("\0"))
        変更 = []
        for ヘッダー in 項目:
            if not ヘッダー:
                break
            左, 右, 左ID, 右ID, 種別 = ヘッダー[1:].split()
            元 = next(項目)
            先 = next(項目) if 種別[0] in "RC" else 元
            変更.append(Git変更(種別[0], 版(元, 左, 左ID), 版(先, 右, 右ID)))
        return tuple(変更)

    def ステージ(自身, パス一覧):
        自身.実行("add", "-A", "--", *パス一覧)

    def ステージを解除(自身, パス一覧, HEAD):
        if HEAD:
            自身.実行("restore", "--staged", "--source=HEAD", "--", *パス一覧)
        else:
            自身.実行("update-index", "--force-remove", "-z", "--stdin",
                     入力=b"".join(os.fsencode(パス) + b"\0" for パス in パス一覧))

    def コミット(自身, 表示状態, メッセージ):
        現在 = 自身.状態()
        if (現在.HEAD, 現在.ブランチ, 現在.ステージ済み) != (表示状態.HEAD, 表示状態.ブランチ, 表示状態.ステージ済み):
            raise Gitエラー("別の操作でステージまたはブランチが変わりました。変更一覧を確認してください。")
        if 現在.競合 or not 現在.ステージ済み:
            raise Gitエラー("競合を解消し、コミットするファイルをステージしてください。")
        自身.実行("-c", "i18n.commitEncoding=UTF-8", "commit", "-F", "-", 入力=メッセージ.encode("utf-8"))

    def ブランチに切替(自身, ブランチ):
        自身.実行("switch", "--", ブランチ)

    def ブランチを作成(自身, ブランチ):
        if not ブランチ or ブランチ.startswith("-"):
            raise Gitエラー("有効なブランチ名を入力してください。")
        自身.実行("check-ref-format", f"refs/heads/{ブランチ}")
        自身.実行("switch", "-c", ブランチ)

    def Fetch(自身, リモート):
        自身.実行("fetch", "--", リモート, ネットワーク=True)

    def Pull(自身, 表示状態):
        自身.同期先を確認(表示状態)
        自身.実行("pull", "--ff-only", "--no-rebase", ネットワーク=True)

    def Push(自身, 表示状態, リモート):
        自身.同期先を確認(表示状態)
        ブランチ = 表示状態.ブランチ
        追跡先 = 自身.実行("for-each-ref", "--format=%(upstream:remotename)%00%(upstream:remoteref)",
                           f"refs/heads/{ブランチ}").decode().splitlines()
        対応 = 追跡先[0].split("\0") if 追跡先 else ("", "")
        送信先, 参照 = 対応 if 表示状態.追跡先 else (リモート, f"refs/heads/{ブランチ}")
        if not 送信先 or not 参照.startswith("refs/heads/"):
            raise Gitエラー("Push先のリモートブランチを確認できません。")
        自身.実行("push", "--set-upstream", "--no-follow-tags", "--", 送信先,
                 f"refs/heads/{ブランチ}:{参照}", ネットワーク=True)

    def 同期先を確認(自身, 表示状態):
        現在 = 自身.状態()
        if (現在.HEAD, 現在.ブランチ, 現在.追跡先) != (表示状態.HEAD, 表示状態.ブランチ, 表示状態.追跡先):
            raise Gitエラー("別の操作でブランチまたは追跡先が変わりました。同期先を確認してください。")

    def ファイルを保存(自身, 版, 保存先, 上限):
        if 版.モード == "160000":
            保存先.write_text(f"サブモジュール {版.オブジェクト or '作業ツリーに変更あり'}\n", encoding="utf-8")
            return
        if 版.オブジェクト:
            サイズ = int(自身.実行("cat-file", "-s", 版.オブジェクト))
            if サイズ > 上限:
                raise Gitエラー("表示上限を超えるファイルです。")
            保存先.write_bytes(自身.実行("cat-file", "blob", 版.オブジェクト))
            return
        対象 = 自身.パス / 版.パス
        if not 対象.parent.resolve().is_relative_to(自身.パス.resolve()):
            raise Gitエラー("リポジトリの外を参照するファイルです。")
        if 対象.is_symlink():
            保存先.write_bytes(os.fsencode(os.readlink(対象)))
            return
        if not 対象.is_file() or not 対象.resolve().is_relative_to(自身.パス.resolve()):
            raise Gitエラー("ファイルの現在の状態を確認できません。変更一覧を更新してください。")
        with 対象.open("rb") as ファイル:
            if os.fstat(ファイル.fileno()).st_size > 上限:
                raise Gitエラー("表示上限を超えるファイルです。")
            データ = ファイル.read(上限 + 1)
        if len(データ) > 上限:
            raise Gitエラー("表示上限を超えるファイルです。")
        保存先.write_bytes(データ)
