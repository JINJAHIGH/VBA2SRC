"""比較モードに応じて、ファイルやフォルダを比較対象にまとめる。"""

from datetime import datetime
from pathlib import Path

from .batch import (
    Officeを抽出,
    パス一覧を読む,
    一括抽出,
    作業フォルダを作成,
    対応拡張子,
    抽出項目,
)
from .comparison_html import 比較HTMLファイル名, 現在の比較をHTML保存
from .comparison_store import 比較日時を取得, 比較記録, 比較記録を保存
from .file_content import 内容を読む
from .formats import 比較モード一覧 as 比較モード一覧
from .paths import 日本時間

ファイル内容 = Path("ファイル内容")


def フォルダ内のファイル(フォルダ):
    def 走査失敗(例外):
        raise 例外

    for 階層, 子フォルダ, ファイル名一覧 in フォルダ.walk(on_error=走査失敗):
        # ジャンクション経由で同じ階層を再訪しないようにする。
        子フォルダ[:] = [名前 for 名前 in 子フォルダ if not (階層 / 名前).is_junction()]
        for 名前 in ファイル名一覧:
            パス = 階層 / 名前
            if パス.is_file():
                yield パス


def 比較対象を準備(本文, モード):
    入力一覧 = パス一覧を読む(本文, フォルダを許可=True)
    Officeのみ = モード == "Officeファイル"
    フォルダ単位 = sum(パス.is_dir() for パス in 入力一覧) >= 2
    対象 = {}
    for パス in 入力一覧:
        if パス.is_dir():
            内部 = sorted(
                子 for 子 in フォルダ内のファイル(パス) if not Officeのみ or 子.suffix.lower() in 対応拡張子
            )
            if Officeのみ and not 内部:
                raise ValueError(f"フォルダ内に対応するOfficeファイルがありません。 {パス}")
            if フォルダ単位:
                対象[パス] = 内部
            else:
                for 子 in 内部:
                    対象[子] = None
        elif not パス.is_file():
            raise ValueError(f"比較対象のファイルまたはフォルダを読み込めません。 {パス}")
        elif not Officeのみ or パス.suffix.lower() in 対応拡張子:
            対象[パス] = None
    if len(対象) < 2:
        種類 = "Officeファイル" if Officeのみ else "ファイルまたはフォルダ"
        raise ValueError(f"比較には{種類}が2件以上必要です。")
    return 対象


def 通常ファイルを処理(パス):
    try:
        内容 = 内容を読む(パス, バイナリ=パス.suffix.lower() in 対応拡張子)
    except OSError as 例外:
        from .runtime import 例外を記録
        例外を記録("COMPARE_READ_FAILED")
        return 抽出項目(パス, None, "失敗", f"ファイルを読み込めませんでした。{例外}", {}, {})
    return 抽出項目(パス, None, "成功", "", {ファイル内容: 内容}, {})


def フォルダ結果を作成(フォルダ, 結果一覧, モード):
    内容 = {}
    除外 = set()
    明細 = []
    exports = []
    成功数 = 0
    要確認数 = 0
    for 結果 in 結果一覧:
        exports.extend(結果.保存用抽出)
        パス = 結果.パス
        相対 = パス.relative_to(フォルダ)
        VBA抽出 = モード in ("自動", "Officeファイル") and パス.suffix.lower() in 対応拡張子
        if モード == "自動":
            相対 = Path("Office抽出" if VBA抽出 else "通常ファイル") / 相対
        明細.append((パス, 結果.状態, 結果.診断))
        if 結果.状態 != "成功":
            要確認数 += 1
        if 結果.状態 == "失敗":
            除外.add(相対)
            continue
        成功数 += 1
        if VBA抽出:
            内容.update((相対 / 名前, 本文) for 名前, 本文 in 結果.比較内容.items())
        else:
            内容[相対] = 結果.比較内容[ファイル内容]
    状態 = "成功" if not 要確認数 else ("一部成功" if 成功数 else "失敗")
    診断 = f"確認が必要なファイル {要確認数} 件" if 要確認数 else ""
    return 抽出項目(フォルダ, None, 状態, 診断, 内容, {}, tuple(明細), frozenset(除外), 保存用抽出=exports)


def 比較を実行(本文, モード, 出力先, 出力名, 進捗, *, まとめ=False, 詳細ログ=False, シートを含む=False, VBA保存差分を無視=True):
    if モード not in 比較モード一覧:
        raise ValueError("比較モードを選択してください。")
    対象 = 比較対象を準備(本文, モード)
    元情報 = {}
    for パス in dict.fromkeys(パス for 親, 子 in 対象.items() for パス in (親, *(子 or ()))):
        try:
            状態 = パス.stat()
            日時 = datetime.fromtimestamp(状態.st_mtime, 日本時間).isoformat(timespec="microseconds")
            元情報[パス] = (日時, 状態.st_size)
        except (OSError, OverflowError, ValueError):
            pass
    フォルダ = 作業フォルダを作成(出力先, 出力名, "比較結果") if 出力先 is not None else None
    日時 = 比較日時を取得()
    if モード == "Officeファイル" and all(子 is None for 子 in 対象.values()):
        結果 = 一括抽出(
            対象, フォルダ, 進捗, まとめ=まとめ, 詳細ログ=詳細ログ,
            シートを含む=シートを含む, VBA保存差分を無視=VBA保存差分を無視,
        )
    else:
        結果 = ファイルを比較(
            対象, モード, フォルダ, 進捗, まとめ, 詳細ログ,
            シートを含む=シートを含む, VBA保存差分を無視=VBA保存差分を無視,
        )
    for 項目 in 結果:
        親 = 項目.パス
        if 親 in 元情報:
            項目.更新日時 = 元情報[親][0]
        子一覧 = 対象[親]
        項目.元ファイル情報 = (
            {子.relative_to(親): 元情報[子] for 子 in 子一覧 if 子 in 元情報}
            if 子一覧 is not None else {Path(親.name): 元情報[親]} if 親 in 元情報 else {}
        )
    記録 = 比較記録(フォルダ, 日時, モード, 結果)
    if フォルダ is not None:
        if モード != "Officeファイル":
            進捗("比較結果をHTMLに保存しています…")
            現在の比較をHTML保存(フォルダ / 比較HTMLファイル名(日時), 記録, 0, 1, 他の対象=range(2, len(結果)))
        進捗("比較結果を保存しています…")
        比較記録を保存(記録)
    return 記録


def ファイルを比較(対象, モード, フォルダ, 進捗, まとめ, 詳細ログ, シートを含む=False, VBA保存差分を無視=True):
    ファイル一覧 = dict.fromkeys(
        子 for パス, 子一覧 in 対象.items() for 子 in ((パス,) if 子一覧 is None else 子一覧)
    )
    処理結果 = {}
    for 番号, パス in enumerate(ファイル一覧, 1):
        進捗(f"比較対象を読込中  {番号} / {len(ファイル一覧)} 件  ・  {パス.name}")
        if モード in ("自動", "Officeファイル") and パス.suffix.lower() in 対応拡張子:
            結果 = Officeを抽出(
                パス, フォルダ, まとめ=まとめ, 詳細ログ=詳細ログ,
                シートを含む=シートを含む, VBA保存差分を無視=VBA保存差分を無視,
            )
            # 自動比較では元のOfficeファイルのハッシュを差分の対象から除く。
            if モード == "自動":
                結果.比較内容.pop(Path("SHA256.txt"), None)
        else:
            結果 = 通常ファイルを処理(パス)
        処理結果[パス] = 結果

    return [
        処理結果[パス] if 子一覧 is None else フォルダ結果を作成(
            パス, (処理結果[子] for 子 in 子一覧), モード
        )
        for パス, 子一覧 in 対象.items()
    ]
