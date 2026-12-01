"""現在の比較を、単体で閲覧できるHTMLに出力する。"""

import json
from collections import defaultdict
from html import escape

from .comparison_store import コメント範囲を割り当て, ファイルを書き出す, 日本日時を表示
from .diff_rows import 差分一覧を取得
from .icons import アイコンのSVG

状態名 = {"変更": "changed", "追加": "added", "削除": "removed", "同一": "equal", "項目": "field"}
記号 = {"追加": "+", "削除": "−"}

スタイル = """
:root {
  color-scheme: light dark;
  --page: #f2f5f8; --panel: #fff; --ink: #1c2d40; --muted: #52667c; --line: #d7e1ec;
  --accent: #0b5da1; --select: #dcecfb; --field: #eef3fa;
  --comment: #fff5d9; --comment-ink: #493713; --comment-line: #99701b;
  --comment-glass: rgb(255 248 228 / 80%); --comment-icon: #bd8d00;
  --added: #e5f5ed; --removed: #fdecef; --good: #136045; --bad: #a5243e;
}
@media (prefers-color-scheme: dark) {
  :root {
    --page: #131b25; --panel: #1d2937; --ink: #eaf1fa; --muted: #b3c4d7; --line: #3b4f66;
    --accent: #9bcbff; --select: #314b65; --field: #233449;
    --comment: #3c301d; --comment-ink: #fff0cd; --comment-line: #c99635;
    --comment-glass: rgb(56 44 29 / 82%); --comment-icon: #ffd54a;
    --added: #174838; --removed: #562d3c; --good: #a9e5bc; --bad: #ffb6c3;
  }
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--page); color: var(--ink);
       font: 15px/1.5 "BIZ UDPGothic", "BIZ UDPゴシック", system-ui, sans-serif; }
header.report { padding: 20px 24px 16px; border-bottom: 1px solid var(--line); background: var(--panel); }
h1 { font-size: 1.45rem; margin: 0 0 6px; }
h2 { font-size: 1rem; margin: 0; }
.report-target { margin: 12px 24px 0; display: flex; align-items: center; gap: 8px; }
.report-target select { font: inherit; max-width: 75vw; }
dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 2px 12px; margin: 0; }
dt { color: var(--muted); }
dd { margin: 0; overflow-wrap: anywhere; }
.processing-note { display: block; color: var(--muted); }
main { display: grid; grid-template-columns: minmax(160px, 22%) minmax(0, 1fr) auto; gap: 16px; padding: 16px; }
.report-actions { display: flex; gap: 8px; margin-top: 14px; }
button { color: inherit; background: var(--panel); border: 1px solid var(--line); border-radius: 6px;
         padding: 5px 10px; cursor: pointer; font: inherit; }
button:hover { background: var(--select); }
.comment-settings { position: relative; }
.settings-body { display: grid; gap: 6px; padding: 10px; position: absolute; z-index: 4;
                 top: calc(100% + 6px); left: 0; background: var(--panel); border: 1px solid var(--line);
                 border-radius: 8px; box-shadow: 0 4px 16px #0003; white-space: nowrap; }
.comment-sidebar { position: sticky; top: 16px; align-self: start; width: var(--sidebar-width, 320px);
                   max-width: 44vw; height: calc(100vh - 32px); display: flex; flex-direction: column;
                   border: 1px solid var(--line); border-radius: 10px; background: var(--panel); }
.sidebar-header { display: flex; align-items: center; gap: 9px; padding: 10px; border-bottom: 1px solid var(--line); }
.icon-button { display: grid; place-items: center; width: 23px; height: 23px; padding: 0; color: var(--muted); }
.icon-button svg { width: 10px; height: 10px; pointer-events: none; }
.sidebar-list { overflow: auto; padding: 4px 12px; }
.sidebar-list li { padding: 8px 0; border-bottom: 1px solid var(--line); }
.sidebar-list a, .sidebar-list small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sidebar-list a { color: #785500; font-weight: 600; }
@media (prefers-color-scheme: dark) { .sidebar-list a { color: #ffd65a; } }
.sidebar-list small { color: var(--muted); }
.sidebar-resize { position: absolute; inset: 0 auto 0 -7px; width: 12px; cursor: col-resize; touch-action: none; }
.comment-anchor { position: relative; display: inline-block; width: 0; height: 0; vertical-align: baseline; }
.hide-comment-icons :is(.comment-marker, .file-comment) { display: none; }
.comment-marker, .file-comment { width: 21px; height: 19px; color: var(--comment-icon); }
.comment-marker { position: absolute; top: -30px; left: calc(var(--slot, 0) * 22px); z-index: 1;
                  padding: 0; border: 0; border-radius: 4px; background: transparent; }
.comment-marker:hover, .comment-marker:focus-visible { background: var(--comment); }
.comment-marker svg, .file-comment svg { display: block; width: 100%; height: 100%; pointer-events: none; }
.file-comment { flex: none; align-self: start; margin-top: .12em; }
tr:has(.comment-anchor) td { padding-top: 18px; }
.comment-range.is-lit {
  background: linear-gradient(#f3cb58, #f3cb58) center / 100% calc(100% - 4px) no-repeat;
  color: #252015;
}
.comment-range.empty.is-lit::before { content: " "; }
.line-comment.is-pinned { position: relative; inset: auto; margin: 5px 0; pointer-events: auto; overflow: auto; }
.line-comment.is-pinned.is-floating { position: fixed; z-index: 6; margin: 0; }
.line-comment.is-pinned header { cursor: grab; touch-action: none; user-select: none; }
.line-comment.is-pinned header:active { cursor: grabbing; }
.comment-close { display: none; width: 18px; height: 18px; margin-inline-start: 8px; }
.line-comment.is-pinned .comment-close { display: grid; float: right; }
.line-comment.is-hovered { position: fixed; z-index: 5; }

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
.count-comment { color: var(--comment-ink); background: var(--comment); border-radius: 4px; padding: 0 4px; }
.line-comment { position: fixed; z-index: 2; width: max-content; max-width: min(360px, calc(100vw - 16px));
                max-height: calc(100vh - 16px); overflow: hidden; padding: 8px 10px;
                border: 1px solid var(--comment-line); border-radius: 10px; box-shadow: 0 5px 18px #0003;
                color: var(--ink); background: var(--comment-glass); text-align: start; white-space: normal;
                backdrop-filter: blur(8px);
                pointer-events: none; }
.line-comment header { color: var(--comment-ink); font-size: .8rem; font-weight: 600; overflow-wrap: anywhere; }
.line-comment p { margin: 4px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.notice { margin: 12px; color: var(--muted); }
@media (max-width: 700px) {
  main { display: block; }
  nav { position: static; max-height: 30vh; margin-bottom: 14px; }
  .comment-sidebar { position: fixed; top: 12px; bottom: 12px; right: 12px; height: auto;
                     max-width: calc(100vw - 24px); z-index: 3; box-shadow: 0 4px 16px #0004; }
}
"""

操作 = """
function initComparison(report) {
  const get = id => report.querySelector('#' + report.dataset.prefix + id);
  const fileLinks = [...get('files').querySelectorAll('a')];
  const showAll = get('show-all');
  const empty = get('empty');
  const articles = fileLinks.map(link => document.getElementById(link.hash.slice(1)));
  const initial = report.dataset.initialFile;
  const comments = [...report.querySelectorAll('.line-comment')];
  const markers = [...report.querySelectorAll('.comment-marker')];
  const ranges = new Map();
  report.querySelectorAll('.comment-range').forEach(span => {
    span.dataset.comments.split(' ').forEach(id => {
      if (!ranges.has(id)) ranges.set(id, []);
      ranges.get(id).push(span);
    });
  });
  const pinned = new Set();
  let hovered = null;
  function refreshComment(id) {
    if (!id) return;
    const card = document.getElementById(id);
    const isPinned = pinned.has(id);
    card.classList.toggle('is-pinned', isPinned);
    card.classList.toggle('is-hovered', !isPinned && hovered === id);
    card.hidden = !isPinned && hovered !== id;
    if (!isPinned) card.classList.remove('is-floating');
    if (!card.classList.contains('is-floating') && hovered !== id) {
      card.style.left = '';
      card.style.top = '';
    }
    for (const span of ranges.get(id) || []) {
      span.classList.toggle('is-lit', span.dataset.comments.split(' ').some(key => pinned.has(key) || hovered === key));
    }
    document.getElementById(id + '-marker').setAttribute('aria-pressed', isPinned);
  }
  function hideComment() {
    const previous = hovered;
    hovered = null;
    refreshComment(previous);
  }
  function showComment(marker) {
    const id = marker.dataset.comment;
    if (hovered === id) return;
    hideComment();
    hovered = id;
    refreshComment(id);
    if (pinned.has(id)) return;
    const tooltip = document.getElementById(id);
    const anchor = marker.getBoundingClientRect();
    const {width, height} = tooltip.getBoundingClientRect();
    const left = anchor.right + 9 + width <= innerWidth - 8 ? anchor.right + 9 : anchor.left - width - 9;
    const top = anchor.bottom + 5 + height <= innerHeight - 8 ? anchor.bottom + 5 : anchor.top - height - 5;
    tooltip.style.left = Math.max(8, left) + 'px';
    tooltip.style.top = Math.max(8, top) + 'px';
  }
  markers.forEach(marker => {
    marker.addEventListener('pointerenter', event => {
      if (event.pointerType !== 'touch') showComment(marker);
    });
    marker.addEventListener('pointerleave', hideComment);
    marker.addEventListener('focus', () => {
      if (marker.matches(':focus-visible')) showComment(marker);
    });
    marker.addEventListener('blur', hideComment);
    marker.addEventListener('click', () => {
      const id = marker.dataset.comment;
      if (pinned.has(id)) pinned.delete(id); else pinned.add(id);
      hideComment();
      refreshComment(id);
    });
  });
  let drag = null;
  function placeCard(card, x, y) {
    card.style.left = Math.max(8, Math.min(x, innerWidth - card.offsetWidth - 8)) + 'px';
    card.style.top = Math.max(8, Math.min(y, innerHeight - card.offsetHeight - 8)) + 'px';
  }
  comments.forEach(card => {
    const handle = card.querySelector('header');
    handle.addEventListener('pointerdown', event => {
      if (event.button !== 0 || event.target.closest('button') || !pinned.has(card.id)) return;
      event.preventDefault();
      const bounds = card.getBoundingClientRect();
      drag = {card, id: event.pointerId, x: event.clientX - bounds.left, y: event.clientY - bounds.top};
      handle.setPointerCapture(event.pointerId);
    });
    card.querySelector('.comment-close').addEventListener('click', () => {
      pinned.delete(card.id);
      refreshComment(card.id);
    });
  });
  window.addEventListener('pointermove', event => {
    if (drag?.id !== event.pointerId) return;
    drag.card.classList.add('is-floating');
    placeCard(drag.card, event.clientX - drag.x, event.clientY - drag.y);
  });
  for (const action of ['pointerup', 'pointercancel']) {
    window.addEventListener(action, event => {
      if (drag?.id === event.pointerId) drag = null;
    });
  }
  const sidebar = get('comment-sidebar');
  const openList = get('open-comments');
  function setSidebar(open) {
    sidebar.hidden = !open;
    openList.setAttribute('aria-expanded', open);
  }
  openList.addEventListener('click', () => setSidebar(sidebar.hidden));
  get('close-comments').addEventListener('click', () => {
    setSidebar(false);
    openList.focus();
  });
  const settings = get('comment-options');
  const settingsButton = get('open-comment-options');
  function setSettings(open) {
    settings.hidden = !open;
    settingsButton.setAttribute('aria-expanded', open);
  }
  settingsButton.addEventListener('click', () => setSettings(settings.hidden));
  document.addEventListener('click', event => {
    if (!event.target.closest('.comment-settings')) setSettings(false);
  });
  function pinAll(show) {
    hideComment();
    pinned.clear();
    if (show) comments.forEach(card => pinned.add(card.id));
    comments.forEach(card => refreshComment(card.id));
  }
  get('pin-comments').addEventListener('click', () => pinAll(true));
  get('unpin-comments').addEventListener('click', () => pinAll(false));
  get('hide-comment-icons').addEventListener('change', event => {
    hideComment();
    report.classList.toggle('hide-comment-icons', event.target.checked);
  });
  const handle = get('comment-resize');
  function resizeSidebar(width) {
    const max = innerWidth <= 700 ? innerWidth - 24 : innerWidth * .44;
    sidebar.style.setProperty('--sidebar-width', Math.min(max, Math.max(170, width)) + 'px');
  }
  let resizeStart;
  handle.addEventListener('pointerdown', event => {
    if (event.button !== 0) return;
    event.preventDefault();
    resizeStart = {pointer: event.pointerId, x: event.clientX, width: sidebar.getBoundingClientRect().width};
    handle.setPointerCapture(event.pointerId);
  });
  window.addEventListener('pointermove', event => {
    if (resizeStart?.pointer === event.pointerId) {
      resizeSidebar(resizeStart.width + resizeStart.x - event.clientX);
    }
  });
  for (const action of ['pointerup', 'pointercancel']) {
    window.addEventListener(action, event => {
      if (resizeStart?.pointer === event.pointerId) resizeStart = null;
    });
  }
  handle.addEventListener('keydown', event => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    resizeSidebar(sidebar.getBoundingClientRect().width + (event.key === 'ArrowLeft' ? 20 : -20));
  });
  report.querySelectorAll('.sidebar-list a').forEach(link => link.addEventListener('click', event => {
    event.preventDefault();
    const card = document.getElementById(link.hash.slice(1));
    selectFile(card.closest('article').id);
    pinned.add(card.id);
    refreshComment(card.id);
    const marker = document.getElementById(card.id + '-marker');
    marker.parentElement.scrollIntoView({block: 'center', inline: 'center'});
    if (marker.getClientRects().length) marker.focus({preventScroll: true});
  }));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      hideComment();
      setSettings(false);
    }
  });
  window.addEventListener('scroll', hideComment, true);
  report.addEventListener('comparison-hide', hideComment);
  window.addEventListener('resize', () => {
    hideComment();
    comments.filter(card => !card.hidden && card.getClientRects().length && card.classList.contains('is-floating'))
      .forEach(card => placeCard(card, parseFloat(card.style.left), parseFloat(card.style.top)));
  });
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
    selectFile(get('files').querySelector('[aria-current="true"]')?.hash.slice(1) || initial);
  });
  fileLinks.forEach(link => link.addEventListener('click', event => {
    event.preventDefault();
    selectFile(link.hash.slice(1));
  }));
  selectFile(location.hash.slice(1) || initial);
}
const reports = [...document.querySelectorAll('[data-initial-file]')];
reports.forEach(initComparison);
const target = document.getElementById('comparison-target');
if (target) {
  target.addEventListener('change', () => {
    reports.forEach((report, index) => {
      report.hidden = target.selectedIndex !== index;
      if (report.hidden) report.dispatchEvent(new Event('comparison-hide'));
    });
  });
}

"""


def コメントのHTML(識別子, 位置, コメント):
    側名 = "変更前" if 位置.side == "old" else "変更後"
    作者 = escape(コメント.user_id)
    日時 = escape(コメント.created_at)
    日時表示 = 日本日時を表示(コメント.created_at)
    更新 = ""
    if コメント.updated_at:
        更新日時 = escape(コメント.updated_at)
        更新表示 = 日本日時を表示(コメント.updated_at)
        更新 = f'<br>更新 {escape(コメント.updated_by)} <time datetime="{更新日時}">{更新表示}</time>'
    開始 = "" if 位置.start_column is None else str(位置.start_column)
    終了 = "" if 位置.end_column is None else str(位置.end_column)
    return (
        f'<aside class="line-comment" id="{識別子}" hidden data-side="{位置.side}" data-line="{位置.line}" '
        f'data-start-column="{開始}" data-end-line="{位置.end_line or 位置.line}" data-end-column="{終了}" '
        f'data-user-id="{作者}"><header><button type="button" class="comment-close icon-button" '
        f'aria-label="コメントの固定を解除">{アイコンのSVG("xmark")}</button>{側名} {位置.行表示()} ・ {作者} '
        f'<time datetime="{日時}">{日時表示}</time>{更新}</header>'
        f"<p>{escape(コメント.text)}</p></aside>"
    )


def コードのHTML(本文, コメント範囲, 開始位置):
    境界 = sorted({0, len(本文), *開始位置, *(点 for 開始, 終了, _ in コメント範囲 for 点 in (開始, 終了))})
    for 番号, 開始 in enumerate(境界):
        for 位置, 識別子 in enumerate(開始位置.get(開始, ())):
            yield (
                f'<span class="comment-anchor"><button type="button" class="comment-marker" '
                f'id="{識別子}-marker" data-comment="{識別子}" aria-label="コメントを固定または解除" '
                f'aria-controls="{識別子}" aria-pressed="false" style="--slot:{位置}">'
                f'{アイコンのSVG("comment")}</button></span>'
            )
        終了 = 境界[番号 + 1] if 番号 + 1 < len(境界) else 開始
        対象 = " ".join(
            識別子 for 左, 右, 識別子 in コメント範囲 if 左 <= 開始 < 右 or 左 == 右 == 開始 and not 本文
        )
        文字列 = escape(本文[開始:終了])
        if 対象:
            空 = " empty" if not 文字列 else ""
            yield f'<span class="comment-range{空}" data-comments="{対象}">{文字列}</span>'
        elif 文字列:
            yield 文字列


def 差分のHTML(識別子, 項目, コメント一覧, コメントID):
    パス = escape(項目.パス.as_posix())
    状態 = 状態名[項目.状態]
    行一覧 = list(項目.行を列挙())
    追加 = sum(種類 == "追加" for 種類, *_ in 行一覧)
    削除 = sum(種類 == "削除" for 種類, *_ in 行一覧)
    状態表示 = "差分なし" if 項目.状態 == "同一" else 項目.状態
    コメント数 = (
        f'<b class="count-comment" title="コメント数">{len(コメント一覧)}</b>' if コメント一覧 else ""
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
    範囲別, 開始別 = defaultdict(list), defaultdict(list)
    設置済み = set()
    for 位置, 行, 開始, 終了 in コメント範囲を割り当て(行一覧, コメント一覧):
        側の行 = 行一覧[行 - 1][1 if 位置.side == "old" else 2]
        if 開始 != 終了 or 側の行 != 位置.end_line or 側の行 == 位置.line:
            範囲別[行].append((開始, 終了, コメントID[位置]))
        if 位置 not in 設置済み:
            開始別[行].append((開始, 位置))
            設置済み.add(位置)
    for 行, (種類, 旧番号, 新番号, 内容) in enumerate(行一覧, 1):
        yield f'<tr data-kind="{状態名[種類]}" data-before-line="{旧番号}" data-after-line="{新番号}">'
        yield f'<td class="num">{旧番号}</td><td class="num">{新番号}</td>'
        yield f'<td class="sign">{記号.get(種類, "")}</td><td class="code"><code>'
        開始位置 = defaultdict(list)
        for 開始, 位置 in 開始別[行]:
            開始位置[開始].append(コメントID[位置])
        if 範囲別[行] or 開始位置:
            yield from コードのHTML(内容, 範囲別[行], 開始位置)
        else:
            yield escape(内容)
        yield "</code>"
        for _, 位置 in 開始別[行]:
            yield コメントのHTML(コメントID[位置], 位置, コメント一覧[位置])
        yield "</td></tr>\n"
    yield "</tbody></table></div></article>\n"


def 比較本文を出力(出力, 記録, 基準, 対象, 全件, 選択, 接頭辞, 表示):
    左, 右 = 記録.結果[基準], 記録.結果[対象]
    失敗 = "失敗" in (左.状態, 右.状態)
    ファイル = {} if 失敗 else 差分一覧を取得(記録, 基準, 対象)
    識別子 = {パス: f"{接頭辞}file-{番号}" for 番号, パス in enumerate(ファイル, 1)}
    初期表示 = 識別子.get(選択, "")
    日時表示 = (
        f'<time datetime="{escape(記録.日時)}">{日本日時を表示(記録.日時)}</time>'
        if 記録.日時
        else "記録なし"
    )
    基準の診断, 対象の診断 = (
        f'<small class="processing-note">{escape(項目.状態)} {escape(項目.診断)}</small>'
        if 項目.状態 != "成功" else "" for 項目 in (左, 右)
    )
    非表示 = "" if 表示 else " hidden"
    出力.write(
        f'<div data-prefix="{接頭辞}" data-initial-file="{初期表示}"{非表示}>'
        '<header class="report"><h1>比較結果</h1><dl>'
        f"<dt>基準</dt><dd>{escape(str(左.パス))}{基準の診断}</dd>"
        f"<dt>比較対象</dt><dd>{escape(str(右.パス))}{対象の診断}</dd>"
        f"<dt>比較日時</dt><dd>{日時表示}</dd></dl>"
        f'<div class="report-actions"><button id="{接頭辞}open-comments" aria-controls="{接頭辞}comment-sidebar" '
        'aria-expanded="false">コメント一覧</button><div class="comment-settings">'
        f'<button id="{接頭辞}open-comment-options" aria-controls="{接頭辞}comment-options" '
        'aria-expanded="false">コメント設定</button>'
        f'<div class="settings-body" id="{接頭辞}comment-options" hidden>'
        f'<button id="{接頭辞}pin-comments">全てのコメントを表示</button>'
        f'<button id="{接頭辞}unpin-comments">全てのコメントを非表示</button>'
        f'<label><input type="checkbox" id="{接頭辞}hide-comment-icons"> コメントアイコンを非表示</label>'
        '</div></div></div></header>\n<main>\n'
    )
    出力.write(
        '<nav aria-label="ファイル一覧"><div class="list-header"><h2>ファイル</h2>'
        f'<label><input id="{接頭辞}show-all" type="checkbox" disabled{" checked" if 全件 else ""}> '
        f'すべてのファイルを表示</label></div><ol id="{接頭辞}files">\n'
    )
    コメント別 = {パス: 記録.ファイルのコメント(基準, 対象, パス) for パス in ファイル}
    for 項目 in ファイル.values():
        印 = (
            '<span class="file-comment" title="コメントあり" role="img" aria-label="コメントあり">'
            f'{アイコンのSVG("comment")}</span>'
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
        f'</ol></nav>\n<section aria-label="差分"><p id="{接頭辞}empty" class="notice"{非表示}>{案内}</p>\n'
    )
    相対パス = {パス.as_posix(): パス for パス in ファイル}
    全コメント = sorted(
        (位置 for 一覧 in コメント別.values() for 位置 in 一覧),
        key=lambda 位置: (位置.path, 位置.line, 位置.start_column or 0, 位置.side),
    )
    コメントID = {位置: f"{接頭辞}comment-{番号}" for 番号, 位置 in enumerate(全コメント, 1)}
    for 項目 in ファイル.values():
        コメント一覧 = コメント別[項目.パス]
        出力.writelines(差分のHTML(識別子[項目.パス], 項目, コメント一覧, コメントID))
    出力.write(
        f'</section><aside id="{接頭辞}comment-sidebar" class="comment-sidebar" aria-label="コメント一覧" hidden>'
        f'<div id="{接頭辞}comment-resize" class="sidebar-resize" role="separator" aria-orientation="vertical" '
        'aria-label="コメント一覧の幅" tabindex="0"></div><header class="sidebar-header">'
        f'<button id="{接頭辞}close-comments" class="icon-button" aria-label="コメント一覧を閉じる">'
        f'{アイコンのSVG("xmark")}</button><h2>コメント一覧</h2>'
        f'<b class="count-comment" title="コメント数">{len(全コメント)}</b></header>'
        '<ol class="sidebar-list">'
    )
    for 位置 in 全コメント:
        パス = 相対パス[位置.path]
        コメント = コメント別[パス][位置]
        抜粋 = escape(" ".join(コメント.text.split()))
        補足 = escape(f"{パス.name} · {位置.行表示()} · {コメント.user_id} · {日本日時を表示(コメント.created_at)}")
        出力.write(f'<li><a href="#{コメントID[位置]}" title="{抜粋}">{抜粋}</a><small title="{補足}">{補足}</small></li>')
    if not 全コメント:
        出力.write('<li class="notice">コメントはありません。</li>')
    出力.write("</ol></aside></main></div>\n")


def 現在の比較をHTML保存(パス, 記録, 基準, 対象, *, 全件=False, 選択=None, 他の対象=()):
    対象一覧 = (対象, *他の対象)
    メタ情報 = {
        "schema": "vba2src.diff-report",
        "version": 1,
        "comparison_id": 記録.識別子,
        "compared_at": 記録.日時,
        "mode": 記録.モード,
        "base": str(記録.結果[基準].パス),
        "target": str(記録.結果[対象].パス),
    }
    if 他の対象:
        メタ情報["targets"] = [str(記録.結果[番号].パス) for 番号 in 対象一覧]
    with ファイルを書き出す(パス) as 出力:
        出力.write(
            '<!doctype html>\n<html lang="ja">\n<head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>VBA2SRC 比較結果</title><style>{スタイル}</style></head>\n<body>"
        )
        if 他の対象:
            出力.write('<label class="report-target">比較対象を切り替え<select id="comparison-target">')
            for 番号 in 対象一覧:
                出力.write(f"<option>{escape(str(記録.結果[番号].パス))}</option>")
            出力.write("</select></label>")
        for 順序, 番号 in enumerate(対象一覧):
            接頭辞 = f"pair-{順序 + 1}-" if 他の対象 else ""
            比較本文を出力(出力, 記録, 基準, 番号, 全件, 選択, 接頭辞, 順序 == 0)
        JSON = json.dumps(メタ情報, ensure_ascii=False, indent=2).replace("<", "\\u003c")
        出力.write(
            f'<script id="comparison-metadata" type="application/json">\n{JSON}\n</script>'
            f"\n<script>{操作}</script>\n</body></html>\n"
        )
