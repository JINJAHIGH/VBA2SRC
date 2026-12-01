"""現在の比較を、単体で閲覧できるHTMLに出力する。"""

import json
from html import escape

from .comparison_store import ファイルを書き出す, 日本日時を表示
from .diff_rows import 差分一覧を取得

状態名 = {"変更": "changed", "追加": "added", "削除": "removed", "同一": "equal", "項目": "field"}
記号 = {"追加": "+", "削除": "−"}

スタイル = """
:root {
  color-scheme: light dark;
  --page: #f2f5f8; --panel: #fff; --ink: #1c2d40; --muted: #52667c; --line: #d7e1ec;
  --accent: #0b5da1; --select: #dcecfb; --field: #eef3fa;
  --comment: #fff5d9; --comment-ink: #493713; --comment-line: #99701b;
  --added: #e5f5ed; --removed: #fdecef; --good: #136045; --bad: #a5243e;
}
@media (prefers-color-scheme: dark) {
  :root {
    --page: #131b25; --panel: #1d2937; --ink: #eaf1fa; --muted: #b3c4d7; --line: #3b4f66;
    --accent: #9bcbff; --select: #314b65; --field: #233449;
    --comment: #3c301d; --comment-ink: #fff0cd; --comment-line: #c99635;
    --added: #174838; --removed: #562d3c; --good: #a9e5bc; --bad: #ffb6c3;
  }
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--page); color: var(--ink); font: 15px/1.5 system-ui, sans-serif; }
header.report { padding: 20px 24px 16px; border-bottom: 1px solid var(--line); background: var(--panel); }
h1 { font-size: 1.45rem; margin: 0 0 6px; }
h2 { font-size: 1rem; margin: 0; }
dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 2px 12px; margin: 0; }
dt { color: var(--muted); }
dd { margin: 0; overflow-wrap: anywhere; }
main { display: grid; grid-template-columns: minmax(210px, 280px) minmax(0, 1fr); gap: 16px; padding: 16px; }
nav, article { border: 1px solid var(--line); border-radius: 10px; background: var(--panel); }
nav { align-self: start; overflow: auto; position: sticky; top: 16px; max-height: calc(100vh - 32px); }
.list-header { padding: 12px; border-bottom: 1px solid var(--line); }
.list-header label { display: block; color: var(--muted); margin-top: 6px; }
input { accent-color: var(--accent); }
ol { list-style: none; margin: 0; padding: 5px; }
nav a { color: inherit; display: flex; gap: 8px; text-decoration: none; padding: 7px 8px; border-radius: 5px; }
nav a:is(:hover, [aria-current="true"]) { background: var(--select); }
.path { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.status { color: var(--muted); white-space: nowrap; }
[data-status="added"] .status, .count-add { color: var(--good); }
[data-status="removed"] .status, .count-del { color: var(--bad); }
article { overflow: hidden; margin-bottom: 14px; }
.file-header { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; padding: 10px 14px;
               background: var(--field); border-bottom: 1px solid var(--line); overflow-wrap: anywhere; }
.counts { display: flex; gap: 8px; color: var(--muted); white-space: nowrap; }
.table-wrap { overflow: auto; }
table { border-collapse: collapse; width: 100%; font-size: .88rem; }
th { padding: 4px 8px; color: var(--muted); font-weight: 500; text-align: left; }
td { padding: 0; vertical-align: top; }
td.num { width: 3.5em; min-width: 3.5em; padding: 2px 8px; text-align: right; color: var(--muted);
         border-right: 1px solid var(--line); font-variant-numeric: tabular-nums; white-space: nowrap; }
td.sign { width: 2em; padding: 2px 5px; text-align: center; user-select: none; }
td.code { padding: 2px 9px; }
code { white-space: pre; font: .93rem/1.45 ui-monospace, Consolas, monospace; tab-size: 4; }
tr[data-kind="added"] { background: var(--added); }
tr[data-kind="removed"] { background: var(--removed); }
tr[data-kind="field"] { background: var(--field); color: var(--accent); }
.comment-marker { display: inline-grid; place-items: center; width: 10px; height: 12px;
                  margin-inline-start: 2px; vertical-align: middle; cursor: help; }
.file-comment { flex: none; align-self: start; margin-top: .44em; width: 9px; height: 9px; border-radius: 50%; background: #ffd54a; border: 1px solid var(--comment-line); }
.count-comment { color: var(--comment-ink); background: var(--comment); border-radius: 4px; padding: 0 4px; }
.comment-marker::before { content: ""; width: 5px; height: 5px; box-sizing: border-box;
                          border: 1px solid #916700; border-radius: 50%; background: #ffd54a; }
.line-comment { position: fixed; z-index: 2; width: max-content; max-width: min(360px, calc(100vw - 16px));
                max-height: calc(100vh - 16px); overflow: hidden; padding: 8px 10px;
                border: 1px solid var(--comment-line); border-radius: 6px; box-shadow: 0 4px 16px #0006;
                color: var(--ink); background: var(--comment); text-align: start; white-space: normal;
                pointer-events: none; }
.line-comment header { color: var(--comment-ink); font-size: .8rem; font-weight: 600; overflow-wrap: anywhere; }
.line-comment p { margin: 4px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.notice { margin: 12px; color: var(--muted); }
@media (max-width: 700px) {
  main { display: block; }
  nav { position: static; max-height: 30vh; margin-bottom: 14px; }
}
"""

操作 = """
const fileLinks = [...document.querySelectorAll('#files a')];
const showAll = document.getElementById('show-all');
const empty = document.getElementById('empty');
const articles = fileLinks.map(link => document.getElementById(link.hash.slice(1)));
const initial = document.querySelector('[data-initial-file]').dataset.initialFile;
let activeMarker = null;
function hideComment() {
  if (activeMarker) activeMarker.nextElementSibling.hidden = true;
  activeMarker = null;
}
function showComment(marker) {
  if (activeMarker === marker) return;
  hideComment();
  activeMarker = marker;
  const tooltip = marker.nextElementSibling;
  tooltip.hidden = false;
  const anchor = marker.getBoundingClientRect();
  const {width, height} = tooltip.getBoundingClientRect();
  const left = anchor.right + 9 + width <= innerWidth - 8 ? anchor.right + 9 : anchor.left - width - 9;
  const top = anchor.bottom + 5 + height <= innerHeight - 8 ? anchor.bottom + 5 : anchor.top - height - 5;
  tooltip.style.left = Math.max(8, left) + 'px';
  tooltip.style.top = Math.max(8, top) + 'px';
}
document.addEventListener('pointerover', event => {
  if (event.pointerType !== 'touch' && event.target.matches('.comment-marker')) showComment(event.target);
});
document.addEventListener('pointerout', event => {
  if (event.target === activeMarker) hideComment();
});
document.addEventListener('focusin', event => {
  if (event.target.matches('.comment-marker:focus-visible')) showComment(event.target);
});
document.addEventListener('focusout', event => {
  if (event.target === activeMarker) hideComment();
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') hideComment();
});
window.addEventListener('scroll', hideComment, true);
window.addEventListener('resize', hideComment);
window.addEventListener('blur', hideComment);
function selectFile(id) {
  hideComment();
  const isVisible = link => showAll.checked || link.closest('li').dataset.status !== 'equal' || link.querySelector('.file-comment');
  const visible = fileLinks.filter(isVisible);
  const active = visible.find(link => link.hash === '#' + id) || visible[0];
  fileLinks.forEach((link, index) => {
    link.closest('li').hidden = !isVisible(link);
    articles[index].hidden = link !== active;
    if (link === active) link.setAttribute('aria-current', 'true');
    else link.removeAttribute('aria-current');
  });
  empty.hidden = Boolean(active);
}
showAll.disabled = false;
showAll.addEventListener('change', () => {
  selectFile(document.querySelector('#files [aria-current="true"]')?.hash.slice(1) || initial);
});
fileLinks.forEach(link => link.addEventListener('click', event => {
  event.preventDefault();
  selectFile(link.hash.slice(1));
}));
selectFile(location.hash.slice(1) || initial);
"""


def コメントのHTML(識別子, コメント, 側, 番号):
    側名 = "変更前" if 側 == "old" else "変更後"
    作者 = escape(コメント.user_id)
    日時 = escape(コメント.created_at)
    日時表示 = 日本日時を表示(コメント.created_at)
    更新 = ""
    if コメント.updated_at:
        更新日時 = escape(コメント.updated_at)
        更新表示 = 日本日時を表示(コメント.updated_at)
        更新 = f'<br>更新 {escape(コメント.updated_by)} <time datetime="{更新日時}">{更新表示}</time>'
    コメントID = f"{識別子}-comment-{側}-{番号}"
    return (
        f'<span class="comment-marker" tabindex="0" aria-label="コメント" aria-describedby="{コメントID}"></span>'
        f'<aside class="line-comment" id="{コメントID}" role="tooltip" hidden data-side="{側}" data-line="{番号}" '
        f'data-user-id="{作者}"><header>{側名} {番号}行 ・ {作者} '
        f'<time datetime="{日時}">{日時表示}</time>{更新}</header>'
        f"<p>{escape(コメント.text)}</p></aside>"
    )


def 差分のHTML(識別子, 項目, コメント一覧):
    パス = escape(項目.パス.as_posix())
    状態 = 状態名[項目.状態]
    行一覧 = list(項目.行を列挙())
    追加 = sum(種類 == "追加" for 種類, *_ in 行一覧)
    削除 = sum(種類 == "削除" for 種類, *_ in 行一覧)
    状態表示 = "差分なし" if 項目.状態 == "同一" else 項目.状態
    コメント数 = (
        f'<b class="count-comment" title="コメント数">・{len(コメント一覧)}</b>' if コメント一覧 else ""
    )
    yield (
        f'<article id="{識別子}" data-path="{パス}" data-status="{状態}" data-type="{escape(項目.種類)}">\n'
        f'<header class="file-header"><h2>{パス}</h2><span class="counts">'
        f"{escape(項目.種類)} ・ {状態表示}"
        f' <b class="count-add" title="コード追加">+{追加}</b> <b class="count-del" title="コード削除">−{削除}</b>{コメント数}</span></header>\n'
    )
    if not 行一覧:
        yield '<p class="notice">表示する内容はありません。</p></article>\n'
        return
    yield (
        '<div class="table-wrap"><table aria-label="差分">'
        '<thead><tr><th scope="col">旧</th><th scope="col">新</th>'
        '<th scope="col" aria-label="差分">±</th><th scope="col">内容</th></tr></thead><tbody>\n'
    )
    for 種類, 旧番号, 新番号, 内容 in 行一覧:
        yield f'<tr data-kind="{状態名[種類]}" data-before-line="{旧番号}" data-after-line="{新番号}">'
        for 側, 番号 in (("old", 旧番号), ("new", 新番号)):
            コメント = コメント一覧.get((側, 番号))
            印 = コメントのHTML(識別子, コメント, 側, 番号) if コメント else ""
            yield f'<td class="num">{番号}{印}</td>'
        yield f'<td class="sign">{記号.get(種類, "")}</td><td class="code"><code>{escape(内容)}</code></td></tr>\n'
    yield "</tbody></table></div></article>\n"


def 現在の比較をHTML保存(パス, 記録, 基準, 対象, *, 全件=False, 選択=None):
    左, 右 = 記録.結果[基準], 記録.結果[対象]
    失敗 = "失敗" in (左.状態, 右.状態)
    ファイル = {} if 失敗 else 差分一覧を取得(記録, 基準, 対象)
    識別子 = {パス: f"file-{番号}" for 番号, パス in enumerate(ファイル, 1)}
    初期表示 = 識別子.get(選択, "")
    日時表示 = (
        f'<time datetime="{escape(記録.日時)}">{日本日時を表示(記録.日時)}</time>'
        if 記録.日時
        else "記録なし"
    )
    メタ情報 = {
        "schema": "vba2src.diff-report",
        "version": 1,
        "comparison_id": 記録.識別子,
        "compared_at": 記録.日時,
        "mode": 記録.モード,
        "base": str(左.パス),
        "target": str(右.パス),
    }
    with ファイルを書き出す(パス) as 出力:
        出力.write(
            '<!doctype html>\n<html lang="ja">\n<head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>VBA2SRC 比較結果</title><style>{スタイル}</style></head>\n"
            f'<body data-initial-file="{初期表示}"><header class="report"><h1>比較結果</h1><dl>'
            f"<dt>基準</dt><dd>{escape(str(左.パス))}</dd><dt>比較対象</dt><dd>{escape(str(右.パス))}</dd>"
            f"<dt>比較日時</dt><dd>{日時表示}</dd></dl></header>\n<main>\n"
        )
        出力.write(
            '<nav aria-label="ファイル一覧"><div class="list-header"><h2>ファイル</h2>'
            f'<label><input id="show-all" type="checkbox" disabled{" checked" if 全件 else ""}> '
            'すべてのファイルを表示</label></div><ol id="files">\n'
        )
        コメント別 = {パス: 記録.ファイルのコメント(基準, 対象, パス) for パス in ファイル}
        for 項目 in ファイル.values():
            印 = (
                '<span class="file-comment" title="コメントあり" role="img" aria-label="コメントあり"></span>'
                if コメント別[項目.パス]
                else ""
            )
            出力.write(
                f'<li data-status="{状態名[項目.状態]}"><a href="#{識別子[項目.パス]}">'
                f'{印}<span class="path">{escape(項目.パス.as_posix())}</span>'
                f'<span class="status">{"同一" if 項目.状態 == "同一" else 項目.状態}</span></a></li>\n'
            )
        案内 = "処理に失敗した対象があるため比較できません。" if 失敗 else "表示する差分はありません。"
        非表示 = " hidden" if ファイル else ""
        出力.write(
            f'</ol></nav>\n<section aria-label="差分"><p id="empty" class="notice"{非表示}>{案内}</p>\n'
        )
        for 項目 in ファイル.values():
            コメント一覧 = コメント別[項目.パス]
            出力.writelines(差分のHTML(識別子[項目.パス], 項目, コメント一覧))
        JSON = json.dumps(メタ情報, ensure_ascii=False, indent=2).replace("<", "\\u003c")
        出力.write(
            f'</section></main>\n<script id="comparison-metadata" type="application/json">\n{JSON}\n</script>'
            f"\n<script>{操作}</script>\n</body></html>\n"
        )
