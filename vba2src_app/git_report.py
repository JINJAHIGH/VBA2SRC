"""Gitの差分を、比較ページと共通のHTMLレポートに出力する。"""

from dataclasses import dataclass, replace
from pathlib import Path

from .batch import 抽出項目
from .comparison_html import 比較HTML情報, 現在の比較をHTML保存
from .comparison_store import 比較日時を取得, 比較記録
from .diff_rows import 差分項目
from .git_operations import 親を読む
from .git_preview import Git差分表示, 変更の差分, 変更の表示名, 状態名, 表示用の行
from .git_repository import Gitエラー, Git変更, Git状態


@dataclass(frozen=True)
class Git比較範囲:
    種類: str
    基準: str
    対象: str
    ファイル: tuple[Git変更, ...]
    基準ID: str = ""
    対象ID: str = ""
    作業状態: Git状態 | None = None


def 作業状態を照合(リポジトリ, 範囲):
    表示時 = 範囲.作業状態
    if 表示時 is None:
        return
    現在 = リポジトリ.状態()
    リポジトリ.作業位置を確認(現在, 表示時)
    if 範囲.種類 == "コミット対象":
        パス一覧 = {パス for 変更 in 範囲.ファイル for パス in 変更.操作パス}
        for 前, 後 in ((表示時.未ステージ, 現在.未ステージ), (表示時.ステージ済み, 現在.ステージ済み),
                     (表示時.競合, 現在.競合)):
            if {変更 for 変更 in 前 if 変更.パス in パス一覧} != {変更 for 変更 in 後 if 変更.パス in パス一覧}:
                raise Gitエラー("コミット対象の変更が更新されています。「更新」で差分を確認してください。")
        return
    現在の変更 = 現在.未ステージ if 範囲.種類 == "未ステージ" else 現在.ステージ済み
    # 比較を開いた後で作成した、レポート自体などの別ファイルは比較範囲に入れない。
    if not set(範囲.ファイル).issubset(現在の変更):
        raise Gitエラー("変更一覧が更新されています。「更新」で差分を確認してからHTMLを出力してください。")


def 差分を整える(変更, 項目一覧, 注意):
    ファイル = Path(変更.パス)
    注記 = "\n".join(文 for 文 in (
        f"{状態名[変更.種別]}  {変更の表示名(変更)}" if 変更.種別 in ("R", "C", "T", "?") else "", 注意,
    ) if 文)
    変更状態 = "追加" if 変更.前 is None else "削除" if 変更.後 is None else "変更"
    if not 項目一覧:
        yield 差分項目(ファイル, 変更状態, "Gitファイル", 既存行=(), 注記=注記)
    for 項目 in 項目一覧:
        項目注記 = "\n".join(文 for 文 in (注記, 項目.注記) if 文)
        パス = 項目.パス if 項目.パス == ファイル else ファイル / 項目.パス
        状態 = 項目.状態 if 項目.状態 in ("追加", "削除", "変更") else 変更状態
        表示 = 表示用の行(項目)
        if 表示 is None:
            上限 = "行差分の表示上限を超えています。"
            yield replace(項目, パス=パス, 状態=状態, 既存行=(), 注記=f"{項目注記}\n{上限}".strip())
        else:
            yield replace(表示, パス=パス, 状態=状態, 注記=項目注記)


def Git比較をHTML保存(パス, リポジトリ, 範囲, ブランチ, *, 選択=None, モジュール=None, 表示内容=None, シートを含む=True, VBA保存差分を無視=True):
    作業状態を照合(リポジトリ, 範囲)
    出力差分 = {}
    選択パス = None
    選択候補 = (Path(選択.パス) / モジュール if 選択 and モジュール and Path(選択.パス) != モジュール else モジュール)
    for 変更 in 範囲.ファイル:
        try:
            内容 = 変更の差分(リポジトリ, 変更, シートを含む=シートを含む, VBA保存差分を無視=VBA保存差分を無視)
        except (Gitエラー, OSError) as 例外:
            内容 = Git差分表示(注意=f"差分を読み込めませんでした。{例外}")
        if 変更 == 選択 and 表示内容 is not None and 変更.後 and not 変更.後.オブジェクト and 内容 != 表示内容:
            raise Gitエラー("表示後に作業ファイルが変わりました。「更新」で確認してからHTMLを出力してください。")
        for 項目 in 差分を整える(変更, 内容.項目, 内容.注意):
            表示パス = 項目.パス
            番号 = 0
            while 表示パス in 出力差分:
                番号 += 1
                表示パス = 項目.パス.with_name(f"{項目.パス.name} ({番号})")
            if 変更 == 選択 and (選択パス is None or 項目.パス == 選択候補):
                選択パス = 表示パス
            出力差分[表示パス] = replace(項目, パス=表示パス)
    作業状態を照合(リポジトリ, 範囲)
    基準ID = 範囲.基準ID
    if 範囲.種類 == "退避":
        基準ID, *_ = 親を読む(リポジトリ, 範囲.対象ID)
    補足 = [("リポジトリ", リポジトリ.パス.name), ("現在のブランチ", ブランチ), ("比較範囲", 範囲.種類)]
    for 名前, ID in (("基準コミット", 基準ID), ("対象コミット", 範囲.対象ID)):
        if ID:
            補足.append((名前, ID))
    if 範囲.作業状態 and 範囲.作業状態.HEAD and not 基準ID:
        補足.append(("比較時のHEAD", 範囲.作業状態.HEAD))
    レポート = 比較HTML情報("Git比較結果", 範囲.基準, 範囲.対象, tuple(補足))
    結果 = [抽出項目(Path(名前), None, "成功", "", {}, {}) for 名前 in ("基準", "比較対象")]
    記録 = 比較記録(None, 比較日時を取得(), "Git", 結果)
    現在の比較をHTML保存(パス, 記録, 0, 1, 選択=選択パス, レポート=レポート, 差分=出力差分)
