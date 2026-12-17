"""Git for Windowsを使い、作業ツリー、インデックス、履歴を扱う。"""

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, replace
from functools import partial
from itertools import batched
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from threading import Lock
from urllib.parse import urlsplit
from urllib.request import url2pathname

from .candidate_config import Git実行ファイルを読む, 候補設定エラー
from .git_identity import Git作成者の環境


class Gitエラー(RuntimeError):
    pass


class Git所有者エラー(Gitエラー):
    def __init__(self, 診断, リポジトリ):
        super().__init__(診断)
        self.リポジトリ = Path(リポジトリ)


所有者設定のロック = Lock()


def Git設定フォルダ():
    return Path(gettempdir()) / "VBA2SRC"


def Gitを実行(実行ファイル, フォルダ, *引数, 入力=None, ネットワーク=False, 許容=(0,), 親探索=True, 作成者=False,
           リテラルパス=False, エディターなし=False, 一時インデックス=None, 英語診断=False, グローバル設定=None):
    環境 = os.environ.copy()
    for 名前 in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX",
               "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH",
               "GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS",
               "GIT_CONFIG"):
        環境.pop(名前, None)
    if グローバル設定 is not None:
        環境["GIT_CONFIG_GLOBAL"] = str(グローバル設定)
    if not 親探索:
        環境["GIT_CEILING_DIRECTORIES"] = str(フォルダ.parent)
    if 一時インデックス is not None:
        環境["GIT_INDEX_FILE"] = str(一時インデックス)
    環境["GIT_TERMINAL_PROMPT"] = "0"
    if 英語診断:
        環境["LC_ALL"] = 環境["LANGUAGE"] = "C"
    if エディターなし:
        環境["GIT_EDITOR"] = ":"
    if 作成者:
        try:
            環境.update(Git作成者の環境())
        except (OSError, ValueError) as 例外:
            raise Gitエラー(str(例外)) from 例外
        引数 = ("-c", "i18n.commitEncoding=UTF-8", *引数)
    # ユーザーのGit設定を読み込み、アプリのsafe.directory登録を保護された設定として追加する。
    登録先 = Git設定フォルダ() / "gitconfig"
    コマンド = [実行ファイル, "--no-pager", "-C", str(フォルダ), "-c", f"include.path={登録先.as_posix()}"]
    if リテラルパス:
        # stashは内部でパス指定 :/ を使う。ファイル名を渡す操作にだけリテラル指定を使う。
        コマンド.append("--literal-pathspecs")
    try:
        結果 = subprocess.run(
            [*コマンド, *引数], input=入力 if 入力 is not None else b"", capture_output=True, env=環境,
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
        if 一致 := re.search(r"^fatal: detected dubious ownership in repository at '([^\r\n]+)'\r?$", 診断, re.MULTILINE):
            raise Git所有者エラー(診断, 一致[1])
        raise Gitエラー(診断 or f"Gitが終了コード {結果.returncode} を返しました。")
    return 結果.stdout


def Gitの場所():
    try:
        指定 = Git実行ファイルを読む()
    except 候補設定エラー as 例外:
        raise Gitエラー(str(例外)) from 例外
    if 指定 is not None:
        if 指定.is_file():
            return str(指定)
        raise Gitエラー(f"設定されたGit実行ファイルが見つかりません。{指定}")
    名前 = "git.exe" if os.name == "nt" else "git"
    for 項目 in os.get_exec_path():
        フォルダ = Path(項目.strip('"'))
        # 作業フォルダに置かれた同名ファイルを実行しない。
        if フォルダ.is_absolute() and (実行ファイル := shutil.which(str(フォルダ / 名前))):
            return 実行ファイル
    raise Gitエラー("Gitが見つかりません。Git for WindowsをインストールしてPATHに設定してください。")


def 作業場所を読む(実行ファイル, フォルダ, *, 親探索=True):
    データ = Gitを実行(実行ファイル, フォルダ, "rev-parse", "--show-toplevel", 親探索=親探索, 英語診断=True)
    return Path(os.fsdecode(データ.rstrip(b"\r\n")))


def 所有者エラーを解消(実行ファイル, 選択先, *, 親探索=True):
    with 所有者設定のロック:
        try:
            return 作業場所を読む(実行ファイル, 選択先, 親探索=親探索), False
        except Git所有者エラー as エラー:
            # リモートやフックが出した案内は使わず、ローカルの作業ツリーだけを対象にする。
            if not エラー.リポジトリ.is_absolute():
                raise
            ルート = エラー.リポジトリ.resolve()
            選択先 = 選択先.resolve()
            対象候補 = (選択先, *選択先.parents) if 親探索 else (選択先,)
            作業ツリー = next((候補 for 候補 in 対象候補 if (候補 / ".git").exists()), None)
            if ルート != 作業ツリー or ルート.name == "*":
                raise
            登録先 = Git設定フォルダ() / "gitconfig"
            try:
                登録先.parent.mkdir(parents=True, exist_ok=True)
                Gitを実行(実行ファイル, ルート, "config", "--file", str(登録先),
                       "--add", "safe.directory", ルート.as_posix())
            except (OSError, Gitエラー) as 登録エラー:
                raise Gitエラー(f"safe.directory に作業場所を登録できませんでした。\n{登録エラー}") from 登録エラー
        return 作業場所を読む(実行ファイル, 選択先, 親探索=親探索), True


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
    def パス(self):
        return (self.後 or self.前).パス

    @property
    def 操作パス(self):
        if self.種別 == "R":
            return (self.前.パス, self.後.パス)
        return (self.パス,)


@dataclass(frozen=True)
class コミット情報:
    ID: str
    親: str
    作成者: str
    日時: str
    件名: str
    対象パス: str = ""


@dataclass(frozen=True)
class ブランチ参照:
    参照: str
    ID: str
    チェックアウト中: bool = False

    @property
    def 表示名(self):
        種類 = "リモート追跡" if self.参照.startswith("refs/remotes/") else "ローカル"
        return f"{self.参照.split('/', 2)[2]}（{種類}）"


@dataclass(frozen=True)
class ブランチ差分:
    現在のみ: int
    比較先のみ: int
    変更: tuple[Git変更, ...]


@dataclass(frozen=True)
class 競合情報:
    パス: str
    現在: Git版 | None
    相手: Git版 | None


@dataclass(frozen=True)
class 退避情報:
    参照: str
    ID: str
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
    競合: tuple[競合情報, ...]
    ブランチ一覧: tuple[str, ...]
    リモート一覧: tuple[str, ...]
    参照一覧: tuple[ブランチ参照, ...]
    マージ中: tuple[str, ...]
    退避一覧: tuple[退避情報, ...]
    継続操作: str = ""
    追跡リモート: str = ""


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
            _, _, _, _, 現在, 相手, _, _, 現在ID, 相手ID, パス = 行.split(" ", 10)
            競合.append(競合情報(パス, 版(パス, 現在, 現在ID), 版(パス, 相手, 相手ID)))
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
    先行, 遅延 = (0 if 値 in ("+?", "-?") else int(値) for 値 in ヘッダー.get("branch.ab", "+0 -0").split())
    ブランチ = ヘッダー["branch.head"]
    HEAD = ヘッダー["branch.oid"]
    return (
        "" if ブランチ == "(detached)" else ブランチ, "" if HEAD == "(initial)" else HEAD,
        ヘッダー.get("branch.upstream", ""), 先行, -遅延, tuple(未ステージ), tuple(ステージ済み), tuple(競合),
    )


def 共有パスを読む(フォルダ, URL):
    if URL.lower().startswith("file://"):
        構成 = urlsplit(URL)
        if 構成.netloc not in ("", "localhost"):
            URL = url2pathname(f"//{構成.netloc}{構成.path}")
        else:
            URL = url2pathname(構成.path)
    パス = Path(URL)
    if not パス.is_absolute() and ":" in URL:
        return None
    try:
        実体 = (フォルダ / パス).resolve(strict=True)
    except OSError:
        return None
    # safe.directory では末尾の /* が配下全体を信頼する指定になる。
    return 実体 if 実体.is_dir() and 実体.name != "*" else None


def 共有先と通信(実行, フォルダ, 引数, URLを読む, 信頼する共有先, **設定):
    def 通信():
        if not 信頼する共有先:
            return 実行(*引数, ネットワーク=True, 英語診断=True, **設定)
        # ローカルの通信相手は -c を引き継がない。ユーザー設定を含む一時ファイルを渡す。
        ユーザー設定 = 実行("var", "GIT_CONFIG_GLOBAL").decode().splitlines()
        設定行 = ["[include]"]
        設定行.extend(f"\tpath = {json.dumps((フォルダ / パス).as_posix(), ensure_ascii=False)}"
                   for パス in map(Path, ユーザー設定))
        設定行.append("[safe]")
        設定行.extend(f"\tdirectory = {json.dumps(パス.as_posix(), ensure_ascii=False)}" for パス in sorted(信頼する共有先))
        with TemporaryDirectory(prefix="vba2src-git-") as 一時:
            パス = Path(一時, "gitconfig")
            パス.write_text("\n".join(設定行) + "\n", encoding="utf-8")
            return 実行(*引数, ネットワーク=True, 英語診断=True, グローバル設定=パス, **設定)

    try:
        return 通信()
    except Git所有者エラー as エラー:
        try:
            URL一覧 = URLを読む()
            共有先 = 共有パスを読む(フォルダ, URL一覧[0]) if len(URL一覧) == 1 else None
            報告パス = エラー.リポジトリ
            if 共有先 is None or not 報告パス.is_absolute() or 報告パス.resolve(strict=True) != 共有先:
                raise エラー
        except (Gitエラー, OSError, ValueError):
            raise エラー from None
        if 共有先 in 信頼する共有先:
            raise
        信頼する共有先.add(共有先)
        return 通信()


class Gitリポジトリ:
    def __init__(self, フォルダ):
        self.実行ファイル = Gitの場所()
        self.信頼する共有先 = set()
        フォルダ = Path(フォルダ)
        try:
            self.パス = 作業場所を読む(self.実行ファイル, フォルダ)
        except Git所有者エラー:
            self.パス, _ = 所有者エラーを解消(self.実行ファイル, フォルダ)

    @classmethod
    def クローン(cls, 接続先, 保存先):
        実行 = partial(Gitを実行, Gitの場所(), 保存先.parent)
        # Git for Windows が所有者確認で照合するパスの区切りを safe.directory とそろえる。
        if os.name == "nt" and Path(接続先).is_absolute():
            接続先 = Path(接続先).as_posix()

        def URLを読む():
            return 実行("ls-remote", "--get-url", "--", 接続先).decode().splitlines()

        信頼する共有先 = set()
        共有先と通信(実行, 保存先.parent, ("clone", "--", 接続先, str(保存先)), URLを読む, 信頼する共有先)
        リポジトリ = cls(保存先)
        リポジトリ.信頼する共有先 = 信頼する共有先
        return リポジトリ

    def 実行(self, *引数, **設定):
        try:
            return Gitを実行(self.実行ファイル, self.パス, *引数, 親探索=False, **設定)
        except Git所有者エラー:
            _, 登録した = 所有者エラーを解消(self.実行ファイル, self.パス, 親探索=False)
            if not 登録した:
                raise
            return Gitを実行(self.実行ファイル, self.パス, *引数, 親探索=False, **設定)

    def 変更状態(self, *, 同期=False, 追跡を数える=False):
        オプション = ("--untracked-files=no", "--ignore-submodules=dirty", "--no-renames") if 同期 else (
            "--untracked-files=all", "--ignore-submodules=none",
        )
        if not 追跡を数える:
            オプション += ("--no-ahead-behind",)
        状態 = 作業状態を読む(self.実行("--no-optional-locks", "status", "--porcelain=v2", "--branch", *オプション, "-z"))
        マージ中, 継続操作 = self.進行中の操作を読む()
        return Git状態(*状態, (), (), (), マージ中, (), 継続操作)

    def 状態(self, *, リモート一覧=None, 退避を含む=True):
        状態 = self.変更状態(追跡を数える=True)
        形式 = "%(refname)%00%(objectname)%00%(symref)%00%(upstream:remotename)%00%(if)%(worktreepath)%(then)1%(end)"
        参照 = self.実行("for-each-ref", f"--format={形式}",
                      "refs/heads/", "refs/remotes/")
        参照行 = [行.split("\0") for 行 in 参照.decode().splitlines()]
        参照一覧 = tuple(ブランチ参照(名前, ID, bool(使用中)) for 名前, ID, 別名, _, 使用中 in 参照行 if not 別名)
        追跡リモート = next((遠隔 for 名前, _, _, 遠隔, _ in 参照行 if 名前 == f"refs/heads/{状態.ブランチ}"), "")
        ブランチ一覧 = tuple(枝.参照.removeprefix("refs/heads/") for 枝 in 参照一覧 if 枝.参照.startswith("refs/heads/"))
        return replace(
            状態, ブランチ一覧=ブランチ一覧, 参照一覧=参照一覧, 追跡リモート=追跡リモート,
            リモート一覧=self.リモートを読む() if リモート一覧 is None else リモート一覧,
            退避一覧=self.退避一覧を読む() if 退避を含む else (),
        )

    def リモートを読む(self):
        return tuple(self.実行("remote").decode().splitlines())

    def 取得候補を読む(self):
        リモート一覧 = self.リモートを読む()
        if len(リモート一覧) < 2:
            return リモート一覧, ""
        行 = self.実行("for-each-ref", "--format=%(HEAD)%(upstream:remotename)", "refs/heads/").decode().splitlines()
        return リモート一覧, next((値[1:] for 値 in 行 if 値.startswith("*")), "")

    def 進行中の操作を読む(self):
        名前 = ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD")
        データ = self.実行("rev-parse", "--path-format=absolute", *(項目 for 値 in 名前 for 項目 in ("--git-path", 値)))
        マージ, リベース, 適用, 取込, 取消 = map(Path, データ.decode().splitlines())
        try:
            マージ先 = tuple(マージ.read_text(encoding="ascii").split())
        except FileNotFoundError:
            マージ先 = ()
        if リベース.is_dir() or (適用 / "rebasing").is_file():
            操作 = "rebase"
        elif 適用.is_dir():
            操作 = "am"
        elif 取込.is_file():
            操作 = "cherry-pick"
        elif 取消.is_file():
            操作 = "revert"
        else:
            操作 = ""
        return マージ先, 操作

    def 退避一覧を読む(self):
        データ = self.実行("stash", "list", "-z", "--format=%gd%x00%H%x00%ci%x00%gs")
        if not データ:
            return ()
        項目 = データ.decode("utf-8", errors="replace").removesuffix("\0").split("\0")
        return tuple(退避情報(*行) for 行 in batched(項目, 4, strict=True))

    def 履歴(self, HEAD):
        if not HEAD:
            return ()
        データ = self.実行("log", "-150", "-z", "--encoding=UTF-8", "--format=%H%x00%P%x00%an%x00%ai%x00%s", HEAD)
        項目 = データ.decode("utf-8", errors="replace").removesuffix("\0").split("\0")
        return tuple(コミット情報(ID, 親.partition(" ")[0], *詳細) for ID, 親, *詳細 in batched(項目, 5, strict=True))

    def コミットの変更(self, コミット):
        版指定 = (コミット.親, コミット.ID) if コミット.親 else (コミット.ID,)
        return self.版の変更(*版指定)

    def 版の変更(self, *版指定):
        データ = self.実行("diff-tree", "--root", "--no-commit-id", "-r", "--raw", "--no-abbrev", "-M", "-z",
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

    def ステージ(self, パス一覧):
        self.実行("add", "-A", "--", *パス一覧, リテラルパス=True)

    def ステージを解除(self, パス一覧, HEAD):
        if HEAD:
            self.実行("restore", "--staged", "--source=HEAD", "--", *パス一覧, リテラルパス=True)
        else:
            self.実行("update-index", "--force-remove", "-z", "--stdin",
                     入力=b"".join(os.fsencode(パス) + b"\0" for パス in パス一覧))

    def コミット(self, 表示状態, メッセージ):
        現在 = self.変更状態()
        self.作業位置を確認(現在, 表示状態)
        if 現在.ステージ済み != 表示状態.ステージ済み:
            raise Gitエラー("別の操作でステージが変わりました。変更一覧を確認してください。")
        if 現在.継続操作 or 現在.競合 or (not 現在.マージ中 and not 現在.ステージ済み):
            raise Gitエラー("競合を解消し、コミットするファイルをステージしてください。")
        if not メッセージ and 現在.マージ中:
            self.実行("commit", "--no-edit", 作成者=True)
        else:
            self.実行("commit", "-F", "-", 入力=メッセージ.encode("utf-8"), 作成者=True)

    def 選択をコミット(self, 表示状態, メッセージ, 全体パス, 選択パス):
        インデックス = Path(os.fsdecode(self.実行("rev-parse", "--path-format=absolute", "--git-path", "index").rstrip(b"\r\n")))
        ロック = インデックス.with_name(インデックス.name + ".lock")
        try:
            ロックファイル = ロック.open("xb")
        except FileExistsError as 例外:
            raise Gitエラー("別の操作がGitのインデックスを使用しています。") from 例外
        ロックを保持 = True
        try:
            ロックファイル.close()
            現在 = self.変更状態()
            self.作業位置を確認(現在, 表示状態)
            if (現在.ステージ済み != 表示状態.ステージ済み or 現在.未ステージ != 表示状態.未ステージ
                    or 現在.競合 or 現在.継続操作):
                raise Gitエラー("変更一覧が変わりました。コミットするファイルを確認してください。")
            if 現在.マージ中 and any(not set(変更.操作パス) <= 選択パス.keys() for 変更 in 現在.ステージ済み):
                raise Gitエラー("マージを確定するには、ステージ済みの全ファイルを選択してください。")
            if not 選択パス and not 現在.マージ中:
                raise Gitエラー("コミット対象を選択してください。")
            with TemporaryDirectory(prefix="vba2src-index-", dir=インデックス.parent) as 一時:
                コミット用, 元 = Path(一時, "commit-index"), Path(一時, "original-index")
                if インデックス.exists():
                    shutil.copyfile(インデックス, コミット用)
                    shutil.copyfile(インデックス, 元)
                if 除外 := set(全体パス) - set(選択パス):
                    if 現在.HEAD:
                        self.インデックスを合わせる(コミット用, 現在.HEAD, 除外)
                    else:
                        self.実行("update-index", "--force-remove", "-z", "--stdin",
                                 入力=self.パスを連結(除外), 一時インデックス=コミット用)
                if 更新 := tuple(パス for パス, 全体 in 選択パス.items() if 全体):
                    self.実行("add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul",
                             入力=self.パスを連結(更新), リテラルパス=True, 一時インデックス=コミット用)
                # 確定前に次のインデックスを準備し、除外したファイルのステージを維持する。
                if 選択パス:
                    ツリー = self.実行("write-tree", 一時インデックス=コミット用).decode("ascii").strip()
                    self.インデックスを合わせる(元, ツリー, 選択パス)
                shutil.copyfile(元, ロック)
                引数 = ("--no-edit",) if not メッセージ and 現在.マージ中 else ("-F", "-")
                self.実行("commit", *引数, 入力=メッセージ.encode("utf-8"), 作成者=True, 一時インデックス=コミット用)
                ロック.replace(インデックス)
                ロックを保持 = False
        finally:
            if ロックを保持:
                ロック.unlink(missing_ok=True)

    @staticmethod
    def パスを連結(パス一覧):
        return b"".join(os.fsencode(パス) + b"\0" for パス in パス一覧)

    def インデックスを合わせる(self, インデックス, 版, パス一覧):
        self.実行("reset", "-q", 版, "--pathspec-from-file=-", "--pathspec-file-nul",
                 入力=self.パスを連結(パス一覧), リテラルパス=True, 一時インデックス=インデックス)

    def 無視ルールを追加(self, 表示状態, パス, フォルダ=False):
        現在 = self.状態()
        self.作業位置を確認(現在, 表示状態)
        if not any(項目.種別 == "?" and (
            項目.パス.startswith(パス + "/") if フォルダ else 項目.パス == パス
        ) for 項目 in 現在.未ステージ):
            raise Gitエラー("対象の未追跡ファイルが見つかりません。")
        if any(文字 in パス for 文字 in ("\r", "\n", "\0")):
            raise Gitエラー("改行を含むパスは無視ルールに追加できません。")
        設定 = self.パス / ".gitignore"
        if 設定.is_symlink() or (設定.exists() and not 設定.is_file()):
            raise Gitエラー("通常の .gitignore ファイルを使用してください。")
        ルール = os.fsencode("/" + re.sub(r"([\\*?\[\] ])", r"\\\1", パス) + ("/" if フォルダ else ""))
        with 設定.open("ab+") as ファイル:
            ファイル.seek(0)
            内容 = ファイル.read()
            if ルール not in 内容.splitlines():
                ファイル.write((b"\n" if 内容 and not 内容.endswith(b"\n") else b"") + ルール + b"\n")

    @staticmethod
    def 作業位置を確認(現在, 表示状態):
        if (現在.HEAD, 現在.ブランチ, 現在.マージ中, 現在.継続操作) != (
            表示状態.HEAD, 表示状態.ブランチ, 表示状態.マージ中, 表示状態.継続操作
        ):
            raise Gitエラー("別の操作でブランチまたはマージの状態が変わりました。画面を更新してください。")

    def ブランチを比較(self, 表示状態, 比較先):
        現在 = self.状態()
        self.作業位置を確認(現在, 表示状態)
        if not 現在.HEAD or 比較先 not in 現在.参照一覧:
            raise Gitエラー("比較先または現在のブランチを確認できません。画面を更新してください。")
        現在のみ, 比較先のみ = map(int, self.実行("rev-list", "--left-right", "--count", f"{現在.HEAD}...{比較先.ID}").split())
        return ブランチ差分(現在のみ, 比較先のみ, self.版の変更(現在.HEAD, 比較先.ID))

    def マージ(self, 表示状態, 比較先):
        現在 = self.状態()
        self.作業位置を確認(現在, 表示状態)
        if not 現在.ブランチ or not 現在.HEAD or 現在.マージ中 or 現在.継続操作 or 現在.競合:
            raise Gitエラー("現在のブランチでマージを開始できません。")
        if 比較先 not in 現在.参照一覧:
            raise Gitエラー("比較先が更新されました。比較し直してください。")
        if 現在.ステージ済み or any(変更.種別 != "?" for 変更 in 現在.未ステージ):
            raise Gitエラー("マージの前に変更をコミットするか退避してください。")
        件名 = f"Merge {比較先.参照.split('/', 2)[2]} into {現在.ブランチ}"
        self.実行("merge", "--ff", "--no-edit", "--no-autostash", "--no-overwrite-ignore",
                 "-m", 件名, 比較先.ID, 作成者=True)

    def マージを中止(self, 表示状態):
        現在 = self.状態()
        self.作業位置を確認(現在, 表示状態)
        if not 現在.マージ中:
            raise Gitエラー("進行中のマージはありません。")
        self.実行("merge", "--abort")

    def 競合の版を採用(self, 表示状態, 競合, 相手を採用):
        現在 = self.状態()
        self.作業位置を確認(現在, 表示状態)
        if not (現在.マージ中 or 現在.継続操作) or 競合 not in 現在.競合:
            raise Gitエラー("競合の状態が変わりました。画面を更新してください。")
        版 = 競合.相手 if 相手を採用 else 競合.現在
        if 版 is None:
            self.実行("rm", "-f", "--", 競合.パス, リテラルパス=True)
        else:
            self.実行("checkout", "--theirs" if 相手を採用 else "--ours", "--", 競合.パス, リテラルパス=True)
            self.ステージ((競合.パス,))

    def 変更を退避(self, 表示状態, 件名, 未追跡を含む):
        現在 = self.状態()
        self.作業位置を確認(現在, 表示状態)
        if not 現在.HEAD or 現在.マージ中 or 現在.継続操作 or 現在.競合:
            raise Gitエラー("初回コミットまたは進行中の競合解消を完了してください。")
        if not 現在.ステージ済み and not any(未追跡を含む or 変更.種別 != "?" for 変更 in 現在.未ステージ):
            raise Gitエラー("退避する変更がありません。未追跡ファイルを退避する場合は設定を確認してください。")
        オプション = ("--include-untracked",) if 未追跡を含む else ()
        self.実行("stash", "push", *オプション, "-m", 件名, 作成者=True)

    def 退避を復元(self, 表示状態, 退避, ステージも復元):
        現在 = self.状態()
        self.作業位置を確認(現在, 表示状態)
        if (not 現在.HEAD or 現在.マージ中 or 現在.継続操作 or 現在.競合 or 現在.ステージ済み
                or any(変更.種別 != "?" for 変更 in 現在.未ステージ)):
            raise Gitエラー("復元の前に、進行中の操作を完了し、追跡済みファイルの変更をコミットするか退避してください。")
        if not any(項目.ID == 退避.ID for 項目 in 現在.退避一覧):
            raise Gitエラー("選択した退避が見つかりません。")
        未追跡の版 = self.実行("rev-parse", "--verify", "--quiet", f"{退避.ID}^3", 許容=(0, 1)).decode().strip()
        if 未追跡の版:
            復元先一覧 = self.実行("ls-tree", "-r", "--name-only", "-z", 未追跡の版)
            for 名前 in 復元先一覧.decode("utf-8", errors="surrogateescape").removesuffix("\0").split("\0"):
                if not 名前:
                    continue
                復元先 = self.パス / 名前
                if not 復元先.parent.resolve().is_relative_to(self.パス.resolve()):
                    raise Gitエラー(f"未追跡ファイルの復元先が作業フォルダの外を参照しています。{名前}")
                if 復元先.exists() or 復元先.is_symlink() or any(
                    (self.パス / 親).exists() and not (self.パス / 親).is_dir() for 親 in Path(名前).parents
                ):
                    raise Gitエラー(f"退避した未追跡ファイルの復元先に既存のファイルがあります。{名前}")
        self.実行("stash", "apply", "--index" if ステージも復元 else "--no-index", 退避.ID)

    def 退避を削除(self, 退避):
        if 退避 not in self.退避一覧を読む():
            raise Gitエラー("退避の順序が変わりました。選択し直してください。")
        self.実行("stash", "drop", 退避.参照)

    def ブランチに切替(self, ブランチ):
        self.実行("switch", "--", ブランチ)

    def ブランチを作成(self, ブランチ):
        if not ブランチ or ブランチ.startswith("-"):
            raise Gitエラー("有効なブランチ名を入力してください。")
        self.実行("check-ref-format", f"refs/heads/{ブランチ}")
        self.実行("switch", "-c", ブランチ)

    def Fetch(self, リモート):
        self.通信する("fetch", "--", リモート, リモート=リモート)

    def Pull(self, 表示状態):
        self.同期先を確認(表示状態)
        self.通信する("pull", "--ff-only", "--no-rebase", "--no-autostash", リモート=表示状態.追跡リモート)

    def Push(self, 表示状態, リモート):
        self.同期先を確認(表示状態)
        ブランチ = 表示状態.ブランチ
        送信先, 参照 = リモート, f"refs/heads/{ブランチ}"
        if 表示状態.追跡リモート not in ("", ".") and 表示状態.追跡先:
            追跡先 = self.実行("for-each-ref", "--format=%(upstream:remotename)%00%(upstream:remoteref)",
                               参照).decode().splitlines()
            送信先, 参照 = 追跡先[0].split("\0") if 追跡先 else ("", "")
        if not 送信先 or not 参照.startswith("refs/heads/"):
            raise Gitエラー("Push先のリモートブランチを確認できません。")
        引数 = ("push", "--set-upstream", "--no-follow-tags", "--", 送信先, f"refs/heads/{ブランチ}:{参照}")
        self.通信する(*引数, リモート=送信先)

    def 通信する(self, *引数, リモート=None, URL=None, **設定):
        def URLを読む():
            if URL is not None:
                return self.実行("ls-remote", "--get-url", "--", URL).decode().splitlines()
            オプション = ("--push",) if 引数[0] == "push" else ()
            return self.実行("remote", "get-url", *オプション, "--all", "--", リモート).decode().splitlines()

        return 共有先と通信(self.実行, self.パス, 引数, URLを読む, self.信頼する共有先, **設定)

    def 同期先を確認(self, 表示状態):
        現在 = self.変更状態(同期=True)
        self.作業位置を確認(現在, 表示状態)
        if 現在.マージ中 or 現在.継続操作 or 現在.競合 or 現在.追跡先 != 表示状態.追跡先:
            raise Gitエラー("別の操作でブランチまたは追跡先が変わりました。同期先を確認してください。")

    def ファイルを保存(self, 版, 保存先, 上限):
        if 版.モード == "160000":
            保存先.write_text(f"サブモジュール {版.オブジェクト or '作業ツリーに変更あり'}\n", encoding="utf-8")
            return
        if 版.オブジェクト:
            サイズ = int(self.実行("cat-file", "-s", 版.オブジェクト))
            if サイズ > 上限:
                raise Gitエラー("表示上限を超えるファイルです。")
            保存先.write_bytes(self.実行("cat-file", "blob", 版.オブジェクト))
            return
        対象 = self.パス / 版.パス
        if not 対象.parent.resolve().is_relative_to(self.パス.resolve()):
            raise Gitエラー("リポジトリの外を参照するファイルです。")
        if 対象.is_symlink():
            保存先.write_bytes(os.fsencode(os.readlink(対象)))
            return
        if not 対象.is_file() or not 対象.resolve().is_relative_to(self.パス.resolve()):
            raise Gitエラー("ファイルの現在の状態を確認できません。変更一覧を更新してください。")
        with 対象.open("rb") as ファイル:
            if os.fstat(ファイル.fileno()).st_size > 上限:
                raise Gitエラー("表示上限を超えるファイルです。")
            データ = ファイル.read(上限 + 1)
        if len(データ) > 上限:
            raise Gitエラー("表示上限を超えるファイルです。")
        保存先.write_bytes(データ)
