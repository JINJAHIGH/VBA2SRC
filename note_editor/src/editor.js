import { Editor, Node as TiptapNode, mergeAttributes } from '@tiptap/core'
import StarterKit from '@tiptap/starter-kit'
import { Placeholder } from '@tiptap/extensions'
import { TableKit } from '@tiptap/extension-table'
import TaskList from '@tiptap/extension-task-list'
import TaskItem from '@tiptap/extension-task-item'
import { Details, DetailsSummary, DetailsContent } from '@tiptap/extension-details'
import Image from '@tiptap/extension-image'
import CodeBlockLowlight from '@tiptap/extension-code-block-lowlight'
import { NodeSelection, TextSelection } from '@tiptap/pm/state'
import { closeHistory } from '@tiptap/pm/history'
import { createLowlight } from 'lowlight'
import python from 'highlight.js/lib/languages/python'
import sql from 'highlight.js/lib/languages/sql'
import vbnet from 'highlight.js/lib/languages/vbnet'
import json from 'highlight.js/lib/languages/json'
import xml from 'highlight.js/lib/languages/xml'
import powershell from 'highlight.js/lib/languages/powershell'

const $ = id => document.getElementById(id)
const lowlight = createLowlight({ python, sql, vb: vbnet, json, xml, powershell })
const languages = { text: 'プレーンテキスト', vb: 'VBA', sql: 'SQL Server', python: 'Python', json: 'JSON', xml: 'XML', powershell: 'PowerShell' }
let editor, bridge, assets = {}, generation = 0, revision = 0, savedJSON = '', loading = false
let hovered = null, dragBlock = null, dropTarget = null, menuItems = [], menuIndex = 0, menuMode = '', menuQuery = '', slashRange = null, dismissedSlash = null
let imagePosition = null, toastTimer, currentPath = '', warning = ''
const blank = () => ({ type: 'doc', content: [{ type: 'pageTitle' }, { type: 'paragraph' }] })

function el(tag, cls, text) { const item = document.createElement(tag); if (cls) item.className = cls; if (text !== undefined) item.textContent = text; return item }
function button(text, title, action) { const item = el('button', '', text); item.type = 'button'; item.title = title; item.onclick = action; return item }
function toast(text) { $('toast').textContent = text; $('toast').hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { $('toast').hidden = true }, 3500) }
function place(panel, x, y, above = false) { panel.hidden = false; const r = panel.getBoundingClientRect(); panel.style.left = `${Math.max(8, Math.min(x, innerWidth - r.width - 10))}px`; panel.style.top = `${Math.max(48, Math.min(above ? y - r.height - 8 : y, innerHeight - r.height - 10))}px` }
function sendAction(action) { closeMenu(); if (bridge) bridge.action(action); else toast('デスクトップ版で利用できます') }
function dirtyState() { return JSON.stringify(editor.getJSON()) !== savedJSON }
function updateStatus() { $('crumb').textContent = editor.state.doc.firstChild.textContent || '無題'; $('status').textContent = dirtyState() ? '未保存の変更' : currentPath ? '保存済み' : 'ローカルのページ'; $('status').title = currentPath; if (bridge) bridge.changed(dirtyState()) }
function setDocAttr(name, value) { const tr = editor.state.tr.setDocAttribute(name, value); editor.view.dispatch(closeHistory(tr)); applyPageStyle() }
function applyPageStyle() { const attrs = editor.state.doc.attrs; $('paper').classList.toggle('wide', !!attrs.wide); $('paper').classList.toggle('small', !!attrs.small); $('editor').style.fontFamily = attrs.font === 'serif' ? 'Georgia, "Yu Mincho", serif' : attrs.font === 'mono' ? 'Consolas, "Yu Gothic UI", monospace' : ''; $('emoji').hidden = !attrs.icon; $('emoji').textContent = attrs.icon || ''; $('add-icon').hidden = !!attrs.icon }

const Root = TiptapNode.create({ name: 'doc', topNode: true, content: 'pageTitle block+', addAttributes() { return { icon: { default: '' }, wide: { default: false }, small: { default: false }, font: { default: 'sans' } } } })
const PageTitle = TiptapNode.create({
  name: 'pageTitle', priority: 1000, content: 'inline*', marks: '', defining: true,
  parseHTML: () => [{ tag: 'h1[data-page-title]' }], renderHTML: ({ HTMLAttributes }) => ['h1', mergeAttributes(HTMLAttributes, { 'data-page-title': '', class: 'page-title' }), 0],
  addKeyboardShortcuts() { return { Enter: () => { if (this.editor.state.selection.$from.parent.type.name !== 'pageTitle') return false; const pos = this.editor.state.doc.firstChild.nodeSize; return this.editor.chain().insertContentAt(pos, { type: 'paragraph' }).setTextSelection(pos + 1).run() } } },
})
const RawBlock = TiptapNode.create({ name: 'rawBlock', group: 'block', content: 'text*', marks: '', code: true, defining: true, parseHTML: () => [{ tag: 'pre[data-raw]' }], renderHTML: () => ['pre', { 'data-raw': '', class: 'raw-block' }, 0] })

const NoteImage = Image.extend({
  addAttributes() { return { ...this.parent?.(), width: { default: 600 }, alt: { default: '' } } },
  addNodeView() { return ({ node, getPos, editor: ed }) => {
    let current = node
    const dom = el('figure', 'image-block'); dom.contentEditable = 'false'
    const img = el('img'); img.draggable = false
    const handle = el('span', 'resize-handle'); handle.title = 'ドラッグして幅を変更'
    const controls = el('div', 'image-actions')
    const caption = el('input', 'image-caption'); caption.placeholder = 'キャプションを追加'; caption.setAttribute('aria-label', '画像の代替テキスト')
    const width = el('input'); width.type = 'number'; width.min = 48; width.max = 4096; width.setAttribute('aria-label', '画像の幅')
    const commit = attrs => { const pos = getPos(); if (typeof pos === 'number') ed.view.dispatch(closeHistory(ed.state.tr.setNodeMarkup(pos, undefined, { ...current.attrs, ...attrs }))) }
    caption.onchange = () => commit({ alt: caption.value }); width.onchange = () => commit({ width: Math.max(48, Math.min(4096, Number(width.value) || 600)) })
    controls.append(button('複製', '画像を複製', () => { const pos = getPos(); ed.chain().focus().insertContentAt(pos + current.nodeSize, current.toJSON()).run() }), width)
    handle.onpointerdown = event => { event.preventDefault(); const startX = event.clientX, startWidth = dom.getBoundingClientRect().width; handle.setPointerCapture(event.pointerId); handle.onpointermove = move => { dom.style.width = `${Math.max(48, Math.min(dom.parentElement.clientWidth, startWidth + move.clientX - startX))}px` }; handle.onpointerup = () => { commit({ width: Math.round(dom.getBoundingClientRect().width) }); handle.onpointermove = handle.onpointerup = null }; handle.onpointercancel = () => { dom.style.width = `${current.attrs.width}px`; handle.onpointermove = handle.onpointerup = null } }
    const missing = el('div', 'image-missing', '外部画像 · ファイルから挿入すると埋め込めます')
    function refresh() { const uri = assets[current.attrs.src] || (/^data:image\/(png|jpeg);base64,/.test(current.attrs.src || '') ? current.attrs.src : ''); img.hidden = !uri; missing.hidden = !!uri; if (uri) img.src = uri; img.alt = current.attrs.alt || ''; dom.style.width = `${current.attrs.width || 600}px`; width.value = current.attrs.width || 600; caption.value = current.attrs.alt || '' }
    dom.append(img, missing, controls, handle, caption); refresh()
    return { dom, update(next) { if (next.type !== node.type) return false; current = next; refresh(); return true }, stopEvent: event => event.target !== img && event.target !== dom, ignoreMutation: () => true }
  } },
}).configure({ allowBase64: true })

const NoteCode = CodeBlockLowlight.extend({
  addAttributes() { return { ...this.parent?.(), lines: { default: false }, wrap: { default: false } } },
  addNodeView() { return ({ node, getPos, editor: ed }) => {
    let current = node
    const dom = el('div', 'code-block'), bar = el('div', 'code-bar'), select = el('select'), actions = el('div', 'code-actions'), content = el('div', 'code-content'), numbers = el('div', 'line-numbers'), pre = el('pre'), code = el('code')
    bar.contentEditable = 'false'; numbers.contentEditable = 'false'; numbers.setAttribute('aria-hidden', 'true'); select.setAttribute('aria-label', 'コードの言語')
    for (const [id, name] of Object.entries(languages)) { const option = el('option', '', name); option.value = id; select.append(option) }
    const commit = attrs => ed.view.dispatch(closeHistory(ed.state.tr.setNodeMarkup(getPos(), undefined, { ...current.attrs, ...attrs })))
    select.onchange = () => commit({ language: select.value })
    actions.append(button('行番号', '行番号を表示', () => commit({ lines: !current.attrs.lines })), button('折り返し', 'コードを折り返す', () => commit({ wrap: !current.attrs.wrap })), button('コピー', 'コードをコピー', () => { if (bridge) bridge.copyText(current.textContent); else navigator.clipboard?.writeText(current.textContent); toast('コードをコピーしました') }))
    bar.append(select, actions); pre.append(code); content.append(numbers, pre); dom.append(bar, content)
    function refresh() { select.value = current.attrs.language || 'text'; numbers.hidden = !current.attrs.lines; numbers.textContent = current.textContent.split('\n').map((_, i) => i + 1).join('\n'); dom.classList.toggle('wrap', !!current.attrs.wrap) }
    refresh()
    return { dom, contentDOM: code, update(next) { if (next.type !== node.type) return false; current = next; refresh(); return true }, stopEvent: event => bar.contains(event.target), ignoreMutation: mutation => mutation.type !== 'selection' && !code.contains(mutation.target) }
  } },
}).configure({ lowlight, defaultLanguage: 'text', enableTabIndentation: true })

const blockChoices = [
  ['text', 'テキスト', '通常のテキストを入力します。', 'T', 'text paragraph テキスト'],
  ['h1', '見出し1', '大きなセクション見出し。', 'H₁', 'heading h1 見出し1'],
  ['h2', '見出し2', '中くらいのセクション見出し。', 'H₂', 'heading h2 見出し2'],
  ['h3', '見出し3', '小さなセクション見出し。', 'H₃', 'heading h3 見出し3'],
  ['task', 'ToDoリスト', 'チェックボックスでタスクを管理。', '☑', 'todo task check チェック'],
  ['bullet', '箇条書きリスト', 'シンプルな箇条書き。', '≡', 'bullet list 箇条書き'],
  ['number', '番号付きリスト', '番号で順番を付けます。', '1.', 'ordered list 番号'],
  ['toggle', 'トグルリスト', '中のブロックを折りたたみます。', '▸', 'toggle details トグル 折りたたみ'],
  ['quote', '引用', '引用文を目立たせます。', '❞', 'quote 引用'],
  ['divider', '区切り線', 'ブロックを視覚的に分けます。', '―', 'divider horizontal 区切り'],
  ['table', 'テーブル', 'シンプルな表を追加します。', '▦', 'table テーブル 表'],
  ['image', '画像', 'PNG・JPEGを追加します。', '▧', 'image picture 画像'],
  ['code', 'コード', 'コードを読みやすく表示します。', '<>', 'code コード sql python vba'],
]

function closeMenu() { $('menu').hidden = true; menuMode = ''; menuItems = []; slashRange = null }
function renderMenu(items, title, x, y, { compact = false, input = false } = {}) {
  const menu = $('menu'); menu.replaceChildren(); menuItems = items; menuIndex = Math.min(menuIndex, Math.max(0, items.length - 1))
  menu.append(el('div', 'menu-heading', title))
  if (input) { const search = el('input', 'menu-input'); search.placeholder = 'ブロックを検索…'; search.value = menuQuery; search.oninput = () => { menuQuery = search.value; menuIndex = 0; showChoices(x, y, true) }; menu.append(search) }
  items.forEach((item, i) => { const row = button('', '', () => item.run()); row.className = `menu-item${compact ? ' compact' : ''}${i === menuIndex ? ' active' : ''}`; row.setAttribute('role', 'option'); row.setAttribute('aria-selected', String(i === menuIndex)); row.append(el('span', 'menu-icon', item.icon || '')); const label = el('span'); label.append(el('strong', '', item.label)); if (item.description && !compact) label.append(el('small', '', item.description)); row.append(label); if (item.shortcut) row.append(el('span', 'menu-shortcut', item.shortcut)); row.onmouseenter = () => { menuIndex = i; highlightMenu() }; row.onmousedown = event => event.preventDefault(); menu.append(row) })
  if (!items.length) menu.append(el('div', 'menu-heading', '一致するブロックがありません'))
  menu.append(el('div', 'menu-footer', '↑↓ 移動　 Enter 選択　 Esc 閉じる'))
  menu.setAttribute('role', 'listbox'); place(menu, x, y)
  if (input) { const search = menu.querySelector('input'); search.focus(); search.setSelectionRange(search.value.length, search.value.length) }
}
function highlightMenu() { $('menu').querySelectorAll('.menu-item').forEach((row, i) => { row.classList.toggle('active', i === menuIndex); row.setAttribute('aria-selected', String(i === menuIndex)); if (i === menuIndex) row.scrollIntoView({ block: 'nearest' }) }) }
function showChoices(x, y, input = false) { const q = menuQuery.toLowerCase(); renderMenu(blockChoices.filter(c => (c[1] + c[4]).toLowerCase().includes(q)).map(c => ({ label: c[1], description: c[2], icon: c[3], run: () => chooseBlock(c[0]) })), '基本ブロック', x, y, { input }) }
function chooseBlock(kind) {
  const range = slashRange && { ...slashRange }; closeMenu()
  let chain = editor.chain().focus()
  if (range) chain = chain.deleteRange(range)
  chain.run()
  if (kind === 'image') { imagePosition = editor.state.selection.from; $('image-file').click(); return }
  if (kind === 'text') editor.chain().focus().clearNodes().setParagraph().run()
  else if (/^h[123]$/.test(kind)) editor.chain().focus().clearNodes().setHeading({ level: Number(kind[1]) }).run()
  else if (kind === 'bullet') editor.chain().focus().toggleBulletList().run()
  else if (kind === 'number') editor.chain().focus().toggleOrderedList().run()
  else if (kind === 'task') editor.chain().focus().toggleTaskList().run()
  else if (kind === 'quote') editor.chain().focus().toggleBlockquote().run()
  else if (kind === 'code') editor.chain().focus().setCodeBlock({ language: 'text' }).run()
  else if (kind === 'divider') editor.chain().focus().setHorizontalRule().run()
  else if (kind === 'table') editor.chain().focus().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()
  else if (kind === 'toggle') editor.chain().focus().setDetails().run()
  editor.view.dispatch(closeHistory(editor.state.tr)); updateOverlays()
}
function checkSlash() {
  if (editor.view.composing || document.activeElement !== editor.view.dom || !editor.state.selection.empty) return
  const { $from } = editor.state.selection
  if (!['paragraph', 'heading'].includes($from.parent.type.name)) return
  const before = $from.parent.textBetween(0, $from.parentOffset, '\n')
  const match = /^\/([^\n]{0,60})$/.exec(before)
  if (!match || $from.parentOffset !== $from.parent.content.size) { if (menuMode === 'slash') closeMenu(); return }
  const signature = `${$from.start()}:${before}`
  if (signature === dismissedSlash) return
  if (menuMode !== 'slash' || menuQuery !== match[1]) menuIndex = 0
  menuMode = 'slash'; menuQuery = match[1]; slashRange = { from: $from.start(), to: $from.pos }
  const rect = editor.view.coordsAtPos($from.pos); showChoices(rect.left, rect.bottom + 8)
}

function linkMenu() {
  const selection = { from: editor.state.selection.from, to: editor.state.selection.to }; const rect = editor.view.coordsAtPos(selection.from)
  closeMenu(); menuMode = 'link'; const menu = $('menu'); menu.replaceChildren(el('div', 'menu-heading', 'リンク先'))
  const input = el('input', 'menu-input'); input.placeholder = 'https://example.com'; input.value = editor.getAttributes('link').href || ''; menu.append(input)
  function apply() { const value = input.value.trim(); if (value && !/^(https?:|mailto:)/i.test(value)) { toast('https://、http://、mailto: のリンクを入力してください'); return } closeMenu(); const chain = editor.chain().focus().setTextSelection(selection).extendMarkRange('link'); if (value) chain.setLink({ href: value }).run(); else chain.unsetLink().run() }
  menu.append(button('適用', 'リンクを適用', apply), button('リンクを解除', 'リンクを解除', () => { input.value = ''; apply() })); input.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); apply() } }; place(menu, rect.left, rect.bottom + 8); input.focus(); input.select()
}

function format(kind) { if (kind === 'link') { linkMenu(); return } if (kind === 'type') { const rect = $('bubble').getBoundingClientRect(); menuMode = 'convert'; menuQuery = ''; showChoices(rect.left, rect.bottom + 6, true); return } const commands = { bold: 'toggleBold', italic: 'toggleItalic', underline: 'toggleUnderline', strike: 'toggleStrike', code: 'toggleCode' }; editor.chain().focus()[commands[kind]]().run() }
document.querySelectorAll('[data-format]').forEach(item => { item.onmousedown = e => e.preventDefault(); item.onclick = () => format(item.dataset.format) })

function updateOverlays() {
  if (!editor || loading) return
  const { selection } = editor.state
  const bubble = $('bubble'); bubble.hidden = true; $('table-tools').hidden = true
  if (!selection.empty && !(selection instanceof NodeSelection) && !editor.isActive('codeBlock') && !editor.isActive('rawBlock') && selection.$from.parent.type.name !== 'pageTitle' && !editor.view.composing) {
    const a = editor.view.coordsAtPos(selection.from), b = editor.view.coordsAtPos(selection.to)
    place(bubble, b.right + 14, b.bottom + 8)
    document.querySelectorAll('[data-format]').forEach(item => item.setAttribute('aria-pressed', String(editor.isActive(item.dataset.format))))
  }
  if (editor.isActive('table') && menuMode === '') {
    const cell = editor.view.domAtPos(selection.from).node.parentElement?.closest('td,th'), table = cell?.closest('table')
    if (table) { const r = table.getBoundingClientRect(); place($('table-tools'), r.left, r.top, true) }
  }
  checkSlash()
}

function hoveredBlock(target) {
  let dom = target.closest('.code-block,.image-block,.tableWrapper,summary,p,h1,h2,h3,li,blockquote,hr,pre')
  if (!dom || !editor.view.dom.contains(dom) || dom.classList.contains('page-title')) return null
  if (dom.closest('.tableWrapper')) dom = dom.closest('.tableWrapper')
  else if (dom.closest('.code-block')) dom = dom.closest('.code-block')
  else if (dom.tagName === 'SUMMARY') dom = dom.closest('[data-type=details]')
  else if (dom.parentElement.tagName === 'LI') dom = dom.parentElement
  else if (dom.parentElement.parentElement?.matches('li[data-checked]')) dom = dom.parentElement.parentElement
  let found = null
  editor.state.doc.descendants((node, pos) => { if (found) return false; if (node.isBlock && editor.view.nodeDOM(pos) === dom) { found = { node, pos, dom }; return false } })
  return found
}
function showHandle(target) { if (dragBlock || menuMode) return; const block = hoveredBlock(target); if (!block) { if (!target.closest('#handles')) $('handles').hidden = true; return } hovered = block; const rect = block.dom.getBoundingClientRect(); $('handles').hidden = false; $('handles').style.left = `${rect.left - 50}px`; $('handles').style.top = `${Math.max(46, rect.top)}px` }
function moveBlock(direction) {
  if (!hovered) return; const { pos, node } = hovered, $pos = editor.state.doc.resolve(pos), parent = $pos.parent, index = $pos.index(); if ((direction < 0 && index === 0) || (direction > 0 && index >= parent.childCount - 1)) return
  const neighbor = parent.child(index + direction); if (neighbor.type.name === 'pageTitle') return
  const target = direction < 0 ? pos - neighbor.nodeSize : pos + neighbor.nodeSize
  try { editor.view.dispatch(closeHistory(editor.state.tr.delete(pos, pos + node.nodeSize).insert(target, node))); closeMenu(); $('handles').hidden = true } catch { toast('この位置には移動できません') }
}
function blockMenu() {
  if (!hovered) return
  const rect = hovered.dom.getBoundingClientRect(); menuMode = 'block'; menuIndex = 0
  const canConvert = ['paragraph', 'heading', 'codeBlock', 'blockquote', 'listItem', 'taskItem'].includes(hovered.node.type.name)
  renderMenu([
    ...(canConvert ? [{ icon: '↳', label: 'ブロックタイプの変換', run: () => { editor.view.dispatch(editor.state.tr.setSelection(TextSelection.near(editor.state.doc.resolve(hovered.pos + 1)))); menuMode = 'convert'; menuQuery = ''; showChoices(rect.left, rect.top + 28, true) } }] : []),
    { icon: '⧉', label: '複製', shortcut: 'Ctrl+D', run: () => { const { pos, node } = hovered; editor.chain().focus().insertContentAt(pos + node.nodeSize, node.toJSON()).run(); closeMenu() } },
    { icon: '↑', label: '上へ移動', run: () => moveBlock(-1) },
    { icon: '↓', label: '下へ移動', run: () => moveBlock(1) },
    { icon: '⌫', label: '削除', shortcut: 'Del', run: () => { const { pos, node } = hovered; editor.chain().focus().deleteRange({ from: pos, to: pos + node.nodeSize }).run(); closeMenu() } },
  ], 'ブロックの操作', rect.left - 48, rect.top + 28, { compact: true })
}
$('drag-block').onclick = blockMenu
$('add-block').onmousedown = e => e.preventDefault()
$('add-block').onclick = () => { if (!hovered) return; const pos = hovered.pos + hovered.node.nodeSize; editor.chain().focus().insertContentAt(pos, { type: 'paragraph' }).setTextSelection(pos + 1).run(); const rect = editor.view.coordsAtPos(pos + 1); menuMode = 'insert'; menuQuery = ''; menuIndex = 0; showChoices(rect.left, rect.bottom + 6, true) }
$('drag-block').ondragstart = event => { if (!hovered) return; dragBlock = { ...hovered }; event.dataTransfer.effectAllowed = 'move'; event.dataTransfer.setData('application/x-vba2src-block', String(hovered.pos)); event.dataTransfer.setData('text/plain', hovered.node.textContent); event.dataTransfer.setDragImage(hovered.dom, 0, 0); closeMenu(); $('bubble').hidden = true }
$('drag-block').ondragend = () => { dragBlock = dropTarget = null; $('drop-line').hidden = true; $('handles').hidden = true }
document.addEventListener('dragover', event => {
  if (!dragBlock) return
  const block = hoveredBlock(event.target); if (!block) return
  event.preventDefault(); const r = block.dom.getBoundingClientRect(), after = event.clientY > r.top + r.height / 2; dropTarget = after ? block.pos + block.node.nodeSize : block.pos
  const line = $('drop-line'); line.hidden = false; line.style.left = `${r.left}px`; line.style.top = `${after ? r.bottom : r.top}px`; line.style.width = `${r.width}px`
  const scroll = $('scroll'); if (event.clientY > innerHeight - 55) scroll.scrollTop += 14; else if (event.clientY < 100) scroll.scrollTop -= 14
})
document.addEventListener('drop', event => {
  if (!dragBlock) return
  event.preventDefault(); event.stopPropagation(); const { pos, node } = dragBlock, target = dropTarget; dragBlock = dropTarget = null; $('drop-line').hidden = true
  if (target == null || (target >= pos && target <= pos + node.nodeSize) || target < editor.state.doc.firstChild.nodeSize) return
  try { const tr = editor.state.tr.delete(pos, pos + node.nodeSize); tr.insert(target > pos ? target - node.nodeSize : target, node); tr.doc.check(); editor.view.dispatch(closeHistory(tr)); editor.commands.focus() } catch { toast('このブロックはそこに移動できません') }
}, true)

async function importFiles(files, pos = editor.state.selection.from) {
  const session = generation
  for (const file of files) {
    if (!['image/png', 'image/jpeg'].includes(file.type) || file.size > 24 * 1024 * 1024) { toast('24MB以下のPNG・JPEGを選んでください'); continue }
    const uri = await new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(reader.result); reader.onerror = reject; reader.readAsDataURL(file) }).catch(() => null)
    if (!uri || session !== generation) continue
    let image
    if (bridge) image = await new Promise(resolve => bridge.importImage(uri, file.name, result => { try { resolve(JSON.parse(result)) } catch { resolve(null) } }))
    else image = { key: 'note-asset:' + crypto.randomUUID(), uri, width: 600 }
    if (session !== generation) return
    if (!image || image.error) { toast(image?.error || '画像を読み込めません'); continue }
    assets[image.key] = image.uri
    pos = Math.max(editor.state.doc.firstChild.nodeSize, Math.min(pos, editor.state.doc.content.size))
    editor.chain().focus().insertContentAt(pos, { type: 'image', attrs: { src: image.key, width: Math.min(600, image.width), alt: file.name || '' } }).run()
    pos = editor.state.selection.to
  }
}
$('image-file').onchange = event => { importFiles([...event.target.files], imagePosition ?? editor.state.selection.from); event.target.value = ''; imagePosition = null }

function pageMenu() {
  closeMenu(); menuMode = 'page'; const r = $('page-menu').getBoundingClientRect(), attrs = editor.state.doc.attrs
  renderMenu([
    { icon: '＋', label: '新規ページ', shortcut: 'Ctrl+N', run: () => sendAction('new') },
    { icon: '▤', label: '開く', shortcut: 'Ctrl+O', run: () => sendAction('open') },
    { icon: '↓', label: '保存', shortcut: 'Ctrl+S', run: () => sendAction('save') },
    { icon: '↗', label: '名前を付けて保存', shortcut: 'Ctrl+Shift+S', run: () => sendAction('saveAs') },
    { icon: '↶', label: '元に戻す', shortcut: 'Ctrl+Z', run: () => { editor.chain().focus().undo().run(); closeMenu() } },
    { icon: '↷', label: 'やり直す', shortcut: 'Ctrl+Y', run: () => { editor.chain().focus().redo().run(); closeMenu() } },
    { icon: '↔', label: '左右の余白を縮小', shortcut: attrs.wide ? 'オン' : 'オフ', run: () => { setDocAttr('wide', !attrs.wide); pageMenu() } },
    { icon: 'A', label: '文字を小さく', shortcut: attrs.small ? 'オン' : 'オフ', run: () => { setDocAttr('small', !attrs.small); pageMenu() } },
  ], 'ページ', r.right - 290, r.bottom + 6, { compact: true })
  const fonts = el('div', 'font-options')
  for (const [id, label, family] of [['sans', '標準', 'sans-serif'], ['serif', '明朝', 'serif'], ['mono', '等幅', 'monospace']]) { const item = button('', label, () => { setDocAttr('font', id); pageMenu() }); item.style.fontFamily = family; item.append(el('span', '', 'Ag'), el('small', '', label)); item.setAttribute('aria-pressed', String(attrs.font === id)); fonts.append(item) }
  $('menu').prepend(fonts); place($('menu'), r.right - 290, r.bottom + 6)
}
$('page-menu').onclick = pageMenu; $('open').onclick = () => sendAction('open'); $('save').onclick = () => sendAction('save')
function iconMenu() { closeMenu(); menuMode = 'icon'; const r = $('page-decoration').getBoundingClientRect(); renderMenu(['📄', '📝', '📚', '💡', '🛠️', '📋', '🎯', '🗂️', ''].map(icon => ({ icon, label: icon ? icon + ' を使用' : 'アイコンを削除', run: () => { setDocAttr('icon', icon); closeMenu() } })), 'ページアイコン', r.left, r.bottom + 4, { compact: true }) }
$('add-icon').onclick = iconMenu; $('emoji').onclick = iconMenu
for (const [label, command] of [['行＋', 'addRowAfter'], ['列＋', 'addColumnAfter'], ['行−', 'deleteRow'], ['列−', 'deleteColumn'], ['見出し', 'toggleHeaderRow'], ['表を削除', 'deleteTable']]) { const item = button(label, label, () => editor.chain().focus()[command]().run()); item.onmousedown = e => e.preventDefault(); $('table-tools').append(item) }
$('end-space').onclick = () => { if (editor.state.doc.lastChild.type.name !== 'paragraph') editor.commands.insertContentAt(editor.state.doc.content.size, { type: 'paragraph' }); editor.commands.focus('end') }
$('scroll').addEventListener('scroll', () => { $('handles').hidden = true; if (menuMode === 'slash') closeMenu(); updateOverlays() })
document.addEventListener('mousemove', event => { if (event.target instanceof Element && !event.target.closest('.popover')) showHandle(event.target) })
document.addEventListener('mousedown', event => { if (!event.target.closest('.popover,#handles,[data-format],#page-menu,#add-icon,#emoji')) closeMenu() })
document.addEventListener('keydown', event => {
  if (event.isComposing || editor?.view.composing || event.keyCode === 229) return
  if (!$('menu').hidden) {
    if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); const { $from } = editor.state.selection; dismissedSlash = `${$from.start()}:${$from.parent.textBetween(0, $from.parentOffset, '\n')}`; closeMenu(); editor.commands.focus(); return }
    if (menuItems.length && ['ArrowDown', 'ArrowUp', 'Enter'].includes(event.key)) { event.preventDefault(); event.stopPropagation(); if (event.key === 'Enter') menuItems[menuIndex].run(); else { menuIndex = (menuIndex + (event.key === 'ArrowDown' ? 1 : -1) + menuItems.length) % menuItems.length; highlightMenu() }; return }
  }
  if (event.ctrlKey || event.metaKey) {
    const key = event.key.toLowerCase()
    if (['s', 'o', 'n'].includes(key)) { event.preventDefault(); event.stopPropagation(); sendAction(key === 's' ? (event.shiftKey ? 'saveAs' : 'save') : key === 'o' ? 'open' : 'new') }
    if (key === 'k') { event.preventDefault(); event.stopPropagation(); linkMenu() }
    if (key === 'd' && document.activeElement === editor.view.dom) { event.preventDefault(); const { $from } = editor.state.selection; if ($from.depth > 0 && $from.parent.type.name !== 'pageTitle') editor.chain().insertContentAt($from.after(), $from.parent.toJSON()).run() }
  }
}, true)

function createEditor(content) {
  if (editor) editor.destroy()
  editor = new Editor({
    element: $('editor'), content,
    extensions: [Root, PageTitle, RawBlock, StarterKit.configure({ document: false, codeBlock: false, heading: { levels: [1, 2, 3] }, link: { openOnClick: false, autolink: true, protocols: ['http', 'https', 'mailto'] }, dropcursor: { color: '#2383e2', width: 3 } }),
      Placeholder.configure({ includeChildren: true, showOnlyCurrent: false, placeholder: ({ node }) => node.type.name === 'pageTitle' ? '無題' : node.type.name === 'detailsSummary' ? 'トグル' : node.type.name === 'paragraph' ? '「/」を入力してブロックを挿入' : '' }),
      TableKit.configure({ table: { resizable: true, allowTableNodeSelection: true } }), TaskList, TaskItem.configure({ nested: true }), Details.configure({ persist: true, openWithoutDelay: true, renderToggleButton: ({ element, isOpen }) => { element.setAttribute('aria-label', isOpen ? '折りたたむ' : '展開する'); element.setAttribute('aria-expanded', String(isOpen)) } }), DetailsSummary, DetailsContent, NoteImage, NoteCode],
    editorProps: {
      attributes: { 'aria-label': 'Noteの本文', spellcheck: 'false' },
      handlePaste(view, event) { const files = [...(event.clipboardData?.files || [])]; if (files.length) { importFiles(files); return true } return false },
      handleClick(view, pos, event) { const link = event.target.closest('a'); if (link && (event.ctrlKey || event.metaKey)) { if (bridge) bridge.openLink(link.getAttribute('href')); return true } return false },
      handleDrop(view, event) { if (dragBlock) return true; const files = [...(event.dataTransfer?.files || [])]; if (files.length) { const pos = view.posAtCoords({ left: event.clientX, top: event.clientY })?.pos; importFiles(files, pos); return true } return false },
    },
    onUpdate() { if (!loading) { revision++; updateStatus(); applyPageStyle(); updateOverlays() } },
    onSelectionUpdate() { requestAnimationFrame(updateOverlays) },
    onFocus() { requestAnimationFrame(updateOverlays) },
    onBlur() { if (!document.activeElement?.closest('.popover')) $('bubble').hidden = true },
  })
  window.noteEditor = editor
}
window.Note = {
  load(payload) {
    loading = true; generation++; assets = payload.assets || {}; warning = payload.warning || ''; currentPath = payload.path || ''; closeMenu(); hovered = null; $('handles').hidden = true
    try { createEditor(payload.document || blank()); editor.state.doc.check(); revision = 0; savedJSON = JSON.stringify(editor.getJSON()); $('notice').textContent = warning; $('notice').hidden = !warning; applyPageStyle(); $('scroll').scrollTop = 0; loading = false; updateStatus(); if (bridge) bridge.loaded() }
    catch (error) { loading = false; $('notice').hidden = false; $('notice').textContent = '文書を表示できません。元のファイルは変更されていません。'; if (bridge) bridge.reportError(String(error)); console.error(error) }
  },
  snapshot() { if (document.activeElement?.matches('.image-caption,.image-actions input')) document.activeElement.blur(); return JSON.stringify({ document: editor.getJSON(), revision, dirty: dirtyState() }) },
  saved(rev, path, serialized) { currentPath = path; savedJSON = serialized; updateStatus(); toast(revision === rev ? '保存しました' : '保存後に新しい変更があります') },
  theme(serialized) { const colors = JSON.parse(serialized); document.body.classList.toggle('dark', colors.dark); for (const name of ['bg', 'fg', 'muted', 'panel', 'code', 'blue', 'selected']) document.body.style.setProperty('--' + name, colors[name]); document.body.style.fontFamily = JSON.stringify(colors.font) + ', sans-serif' },
  option(name, value) { setDocAttr(name, value) },
  addBlock() { editor.commands.focus(); if (editor.state.selection.$from.parent.type.name === 'pageTitle') editor.commands.setTextSelection(editor.state.doc.firstChild.nodeSize + 1); menuMode = 'insert'; menuQuery = ''; menuIndex = 0; const r = editor.view.coordsAtPos(editor.state.selection.from); showChoices(r.left, r.bottom + 6, true) },
  error(message) { toast(message) },
}
if (window.qt?.webChannelTransport && window.QWebChannel) {
  new QWebChannel(qt.webChannelTransport, channel => { bridge = channel.objects.note; bridge.documentReady.connect(json => Note.load(JSON.parse(json))); bridge.themeChanged.connect(dark => Note.theme(dark)); bridge.ready() })
} else Note.load({ document: blank() })
