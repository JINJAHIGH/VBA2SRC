"""現在の比較を、単体で閲覧できるHTMLに出力する。"""

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from html import escape
from itertools import tee

from .comparison_sources import ファイル種別, 一覧の表示名, 元ファイルの一覧
from .comparison_store import コメント範囲を割り当て, ファイルを書き出す, 日本日時を表示, 比較日時を取得
from .diff_rows import タブ桁数, 変更の種類, 変更ブロック, 差分を整列, 差分一覧を取得
from .fontawesome import svg
from .gui.syntax import (
    JSONを色分け,
    SQLを色分け,
    VBAを色分け,
    ダーク,
    プレーン,
    ライト,
    言語を判定,
    追加言語,
    追加言語の差分を色分け,
)
from .paths import 日本時間
from .report_assets import asset, data_block, style

状態名 = {"変更": "changed", "追加": "added", "削除": "removed", "同一": "equal", "項目": "field", "空き": "gap"}
上矢印 = ('<!-- Font Awesome Free 6.7.2 by Fonticons, Inc. (CC BY 4.0) https://fontawesome.com/license/free -->'
       + svg("arrow-up"))
記号 = {"追加": "+", "削除": "−"}

構文色のCSS = "\n".join(f".syntax-{分類} {{ color: {色}; }}" for 分類, 色 in ライト.items()) + (
    "\n@media (prefers-color-scheme: dark) {\n"
    + "\n".join(f".syntax-{分類} {{ color: {色}; }}" for 分類, 色 in ダーク.items()) + "\n}"
)

スタイル = """
:root {
  color-scheme: light dark;
  --page: #f2f5f8; --panel: #fff; --ink: #1c2d40; --muted: #52667c; --line: #d7e1ec;
  --map-bg: #ffffff; --map-ink: #a1a9b7; --map-add: #31b977; --map-remove: #ed5875;
  --map-fill: rgb(47 110 173 / 11%); --map-line: rgb(47 110 173 / 49%);
  --accent: #0b5da1; --select: #dcecfb; --field: #eef3fa;
  --comment: #fff5d9; --comment-ink: #493713; --comment-line: #99701b;
  --comment-glass: rgb(255 249 233 / 83%); --comment-icon: #996500;
  --added: #e5f5ed; --removed: #fdecef; --good: #136045; --bad: #a5243e;
  --add-mark: #a5dec1; --remove-mark: #f2aebc; --gap: #edf0f4; --hatch: #cdd4dd;
}
@media (prefers-color-scheme: dark) {
  :root {
    --page: #131b25; --panel: #1d2937; --ink: #eaf1fa; --muted: #b3c4d7; --line: #3b4f66;
    --map-bg: #262932; --map-ink: #8992a5; --map-add: #58edac; --map-remove: #ff778d;
    --map-fill: rgb(255 255 255 / 19%); --map-line: rgb(255 255 255 / 52%);
    --accent: #9bcbff; --select: #314b65; --field: #233449;
    --comment: #3c301d; --comment-ink: #fff0cd; --comment-line: #c99635;
    --comment-glass: rgb(55 49 33 / 85%); --comment-icon: #ffdc36;
    --added: #174838; --removed: #562d3c; --good: #a9e5bc; --bad: #ffb6c3;
    --add-mark: #306e50; --remove-mark: #854456; --gap: #2d3037; --hatch: #3c4350;
  }
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--page); color: var(--ink);
       font: 15px/1.5 "BIZ UDPGothic", "BIZ UDPゴシック", system-ui, sans-serif; }
header.report { position: sticky; top: var(--target-height, 0px); z-index: 7; max-height: 48vh; padding: 20px 24px 16px; border-bottom: 1px solid var(--line); background: var(--panel); }
h1 { font-size: 1.45rem; margin: 0 0 6px; }
h2 { font-size: 1rem; margin: 0; }
.report-target { position: sticky; top: 0; z-index: 8; padding: 8px 24px; display: flex;
                 align-items: center; gap: 8px; background: var(--panel); border-bottom: 1px solid var(--line); }
.report-target select { font: inherit; max-width: 75vw; }
dl { max-height: 22vh; overflow: auto; display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 2px 12px; margin: 0; }
dt { color: var(--muted); }
dd { margin: 0; overflow-wrap: anywhere; }
.processing-note { display: block; color: var(--muted); }
.text-only main { grid-template-columns: minmax(0, 1fr) auto; }
.text-only nav, .text-only .diff-mode { display:none; }
main { display: grid; grid-template-columns: minmax(160px, 22%) minmax(0, 1fr) auto; gap: 16px; padding: 16px; }
.report-actions { display: flex; gap: 8px; margin-top: 14px; }
button { color: inherit; background: var(--panel); border: 1px solid var(--line); border-radius: 6px;
         padding: 5px 10px; cursor: pointer; font: inherit; }
button:hover { background: var(--select); }
.comment-settings { position: relative; }
.settings-body { display: grid; gap: 6px; padding: 10px; position: absolute; z-index: 4;
                 top: calc(100% + 6px); left: 0; background: var(--panel); border: 1px solid var(--line);
                 border-radius: 8px; box-shadow: 0 4px 16px #0003; white-space: nowrap; }
.comment-sidebar { position: sticky; top: calc(var(--report-top, 0px) + 16px); align-self: start; width: var(--sidebar-width, 320px);
                   max-width: 44vw; height: max(40px, calc(100vh - var(--report-top, 0px) - 32px)); display: flex; flex-direction: column;
                   border: 1px solid var(--line); border-radius: 10px; background: var(--panel); }
.sidebar-header { display: flex; align-items: center; gap: 9px; padding: 10px; border-bottom: 1px solid var(--line); }
.icon-button { display: grid; place-items: center; width: 23px; height: 23px; padding: 0; color: var(--muted); }
.icon-button { font-size: 16px; line-height: 1; }
.icon-button svg { width: 13px; height: 15px; }
[data-hint] { overflow: visible; }
[data-hint]:is(:hover, :focus-visible)::after {
  content: attr(data-hint); position: absolute; z-index: 8; top: calc(100% + 5px); right: 0;
  width: max-content; max-width: min(230px, 72vw); white-space: pre-line; color: var(--ink);
  background: var(--panel); border: 1px solid var(--line); border-radius: 6px; padding: 7px 9px;
  box-shadow: 0 4px 12px #0002; font: .79rem/1.45 system-ui, sans-serif; text-align: left; pointer-events: none;
}
.back-to-top[data-hint]:is(:hover, :focus-visible)::after { top: auto; bottom: calc(100% + 5px); }
.sidebar-list { overflow: auto; padding: 4px 12px; }
.sidebar-list li { padding: 8px 0; border-bottom: 1px solid var(--line); }
.sidebar-list a, .sidebar-list small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sidebar-list a { color: #825500; font-weight: 700; font-size: 1rem; }
@media (prefers-color-scheme: dark) { .sidebar-list a { color: #ffd65a; } }
.sidebar-list small { color: var(--muted); font-size: .72rem; margin-top: 3px; display: flex; gap: .4em; }
.sidebar-list small span { overflow: hidden; text-overflow: ellipsis; }
.sidebar-list small span + span { max-width: 34%; flex-shrink: 0; }
.sidebar-list small time { flex: none; }
.sidebar-resize { position: absolute; inset: 0 auto 0 -7px; width: 12px; cursor: col-resize; touch-action: none; }
.comment-anchor { position: relative; display: inline-block; width: 0; height: 0; vertical-align: baseline; }
.hide-comment-icons :is(.comment-marker, .file-comment) { display: none; }
.comment-marker, .file-comment { width: 21px; height: 19px; color: var(--comment-icon); }
.comment-marker { position: absolute; top: -30px; left: calc(var(--slot, 0) * 22px); z-index: 1;
                  padding: 0; border: 0; border-radius: 4px; background: transparent; }
.comment-marker:hover, .comment-marker:focus-visible { background: var(--comment); }
.comment-marker svg, .file-comment svg { display: block; margin: auto; width: 14px; height: 14px; }
.file-comment { flex: none; align-self: start; margin-top: .12em; }
tr:has(.comment-anchor) td, .split-view tr.has-marker td { padding-top: 18px; }
.comment-range.is-lit {
  background: linear-gradient(#f3cb58, #f3cb58) center / 100% calc(100% - 4px) no-repeat;
  color: #252015;
}
.comment-range.empty.is-lit::before { content: " "; }
.comment-range.is-lit .changed-text { background: transparent; }
.line-comment.is-pinned { pointer-events: auto; overflow: visible; }
.line-comment.is-outside { visibility: hidden; }
.comment-close { display: none; width: 18px; height: 18px; margin-inline-start: 8px; }
.line-comment.is-pinned .comment-close { display: grid; float: right; }


nav, article { border: 1px solid var(--line); border-radius: 10px; background: var(--panel); }
nav { align-self: start; overflow: auto; position: sticky; top: calc(var(--report-top, 0px) + 16px); max-height: max(40px, calc(100vh - var(--report-top, 0px) - 32px)); }
header.report>button { position:absolute; right:18px; top:14px; }
@media(max-width:700px){header.report>button{position:static}}
.list-header>.rv>details { margin-top:6px; font-size:.84rem; }
.list-header { padding: 12px; border-bottom: 1px solid var(--line); }
.list-header label { display: block; color: var(--muted); margin-top: 6px; }
input { accent-color: var(--accent); }
ol { list-style: none; margin: 0; padding: 5px; }
nav a { color:inherit; display:flex; gap:8px; text-decoration:none; align-items:center; min-height:30px; padding:3px 5px; border-radius:0; font-size:.88rem; }
nav .branch summary { cursor:pointer; padding:5px; overflow-wrap:anywhere; font-size:.85rem; }
nav .branch ol { padding:0 0 0 13px; }
nav li[data-status] { position:relative; }
nav li[data-status]:hover { background:#878d9626; }
nav a[aria-current="true"] { background:var(--select); box-shadow:inset 3px 0 var(--accent); }
nav .status { font-size:0; width:14px; height:14px; flex:none; display:grid; place-items:center; border-radius:3px; }
nav [data-status="changed"] .status { border:2px solid #d0a00d; }
nav [data-status="changed"] .status:after { content:""; width:6px; height:6px; border-radius:50%; background:#d0a00d; }
nav [data-status="added"] .status:after, nav [data-status="removed"] .status:after { font:bold 16px/14px sans-serif; }
nav [data-status="added"] .status:after { content:"+"; }
nav [data-status="removed"] .status:after { content:"−"; }
nav .list-header .rv-bar>select { max-width:100%; }
nav .list-header details details { max-height:190px; overflow:auto; font-size:.85rem; }
nav .list-header details label { overflow-wrap:anywhere; }
nav .list-header details input { margin-right:6px; }
.path { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.status { color: var(--muted); white-space: nowrap; }
[data-status="added"] .status, .count-add { color: var(--good); }
[data-status="removed"] .status, .count-del { color: var(--bad); }
article { overflow: clip; scroll-margin-top: var(--report-top, 0px); margin-bottom: 14px; }
.file-header { position: sticky; top: var(--report-top, 0px); z-index: 4; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; padding: 10px 14px;
               background: var(--field); border-bottom: 1px solid var(--line); overflow-wrap: anywhere; }
.file-title { display:flex; align-items:center; gap:6px; min-width:0; }
.counts { display: flex; gap: 8px; color: var(--muted); white-space: nowrap; }
.table-wrap { overflow: auto; }
.diff-controls { display:flex; flex:1 0 100%; align-items:center; flex-wrap:wrap; gap:8px; }
.diff-controls .next-diff { margin-left:auto; }
.diff-controls .diff-mode { order:1; }
.diff-controls .detach { order:2; }
.diff-controls .find-code { margin-right:8px; }
.diff-controls .diff-mode { border-left:1px solid var(--line); margin-left:6px; }
.diff-controls .find-code::before { content:""; position:absolute; right:-13px; height:18px; border-right:1px solid var(--muted); }
.text-only .find-code::before { display:none; }
.file-title { flex:1 0 100%; }
.file-title h2 { overflow-wrap:anywhere; min-width:0; }
.counts { flex-wrap:wrap; }
.processing-note .older { color:var(--bad); }
.processing-note .newer { color:var(--good); }
.diff-controls button { position:relative; }
.type-icon { display:inline-grid; place-items:center; flex:none; width:24px; height:24px; border-radius:5px; color:white; font:bold 10px "Segoe UI",sans-serif; }
.detached nav,.detached .detach,.detached .report dl,.detached .report h1 { display:none; }
.detached main { grid-template-columns:minmax(0,1fr) auto; padding:6px; }
.detached header.report { padding:2px 10px; }
.detached .report-actions { margin:0; }
.comment-range { outline:2px dotted #bd8400; outline-offset:-1px; }
.note-menu { position:fixed; z-index:30; padding:5px; border-radius:8px; background:var(--panel); box-shadow:0 3px 16px #0004; }
.review-dialog.rv-modal { width:min(500px,90vw); }
.review-dialog textarea { width:100%; min-height:8em; font:inherit; }
.review-dialog p { white-space:pre-wrap; overflow-wrap:anywhere; }
.note-menu button { display:block; width:100%; text-align:left; }
.file-title .comment-marker { color:#dfa300; }
.line-comment::after { content:""; position:absolute; left:var(--tip,18px); top:-7px; width:12px; height:12px; transform:rotate(45deg); background:#fff6d9; border:solid #d4a63e; border-width:1px 0 0 1px; }
.line-comment.above::after { top:auto; bottom:-7px; transform:rotate(225deg); }
.line-comment p { max-height:40vh; overflow:auto; }
button[id$="open-comments"] { background:#ffecaa; color:#402f00; border-color:#dfbf63; }
.copy-all { display: flex; align-items: center; gap: 5px; padding: 2px 8px; white-space: nowrap; }
.copy-all svg { width: 14px; height: 14px; }
.diff-mode, .next-diff, .copy-code, .sidebar-header .icon-button { position: relative; }
.code-actions { position: sticky; left: 0; display: flex; justify-content: end; padding: 5px 10px 0; }
.copy-code { border-radius: 50%; }
.diff-mode svg:last-child, .split-mode .diff-mode svg:first-child { display: none; }
.split-mode .diff-mode svg:last-child { display: inline; }
.split-view { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 2px; padding: 0 5px; }
.split-pane { display: grid; min-width: 0; grid-template-columns: minmax(0, 1fr) auto; column-gap: 4px; }
.split-pane[data-side="old"] { grid-template-columns: auto minmax(0, 1fr); }
.split-pane h3 { grid-column: 1 / -1; margin: 0; padding: 5px 8px; color: var(--muted); font-size: .82rem; }
.split-pane .diff-minimap { width: 52px; max-width: 9vw; top: var(--code-top, 0px); }
.split-pane[data-side="old"] .diff-minimap { grid-column: 1; grid-row: 2; }
.split-pane[data-side="old"] .table-wrap { grid-column: 2; grid-row: 2; }
.split-mode .diff-workspace { grid-template-columns: minmax(0, 1fr); }
.split-mode .inline-view { display: none; }
.diff-workspace { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px; }
.diff-files { min-width: 0; }
.diff-minimap { position: sticky; top: calc(var(--report-top, 0px) + 12px); align-self: start; display: block; width: 96px;
                max-width: 15vw; border-radius: 8px; background: var(--map-bg); box-shadow: 0 0 0 1px var(--line); cursor: pointer; touch-action: none; }
.diff-minimap:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
table { border-collapse: collapse; width: 100%; font-size: .88rem; }
th { padding: 4px 8px; color: var(--muted); font-weight: 500; text-align: left; }
td { padding: 0; vertical-align: top; }
td.num { width: 3.5em; min-width: 3.5em; padding: 2px 8px; text-align: right; color: var(--muted);
         border-right: 1px solid var(--line); font-variant-numeric: tabular-nums; white-space: nowrap; }
td.sign { width: 2em; padding: 2px 5px; text-align: center; user-select: none; }
td.code { padding: 2px 9px; }
code { display: block; min-height: 1.45em; white-space: pre; font: .93rem/1.45 Consolas, ui-monospace, monospace;
       tab-size: var(--tab-size); font-variant-ligatures: none; }
tr[data-kind="added"] { background: var(--added); }
tr[data-kind="removed"] { background: var(--removed); }
tr[data-kind="field"] { background: var(--field); color: var(--accent); }
tr[data-kind="gap"] { background: repeating-linear-gradient(135deg, var(--hatch) 0 1px, var(--gap) 1px 6px); }
tr[data-kind="added"] .changed-text { background: var(--add-mark); }
tr[data-kind="removed"] .changed-text { background: var(--remove-mark); }
tr.is-current-change > td {
  box-shadow: inset var(--box-left, 0) 0 var(--accent), inset var(--box-right, 0) 0 var(--accent),
              inset 0 var(--box-top, 0) var(--accent), inset 0 var(--box-bottom, 0) var(--accent);
}
tr.is-current-change > td:first-child { --box-left: 2px; }
tr.is-current-change > td:last-child { --box-right: -2px; }
tr.is-current-change:first-child, tr:not(.is-current-change) + tr.is-current-change { --box-top: 2px; }
tr.is-current-change:not(:has(+ .is-current-change)) { --box-bottom: -2px; }
.split-view td.num { width: 2.8em; min-width: 2.8em; }
.split-view tr[data-kind="equal"] { background-color: var(--panel); }
.split-view :is(td.num, th.num) { position: sticky; background: inherit; z-index: 1; }
.split-view th.num { background: var(--panel); text-align: right; }
.split-pane[data-side="old"] .num { right: 0; border-left: 1px solid var(--line); border-right: 0; }
.split-pane[data-side="new"] .num { left: 0; }
.count-comment { color: var(--comment-ink); background: var(--comment); border-radius: 4px; padding: 0 4px; }
.line-comment { position: fixed; z-index: 20; width: max-content; max-width: min(360px, calc(100vw - 16px));
                max-height: calc(100vh - 16px); overflow: visible; padding: 8px 10px;
                border: 1px solid var(--comment-line); border-radius: 10px; box-shadow: 0 5px 18px #0003;
                color:#241b09; background:#fff6d9; border-color:#d4a63e; text-align: start; white-space: normal;
                backdrop-filter: blur(8px);
                pointer-events: none; }
.line-comment header { color:#72520a; font-size: .8rem; font-weight: 600; overflow-wrap: anywhere; }
.line-comment p { margin: 4px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.back-to-top { position: fixed; z-index: 5; bottom: 18px; display: grid; place-items: center;
               width: 38px; height: 38px; border-radius: 50%; padding: 0; border: 0;
               background: #fff; color: #202128; box-shadow: 0 3px 12px #0003; }
.back-to-top:hover, .back-to-top:focus-visible { background: #fff; color: #0065ce; }
.back-to-top svg { width: 13px; height: 17px; }
.notice { margin: 12px; color: var(--muted); }
.file-note { white-space: pre-line; overflow-wrap: anywhere; }
@media (max-width: 700px) {
  header.report { padding: 9px 12px; }
  header.report h1 { font-size: 1.15rem; }
  .report-target { padding-inline: 12px; }
  main { display: block; }
  nav { position: static; max-height: 30vh; margin-bottom: 14px; }
  .comment-sidebar { position: fixed; top: calc(var(--report-top, 0px) + 12px); bottom: 12px; right: 12px; height: auto;
                     max-width: calc(100vw - 24px); z-index: 6; box-shadow: 0 4px 16px #0004; }
}
"""

操作 = r"""
function initComparison(report) {
  const get = id => report.querySelector('#' + report.dataset.prefix + id);
  const fileLinks = [...get('files').querySelectorAll('a')];
  const showAll = get('show-all');
  const empty = get('empty');
  const articles = [];
  const initial = report.dataset.initialFile;
  const allowed = setupReport(report, fileLinks, () => {
    articles.splice(0, articles.length, ...fileLinks.map(link => document.getElementById(link.hash.slice(1))));
    selectFile(activeArticle?.id || initial);
  });
  articles.push(...fileLinks.map(link => document.getElementById(link.hash.slice(1))));
  const comments = [...report.querySelectorAll('.line-comment')];
  const markers = [...report.querySelectorAll('.comment-marker')];
  const header = report.querySelector('.report');
  const files = report.querySelector('.diff-files');
  const toTop = get('back-to-top');
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
  let activeArticle;
  let reportTop = 0;
  let mode = report.classList.contains('text-only') ? 'split' : 'inline';
  let currentBlock = null;
  let cycleStart = null;
  let boxedRows = [];
  let boxPinned = false;
  // ヘッダーの実寸から、固定するファイル名と各サイドパネルの位置を決める。
  function layout() {
    if (report.hidden) return;
    reportTop = header.offsetHeight + (target?.closest('label').offsetHeight || 0);
    report.style.setProperty('--report-top', reportTop + 'px');
    report.style.setProperty('--code-top', codeTop() + 'px');
    toTop.style.left = Math.max(8, files.getBoundingClientRect().right - 52) + 'px';
    toTop.hidden = !activeArticle || activeArticle.getBoundingClientRect().top >= reportTop - 1;
    maps.forEach(map => map.refresh());
    placePinned();
  }
  function codeTop() {
    return reportTop + (activeArticle?.querySelector('.file-header').offsetHeight || 0);
  }
  const maps = ['minimap', 'minimap-old', 'minimap-new'].map((id, index) =>
    initMinimap(get(id), () => index ? codeTop() : reportTop, codeTop, Boolean(index)));
  const layoutObserver = new ResizeObserver(layout);
  layoutObserver.observe(header);
  layoutObserver.observe(files);
  toTop.addEventListener('click', () => activeArticle?.scrollIntoView({
    block: 'start', behavior: reduceMotion.matches ? 'instant' : 'smooth',
  }));
  let lastScroll = scrollY;
  let motion;
  reduceMotion.addEventListener('change', event => {
    if (event.matches) motion?.cancel();
  });
  function moveTopButton() {
    const delta = scrollY - lastScroll;
    lastScroll = scrollY;
    toTop.hidden = !activeArticle || activeArticle.getBoundingClientRect().top >= reportTop - 1;
    if (reduceMotion.matches || toTop.hidden || !delta) return;
    // スクロール方向へ最大4pxだけ引っ張り、停止時は自然に元の位置へ戻す。
    const shift = Math.max(-4, Math.min(4, delta / 12));
    motion?.cancel();
    motion = toTop.animate(
      [{transform: 'translateY(' + shift + 'px)'}, {transform: 'translateY(0)'}],
      {duration: 260, easing: 'cubic-bezier(.2,.7,.25,1)'},
    );
  }
  window.addEventListener('scroll', moveTopButton, {passive: true});
  const ranges = new Map();
  report.querySelectorAll('.comment-range').forEach(span => {
    span.dataset.comments.split(' ').forEach(id => {
      if (!ranges.has(id)) ranges.set(id, []);
      ranges.get(id).push(span);
    });
  });
  const pinned = new Set();
  let hovered = null;
  let preview = null;
  const inlineMarker = id => document.getElementById(id + '-marker');
  const markerFor = id => {
    const canonical = inlineMarker(id);
    if (mode === 'split' && canonical.closest('article') === activeArticle) {
      return document.getElementById(id + '-old-marker') || document.getElementById(id + '-new-marker') || canonical;
    }
    return canonical;
  };
  function refreshComment(id) {
    if (!id) return;
    const card = document.getElementById(id);
    const isPinned = pinned.has(id);
    card.classList.toggle('is-pinned', isPinned);
    card.hidden = !isPinned && hovered !== id && preview !== id;
    for (const span of ranges.get(id) || []) {
      span.classList.toggle('is-lit', span.dataset.comments.split(' ').some(key => pinned.has(key) || hovered === key || preview === key));
    }
    inlineMarker(id).setAttribute('aria-pressed', isPinned);
    const marker = markerFor(id);
    marker.setAttribute('aria-pressed', isPinned);
    const cell = marker.closest('td') || marker.parentElement;
    if (card.parentElement !== cell) cell.append(card);
    if (!card.hidden) placeCard(card);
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
  }
  function bindMarker(marker) {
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
      refreshComment(id);
    });
  }
  markers.forEach(bindMarker);
  report.addEventListener('pointerover', e => {
    const span = e.target.closest('.comment-range');
    if (span) showComment(markerFor(span.dataset.comments.split(' ')[0]));
  });
  report.addEventListener('pointerout', e => {
    if (e.target.closest('.comment-range')) hideComment();
  });
  function positionNote(card, rect) {
    const x = (rect.left + rect.right)/2;
    const left = Math.max(8, Math.min(x-40,innerWidth-card.offsetWidth-8));
    const above = rect.bottom+card.offsetHeight+14>innerHeight && rect.top>innerHeight-rect.bottom;
    card.classList.toggle('above',above);
    card.style.setProperty('--tip',Math.max(9,Math.min(x-left-6,card.offsetWidth-22))+'px');
    card.style.left = left+'px';
    card.style.top = Math.max(8,Math.min(innerHeight-card.offsetHeight-8,
      above ? rect.top-card.offsetHeight-10 : rect.bottom+10))+'px';
  }
  function placeCard(card) {
    // 座標は本文中の吹き出しから取り、固定中もページとコード欄のスクロールに追従させる。
    const marker = markerFor(card.id);
    const spans = (ranges.get(card.id)||[]).filter(el => el.getClientRects().length);
    const rect = (spans[0] || marker).getBoundingClientRect();
    const end = spans.length ? spans.at(-1).getBoundingClientRect() : rect;
    const top = card.dataset.side === 'file' ? 0 : codeTop();
    const outside = !rect.height || end.bottom <= top || rect.top >= innerHeight;
    card.classList.toggle('is-outside', outside);
    if (!outside) positionNote(card, {left:rect.left,right:rect.right,top:Math.max(rect.top,top),bottom:end.bottom});
  }

  let placementFrame = 0;
  function placePinned() {
    if (placementFrame) return;
    placementFrame = requestAnimationFrame(() => {
      placementFrame = 0;
      for (const id of pinned) placeCard(document.getElementById(id));
      if (hovered && !pinned.has(hovered)) placeCard(document.getElementById(hovered));
      if (preview && !pinned.has(preview)) placeCard(document.getElementById(preview));
    });
  }
  comments.forEach(card => {
    card.querySelector('.comment-close').addEventListener('click', () => {
      pinned.delete(card.id);
      if (hovered === card.id) hovered = null;
      refreshComment(card.id);
    });
  });

  const sidebar = get('comment-sidebar');
  const openList = get('open-comments');
  const previews = [...sidebar.querySelectorAll('.sidebar-list a')].map(link => [link, link.textContent]);
  const measure = document.createElement('canvas').getContext('2d');
  const fitPreviews = new ResizeObserver(() => {
    if (!sidebar.clientWidth || !previews.length) return;
    const font = getComputedStyle(previews[0][0]);
    measure.font = [font.fontWeight, font.fontSize, font.fontFamily].join(' ');
    for (const [link, text] of previews) {
      const width = link.clientWidth;
      if (measure.measureText(text).width <= width) {
        link.textContent = text;
        continue;
      }
      // 幅に収まる最大の文字数を探し、末尾に3点を付ける。
      const characters = Array.from(text);
      let start = 0;
      let end = characters.length;
      while (start + 1 < end) {
        const mid = Math.floor((start + end) / 2);
        const candidate = characters.slice(0, mid).join('') + '...';
        if (measure.measureText(candidate).width <= width) start = mid;
        else end = mid;
      }
      link.textContent = characters.slice(0, start).join('') + '...';
    }
  });
  fitPreviews.observe(sidebar.querySelector('.sidebar-list'));
  let sidebarOpen = false;
  let sidebarMotion;
  function setSidebar(open) {
    sidebarOpen = open;
    openList.setAttribute('aria-expanded', open);
    sidebar.inert = !open;
    if (open) sidebar.hidden = false;
    const current = getComputedStyle(sidebar);
    const from = sidebarMotion
      ? {opacity: current.opacity, transform: current.transform}
      : {opacity: open ? 0 : 1, transform: open ? 'translateX(14px)' : 'none'};
    sidebarMotion?.cancel();
    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    sidebarMotion = sidebar.animate(
      [from, {opacity: open ? 1 : 0, transform: open ? 'none' : 'translateX(14px)'}],
      {duration: reduced ? 0 : 190, easing: 'ease-out'},
    );
    sidebarMotion.onfinish = () => {
      sidebar.hidden = !sidebarOpen;
      sidebarMotion = null;
      placePinned();
    };
    placePinned();
  }
  openList.addEventListener('click', () => setSidebar(!sidebarOpen));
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
    placePinned();
  });
  const handle = get('comment-resize');
  function resizeSidebar(width) {
    const max = innerWidth <= 700 ? innerWidth - 24 : innerWidth * .44;
    sidebar.style.setProperty('--sidebar-width', Math.min(max, Math.max(170, width)) + 'px');
    placePinned();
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
  function contextMenu(event, actions) {
    event.preventDefault();
    hideComment();
    document.querySelector('.note-menu')?.remove();
    const menu = ReportUI.add(document.body,'div',null,'note-menu');
    for(const [label,run] of actions) ReportUI.button(menu,label,()=>{menu.remove();run()});
    menu.style.left=Math.min(event.clientX,innerWidth-menu.offsetWidth)+'px';
    menu.style.top=Math.min(event.clientY,innerHeight-menu.offsetHeight)+'px';
    menu.onkeydown=e=>{if(e.key==='Escape')menu.remove()};
    menu.firstChild.focus({preventScroll:true});
    document.addEventListener('pointerdown',e=>{if(!menu.contains(e.target))menu.remove()},{once:true});
  }
  function manageComment(entry,remove) {
    const [link]=entry;
    const id=link.hash.slice(1), card=document.getElementById(id);
    const article=card.closest('article'), file=fileLinks.find(a=>a.hash==='#'+article.id);
    const {add,button}=ReportUI;
    const dialog=add(document.body,'dialog',null,'rv rv-modal review-dialog');
    add(dialog,'h2',remove?'このコメントを削除しますか？':'コメントを編集');
    add(dialog,'p','変更はこの画面を閉じるまで有効です。');
    const body=card.querySelector('p');
    const field=add(dialog,remove?'p':'textarea',body.textContent);
    const bar=add(dialog,'div',null,'rv-bar');
    button(bar,'キャンセル',()=>dialog.close());
    function apply(){
      if(!remove) {
        if(!field.value.trim())return;
        body.textContent=field.value;
        entry[1]=link.textContent=link.title=field.value;
        link.setAttribute('aria-label',field.value);
        if(card.dataset.side==='file')file.dataset.note=field.value;
        dialog.close();
        return;
      }
      hideComment();
      dismissPreview();
      pinned.delete(id);
      if(card.dataset.side==='file')delete file.dataset.note;
      for(const span of ranges.get(id)||[]) {
        const remaining=span.dataset.comments.split(' ').filter(k=>k!==id);
        span.dataset.comments=remaining.join(' ');
        if(!remaining.length)span.classList.remove('comment-range');
        span.classList.toggle('is-lit',remaining.some(k=>pinned.has(k)));
      }
      ranges.delete(id);
      for(const marker of article.querySelectorAll('.comment-marker')){
        if(marker.dataset.comment!==id)continue;
        const row=marker.closest('tr');
        marker.parentElement.remove();
        if(row&&!row.querySelector('.comment-marker'))row.classList.remove('has-marker');
      }
      card.remove();
      link.closest('li').remove();
      comments.splice(comments.indexOf(card),1);
      previews.splice(previews.indexOf(entry),1);
      sidebar.querySelector('.count-comment').textContent=comments.length;
      const count=article.querySelector('.count-comment');
      count.textContent=article.querySelectorAll('.line-comment').length;
      if(count.textContent==='0'){count.remove();file.querySelector('.file-comment')?.remove()}
      if(!comments.length){setSidebar(false);report.querySelector('.report-actions').hidden=true}
      dialog.close();
      selectFile(activeArticle?.id);
    }
    button(bar,remove?'削除':'変更',apply);
    if(!remove)field.onkeydown=e=>{
      if(e.ctrlKey&&e.key==='Enter'&&!e.isComposing){e.preventDefault();apply()}
    };
    dialog.onclose=()=>dialog.remove();
    dialog.showModal();
    if(!remove)field.focus();
  }
  for(const entry of previews)entry[0].oncontextmenu=e=>contextMenu(e,[
    ['コメントを編集',()=>manageComment(entry,false)],
    ['コメントを削除',()=>manageComment(entry,true)]
  ]);
  function dismissPreview() {
    const id = preview;
    preview = null;
    refreshComment(id);
  }
  document.addEventListener('pointerdown', dismissPreview);
  document.addEventListener('pointerdown', () => {
    boxPinned = false;
    showChangeBox(false);
  });
  report.querySelectorAll('.sidebar-list a').forEach(link => link.addEventListener('click', event => {
    event.preventDefault();
    const card = document.getElementById(link.hash.slice(1));
    const article = card.closest('article');
    if (card.closest('tr')?.dataset.kind === 'equal') article.querySelector('.only').checked = false;
    selectFile(article.id,true);
    dismissPreview();
    preview = card.id;
    refreshComment(card.id);
    const marker = markerFor(card.id);
    marker.parentElement.scrollIntoView({block: 'center', inline: 'center'});
    if (marker.getClientRects().length) marker.focus({preventScroll: true});
  }));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      hideComment();
      dismissPreview();
      setSettings(false);
    }
  });
  window.addEventListener('scroll', () => {
    hideComment();
    placePinned();
  }, {capture: true, passive: true});
  report.addEventListener('comparison-hide', hideComment);
  report.addEventListener('comparison-show', () => {
    layout();
    followHash();
  });
  report.addEventListener('comparison-layout', layout);
  window.addEventListener('resize', layout);
  window.addEventListener('blur', hideComment);
  function visibleRows() {
    return [...activeArticle?.querySelectorAll(mode === 'split'
      ? '.split-pane[data-side="old"] tbody tr' : '.inline-view tbody tr') || []];
  }
  function splitRow(number) {
    return activeArticle.querySelector('[data-source-row="' + number + '"]');
  }
  function moveToRow(row) {
    if (!row) return;
    const box = row.getBoundingClientRect();
    window.scrollBy(0, box.top + (box.height - innerHeight - codeTop()) / 2);
  }
  function updateMode() {
    report.classList.toggle('split-mode', mode === 'split');
    const control = activeArticle?.querySelector('.diff-mode');
    const hint = mode === 'split' ? '統合表示に切り替える' : '分割表示に切り替える';
    control?.setAttribute('aria-label', hint);
    control?.setAttribute('data-hint', hint);
    const panes = activeArticle?.querySelectorAll('.split-pane');
    const split = activeArticle?.querySelector('.split-view');
    if (split) split.hidden = mode !== 'split';
    maps[0].select(mode === 'inline' ? activeArticle?.querySelector('.inline-view') : null);
    panes?.forEach((pane, index) => {
      if (mode === 'split') pane.append(get('minimap-' + pane.dataset.side));
      maps[index + 1].select(mode === 'split' ? pane : null);
    });
    for (const id of pinned) refreshComment(id);
    layout();
  }
  function showChangeBox(show) {
    for (const row of boxedRows) row.classList.remove('is-current-change');
    boxedRows = show && currentBlock !== null
      ? [...activeArticle.querySelectorAll('[data-change-block="' + currentBlock + '"]')] : [];
    for (const row of boxedRows) row.classList.add('is-current-change');
  }
  function changesIn(article) {
    const selector = mode === 'split' ? '.split-pane[data-side="old"]' : '.inline-view';
    return [...article.querySelectorAll(selector + ' [data-change-start]')];
  }
  function goToNextChange() {
    const current = activeArticle;
    if (!current) return;
    current.querySelector('.diff-end').hidden = true;
    const visible = detached ? [current] : articles.filter((article, index) => !fileLinks[index].closest('li').hidden);
    const start = visible.indexOf(current);
    for (let offset = 0; offset <= visible.length; offset++) {
      const article = visible[(start + offset) % visible.length];
      const changes = changesIn(article);
      const row = offset > 0 ? changes[0] : changes.find(row => currentBlock === null
        ? row.getBoundingClientRect().bottom > codeTop()
        : Number(row.dataset.changeBlock) > currentBlock);
      if (!row) continue;
      const block = Number(row.dataset.changeBlock);
      const key = article.id + ':' + block;
      if (key === cycleStart) break;
      if (article !== current) selectFile(article.id, false, true);
      currentBlock = block;
      cycleStart ??= key;
      boxPinned = true;
      showChangeBox(true);
      moveToRow(row);
      return;
    }
    boxPinned = false;
    showChangeBox(false);
    currentBlock = cycleStart = null;
    current.querySelector('.diff-end').hidden = false;
  }
  function copyTable(article, range, pane) {
    const tables = pane ? [pane] : [...article.querySelectorAll(mode === 'split'
      ? '.split-pane .table-wrap table' : '.inline-view table')];
    const selectionOnly = range && mode==='split';
    if(selectionOnly) {
      const selected = tables.find(t => t.contains(range.startContainer));
      if(selected)tables.splice(0,tables.length,selected);
    }
    const theme = getComputedStyle(article);
    const color = name => theme.getPropertyValue('--' + name).trim();
    const tab = ' '.repeat(Number(color('tab-size')) || 4);
    const fills = {added: 'added', removed: 'removed', gap: 'gap', field: 'field'};
    const output = document.createElement('table');
    output.setAttribute('xmlns:x', 'urn:schemas-microsoft-com:office:excel');
    const lines = [];
    const colors = new Map();
    // Only copy source tokens. Comment controls and review text stay in the report.
    function appendCode(target, node) {
      for (const part of node.childNodes) {
        if (part.nodeType === Node.TEXT_NODE) {
          if(selectionOnly && !range.intersectsNode(part))continue;
          const value = selectionOnly ? part.data.slice(
            part===range.startContainer?range.startOffset:0,
            part===range.endContainer?range.endOffset:part.length) : part.data;
          const text = value.replace(/\t/g, tab);
          target.append(text.replace(/ {2,}|^ (?=.)/g, spaces =>
            spaces.length === 1 && (part.previousSibling || node.tagName !== 'CODE')
              ? spaces : '\u00a0'.repeat(spaces.length)));
        } else if (part.matches('span:not(.comment-anchor)')) {
          if(selectionOnly && !range.intersectsNode(part))continue;
          const syntax = part.className.startsWith('syntax-');
          const token = document.createElement(syntax ? 'font' : part.matches('.changed-text') ? 'b' : 'span');
          if (syntax) {
            if (!colors.has(part.className)) {
              const rgb = getComputedStyle(part).color.match(/\d+/g);
              colors.set(part.className, '#' + rgb.slice(0, 3).map(n => Number(n).toString(16).padStart(2, '0')).join(''));
            }
            token.color = colors.get(part.className);
          }
          if (part.matches('.changed-text')) token.style.backgroundColor = getComputedStyle(part).backgroundColor;
          appendCode(token, part);
          target.append(token);
        }
      }
    }
    for (let i = 0; i < tables[0].rows.length; i++) {
      if (!pane && i && tables.every(table => !table.rows[i].getClientRects().length)) continue;
      if (range && !tables.some(table => range.intersectsNode(table.rows[i]))) continue;
      if (pane && tables[0].rows[i].dataset.kind === 'gap') continue;
      const row = output.insertRow();
      const fields = [];
      for (const table of tables) {
        const source = table.rows[i];
        const kind = source.dataset.kind;
        const fill = color(i ? fills[kind] || 'panel' : 'field');
        for (const cell of source.cells) {
          const code = cell.querySelector('code');
          if(selectionOnly && !code)continue;
          const td = row.insertCell();
          const align = cell.matches('.num') ? 'right' : cell.matches('.sign') ? 'center' : 'left';
          td.setAttribute('bgcolor', fill);
          td.style.cssText = 'background-color:' + fill + ';color:' + color(i ? 'ink' : 'muted')
            + ';text-align:' + align + ';font-family:Consolas,monospace;white-space:pre';
          if (code) {
            appendCode(td, code);
            td.setAttribute('x:str', selectionOnly ? td.textContent : code.textContent);
            td.setAttribute('style', td.style.cssText + 'mso-number-format:\\@');
          } else {
            td.textContent = cell.textContent;
          }
          fields.push((code || cell).textContent.replace(/\t/g, tab));
        }
      }
      lines.push(fields.join('\t'));
    }
    return {text: lines.join('\n'), html: '<html xmlns:x="urn:schemas-microsoft-com:office:excel"><body>'
      + output.outerHTML + '</body></html>'};
  }
  report.addEventListener('copy', event => {
    const selection = window.getSelection();
    if (!selection.rangeCount || selection.isCollapsed) return;
    const range = selection.getRangeAt(0);
    const article = range.startContainer.parentElement?.closest('article');
    if (!article || !article.contains(range.endContainer) ||
        !range.startContainer.parentElement.closest('.table-wrap') ||
        range.startContainer.parentElement.closest('.line-comment')) return;
    const {text, html} = copyTable(article, range);
    event.preventDefault();
    event.clipboardData.setData('text/plain', selection.toString());
    event.clipboardData.setData('text/html', html);
  });
  async function copyAll(button, pane) {
    const {text, html} = copyTable(button.closest('article'), null, pane);
    let copied = false;
    try {
      await navigator.clipboard.write([new ClipboardItem({
        'text/html': new Blob([html], {type: 'text/html'}),
        'text/plain': new Blob([text], {type: 'text/plain'})
      })]);
      copied = true;
    } catch {
      const fallback = event => {
        event.preventDefault();
        event.clipboardData.setData('text/html', html);
        event.clipboardData.setData('text/plain', text);
        copied = true;
      };
      document.addEventListener('copy', fallback);
      try { document.execCommand('copy'); }
      finally { document.removeEventListener('copy', fallback); }
    }
    const label = button.querySelector('span');
    if (!label) {
      button.dataset.hint = copied ? 'コピーしました' : 'コピー失敗';
      return;
    }
    label.textContent = copied ? 'コピーしました' : 'コピー失敗';
    setTimeout(() => { label.textContent = '全てコピー'; }, 1800);
  }
  const detached = window.name.startsWith('vba2src-view-');
  if(detached) {
    report.classList.add('detached');
    mode = window.name.startsWith('vba2src-view-split-') ? 'split' : mode;
  }
  function detach(article) {
    const child = window.open(location.href.split('#')[0]+'#'+article.id,
      'vba2src-view-'+mode+'-'+article.id, 'popup,width=1100,height=740');
    if(child) window.addEventListener('pagehide',()=>child.close(),{once:true});
  }
  function copyCode(button) {
    return copyAll(button, button.closest('.table-wrap').querySelector('table'));
  }
  for (const link of fileLinks) {
    const article = document.getElementById(link.hash.slice(1));
    const title = article.querySelector('.file-title');
    const marker = () => title.querySelector('.comment-marker');
    title.onpointerenter = () => { if(marker()) showComment(marker()); };
    title.onpointerleave = hideComment;
    const bubble = document.createElement('aside');
    bubble.className = 'line-comment';
    link.onpointerenter = () => {
      if(!link.dataset.note)return;
      bubble.textContent = link.dataset.note;
      document.body.append(bubble);
      positionNote(bubble,link.querySelector('.path').getBoundingClientRect());
    };
    link.onpointerleave = () => bubble.remove();
    if(detached || report.classList.contains('text-only')) continue;
    link.oncontextmenu = title.oncontextmenu = e => {
      bubble.remove();
      contextMenu(e,[['別ウィンドウで開く',()=>detach(article)]]);
    };
  }
  for (const article of articles) {
    const only = article.querySelector('.only');
    only.checked = document.body.dataset[article.dataset.view] === '1';
    only.onchange = () => {
      report.classList.toggle('changes-only',only.checked);
      updateMode();
      placePinned();
    };
    article.querySelector('.detach').onclick = () => detach(article);
    article.querySelector('.find-code').onclick = () => {
      let field = article.querySelector('.file-search');
      if (!field) {
        field = document.createElement('input');
        field.type = 'search';
        field.className = 'file-search';
        field.placeholder = '検索して Ctrl+Enter';
        field.onkeydown = e => {
          if(e.key==='Escape') field.remove();
          if(e.key!=='Enter'||!e.ctrlKey||e.isComposing||!field.value)return;
          const hits = [...article.querySelectorAll('td.code code')].filter(c =>
            c.textContent.toLowerCase().includes(field.value.toLowerCase()) && c.getClientRects().length);
          const hit = hits.find(c => c.getBoundingClientRect().top > innerHeight/2+2) || hits[0];
          if(hit) { hit.scrollIntoView({block:'center'}); hit.animate([{background:'#ffda60'},{}],1400); }
          else field.setCustomValidity('一致する行がありません');
          field.reportValidity();
        };
        field.oninput = () => field.setCustomValidity('');
        article.querySelector('.find-code').after(field);
      }
      field.focus();
    };
    article.querySelector('.copy-all')?.addEventListener('click', event => copyAll(event.currentTarget));
    article.querySelector('.diff-mode')?.addEventListener('click', () => {
      const first = visibleRows().find(row => row.getBoundingClientRect().bottom > codeTop());
      const paired = first && first.dataset.alignedRow !== undefined
        ? article.querySelector('.split-pane[data-side="new"] [data-aligned-row="' + first.dataset.alignedRow + '"]')
        : null;
      const source = first?.dataset.diffRow || first?.dataset.sourceRow || paired?.dataset.sourceRow;
      const previousTop = first?.getBoundingClientRect().top;
      hideComment();
      dismissPreview();
      mode = mode === 'split' ? 'inline' : 'split';
      updateMode();
      const row = source && (mode === 'split'
        ? splitRow(source) : document.getElementById(article.id + '-row-' + source));
      if (row) window.scrollBy(0, row.getBoundingClientRect().top - previousTop);
    });
    const next = article.querySelector('.next-diff');
    next.addEventListener('click', goToNextChange);
    next.addEventListener('pointerenter', () => showChangeBox(true));
    next.addEventListener('pointerleave', () => {
      if (!boxPinned) showChangeBox(false);
    });
    article.querySelectorAll('.copy-code').forEach(button => {
      button.addEventListener('click', () => copyCode(button));
      button.addEventListener('pointerleave', () => button.dataset.hint = 'コード全体をコピー');
    });
  }
  function selectFile(id, force = false, navigating = false) {
    hideComment();
    dismissPreview();
    showChangeBox(false);
    boxPinned = false;
    currentBlock = null;
    if (!navigating) cycleStart = null;
    const isVisible = link => (force && link.hash === '#' + id) || (allowed(link) && (showAll.checked || link.closest('li').dataset.status !== 'equal' || link.querySelector('.file-comment')));
    const visible = fileLinks.filter(isVisible);
    const visibleSet = new Set(visible);
    const active = visible.find(link => link.hash === '#' + id) || visible[0];
    fileLinks.forEach((link, index) => {
      link.closest('li').hidden = !visibleSet.has(link);
      articles[index].hidden = link !== active;
      const split = articles[index].querySelector('.split-view');
      if (split) split.hidden = true;
      if (link === active) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    });
    updateFileTree(report,active,visible.length);
    empty.hidden = Boolean(active);
    activeArticle = active ? document.getElementById(active.hash.slice(1)) : null;
    report.classList.toggle('changes-only',!!activeArticle?.querySelector('.only').checked);
    if (activeArticle) activeArticle.querySelector('.diff-end').hidden = true;
    updateMode();
    placePinned();
  }
  showAll.disabled = false;
  showAll.addEventListener('change', () => {
    selectFile(get('files').querySelector('[aria-current="true"]')?.hash.slice(1) || initial);
  });
  fileLinks.forEach(link => link.addEventListener('click', event => {
    event.preventDefault();
    selectFile(link.hash.slice(1));
    if (innerWidth <= 700 || activeArticle?.getBoundingClientRect().top < reportTop) {
      activeArticle?.scrollIntoView({block: 'start'});
    }
  }));
  get('files').addEventListener('keydown',e=>{
    if(!e.target.matches('a')||!['ArrowUp','ArrowDown'].includes(e.key))return;
    e.preventDefault();
    const rows=fileLinks.filter(link=>link.getClientRects().length);
    const next=rows[rows.indexOf(e.target)+(e.key==='ArrowUp'?-1:1)];
    if(next){next.focus();next.click()}
  });
  function followHash() {
    const node = document.getElementById(location.hash.slice(1));
    if (report.hidden || !node || !report.contains(node)) return;
    const article = node.closest('article');
    if (!article) return;
    selectFile(article.id, true);
    if (node.matches('.line-comment')) {
      preview = node.id;
      refreshComment(preview);
      markerFor(preview).parentElement.scrollIntoView({block: 'center'});
    } else {
      const row = mode === 'split' && node.dataset.diffRow ? splitRow(node.dataset.diffRow) : node;
      row?.scrollIntoView({block: node === article ? 'start' : 'center'});
    }
  }
  window.addEventListener('hashchange', followHash);
  selectFile(initial);
  if (!report.hidden) followHash();
}

function initMinimap(canvas, reportTop, codeTop, split) {
  const ctx = canvas.getContext('2d');
  const background = document.createElement('canvas');
  const ink = background.getContext('2d');
  const mapTheme = matchMedia('(prefers-color-scheme: dark)');
  mapTheme.addEventListener('change', () => queue(true));
  let body = null;
  let rows = [];
  let highlighted = [];
  let offsets = [];
  let drawHeight = 0;
  let scaleX = 1;
  let scaleY = 1;
  let pending = 0;
  let rebuild = false;
  let pointer = null;

  // コメントの固定などで行の高さが変わる。位置の計測はレイアウト変更時だけ行う。
  const observer = new ResizeObserver(() => queue(true));
  function select(article) {
    observer.disconnect();
    body = article?.querySelector('tbody') || null;
    const only = article?.closest('article')?.querySelector('.only').checked;
    rows = body ? [...body.rows].filter(row => !only || row.dataset.kind !== 'equal') : [];
    highlighted = rows.flatMap((row,i) => row.querySelector('.comment-range') ? [i] : []);
    canvas.hidden = rows.length === 0;
    offsets = [];
    if (rows.length) observer.observe(body);
    queue(true);
  }

  function build() {
    const bounds = body.getBoundingClientRect();
    offsets = rows.map(row => row.getBoundingClientRect().top - bounds.top);
    offsets.push(bounds.height);
    const height = Math.max(6, Math.min(innerHeight - reportTop() - 28, rows.length * 3 + 8));
    canvas.style.height = height + 'px';
    const width = canvas.clientWidth;
    const dpr = devicePixelRatio || 1;
    canvas.width = background.width = Math.max(1, Math.round(width * dpr));
    canvas.height = background.height = Math.round(height * dpr);
    scaleX = canvas.width / width;
    scaleY = canvas.height / height;
    drawHeight = Math.max(1, height - 8);
    ink.setTransform(scaleX, 0, 0, scaleY, 0, 0);
    const theme = getComputedStyle(canvas);
    const colors = {added: theme.getPropertyValue('--map-add'), removed: theme.getPropertyValue('--map-remove'),
                    field: '#6799dc'};
    const codeColor = theme.getPropertyValue('--map-ink');
    ink.fillStyle = theme.getPropertyValue('--map-bg');
    ink.fillRect(0, 0, width, height);
    const lineHeight = Math.max(1 / scaleY, drawHeight / rows.length - .5);
    const rowY = index => 4 + index * drawHeight / rows.length;
    const half = width / 2;
    ink.fillStyle = codeColor;
    const tabSize = Number(theme.getPropertyValue('--tab-size'));
    rows.forEach((row, index) => {
      const text = row.querySelector('code')?.textContent || '';
      let code = '';
      for (const character of text) code += character === '\t' ? ' '.repeat(tabSize - code.length % tabSize) : character;
      const indent = code.length - code.trimStart().length;
      const length = code.trim().length;
      const start = 4 + Math.min(24, indent) * width / 140;
      ink.fillRect(start, rowY(index), Math.min(Math.max(0, width - start - 5), length * .82), lineHeight);
    });
    // コードの形の上から色を描き、複数の行が1画素に縮んでも左右の色を維持する。
    for (const [kind, color] of Object.entries(colors)) {
      ink.fillStyle = color;
      const left = kind === 'field' ? half - 1 : !split && kind === 'added' ? half : 0;
      ink.beginPath();
      rows.forEach((row, index) => {
        if (row.dataset.kind === kind)
          ink.rect(left, rowY(index), kind === 'field' ? 2 : split ? width : half, lineHeight);
      });
      ink.fill();
    }
    ink.fillStyle='#ffedaa';
    for (const i of highlighted) ink.fillRect(0,rowY(i),width,Math.max(2,drawHeight/rows.length));
  }

  function rowAt(y) {
    let left = 0;
    let right = rows.length;
    while (left + 1 < right) {
      const middle = Math.floor((left + right) / 2);
      if (offsets[middle] <= y) left = middle;
      else right = middle;
    }
    return left;
  }

  function queue(layoutChanged = false) {
    rebuild ||= layoutChanged;
    if (pending) return;
    pending = requestAnimationFrame(() => {
      pending = 0;
      if (!rows.length || !canvas.clientWidth) return;
      if (rebuild) build();
      rebuild = false;
      const bounds = body.getBoundingClientRect();
      const first = rowAt(codeTop() - bounds.top);
      const last = rowAt(innerHeight - bounds.top) + 1;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.drawImage(background, 0, 0);
      ctx.setTransform(scaleX, 0, 0, scaleY, 0, 0);
      const top = 4 + first * drawHeight / rows.length;
      const bottom = 4 + Math.min(drawHeight, Math.max(last * drawHeight / rows.length, top - 4 + 3));
      const theme = getComputedStyle(canvas);
      if (bounds.top < innerHeight && bounds.bottom > codeTop()) {
        ctx.fillStyle = theme.getPropertyValue('--map-fill');
        ctx.fillRect(1, top, canvas.clientWidth - 2, bottom - top);
        ctx.strokeStyle = theme.getPropertyValue('--map-line');
        ctx.strokeRect(.5, top, canvas.clientWidth - 1, bottom - top);
      }
    });
  }

  function jump(index) {
    const row = rows[Math.max(0, Math.min(rows.length - 1, index))];
    if (!row) return;
    const box = row.getBoundingClientRect();
    // 本文の横スクロールを維持し、クリックした行だけを画面中央に移動する。
    window.scrollBy(0, box.top + (box.height - innerHeight - codeTop()) / 2);
  }
  function pointerJump(event) {
    const y = event.clientY - canvas.getBoundingClientRect().top - 4;
    jump(Math.floor(y / drawHeight * rows.length));
  }
  canvas.addEventListener('pointerdown', event => {
    if (event.button !== 0 || !drawHeight) return;
    pointer = event.pointerId;
    canvas.setPointerCapture(pointer);
    pointerJump(event);
  });
  canvas.addEventListener('pointermove', event => {
    if (pointer === event.pointerId) pointerJump(event);
  });
  canvas.addEventListener('lostpointercapture', () => { pointer = null; });
  canvas.addEventListener('keydown', event => {
    if (!body || !offsets.length) return;
    const center = rowAt((innerHeight + codeTop()) / 2 - body.getBoundingClientRect().top);
    const top = body.getBoundingClientRect().top;
    const visible = Math.max(1, rowAt(innerHeight - top) - rowAt(codeTop() - top) + 1);
    const row = {
      Home: 0, End: rows.length - 1, ArrowUp: center - 3, ArrowDown: center + 3,
      PageUp: center - visible, PageDown: center + visible,
    }[event.key];
    if (row === undefined) return;
    event.preventDefault();
    jump(row);
  });
  window.addEventListener('scroll', () => queue(), {passive: true});
  window.addEventListener('resize', () => queue(true));
  return {select, refresh: () => queue(true)};
}

const reports = [...document.querySelectorAll('[data-initial-file]')];
const target = document.getElementById('comparison-target');
if (target) {
  const selector = target.closest('label');
  const size = new ResizeObserver(() => {
    document.documentElement.style.setProperty('--target-height', selector.offsetHeight + 'px');
    reports.find(report => !report.hidden)?.dispatchEvent(new Event('comparison-layout'));
  });
  size.observe(selector);
}
reports.forEach(initComparison);
if (target) {
  function selectReport() {
    reports.forEach((report, index) => {
      report.hidden = target.selectedIndex !== index;
      report.dispatchEvent(new Event(report.hidden ? 'comparison-hide' : 'comparison-show'));
    });
  }
  function followReportHash() {
    const locationNode = document.getElementById(location.hash.slice(1));
    const index = reports.indexOf(locationNode?.closest('[data-initial-file]'));
    if (index >= 0 && index !== target.selectedIndex) {
      target.selectedIndex = index;
      selectReport();
    }
  }
  target.addEventListener('change', selectReport);
  window.addEventListener('hashchange', followReportHash);
  followReportHash();
}

"""


def コメントのHTML(識別子, 位置, コメント):
    側名 = {"old": "変更前", "new": "変更後", "diff": "差分", "file": ""}[位置.side]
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
        f'aria-label="コメントの固定を解除">{svg("xmark")}</button>{側名} {位置.行表示()} ・ {作者} '
        f'<time datetime="{日時}">{日時表示}</time>{更新}</header>'
        f"<p>{escape(コメント.text)}</p></aside>"
    )


def コードのHTML(本文, コメント範囲, 開始位置, 文字差分, 側, 構文=()):
    境界 = sorted({
        0, len(本文), *開始位置, *(点 for 開始, 終了, *_ in (*コメント範囲, *文字差分, *構文) for 点 in (開始, 終了))
    })
    構文一覧 = iter(構文)
    トークン = next(構文一覧, None)
    for 番号, 開始 in enumerate(境界):
        for 位置, 識別子 in enumerate(開始位置.get(開始, ())):
            クラス = "comment-marker split-marker" if 側 else "comment-marker"
            yield (
                f'<span class="comment-anchor"><button type="button" class="{クラス}" '
                f'id="{識別子}{側}-marker" data-comment="{識別子}" aria-label="コメントを固定または解除" '
                f'aria-controls="{識別子}" aria-pressed="false" style="--slot:{位置}">'
                f'{svg("comment")}</button></span>'
            )
        終了 = 境界[番号 + 1] if 番号 + 1 < len(境界) else 開始
        対象 = " ".join(
            識別子 for 左, 右, 識別子 in コメント範囲 if 左 <= 開始 < 右 or 左 == 右 == 開始 and not 本文
        )
        文字列 = escape(本文[開始:終了])
        while トークン and トークン[1] <= 開始:
            トークン = next(構文一覧, None)
        if 文字列 and トークン and トークン[0] <= 開始:
            文字列 = f'<span class="syntax-{トークン[2]}">{文字列}</span>'
        強調 = any(左 <= 開始 < 右 for 左, 右 in 文字差分)
        if 強調:
            文字列 = f'<span class="changed-text">{文字列}</span>'
        if 対象:
            空 = " empty" if not 文字列 else ""
            yield f'<span class="comment-range{空}" data-comments="{対象}">{文字列}</span>'
        elif 文字列:
            yield 文字列


def 構文範囲を列挙(行一覧, 言語, 側):
    if 言語 in 追加言語:
        yield from 追加言語の差分を色分け(list(行一覧), 言語, 側.lstrip("-") or "diff")
        return
    左状態 = 右状態 = 0
    for 種類, _, _, 本文 in 行一覧:
        範囲 = ()
        if 種類 == "項目":
            左状態 = 右状態 = 0
        elif 種類 != "空き":
            if 言語 == "SQL":
                if 種類 != "追加":
                    範囲, 左状態 = SQLを色分け(本文, 左状態)
                if 種類 != "削除":
                    右範囲, 右状態 = SQLを色分け(本文, 右状態)
                    if 側 != "-old":
                        範囲 = 右範囲
            elif 言語 == "VBA":
                範囲 = VBAを色分け(本文)
            elif 言語 == "JSON":
                範囲 = JSONを色分け(本文)
        yield tuple(sorted(範囲))


def 差分表のHTML(識別子, 行一覧, 元の行, 範囲別, 開始別, 文字差分, コメント一覧, コメントID, ブロック, 言語, 側=""):
    統合 = not 側
    種類名 = {"": "差分", "-old": "変更前", "-new": "変更後"}[側]
    区分 = ' inline-view' if 統合 else ''
    yield (
        f'<div class="table-wrap{区分}"><div class="code-actions">'
        '<button type="button" class="icon-button copy-code" aria-label="コード全体をコピー" data-hint="コード全体をコピー">'
        f'{svg("copy")}'
        f'</button></div><table aria-label="{種類名}">'
    )
    番号欄 = '<th scope="col">旧</th><th scope="col">新</th>' if 統合 else '<th scope="col" class="num">行</th>'
    符号欄 = '<th scope="col" aria-label="差分">±</th>'
    内容欄 = '<th scope="col">内容</th>'
    変更前 = 側 == "-old"
    見出し = 内容欄 + 符号欄 + 番号欄 if 変更前 else 番号欄 + 符号欄 + 内容欄
    yield f'<thead><tr>{見出し}</tr></thead><tbody>\n'
    表示行, 構文用の行 = tee(行一覧)
    行と構文 = zip(表示行, 元の行, 構文範囲を列挙(構文用の行, 言語, 側), strict=True)
    for 番号, ((種類, 旧番号, 新番号, 内容), 元, 構文) in enumerate(行と構文):
        行属性 = (
            f'id="{識別子}-row-{元 + 1}" data-diff-row="{元 + 1}" '
            if 統合 else f'data-source-row="{元 + 1}" ' if 元 is not None else ""
        )
        if 番号 in ブロック:
            行属性 += f'data-change-block="{ブロック[番号]}" '
            if ブロック.get(番号 - 1) != ブロック[番号]:
                行属性 += 'data-change-start '
        if not 統合:
            行属性 += f'data-aligned-row="{番号}" '
            if 番号 in 開始別:
                行属性 += 'class="has-marker" '
        座標 = f' data-before-line="{旧番号}" data-after-line="{新番号}"' if 統合 else ""
        yield f'<tr {行属性}data-kind="{状態名[種類]}"{座標}>'
        行番号欄 = "".join(f'<td class="num">{行番号}</td>'
                        for 行番号 in ((旧番号, 新番号) if 統合 else (旧番号 or 新番号,)))
        符号 = f'<td class="sign">{記号.get(種類, "")}</td>'
        if not 変更前:
            yield 行番号欄 + 符号
        yield '<td class="code"><code>'
        開始位置 = defaultdict(list)
        for 開始, 位置 in 開始別.get(番号, ()):
            if 位置 is not None:
                開始位置[開始].append(コメントID[位置])
        範囲 = 範囲別.get(番号, ())
        強調 = 文字差分.get(元, ())
        if 範囲 or 開始位置 or 強調 or 構文:
            yield from コードのHTML(内容, 範囲, 開始位置, 強調, 側, 構文)
        else:
            yield escape(内容)
        yield "</code>"
        if 統合:
            for _, 位置 in 開始別.get(番号, ()):
                yield コメントのHTML(コメントID[位置], 位置, コメント一覧[位置])
        yield "</td>"
        if 変更前:
            yield 符号 + 行番号欄
        yield "</tr>\n"
    yield "</tbody></table></div>"


# ブラウザーではコメントとして扱い、ExcelのHTML読込時だけ静的な表を表示する。
Excel開始 = '<!--<![endif]--><!--[if gte mso 9]>'
Excel終了 = '<![endif]--><!--[if !mso]><!-->'
Excel背景 = {"追加": "#e5f5ed", "削除": "#fdecef", "空き": "#edf0f4", "項目": "#eef3fa"}


def Excel文字(値):
    return escape(str(値)).replace("[", "&#91;").replace("--", "&#45;&#45;")


def Excel行(行, 構文, 旧側):
    種類, 旧, 新, 本文 = 行
    色 = Excel背景.get(種類, "#ffffff")
    番号 = f'<td bgcolor="{色}" align="right">{Excel文字(旧 or 新)}</td>'
    符号 = f'<td bgcolor="{色}" align="center">{記号.get(種類, "")}</td>'
    部分 = []
    開始 = 0
    for 左, 右, 分類 in 構文:
        部分.append(Excel文字(本文[開始:左]))
        部分.append(f'<font color="{ライト.get(分類, "#1c2d40")}">{Excel文字(本文[左:右])}</font>')
        開始 = 右
    部分.append(Excel文字(本文[開始:]))
    内容 = "".join(部分).replace("\t", "&nbsp;" * タブ桁数).replace("  ", "&nbsp;&nbsp;")
    値 = Excel文字(本文).replace("\t", "&#9;")
    コード = (f'<td bgcolor="{色}" x:str="{値}" style="mso-number-format:\\@;'
            f'font-family:Consolas;vertical-align:top">{内容}</td>')
    return コード + 符号 + 番号 if 旧側 else 番号 + 符号 + コード


def Excel差分表(整列, 言語):
    左右 = [整列.側の行(i) for i in range(2)]
    構文 = [構文範囲を列挙(整列.側の行(i), 言語, 側) for i, 側 in enumerate(("-old", "-new"))]
    yield '<tr bgcolor="#eef3fa"><th width="460">変更前</th><th width="30">±</th><th width="50">行</th>'
    yield '<th width="50">行</th><th width="30">±</th><th width="460">変更後</th></tr>\n'
    for 旧, 新, 左, 右 in zip(*左右, *構文, strict=True):
        yield "<tr>" + Excel行(旧, 左, True) + Excel行(新, 右, False) + "</tr>\n"


def 差分のHTML(識別子, 項目, コメント一覧, コメントID, 言語パス=None, 選択言語=None):
    パス = escape(項目.パス.as_posix())
    状態 = 状態名[項目.状態]
    # セルコメントの座標は同一セルを含む全行に対応する。
    行一覧 = list(項目.行を列挙(シート全行=any(位置.side == "diff" for 位置 in コメント一覧)))
    言語 = 選択言語 or (
        プレーン if 項目.種類 == "バイナリファイル"
        else 言語を判定(言語パス or 項目.パス, "\n".join(行[3][:512] for 行 in 行一覧[:100]))
    )
    追加 = sum(種類 == "追加" for 種類, *_ in 行一覧)
    削除 = sum(種類 == "削除" for 種類, *_ in 行一覧)
    状態表示 = "差分なし" if 項目.状態 == "同一" else 項目.状態
    コメント数 = (
        f'<b class="count-comment" title="コメント数">{len(コメント一覧)}</b>' if コメント一覧 else ""
    )
    yield Excel開始
    yield f'<tr><td colspan="6" bgcolor="#dce8f7" x:str><b>{Excel文字(項目.パス.as_posix())}　{状態表示}</b></td></tr>'
    yield Excel終了
    変更位置 = set(変更ブロック(行一覧))
    ブロック = {}
    for 番号, 行 in enumerate(行一覧):
        if 番号 in 変更位置:
            開始 = 番号
        if 行[0] in 変更の種類:
            ブロック[番号] = 開始
    操作 = '<div class="diff-controls"><span class="diff-end" role="status" hidden>差分は以上です</span>'
    表 = 項目.種類 == "Excelシート" or isinstance(項目.左, dict) or isinstance(項目.右, dict) or (言語パス or 項目.パス).suffix.lower() in (".csv", ".json", ".tsv")
    操作 += '<label><input class="only" type="checkbox"> 差分のみ表示</label>'
    ファイル印 = ""
    for 位置, コメント in コメント一覧.items():
        if 位置.side == "file":
            番号 = コメントID[位置]
            ファイル印 += (
                f'<span><button type="button" class="comment-marker" style="position:static" '
                f'id="{番号}-marker" data-comment="{番号}" aria-label="ファイル全体のコメント" '
                f'aria-controls="{番号}" aria-pressed="false">{svg("comment")}</button>'
                f'{コメントのHTML(番号, 位置, コメント)}</span>'
            )
    if 行一覧:
        操作 += (
            '<button type="button" class="copy-all" title="表示中の差分を行番号・記号・書式付きでコピー">'
            f'{svg("copy")}<span>全てコピー</span></button>'
            '<button type="button" class="icon-button diff-mode" '
            'aria-label="分割表示に切り替える" data-hint="分割表示に切り替える">'
            f'{svg("window-split")}{svg("window-maximize")}</button>'
        )
    操作 += (
            '<button type="button" class="icon-button next-diff" aria-label="次の差分へ" '
            'data-hint="次の差分へ&#10;ファイル一覧を一周するとお知らせします。">'
            f'{svg("arrow-down")}</button>'
            f'<button class="icon-button find-code" aria-label="検索" data-hint="検索">{svg("magnifying-glass")}</button>'
            f'<button class="icon-button detach" aria-label="別ウィンドウで開く" data-hint="別ウィンドウで開く">{svg("window-restore")}</button>'
            '</div>'
    )
    yield (
        f'<article id="{識別子}" data-view="{"table" if 表 else "code"}" data-path="{パス}" data-status="{状態}" data-type="{escape(項目.種類)}">\n'
        f'<header class="file-header"><div class="file-title"><h2>{パス}</h2>{ファイル印}</div><span class="counts">'
        f"{escape(項目.種類)} ・ {状態表示}"
        f' <b class="count-add" title="コード追加">+{追加}</b> <b class="count-del" title="コード削除">−{削除}</b>{コメント数}</span>{操作}</header>\n'
    )
    if 項目.種類 == "Excelシート" and (項目.左 is not None or 項目.右 is not None):
        yield data_block("sheet-values", [項目.左, 項目.右])
    if 項目.注記:
        yield f'<p class="notice file-note">{escape(項目.注記)}</p>\n'
    if not 行一覧:
        if not 項目.注記:
            yield '<p class="notice">表示する内容はありません。</p>'
        yield '</article>\n'
        return
    範囲別, 開始別 = defaultdict(list), defaultdict(list)
    設置済み = set()
    コメント位置 = {コメントID[位置]: 位置 for 位置 in コメント一覧}
    for 位置, 行, 開始, 終了 in コメント範囲を割り当て(行一覧, コメント一覧):
        側の行 = 行 if 位置.side == "diff" else 行一覧[行 - 1][1 if 位置.side == "old" else 2]
        if 開始 != 終了 or 側の行 != 位置.end_line or 側の行 == 位置.line:
            範囲別[行 - 1].append((開始, 終了, コメントID[位置]))
        if 位置 not in 設置済み:
            開始別[行 - 1].append((開始, 位置))
            設置済み.add(位置)
    整列 = 差分を整列(行一覧, 項目)
    yield Excel開始
    yield from Excel差分表(整列, 言語)
    yield Excel終了
    yield from 差分表のHTML(識別子, 行一覧, range(len(行一覧)), 範囲別, 開始別, 整列.文字差分,
                     コメント一覧, コメントID, ブロック, 言語)
    yield '<div class="split-view" hidden>'
    元の行 = [整列.元の行(列) for 列 in range(2)]
    行の組 = list(zip(*元の行, strict=True))
    左右ブロック = {番号: 次 for 番号, 組 in enumerate(行の組)
              if (次 := next((ブロック[元] for 元 in 組 if 元 in ブロック), None)) is not None}
    for 列, (側, 見出し) in enumerate((("old", "変更前"), ("new", "変更後"))):
        yield f'<section class="split-pane" data-side="{側}"><h3>{見出し}</h3>'
        側の範囲, 側の開始 = defaultdict(list), defaultdict(list)
        for 番号, 組 in enumerate(行の組):
            元 = 組[列]
            側の範囲[番号] = [
                範囲 for 範囲 in 範囲別.get(元, ()) if コメント位置[範囲[2]].side in ("diff", 側)
            ]
            for 開始, 位置 in 開始別.get(元, ()):
                優先側 = "new" if 組[1] == 元 else "old"
                if 位置.side == 側 or 位置.side == "diff" and 優先側 == 側:
                    側の開始[番号].append((開始, 位置))
            if any(開始別.get(行) for 行 in 組) and not 側の開始[番号]:
                側の開始[番号].append((0, None))
        yield from 差分表のHTML(識別子, 整列.側の行(列), 元の行[列],
                         側の範囲, 側の開始, 整列.文字差分, コメント一覧, コメントID, 左右ブロック, 言語, "-" + 側)
        yield '</section>'
    yield '</div></article>\n'


@dataclass(frozen=True)
class 比較HTML情報:
    タイトル: str
    基準: str
    対象: str
    補足: tuple[tuple[str, str], ...] = ()
    復元データ: dict | None = None


def 比較HTMLファイル名(日時=None):
    作成日時 = datetime.fromisoformat(日時 or 比較日時を取得()).astimezone(日本時間)
    return f"比較データ_{作成日時:%Y%m%d_%H%M%S}.html"


def 比較本文を出力(出力, 記録, 基準, 対象, 全件, 選択, 接頭辞, 表示, *, レポート=None, 絞込出力=False, 差分=None, 言語設定=None):
    from .file_compare import ファイル内容

    左, 右 = 記録.結果[基準], 記録.結果[対象]
    失敗 = "失敗" in (左.状態, 右.状態)
    ファイル = {} if 失敗 else 差分一覧を取得(記録, 基準, 対象) if 差分 is None else 差分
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
    if 絞込出力:
        基準の診断 = 対象の診断 = ""
    更新表示 = []
    for 自分, 相手 in ((左.更新日時, 右.更新日時), (右.更新日時, 左.更新日時)):
        色 = ""
        if 自分 and 相手 and 自分 != 相手:
            色 = "older" if datetime.fromisoformat(自分).timestamp() < datetime.fromisoformat(相手).timestamp() else "newer"
        更新表示.append(f'<small class="processing-note">最終更新日：<span class="{色}">{日本日時を表示(自分)}</span></small>' if 自分 else "")
    コメント別 = {パス: 記録.ファイルのコメント(基準, 対象, パス) for パス in ファイル}
    コメント非表示 = "" if any(コメント別.values()) else " hidden"
    非表示 = "" if 表示 else " hidden"
    タイトル = レポート.タイトル if レポート else "比較結果"
    表示種別 = ' class="text-only"' if 記録.モード == "テキスト比較" else ""
    基準名, 対象名 = (レポート.基準, レポート.対象) if レポート else (str(左.パス), str(右.パス))
    出力.write(Excel開始 + '<table xmlns:x="urn:schemas-microsoft-com:office:excel" border="0">'
             f'<tr><td colspan="3" x:str>基準　{Excel文字(基準名)}</td>'
             f'<td colspan="3" x:str>比較対象　{Excel文字(対象名)}</td></tr>' + Excel終了)
    補足 = "".join(f"<dt>{escape(名前)}</dt><dd>{escape(値)}</dd>" for 名前, 値 in レポート.補足) if レポート else ""
    出力.write(
        f'<div{表示種別} data-prefix="{接頭辞}" data-initial-file="{初期表示}"{非表示}>'
        f'<header class="report"><h1>{escape(タイトル)}</h1><dl>'
        f"<dt>基準</dt><dd>{escape(基準名)}{更新表示[0]}{基準の診断}</dd>"
        f"<dt>比較対象</dt><dd>{escape(対象名)}{更新表示[1]}{対象の診断}</dd>{補足}"
        f"<dt>比較日時</dt><dd>{日時表示}</dd></dl>"
        f'<div class="report-actions"{コメント非表示}><button id="{接頭辞}open-comments" aria-controls="{接頭辞}comment-sidebar" '
        'aria-expanded="false">コメント一覧</button><div class="comment-settings">'
        f'<button id="{接頭辞}open-comment-options" aria-controls="{接頭辞}comment-options" '
        'aria-expanded="false">コメント設定</button>'
        f'<div class="settings-body" id="{接頭辞}comment-options" hidden>'
        f'<button id="{接頭辞}pin-comments">全てのコメントを表示</button>'
        f'<button id="{接頭辞}unpin-comments">全てのコメントを非表示</button>'
        f'<label><input type="checkbox" id="{接頭辞}hide-comment-icons"> コメントアイコンを非表示</label>'
        '</div></div></div></header>\n<main>\n'
    )
    rows = [(str(path), state, note) for item in (左, 右)
            for path, state, note in item.処理明細 or ((item.パス, item.状態, item.診断),)]
    if 絞込出力:
        # 処理明細と診断には非表示のパスが含まれるため比較元の概要だけを残す。
        rows = [(str(item.パス), item.状態, "") for item in (左, 右)]
    出力.write(data_block("process-results", rows))
    sources = 元ファイルの一覧(ファイル, 左, 右, 記録.モード, 記録.ファイル対応.get((基準, 対象)))
    出力.write(data_block("source-info", {
        識別子[key]: [kind, path.as_posix(), date.isoformat() if date else None, size]
        for key, ((kind, path), date, size) in sources.items()
    }))
    # 目次はHTMLソース内のJSONだけに置く。通常の画面には既存のファイル一覧を表示する。
    目次 = [
        {"id": 識別子[パス], "path": パス.as_posix(), "status": 状態名[項目.状態]}
        for パス, 項目 in ファイル.items()
    ]
    目次JSON = json.dumps(目次, ensure_ascii=False).replace("<", "\\u003c")
    出力.write(f'<script type="application/json" id="{接頭辞}file-index" data-file-index>{目次JSON}</script>\n')
    出力.write(
        '<nav aria-label="ファイル一覧"><div class="list-header"><h2>ファイル</h2>'
        f'<label><input id="{接頭辞}show-all" type="checkbox" disabled{" checked" if 全件 else ""}> '
        f'全てのファイルを表示</label></div><ol id="{接頭辞}files">\n'
    )
    for 項目 in ファイル.values():
        説明 = next((c.text for ref, c in コメント別[項目.パス].items() if ref.side == "file"), "")
        ヒント = f' data-note="{escape(説明)}"' if 説明 else ""
        字, 色 = ("", "") if 記録.モード == "SQL" else ファイル種別(項目.パス)
        種別印 = f'<i class="type-icon" style="background:{色}">{escape(字)}</i>' if 字 else ""
        印 = (
            '<span class="file-comment" role="img" aria-label="コメントあり">'
            f'{svg("comment")}</span>'
            if コメント別[項目.パス]
            else ""
        )
        出力.write(
            f'<li data-status="{状態名[項目.状態]}"><a href="#{識別子[項目.パス]}"{ヒント}>'
            f'{種別印}<span class="path">{escape(一覧の表示名(項目))}</span>{印}'
            f'<span class="status" title="{escape(項目.状態)}">{"同一" if 項目.状態 == "同一" else 項目.状態}</span></a></li>\n'
        )
    案内 = "処理に失敗した対象があるため比較できません。" if 失敗 else "表示する差分はありません。"
    非表示 = " hidden" if ファイル else ""
    出力.write(
        f'</ol></nav>\n<section aria-label="差分" class="diff-workspace"><div class="diff-files">'
        f'<p id="{接頭辞}empty" class="notice"{非表示}>{案内}</p>\n'
    )
    相対パス = {パス.as_posix(): パス for パス in ファイル}
    全コメント = sorted(
        (位置 for 一覧 in コメント別.values() for 位置 in 一覧),
        key=lambda 位置: (位置.path, 位置.line, 位置.start_column or 0, 位置.side),
    )
    コメントID = {位置: f"{接頭辞}comment-{番号}" for 番号, 位置 in enumerate(全コメント, 1)}
    for 項目 in ファイル.values():
        コメント一覧 = コメント別[項目.パス]
        言語パス = (右.パス if 項目.右 is not None else 左.パス) if 項目.パス == ファイル内容 else None
        言語 = (言語設定 or {}).get(言語パス or 項目.パス, 記録.テキスト言語)
        出力.writelines(差分のHTML(識別子[項目.パス], 項目, コメント一覧, コメントID, 言語パス, 言語))
    出力.write(Excel開始 + "</table>" + Excel終了)
    出力.write(
        f'<button type="button" id="{接頭辞}back-to-top" class="back-to-top" '
        f'aria-label="ページの先頭へ戻る" data-hint="ページの先頭へ戻る" hidden>{上矢印}</button>'
        f'</div><canvas id="{接頭辞}minimap" class="diff-minimap" tabindex="0" role="group" '
        f'aria-label="差分のミニマップ。クリックまたは矢印キーで移動" title="左の赤は削除、右の緑は追加、黄色はコメント" hidden></canvas>'
        f'<canvas id="{接頭辞}minimap-old" class="diff-minimap" tabindex="0" role="group" '
        'aria-label="変更前のミニマップ。クリックまたは矢印キーで移動" hidden></canvas>'
        f'<canvas id="{接頭辞}minimap-new" class="diff-minimap" tabindex="0" role="group" '
        'aria-label="変更後のミニマップ。クリックまたは矢印キーで移動" hidden></canvas>'
        f'</section><aside id="{接頭辞}comment-sidebar" class="comment-sidebar" aria-label="コメント一覧" hidden>'
        f'<div id="{接頭辞}comment-resize" class="sidebar-resize" role="separator" aria-orientation="vertical" '
        'aria-label="コメント一覧の幅" tabindex="0"></div><header class="sidebar-header">'
        f'<button id="{接頭辞}close-comments" class="icon-button" aria-label="コメント一覧を閉じる" '
        'data-hint="コメント一覧を閉じる">'
        f'{svg("xmark")}</button><h2>コメント一覧</h2>'
        f'<b class="count-comment" title="コメント数">{len(全コメント)}</b></header>'
        '<ol class="sidebar-list">'
    )
    for 位置 in 全コメント:
        パス = 相対パス[位置.path]
        コメント = コメント別[パス][位置]
        抜粋 = escape(" ".join(コメント.text.split()))
        ファイル名, 記入者 = escape(パス.name), escape(コメント.user_id)
        日時 = 日本日時を表示(コメント.created_at)
        出力.write(
            f'<li><a href="#{コメントID[位置]}" title="{抜粋}" aria-label="{抜粋}">{抜粋}</a>'
            f'<small title="{ファイル名} · {記入者} · {日時}"><span>{ファイル名}</span><span>· {記入者}</span>'
            f'<time datetime="{escape(コメント.created_at)}">· {日時}</time></small></li>'
        )
    if not 全コメント:
        出力.write('<li class="notice">コメントはありません。</li>')
    出力.write("</ol></aside></main></div>\n")


def 現在の比較をHTML保存(パス, 記録, 基準, 対象, *, 全件=False, 選択=None, 他の対象=(), レポート=None, 絞込出力=False, 差分=None, accent="#0065ce", 表示既定=(True, False), 言語設定=None):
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
    メタ情報["navigation"] = {
        "file_index": "script[data-file-index]",
        "file_anchor": "article[data-path]",
        "row_anchor": "<file-id>-row-<1-based-diff-row>",
        "comment_anchor": "aside.line-comment",
        "coordinates": {"diff": "data-diff-row", "old": "data-before-line", "new": "data-after-line",
                        "line_base": 1, "column_base": 0, "column_unit": "Unicode code points",
                        "end_column": "exclusive"},
    }
    if 他の対象:
        メタ情報["targets"] = [str(記録.結果[番号].パス) for 番号 in 対象一覧]
    if レポート:
        メタ情報.update(base=レポート.基準, target=レポート.対象, details=dict(レポート.補足))
    JSON = json.dumps(メタ情報, ensure_ascii=False, indent=2).replace("<", "\\u003c")
    タイトル = レポート.タイトル if レポート else "比較結果"
    with ファイルを書き出す(パス) as 出力:
        出力.write(
            '<!doctype html>\n<html lang="ja">\n<head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>VBA2SRC {escape(タイトル)}</title>"
            f'<script id="comparison-metadata" type="application/json">\n{JSON}\n</script>'
            f"<style>:root{{--tab-size:{タブ桁数}}}{スタイル}{構文色のCSS}{style(accent)}</style></head>\n<body data-table='{int(表示既定[0])}' data-code='{int(表示既定[1])}'><!--[if !mso]><!-->"
        )
        if レポート and レポート.復元データ:
            for key, value in レポート.復元データ.items():
                payload = json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")
                出力.write(f'<script id="{escape(key)}" type="application/json">{payload}</script>')
        if 他の対象:
            出力.write('<label class="report-target">比較対象を切り替え<select id="comparison-target">')
            for 番号 in 対象一覧:
                出力.write(f"<option>{escape(str(記録.結果[番号].パス))}</option>")
            出力.write("</select></label>")
        for 順序, 番号 in enumerate(対象一覧):
            接頭辞 = f"pair-{順序 + 1}-" if 他の対象 else ""
            比較本文を出力(出力, 記録, 基準, 番号, 全件, 選択, 接頭辞, 順序 == 0, レポート=レポート, 絞込出力=絞込出力, 差分=差分, 言語設定=言語設定 if 番号 == 対象 else None)
        scripts = asset("grid.js") + asset("compare.js") + 操作
        出力.write(f"\n<script>{scripts}</script>\n<!--<![endif]--></body></html>\n")
