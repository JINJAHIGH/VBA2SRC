"""名前付きCLI。既存処理へ接続し、スクリプト向けに結果を出力する。"""

import json
from pathlib import Path

比較モード = {"auto": "自動", "office": "Officeファイル", "files": "通常ファイル"}


def コマンド解析器(解析器, 版):
    root = 解析器(
        prog="VBA2SRC", description="OfficeのVBA抽出、ファイル比較と検索を行います。",
        epilog="各コマンドの詳細は「VBA2SRC コマンド --help」。旧形式「VBA2SRC PATH --no-ui」にも対応します。",
    )
    root.add_argument("--version", action="version", version=f"VBA2SRC {版}")
    sub = root.add_subparsers(dest="command", required=True, metavar="command")

    def 入力(parser, *, 複数=True):
        parser.add_argument("paths", nargs="*" if 複数 else 1, metavar="PATH")
        if 複数:
            parser.add_argument("--input-list", type=Path, metavar="FILE", help="UTF-8の1行1パスの一覧")

    def 出力(parser, *, 必須=False):
        parser.add_argument("-o", "--output", type=Path, required=必須, metavar="DIR", help="出力先の親フォルダ")

    def 抽出設定(parser):
        parser.add_argument("--debug-log", action="store_true", help="詳細ログを保存")
        parser.add_argument("--group-by-type", action="store_true", help="種類別VBAまとめを保存")

    抽出 = sub.add_parser("extract", help="1件または複数件のVBAを抽出")
    入力(抽出)
    出力(抽出)
    抽出設定(抽出)

    情報 = sub.add_parser("inspect", help="VBAソース以外の抽出情報を取得")
    入力(情報, 複数=False)
    情報.add_argument("--tsv", type=Path, metavar="FILE", help="Excel向けキーと値をUTF-8 TSVに保存")

    比較 = sub.add_parser("compare", help="2件以上を比較する")
    入力(比較)
    出力(比較)
    比較.add_argument("--mode", choices=比較モード, default="auto", help="自動・Officeのみ・通常ファイル")
    比較.add_argument("--html", type=Path, metavar="FILE", help="単体HTMLを保存")
    比較.add_argument("--name", default="", help="保存比較のフォルダ名")
    比較.add_argument("--all-files", action="store_true", help="--html で出力するレポートを全件表示で開く")
    抽出設定(比較)

    検索 = sub.add_parser("search", help="Officeファイルから情報を抽出して検索")
    入力(検索)
    出力(検索, 必須=True)
    検索.add_argument("-q", "--query", required=True, help="大文字小文字を区別しない部分一致")
    検索.add_argument("--kind", default="すべて", help="VBAコード、参照設定など")
    検索.add_argument("--tsv", type=Path, metavar="FILE", help="一致位置をUTF-8 TSVに保存")
    検索.add_argument("--recursive", action="store_true", help="指定フォルダを再帰検索")
    検索.add_argument("--exclude-dir", action="append", default=[])
    検索.add_argument("--exclude-file", action="append", default=[])
    抽出設定(検索)

    HTML = sub.add_parser("html", help="保存済みの比較フォルダからHTMLを作成")
    HTML.add_argument("folder", type=Path)
    HTML.add_argument("-o", "--output", type=Path, required=True, metavar="FILE")
    HTML.add_argument("--base", type=int, default=1)
    HTML.add_argument("--target", type=int, default=2)
    HTML.add_argument("--all-files", action="store_true")

    GUI = sub.add_parser("gui", help="指定ページを表示する")
    GUI.add_argument("--page", choices=("extract", "compare", "search"), default="extract")
    入力(GUI)
    GUI.add_argument("--run", action="store_true", help="入力した対象を比較画面で直ちに比較する")
    GUI.add_argument("--mode", choices=比較モード, default="auto", help="比較画面の比較モード")
    GUI.add_argument("--comparison", type=Path, help="保存比較を比較画面で開く")
    return root


def 入力パス(引数, 最小=1):
    一覧 = list(引数.paths)
    一覧ファイル = getattr(引数, "input_list", None)
    if 一覧ファイル:
        with 一覧ファイル.open(encoding="utf-8-sig") as 行一覧:
            一覧.extend(line.strip().strip('"') for line in 行一覧 if line.strip())
    if len(一覧) < 最小:
        raise ValueError(f"対象を{最小}件以上指定してください。")
    if any("\r" in path or "\n" in path for path in 一覧):
        raise ValueError("対象パスに改行を含めることはできません。")
    return [str(Path(path).absolute()) for path in 一覧]


def 状態コード(状態):
    値 = list(状態)
    if all(x == "失敗" for x in 値):
        return 1
    return 3 if any(x != "成功" for x in 値) else 0


def 項目情報(項目):
    return {"path": str(項目.パス), "status": 項目.状態, "diagnostic": 項目.診断}


def 抽出(引数):
    from .run import 抽出を実行

    結果 = []
    for パス in 入力パス(引数):
        実行 = 抽出を実行(パス, 引数.output, 詳細ログ=引数.debug_log, 種類別出力=引数.group_by_type)
        if 実行.終了コード == 130:
            return 130, {"files": 結果, "message": 実行.メッセージ}
        結果.append({"path": パス, "exit_code": 実行.終了コード, "output": str(実行.フォルダ) if 実行.フォルダ else None,
                    "message": 実行.メッセージ})
    コード = {項目["exit_code"] for 項目 in 結果}
    return (0 if コード == {0} else 1 if コード == {1} else 3), {"files": 結果}


def 抽出情報(引数):
    from .batch import JSON項目を列挙, 情報の種類
    from .output import 抽出出力を列挙
    from .run import 抽出を実行

    対象 = Path(引数.paths[0])
    if 引数.tsv:
        入力を上書きしない(引数.tsv, (対象,))
    実行 = 抽出を実行(対象, 保存=False)
    if 実行.結果 is None:
        return 実行.終了コード, {"message": 実行.メッセージ, "fields": []}
    項目 = []
    キー一覧 = set()
    for パス, 本文 in 抽出出力を列挙(実行.結果):
        if パス.name == "SHA256.txt":
            行一覧 = (("SHA-256", 本文.strip()),)
        elif パス.suffix == ".json":
            行一覧 = JSON項目を列挙(json.loads(本文))
        else:
            continue
        for 場所, 値 in 行一覧:
            # パスワード候補・一致値は外部連携向けデータに含めない。
            if "パスワード" in 場所:
                continue
            元のキー = キー = f"{パス.as_posix()} / {場所}"
            連番 = 1
            while キー in キー一覧:
                連番 += 1
                キー = f"{元のキー} ({連番})"
            キー一覧.add(キー)
            項目.append({"key": キー, "kind": 情報の種類(パス), "value": 値})
    if 引数.tsv:
        TSVを書き出す(引数.tsv, ("key", "value"), 項目)
    return 実行.終了コード, {"fields": 項目}


def TSV値(値):
    return 値.replace(chr(92), chr(92) * 2).replace("\t", chr(92) + "t").replace("\r", chr(92) + "r").replace("\n", chr(92) + "n")


def TSVを書き出す(パス, 列一覧, 行一覧):
    from .comparison_store import ファイルを書き出す

    パス.parent.mkdir(parents=True, exist_ok=True)
    with ファイルを書き出す(パス) as 出力:
        出力.write("\t".join(列一覧) + "\n")
        for 行 in 行一覧:
            出力.write("\t".join(TSV値(行[列]) for 列 in 列一覧) + "\n")


def 入力を上書きしない(出力, 入力一覧):
    from .paths import 入出力パス

    出力先 = 入出力パス(出力)
    for 対象 in 入力一覧:
        入力先 = 入出力パス(対象)
        try:
            同一 = 出力先 == 入力先 or 出力先.samefile(入力先)
        except FileNotFoundError:
            continue
        if 同一:
            raise ValueError("出力先には入力と異なるファイルを指定してください。")


def 比較(引数):
    from .comparison_html import 比較HTMLファイル名, 現在の比較をHTML保存
    from .file_compare import 比較を実行

    if 引数.output is None and 引数.html is None:
        raise ValueError("--output または --html を指定してください。")
    if 引数.all_files and 引数.html is None:
        raise ValueError("--all-files と組み合わせて --html を指定してください。")
    入力 = 入力パス(引数, 2)
    if 引数.html:
        HTML保存先を確認(引数.html)
        入力を上書きしない(引数.html, 入力)
    記録 = 比較を実行("\n".join(入力), 比較モード[引数.mode],
                 引数.output, 引数.name, lambda _: None, まとめ=引数.group_by_type, 詳細ログ=引数.debug_log)
    HTML = 引数.html
    if HTML:
        HTML.parent.mkdir(parents=True, exist_ok=True)
        現在の比較をHTML保存(HTML, 記録, 0, 1, 全件=引数.all_files, 他の対象=range(2, len(記録.結果)))
    elif 引数.mode != "office":
        HTML = 記録.フォルダ / 比較HTMLファイル名(記録.日時)
    return 状態コード(x.状態 for x in 記録.結果), {
        "output": str(記録.フォルダ) if 記録.フォルダ else None, "html": str(HTML) if HTML else None,
        "files": [項目情報(x) for x in 記録.結果],
    }


def 検索(引数):
    from .batch import フォルダを検索, 一括抽出, 一致箇所を検索, 作業フォルダを作成

    if not 引数.query.strip():
        raise ValueError("--query に検索語を入力してください。")
    対象 = []
    for 名前 in 入力パス(引数):
        パス = Path(名前)
        対象.extend(フォルダを検索(パス, 引数.recursive, 引数.exclude_dir, 引数.exclude_file)
                     if パス.is_dir() else (パス,))
    if not 対象:
        raise ValueError("検索対象がありません。")
    if 引数.tsv:
        入力を上書きしない(引数.tsv, 対象)
    フォルダ = 作業フォルダを作成(引数.output, "", "検索作業")

    def 進捗(_):
        pass

    結果 = 一括抽出(dict.fromkeys(対象), フォルダ, 進捗, まとめ=引数.group_by_type, 詳細ログ=引数.debug_log)
    列一覧 = ("path", "kind", "location", "value")
    一致 = [dict(zip(列一覧, 行, strict=True)) for 行 in 一致箇所を検索(結果, 引数.query, 引数.kind, 進捗)]
    if 引数.tsv:
        TSVを書き出す(引数.tsv, 列一覧, 一致)
    return 状態コード(x.状態 for x in 結果), {"output": str(フォルダ), "count": len(一致),
        "matches": 一致,
        "files": [項目情報(x) for x in 結果]}


def HTML保存先を確認(パス):
    if パス.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("HTMLの出力先には .html または .htm を指定してください。")


def HTML出力(引数):
    from .comparison_html import 現在の比較をHTML保存
    from .comparison_store import 比較記録を読む

    HTML保存先を確認(引数.output)
    記録 = 比較記録を読む(引数.folder)
    基準, 対象 = 引数.base - 1, 引数.target - 1
    if not all(0 <= 番号 < len(記録.結果) for 番号 in (基準, 対象)) or 基準 == 対象:
        raise ValueError("--base と --target に異なる有効な1始まりの番号を指定してください。")
    if 記録.旧版差分 is not None and (基準, 対象) not in 記録.旧版差分:
        raise ValueError("旧版の比較結果に、その基準と比較対象の組は保存されていません。")
    引数.output.parent.mkdir(parents=True, exist_ok=True)
    現在の比較をHTML保存(引数.output, 記録, 基準, 対象, 全件=引数.all_files)
    return 状態コード(記録.結果[i].状態 for i in (基準, 対象)), {"html": str(引数.output)}


def 実行(引数):
    if 引数.command == "gui":
        from .gui import GUIを起動

        if 引数.comparison and 引数.page != "compare":
            raise ValueError("--comparison は --page compare と組み合わせてください。")
        if (引数.run or 引数.mode != "auto") and 引数.page != "compare":
            raise ValueError("--run と --mode は --page compare で使用できます。")
        if 引数.comparison and (引数.paths or 引数.input_list or 引数.run):
            raise ValueError("--comparison は入力パスや --run と同時に指定できません。")
        一覧 = 入力パス(引数, 2 if 引数.run else 0)
        if 引数.page == "extract" and len(一覧) > 1:
            raise ValueError("抽出ページに設定する対象は1件です。")
        return GUIを起動(引数.page, 一覧, 引数.comparison, 比較モード[引数.mode], 引数.run)
    処理 = {"extract": 抽出, "inspect": 抽出情報, "compare": 比較, "search": 検索, "html": HTML出力}
    コード, 結果 = 処理[引数.command](引数)
    print(json.dumps({"schema": "vba2src.cli.v1", "command": 引数.command, "exit_code": コード, **結果},
                     ensure_ascii=False))
    return コード
