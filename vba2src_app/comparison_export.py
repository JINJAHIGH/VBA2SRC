"""比較時点のデータを、元ファイルを再読込せずに出力する。"""

from dataclasses import replace

from .comparison_html import 現在の比較をHTML保存
from .comparison_store import 比較日時を取得, 比較記録を保存
from .output import テキストを保存, 抽出結果を保存
from .paths import HTML出力名, 結果フォルダを作成


def html_path(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    number = 0
    while True:
        candidate = path if not number else path.with_stem(f"{path.stem}_{number:03d}")
        try:
            candidate.touch(exist_ok=False)
            return candidate
        except FileExistsError:
            number += 1


def export_html(folder, settings, record, pair, show_all, selected, visible=None, *, languages=None):
    base, target = pair
    if visible is not None and not visible:
        raise ValueError("表示中のファイルがありません。絞り込みを変更してください。")
    pattern = settings.テキストHTML名 if record.モード == "テキスト比較" else settings.比較HTML名
    name = HTML出力名(record.結果[base].パス.name, pattern)
    path = html_path(folder, name)
    others = tuple(i for i in range(1, len(record.結果)) if record.旧版差分 is not None and i != target)
    try:
        現在の比較をHTML保存(path, record, base, target, 全件=show_all or visible is not None, 選択=selected,
                      他の対象=others if visible is None else (), 差分=visible, 絞込出力=visible is not None,
                      言語設定=languages, accent=settings.アクセントカラー, 表示既定=(settings.表の差分のみ, settings.コードの差分のみ))
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path


def export_folder(folder, settings, record, modules=False, logs=False):
    source = record.結果[0].パス.name
    root = 結果フォルダを作成(folder, source, 書式=settings.比較フォルダ名)
    saved = replace(record, フォルダ=root, 日時=record.日時 or 比較日時を取得())
    seen = set()
    for item in saved.結果:
        for path, result, log in item.保存用抽出:
            if path in seen:
                continue
            seen.add(path)
            dest = 結果フォルダを作成(root, path.name, 書式=settings.出力フォルダ名)
            if result is not None:
                抽出結果を保存(dest, result, 種類別出力=modules)
            if logs and log:
                テキストを保存(dest / "ログ" / "実行ログ.txt", log)
    report = None
    if saved.モード != "Officeファイル" or saved.旧版差分 is not None:
        name = HTML出力名(source, settings.比較HTML名)
        現在の比較をHTML保存(root / name, saved, 0, 1, 他の対象=range(2, len(saved.結果)))
        if saved.旧版差分 is not None:
            report = name
    比較記録を保存(saved, report=report)
    return root
