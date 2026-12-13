"""抽出時点の成果物を一括表示し、フォルダと自己完結型HTMLで受け渡す。"""

import json
import os
from dataclasses import dataclass
from io import StringIO
from pathlib import Path

from ..comparison_export import html_path
from ..formats import 対応拡張子
from ..output import テキストを保存, 種類別出力を列挙
from ..paths import HTML出力名, 結果フォルダを作成
from .results import 保存パスを取得, 結果を読む, 結果表示, 表示内容を作成, 閲覧結果を作成


@dataclass
class Item:
    view: 結果表示
    log: str = ""
    summaries: tuple = ()
    label: str = ""

    @property
    def name(self):
        return self.view.入力["元ファイル名"]

    def files(self):
        if self.view.閲覧内容 is not None:
            return self.view.閲覧内容
        return {path: 保存パスを取得(self.view.フォルダ, path).read_text("utf-8-sig")
                for path in self.view.保存ファイル}


def scan(root):
    direct, nested = [], []
    subfolders = False
    for directory, dirs, files in root.walk(on_error=raise_error):
        dirs[:] = sorted(d for d in dirs if not (directory / d).is_junction())
        subfolders |= bool(dirs)
        target = direct if directory == root else nested
        for name in sorted(files):
            path = directory / name
            if path.suffix.lower() in 対応拡張子 and not name.startswith("~$") and path.is_file():
                target.append(path)
    return direct, nested, subfolders


def raise_error(error):
    raise error


def extract(paths, sheets, notify, root=None):
    from ..run import 抽出を実行

    items, warnings = [], []
    for index, path in enumerate(paths, 1):
        notify(f"抽出中 {index}/{len(paths)}　{path.name}")
        log = StringIO()
        run = 抽出を実行(str(path), 保存=False, シートを含む=sheets, 詳細ログ=True, ログ出力=log)
        if run.結果 is not None:
            view = 閲覧結果を作成(run.結果)
            label = str(path.relative_to(root)) if root and root != path else path.name
            items.append(Item(view, log.getvalue(), tuple(種類別出力を列挙(run.結果.プロジェクト一覧)), label))
        if run.終了コード or run.設定の注意:
            warnings.append(f"{path.name}　{run.メッセージ or run.設定の注意 or run.結果.状態}")
    return items, warnings


MARKER = '<script type="application/json" id="vba2src-extraction">'
REPORT = """<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VBA2SRC｜抽出結果</title>
<style>
:root{color-scheme:light dark;font:15px system-ui}
body{margin:0 auto;max-width:1200px;padding:3vw}
h1{font-size:21px}select{max-width:100%;font:inherit;padding:8px;border-radius:8px}
nav{display:flex;flex-wrap:wrap;gap:12px}
pre{padding:20px;background:#80809012;overflow:auto;line-height:1.6;border-radius:14px}
</style><h1>VBA2SRC　抽出結果</h1><nav><select aria-label="対象ファイル"></select>
<select aria-label="抽出内容"></select></nav><pre></pre>"""
SCRIPT = """</script><script>
const data=JSON.parse(document.getElementById("vba2src-extraction").textContent);
const [source,file]=document.querySelectorAll("select");
data.forEach((entry,i)=>source.add(new Option((i+1)+"　"+entry.name,i)));
file.onchange=()=>document.querySelector("pre").textContent=data[source.value].files[file.value];
source.onchange=()=>{
 file.replaceChildren();
 Object.keys(data[source.value].files).forEach(p=>file.add(new Option(p,p)));
 file.value="入力情報.json";file.onchange();
};
source.onchange();
</script></html>"""


def validate(path):
    if (path.anchor or ".." in path.parts or path.suffix.lower() not in
            {".txt", ".json", ".jsonl", ".bas", ".cls", ".vba"} or
            any(os.path.isreserved(part) or part != part.rstrip(" .") for part in path.parts)):
        raise ValueError("抽出結果の保存パスが不正です。")
    return path


def read_item(entry):
    files = {validate(Path(key)): value for key, value in entry["files"].items()}
    if not all(isinstance(value, str) for value in files.values()):
        raise ValueError("抽出内容が不正です。")

    def read(path):
        if path not in files:
            raise FileNotFoundError(path)
        return files[path]

    return Item(結果表示(None, *表示内容を作成(read), sorted(files), files), label=entry.get("name", ""))


def load(path):
    root = Path(path).resolve()
    if root.is_file():
        payload = root.read_text("utf-8-sig").partition(MARKER)[2].partition("</script>")[0]
        if not payload:
            raise ValueError("VBA2SRCの抽出HTMLを指定してください。")
        items = [read_item(entry) for entry in json.loads(payload)]
    elif (root / "一括抽出.json").is_file():
        names = json.loads(保存パスを取得(root, "一括抽出.json").read_text("utf-8-sig"))
        if not isinstance(names, list) or any(not isinstance(n, str) or Path(n).name != n or
                                               n in ("", ".", "..") for n in names):
            raise ValueError("一括抽出のフォルダ一覧が不正です。")
        items = [Item(結果を読む(保存パスを取得(root, name)), label=name) for name in names]
    else:
        items = [Item(結果を読む(root))]
    if not items or not all(isinstance(item.name, str) for item in items):
        raise ValueError("抽出結果がありません。")
    return items


def export(folder, items, source, settings, html, modules, logs):
    if html:
        data = [{"name": item.label or item.name, "files": {p.as_posix(): v for p, v in item.files().items()}}
                for item in items]
        payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        path = html_path(folder, HTML出力名(source, settings.抽出HTML名))
        try:
            path.write_text(REPORT + MARKER + payload + SCRIPT, encoding="utf8")
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return path
    root = 結果フォルダを作成(folder, source, 書式=settings.出力フォルダ名)
    names = []
    for item in items:
        dest = root if len(items) == 1 else 結果フォルダを作成(root, item.name, 書式="{filename}")
        names.append(dest.name)
        for path, value in item.files().items():
            テキストを保存(dest / validate(path), value)
        if modules:
            for path, value in item.summaries:
                テキストを保存(dest / path, value)
        if logs and item.log:
            テキストを保存(dest / "ログ" / "実行ログ.txt", item.log)
    if len(items) > 1:
        テキストを保存(root / "一括抽出.json", json.dumps(names, ensure_ascii=False))
    return root
