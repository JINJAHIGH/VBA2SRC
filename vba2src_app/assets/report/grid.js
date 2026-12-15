// All report data is untrusted. Render values as text, never as markup.
const ReportUI = (() => {
  const string = v => v == null ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v);
  function add(parent, tag, label, cls) {
    const node = document.createElement(tag);
    if (label != null) node.textContent = string(label);
    if (cls) node.className = cls;
    parent.append(node);
    return node;
  }
  function button(parent, label, action) {
    const b = add(parent, 'button', label);
    b.onclick = action;
    return b;
  }
  function search(parent, hint, update) {
    const input = add(parent, 'input');
    input.type = 'search';
    input.placeholder = hint;
    input.setAttribute('aria-label', hint);
    input.oninput = () => update(input.value.toLocaleLowerCase());
    return input;
  }
  async function copy(text, b, html) {
    try {
      if (html && window.ClipboardItem && navigator.clipboard.write) {
        const formats={'text/plain':new Blob([text],{type:'text/plain'}),'text/html':new Blob([html],{type:'text/html'})};
        await navigator.clipboard.write([new ClipboardItem(formats)]);
      } else await navigator.clipboard.writeText(text);
    } catch {
      const field = add(document.body, 'textarea');
      field.value = text;
      field.select();
      const ok = document.execCommand('copy');
      field.remove();
      if (!ok) return alert('コピーできませんでした。');
    }
    if (b) {
      const name = b.textContent;
      b.textContent = 'コピーしました';
      setTimeout(() => b.textContent = name, 1200);
    }
  }
  function filterMenu(e, values, selected, apply, sort, reset, resize) {
    e.preventDefault();
    document.querySelector('.rv-popup')?.remove();
    const popup = add(e.target.closest('dialog')||document.body,'div',null,'rv rv-popup');
    popup.popover = 'auto';
    popup.onkeydown = e => {
      if (e.key==='Escape' && !e.isComposing) {e.preventDefault();popup.hidePopover()}
    };
    const close = () => popup.hidePopover();
    popup.ontoggle = () => { if (!popup.matches(':popover-open')) popup.remove(); };
    for (const [title, handler] of [
      ['↑　昇順',()=>sort(1)], ['↓　降順',()=>sort(-1)],
      ['この列のフィルターを解除',()=>apply(null)], ['すべての条件を解除',reset],
      ['列幅を指定…',resize]
    ]) button(popup,title,()=>{close();handler()});
    const checked = new Set(selected || values);
    let shown = values;
    const query = search(popup,'検索',q=>{
      shown = values.filter(v => (v || '（空白）').toLowerCase().includes(q));
      list.scrollTop = 0;
      paint();
    });
    const all = add(add(popup,'label'),'input');
    all.type = 'checkbox';
    all.parentNode.append(' すべて選択');
    all.onchange = () => {for (const v of shown) all.checked ? checked.add(v) : checked.delete(v); paint()};
    const list = add(popup,'div',null,'rv-list');
    const body = add(list,'div');
    function paint() {
      const count = shown.filter(v=>checked.has(v)).length;
      all.checked = count === shown.length && count > 0;
      all.indeterminate = count > 0 && count < shown.length;
      body.replaceChildren();
      body.style.height = shown.length * 30 + 'px';
      const start = Math.floor(list.scrollTop / 30);
      for (let i=start; i<Math.min(start+10,shown.length); i++) {
        const v = shown[i], label = add(body,'label');
        label.style.top = i*30+'px';
        const box = add(label,'input');
        box.type = 'checkbox';
        box.checked = checked.has(v);
        box.onchange = () => {box.checked ? checked.add(v) : checked.delete(v); paint()};
        label.append(' '+(v || '（空白）'));
        label.title = v;
      }
    }
    list.onscroll = paint;
    paint();
    const actions = add(popup,'div',null,'rv-bar');
    button(actions,'キャンセル',close);
    button(actions,'OK',()=>{
      const chosen = query.value ? new Set(shown.filter(v=>checked.has(v))) : checked;
      apply(chosen.size === values.length ? null : chosen);
      close();
    });
    popup.showPopover();
    popup.style.left = Math.max(0,Math.min(innerWidth-popup.offsetWidth-6,e.clientX))+'px';
    popup.style.top = Math.max(0,Math.min(innerHeight-popup.offsetHeight-6,e.clientY))+'px';
    query.focus();
  }
  function grid(parent, headers, rows, detail, clipboard) {
    const root = add(parent,'div',null,'rv');
    const bar = add(root,'div',null,'rv-bar');
    let query='', sort=-1, direction=1, page=0, visible=[], anchor, drag, selected=new Set();
    const filters = new Map(), size=250, n=headers.length;
    const compare = (a,b) => {
      if (!a || !b) return Number(!a)-Number(!b);
      const numeric = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/;
      if (numeric.test(a) && numeric.test(b)) return Number(a)-Number(b);
      return collation.compare(a,b);
    };
    const collation = new Intl.Collator('ja',{numeric:true});
    const value = (i,j)=>string(rows[i][j]);
    const refresh = ()=>{page=0; render()};
    const field = search(bar,'表を検索',q=>{query=q;refresh()});
    const reset = ()=>{filters.clear();sort=-1;field.value=query='';refresh()};
    button(bar,'解除',reset);
    const status = add(bar,'span');
    const prev = button(bar,'前へ',()=>{page--;render()});
    const next = button(bar,'次へ',()=>{page++;render()});
    const copyButton = button(bar,'選択範囲をコピー',()=>copySelection(copyButton));
    const wrap = add(root,'div',null,'rv-wrap');
    wrap.tabIndex=0;
    const table=add(wrap,'table'), cols=add(table,'colgroup'), head=add(add(table,'thead'),'tr'), body=add(table,'tbody');
    const widths=headers.map((_,j)=>Math.min(460,Math.max(130,...rows.slice(0,60).map(r=>string(r[j]).length*9+36))));
    const width=(j,w)=>{
      widths[j]=Math.min(10000,Math.max(48,Math.round(w)));
      cols.children[j].style.width=widths[j]+'px';
      table.style.width=widths.reduce((a,b)=>a+b,0)+'px';
    };
    const key=(r,c)=>r*n+c;
    function highlight() {
      for (const cell of body.querySelectorAll('td')) {
        const r=cell.parentNode.sectionRowIndex+page*size,c=cell.cellIndex;
        const has=(i,j)=>j>=0&&j<n&&selected.has(key(i,j));
        const picked=has(r,c);
        cell.className=picked?'picked':'';
        cell.style.boxShadow=picked?[[r-1,c,'0 2px'],[r+1,c,'0 -2px'],[r,c-1,'2px 0'],[r,c+1,'-2px 0']]
          .filter(([i,j])=>!has(i,j)).map(a=>'inset '+a[2]+' var(--rv-accent)').join(','):'';
      }
      copyButton.disabled=!selected.size;
    }
    function pick(e,r,c,move=false) {
      if (!move) {
        if (!e.shiftKey || !anchor || (anchor[0]<0)!==(r<0)) anchor=[r,c];
        drag={base:e.ctrlKey||e.metaKey?new Set(selected):new Set(),remove:e.ctrlKey&&selected.has(key(Math.max(0,r),c))};
      }
      const [a,b]=anchor;
      selected=new Set(drag.base);
      for(let i=r<0?0:Math.min(a,r);i<=(r<0?visible.length-1:Math.max(a,r));i++)
        for(let j=Math.min(b,c);j<=Math.max(b,c);j++)
          drag.remove?selected.delete(key(i,j)):selected.add(key(i,j));
      highlight();
      if (r>=0 && !move) detail?.(visible[r]);
    }
    function copySelection(b) {
      if(!selected.size)return;
      const ids=[...selected].sort((a,b)=>a-b);
      const rs=[...new Set(ids.map(k=>Math.floor(k/n)))], cs=[...new Set(ids.map(k=>k%n))].sort((a,b)=>a-b);
      const sheet=document.createElement('table');
      sheet.setAttribute('xmlns:x','urn:schemas-microsoft-com:office:excel');
      const text=rs.map(r=>{
        const tr=sheet.insertRow();
        return cs.map(c=>{
        const cell=tr.insertCell();
        if (!selected.has(key(r,c)))return '';
        const i=visible[r], s=string(clipboard?.(i,c)??rows[i][c]);
        if(!/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(s)||s.length>15){
          cell.setAttribute('x:str',s);
          cell.setAttribute('style','mso-number-format:"\\@";white-space:pre');
        }
        cell.textContent=s;
        return /[\r\n\t"]/.test(s)?'"'+s.replaceAll('"','""')+'"':s;
        }).join('\t');
      }).join('\r\n');
      copy(text,b,sheet.outerHTML);
    }
    wrap.onkeydown=e=>{
      if(!(e.ctrlKey||e.metaKey))return;
      if(e.key.toLowerCase()==='c'){e.preventDefault();copySelection(copyButton)}
      if(e.key.toLowerCase()==='a'){e.preventDefault();selected=new Set(Array.from({length:visible.length*n},(_,k)=>k));highlight()}
    };
    headers.forEach((title,j)=>{
      add(cols,'col');width(j,widths[j]);
      const th=add(head,'th'), label=add(th,'span',title);
      th.title='右クリックで並べ替え・絞り込み、ダブルクリックで列幅指定';
      th.onmousedown=e=>{if(!e.button){wrap.focus({preventScroll:true});pick(e,-1,j)}};
      const resize=()=>{const w=Number(prompt('列幅（px）',widths[j]));if(Number.isFinite(w)&&w>0)width(j,w)};
      th.ondblclick=resize;
      th.oncontextmenu=e=>{
        const values=[...new Set(rows.map((_,i)=>value(i,j)))].sort(collation.compare);
        filterMenu(e,values,filters.get(j),set=>{set?filters.set(j,set):filters.delete(j);refresh()},
          d=>{sort=j;direction=d;refresh()},reset,resize);
      };
      const grip=add(th,'i');
      grip.onmousedown=e=>e.stopPropagation();
      grip.onpointerdown=e=>{
        const x=e.clientX,w=widths[j];
        grip.setPointerCapture(e.pointerId);
        grip.onpointermove=ev=>width(j,w+ev.clientX-x);
        grip.onlostpointercapture=()=>grip.onpointermove=null;
      };
      label.title=title+'　'+th.title;
    });
    function render(){
      selected.clear();anchor=drag=null;
      visible=rows.map((_,i)=>i).filter(i=>(!query||rows[i].some(v=>string(v).toLowerCase().includes(query)))&&
        [...filters].every(([j,set])=>set.has(value(i,j))));
      if(sort>=0)visible.sort((a,b)=>direction*compare(value(a,sort),value(b,sort)));
      headers.forEach((name,j)=>{
        const label=head.children[j].firstChild;
        label.textContent=name+(sort===j?(direction===1?' ↑':' ↓'):'');
        if(filters.has(j))add(label,'b','', 'rv-filter').title='絞り込み中';
      });
      prev.hidden=next.hidden=visible.length<=size;
      prev.disabled=!page;next.disabled=(page+1)*size>=visible.length;
      status.textContent=visible.length+' / '+rows.length+' 件'+(prev.hidden?'':'　'+(page+1)+'ページ');
      body.replaceChildren();wrap.scrollTop=0;
      visible.slice(page*size,(page+1)*size).forEach((i,k)=>{
        const tr=add(body,'tr');
        headers.forEach((_,c)=>{
          const td=add(tr,'td',value(i,c)),r=page*size+k;
          td.title=value(i,c);
          if (headers[c]==='状態') {
            const fill={'追加':'#27b87455','削除':'#ec516755','変更':'#edb32055'}[td.title];
            if(fill)td.style.backgroundColor=fill;
          }
          td.onmousedown=e=>{if(!e.button){wrap.focus({preventScroll:true});pick(e,r,c)}};
          td.onmouseenter=e=>{if(e.buttons===1&&drag&&anchor[0]>=0)pick(e,r,c,true)};
        });
      });
      highlight();
      detail?.(visible[page*size]);
    }
    render();
    return {field,find:q=>{field.value=q;query=q.toLowerCase();refresh()}};
  }
  return {grid,add,button,search,copy,string};
})();