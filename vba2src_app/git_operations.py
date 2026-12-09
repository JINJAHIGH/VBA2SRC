"""履歴、参照、作業ツリーに対するGit操作。"""

from dataclasses import dataclass
from pathlib import PurePosixPath

from .git_repository import Gitエラー, コミット情報

継続できる操作 = {"rebase": "Rebase", "revert": "Revert", "cherry-pick": "Cherry-pick"}


def コミットを解決(リポジトリ, 指定):
    if not 指定.strip():
        raise Gitエラー("コミットID、ブランチ名、またはタグ名を入力してください。")
    return リポジトリ.実行("rev-parse", "--verify", "--end-of-options", f"{指定.strip()}^{{commit}}").decode().strip()


def 親を読む(リポジトリ, ID):
    return tuple(リポジトリ.実行("rev-list", "--parents", "-1", ID).decode().split()[1:])


def コミット詳細を読む(リポジトリ, コミット):
    ID = コミットを解決(リポジトリ, コミット.ID)
    形式 = "%H%x00%P%x00%an%x00%ae%x00%aI%x00%cn%x00%ce%x00%cI%x00%s%x00%b"
    本文 = リポジトリ.実行("show", "--no-patch", "--no-show-signature", "--encoding=UTF-8",
                        "--format=" + 形式, ID, "--").decode("utf-8", errors="replace")
    値 = 本文.split("\0", 9)
    if len(値) != 10 or 値[0] != ID:
        raise Gitエラー("コミットの詳細を読み込めませんでした。")
    見出し = ("コミットID", "親コミット", "作成者", "作成者メール", "作成日時",
           "コミット実行者", "実行者メール", "コミット日時", "件名", "説明")
    値[-1] = 値[-1].rstrip("\n")
    return dict(zip(見出し, 値, strict=True)), リポジトリ.コミットの変更(コミット)


def コミットを比較(リポジトリ, 前, 後):
    左, 右 = (コミットを解決(リポジトリ, 指定) for 指定 in (前, 後))
    return 左, 右, リポジトリ.版の変更(左, 右)


def ファイル履歴(リポジトリ, 開始, パス):
    パス = PurePosixPath(パス.strip().replace("\\", "/"))
    if not パス.name or パス.is_absolute() or ".." in パス.parts or ":" in パス.parts[0]:
        raise Gitエラー("リポジトリ内のファイルの相対パスを入力してください。")
    ID = コミットを解決(リポジトリ, 開始)
    データ = リポジトリ.実行("log", "-150", "--follow", "--name-status", "-z", "--encoding=UTF-8", "--no-show-signature",
                        "--format=%x00%H%x00%P%x00%an%x00%ai%x00%s", ID, "--", パス.as_posix(), リテラルパス=True)
    if not データ:
        return ()
    項目 = iter(データ.decode("utf-8", errors="surrogateescape").split("\0"))
    一覧 = []
    for 区切り in 項目:
        if 区切り:
            raise Gitエラー("ファイル履歴の形式を読み込めませんでした。")
        コミット = next(項目, "")
        if not コミット:
            break
        親, 作成者, 日時, 件名 = (next(項目) for _ in range(4))
        状態 = next(項目).strip()
        名前 = next(項目)
        if 状態.startswith(("R", "C")):
            名前 = next(項目)
        一覧.append(コミット情報(コミット, 親.partition(" ")[0], 作成者, 日時, 件名, 名前))
    return tuple(一覧)


def 退避の変更(リポジトリ, 退避):
    if not any(項目.ID == 退避.ID for 項目 in リポジトリ.退避一覧を読む()):
        raise Gitエラー("選択した退避が見つかりません。")
    親 = 親を読む(リポジトリ, 退避.ID)
    変更 = リポジトリ.版の変更(親[0], 退避.ID)
    return 変更 + リポジトリ.版の変更(親[2]) if len(親) > 2 else 変更


def 作業を確認(リポジトリ, 表示状態, *, きれい=False, ブランチが必要=False):
    現在 = リポジトリ.状態()
    リポジトリ.作業位置を確認(現在, 表示状態)
    if 現在.継続操作 or 現在.マージ中 or 現在.競合:
        raise Gitエラー("進行中のGit操作を完了してください。")
    if ブランチが必要 and (not 現在.HEAD or not 現在.ブランチ):
        raise Gitエラー("コミットのあるローカルブランチに切り替えてください。")
    if きれい and (現在.ステージ済み or any(変更.種別 != "?" for 変更 in 現在.未ステージ)):
        raise Gitエラー("作業中の変更をコミットするか退避してください。")
    return 現在


def 選択コミットを適用(リポジトリ, 表示状態, 指定, 操作, 親番号=None):
    if 操作 not in ("revert", "cherry-pick"):
        raise ValueError("利用できないコミット操作です。")
    作業を確認(リポジトリ, 表示状態, きれい=True, ブランチが必要=True)
    ID = コミットを解決(リポジトリ, 指定)
    親 = 親を読む(リポジトリ, ID)
    親指定 = ()
    if len(親) > 1:
        if 親番号 not in range(1, len(親) + 1):
            raise Gitエラー("マージコミットの基準にする親を選択してください。")
        親指定 = ("-m", str(親番号))
    リポジトリ.実行(操作, "--no-edit", *親指定, ID, 作成者=True, エディターなし=True)


def 進行中の操作を処理(リポジトリ, 表示状態, 手順):
    現在 = リポジトリ.状態()
    リポジトリ.作業位置を確認(現在, 表示状態)
    if 現在.継続操作 not in 継続できる操作 or 手順 not in ("--continue", "--abort", "--skip"):
        raise Gitエラー("実行できる続きの操作がありません。")
    if 手順 == "--continue" and 現在.競合:
        raise Gitエラー("すべての競合を解消してステージしてください。")
    リポジトリ.実行(現在.継続操作, 手順, 作成者=手順 != "--abort", エディターなし=True)


def 直前のコミットを修正(リポジトリ, 表示状態, メッセージ):
    現在 = 作業を確認(リポジトリ, 表示状態, ブランチが必要=True)
    if 現在.ステージ済み != 表示状態.ステージ済み:
        raise Gitエラー("ステージの内容が変わりました。ファイル一覧を確認してください。")
    オプション = ("-F", "-") if メッセージ.strip() else ("--no-edit",)
    リポジトリ.実行("commit", "--amend", "--reset-author", *オプション, 入力=メッセージ.encode("utf-8"), 作成者=True)


def リベース(リポジトリ, 表示状態, 比較先):
    現在 = 作業を確認(リポジトリ, 表示状態, きれい=True, ブランチが必要=True)
    if 比較先 not in 現在.参照一覧:
        raise Gitエラー("取り込み先のブランチが更新されました。選択し直してください。")
    リポジトリ.実行("rebase", "--no-autostash", "--no-update-refs", "--no-autosquash", 比較先.ID,
                 作成者=True, エディターなし=True)


def コミットをまとめる(リポジトリ, 表示状態, 開始, メッセージ):
    現在 = 作業を確認(リポジトリ, 表示状態, きれい=True, ブランチが必要=True)
    開始ID = コミットを解決(リポジトリ, 開始)
    親 = 親を読む(リポジトリ, 開始ID)
    if not 親 or not メッセージ.strip():
        raise Gitエラー("初回コミット以降の開始位置と、新しいコミットの件名を指定してください。")
    基準 = 親[0]
    履歴 = [行.split() for 行 in リポジトリ.実行("rev-list", "--first-parent", "--parents", f"{基準}..{現在.HEAD}").decode().splitlines()]
    if (len(履歴) < 2 or 履歴[-1][0] != 開始ID or 履歴[-1][-1] != 基準
            or any(len(行) != 2 for 行 in 履歴)):
        raise Gitエラー("直近の連続する2件以上を選び、マージコミットを範囲から外してください。")
    リポジトリ.実行("reset", "--soft", 基準)
    try:
        リポジトリ.実行("commit", "--allow-empty", "-F", "-", 入力=メッセージ.encode("utf-8"), 作成者=True)
    except Gitエラー as 例外:
        失敗後 = リポジトリ.状態()
        if 失敗後.ブランチ == 現在.ブランチ and 失敗後.HEAD == 基準:
            try:
                リポジトリ.実行("reset", "--soft", 現在.HEAD)
            except Gitエラー as 復旧エラー:
                raise Gitエラー(f"Squashに失敗し、HEADの復元も失敗しました。元のコミット {現在.HEAD}\n{復旧エラー}") from 例外
        raise


def リセット(リポジトリ, 表示状態, 指定, モード):
    作業を確認(リポジトリ, 表示状態, ブランチが必要=True)
    if モード not in ("soft", "mixed", "hard"):
        raise ValueError("Resetの種類を選択してください。")
    ID = コミットを解決(リポジトリ, 指定)
    リポジトリ.実行("reset", f"--{モード}", "--no-recurse-submodules", ID)


def ローカルブランチを変更(リポジトリ, 表示状態, ブランチ, 新名=None, *, 強制=False):
    現在 = 作業を確認(リポジトリ, 表示状態)
    if ブランチ not in 現在.参照一覧 or not ブランチ.参照.startswith("refs/heads/"):
        raise Gitエラー("ローカルブランチが更新されました。選択し直してください。")
    名前 = ブランチ.参照.removeprefix("refs/heads/")
    if 新名 is None:
        if ブランチ not in ローカル削除候補(現在):
            raise Gitエラー("作業ツリーでチェックアウト中のブランチは削除できません。")
        リポジトリ.実行("branch", "-D" if 強制 else "-d", "--", 名前)
    else:
        ブランチ名を確認(リポジトリ, 新名)
        リポジトリ.実行("branch", "-m", "--", 名前, 新名)


def ローカル削除候補(状態):
    return tuple(枝 for 枝 in 状態.参照一覧 if 枝.参照.startswith("refs/heads/") and not 枝.チェックアウト中
                 and 枝.参照 != f"refs/heads/{状態.ブランチ}")


def ブランチ名を確認(リポジトリ, 名前):
    if not 名前 or 名前.startswith("-"):
        raise Gitエラー("有効なブランチ名を入力してください。")
    リポジトリ.実行("check-ref-format", f"refs/heads/{名前}")


def リモートをチェックアウト(リポジトリ, 表示状態, ブランチ, 名前):
    現在 = 作業を確認(リポジトリ, 表示状態)
    if ブランチ not in 現在.参照一覧 or not ブランチ.参照.startswith("refs/remotes/"):
        raise Gitエラー("リモート追跡ブランチが更新されました。選択し直してください。")
    ブランチ名を確認(リポジトリ, 名前)
    リポジトリ.実行("switch", "--track=direct", "-c", 名前, ブランチ.参照)


def リモート参照の内訳(ブランチ, リモート一覧):
    参照 = ブランチ.参照.removeprefix("refs/remotes/")
    リモート = max((名前 for 名前 in リモート一覧 if 参照.startswith(名前 + "/")), key=len, default="")
    return リモート, 参照[len(リモート) + 1:] if リモート else ""


def 参照パターンに一致(パターン, 参照):
    前, 星, 後 = パターン.partition("*")
    if not 星:
        return "" if パターン == 参照 else None
    if 参照.startswith(前) and 参照.endswith(後) and len(参照) >= len(前) + len(後):
        return 参照[len(前):len(参照) - len(後)]
    return None


@dataclass(frozen=True)
class リモート削除先:
    リモート: str
    参照: str
    取得URL: str
    送信URL: tuple[str, ...]


def リモート削除先を読む(リポジトリ, 状態, ブランチ):
    if ブランチ not in 状態.参照一覧 or not ブランチ.参照.startswith("refs/remotes/"):
        raise Gitエラー("対象のリモート追跡ブランチが変わりました。選択し直してください。")
    対応先 = set()
    for リモート in 状態.リモート一覧:
        設定 = リポジトリ.実行("config", "-z", "--get-all", f"remote.{リモート}.fetch", 許容=(0, 1))
        参照指定 = 設定.decode("utf-8", errors="surrogateescape").split("\0")
        除外 = tuple(指定[1:] for 指定 in 参照指定 if 指定.startswith("^"))
        for 指定 in 参照指定:
            元, 区切り, 先 = 指定.removeprefix("+").partition(":")
            if not 区切り or not 元.startswith("refs/heads/"):
                continue
            一致 = 参照パターンに一致(先, ブランチ.参照)
            if 一致 is not None:
                参照 = 元.replace("*", 一致)
                if not any(参照パターンに一致(条件, 参照) is not None for 条件 in 除外):
                    対応先.add((リモート, 参照))
    if len(対応先) != 1:
        raise Gitエラー("追跡名に対応する共有ブランチを一意に確認できません。リモートのFetch設定を確認してください。")
    リモート, 参照 = 対応先.pop()
    取得 = リポジトリ.実行("remote", "get-url", "--", リモート).decode().rstrip("\r\n")
    送信 = tuple(リポジトリ.実行("remote", "get-url", "--push", "--all", "--", リモート).decode().splitlines())
    return リモート削除先(リモート, 参照, 取得, 送信)


def リモートブランチを削除(リポジトリ, 表示状態, ブランチ, *, 確認した削除先=None):
    現在 = 作業を確認(リポジトリ, 表示状態)
    削除先 = リモート削除先を読む(リポジトリ, 現在, ブランチ)
    if 確認した削除先 is not None and 確認した削除先 != 削除先:
        raise Gitエラー("確認後に共有ブランチの対応が変わりました。選択し直してください。")
    リモート, 参照 = 削除先.リモート, 削除先.参照
    # 最後のFetch以降に共同作業者が更新したブランチは削除しない。
    try:
        リポジトリ.通信する("push", "--no-follow-tags", f"--force-with-lease={参照}:{ブランチ.ID}", "--", リモート,
                     f":{参照}", リモート=リモート)
    except Gitエラー as 例外:
        if "(stale info)" not in str(例外):
            raise
        for URL in dict.fromkeys((削除先.取得URL, *削除先.送信URL)):
            if リポジトリ.通信する("ls-remote", "--exit-code", "--heads", "--", URL, 参照,
                            URL=URL, 許容=(0, 2)):
                raise Gitエラー("共有側でブランチが更新されました。Fetchしてから選択し直してください。") from 例外
        リポジトリ.実行("update-ref", "--no-deref", "-d", ブランチ.参照, ブランチ.ID)
        return "共有側ですでに削除されていたため、追跡表示を更新しました。"
    return "リモートブランチを削除しました。"


@dataclass(frozen=True)
class Gitタグ:
    名前: str
    ID: str
    種類: str
    件名: str


def タグ一覧(リポジトリ):
    データ = リポジトリ.実行("for-each-ref", "--sort=-creatordate",
                        "--format=%(refname:lstrip=2)%00%(objectname)%00%(objecttype)%00%(subject)", "refs/tags/")
    return tuple(Gitタグ(*行.split("\0", 3)) for 行 in データ.decode("utf-8", errors="replace").splitlines())


def タグを作成(リポジトリ, 名前, 指定, 注釈):
    if not 名前 or 名前.startswith("-"):
        raise Gitエラー("有効なタグ名を入力してください。")
    リポジトリ.実行("check-ref-format", f"refs/tags/{名前}")
    ID = コミットを解決(リポジトリ, 指定)
    オプション = ("-a", "-m", 注釈) if 注釈.strip() else ()
    リポジトリ.実行("tag", *オプション, "--", 名前, ID, 作成者=bool(オプション))


def タグを送信(リポジトリ, タグ, リモート):
    if タグ not in タグ一覧(リポジトリ) or リモート not in リポジトリ.状態().リモート一覧:
        raise Gitエラー("対象のタグまたはリモートが変わりました。選択し直してください。")
    リポジトリ.通信する("push", "--no-follow-tags", "--", リモート, f"{タグ.ID}:refs/tags/{タグ.名前}", リモート=リモート)


def 変更を破棄(リポジトリ, 表示状態, 選択, ステージも):
    現在 = 作業を確認(リポジトリ, 表示状態)
    if (現在.ステージ済み, 現在.未ステージ) != (表示状態.ステージ済み, 表示状態.未ステージ):
        raise Gitエラー("ファイル一覧が変わりました。対象を確認してください。")
    追跡 = dict.fromkeys(パス for 分類, 変更 in 選択 if 変更.種別 != "?" and (ステージも or 分類 == "未ステージ")
                       for パス in 変更.操作パス)
    未追跡 = {変更.パス: None for _, 変更 in 選択 if 変更.種別 == "?"}
    if ステージも:
        for 変更 in 現在.ステージ済み:
            if any(パス in 追跡 or パス in 未追跡 for パス in 変更.操作パス):
                追跡.update(dict.fromkeys(変更.操作パス))
        if 追跡 and 現在.HEAD:
            リポジトリ.実行("restore", "--source=HEAD", "--staged", "--worktree", "--", *追跡, リテラルパス=True)
        elif 追跡:
            リポジトリ.実行("rm", "-f", "--", *追跡, リテラルパス=True)
    elif 追跡:
        リポジトリ.実行("restore", "--worktree", "--", *追跡, リテラルパス=True)
    削除 = tuple(パス for パス in 未追跡 if パス not in 追跡 or not ステージも)
    if 削除:
        リポジトリ.実行("clean", "-f", "--", *削除, リテラルパス=True)
