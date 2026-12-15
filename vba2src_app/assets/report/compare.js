function setupReport(report, links, refresh) {
  const {add,button,search,grid}=ReportUI;
  const list=report.querySelector('.list-header');
  const panel=add(list,'div',null,'rv');
  const tools=add(panel,'div',null,'rv-bar');
  let query='',code='',match=0;
  const article=link=>document.getElementById(link.hash.slice(1));
  const info=JSON.parse(report.querySelector('.source-info').textContent);
  const source=link=>info[link.hash.slice(1)];
  const options=add(tools,'details');
  add(options,'summary','絞り込み');
  const type=add(options,'select'),order=add(options,'select');
  type.setAttribute('aria-label','種類');
  type.add(new Option('すべての種類',''));
  for(const key of new Set(links.map(link=>source(link)[0])))type.add(new Option(['通常ファイル','Officeファイル'][key],key));
  type.onchange=refresh;
  order.setAttribute('aria-label','ファイルの並び順');
  ['出力順','名前（昇順）','名前（降順）','変更日時（新しい順）','変更日時（古い順）','サイズ（大きい順）','サイズ（小さい順）']
    .forEach(name=>order.add(new Option(name)));
  const original=new Map(links.map((link,i)=>[link,i]));
  order.onchange=()=>{
    const by=order.selectedIndex;
    links.sort((a,b)=>{
      if(!by)return original.get(a)-original.get(b);
      const x=source(a),y=source(b),key=Math.ceil(by/2);
      if(x[key]==null||y[key]==null)return (x[key]==null)-(y[key]==null);
      const diff=key===1?x[1].localeCompare(y[1],'ja',{numeric:true}):key===2?Date.parse(y[2])-Date.parse(x[2]):y[3]-x[3];
      return (by%2?diff:-diff)||original.get(a)-original.get(b);
    });
    for(const link of links)link.parentNode.parentNode.append(link.parentNode);
    refresh();
  };
  tools.append(list.querySelector('label'));
  const path=search(tools,'ファイル名を検索',q=>{query=q;refresh()});
  const status=add(tools,'select');
  status.setAttribute('aria-label','絞り込み');
  status.add(new Option('すべての状態',''));
  for(const link of links){
    const key=link.parentNode.dataset.status;
    if(!Array.from(status.options).some(o=>o.value===key))status.add(new Option(link.querySelector('.status').textContent,key));
  }
  status.add(new Option('コメントあり','comment'));
  status.onchange=refresh;
  options.append(status);
  const find=search(tools,'コードを検索',q=>{code=q;match=0});
  const counter=add(tools,'small');
  function next(){
    if(!code)return;
    const hits=[];
    for(const link of links)if(!link.parentNode.hidden){
      for(const cell of article(link).querySelectorAll('[data-diff-row] code')){
        if(cell.textContent.toLowerCase().includes(code))hits.push([link,cell]);
      }
    }
    if(!hits.length){counter.textContent='0 件';return}
    match%=hits.length;
    const [link,cell]=hits[match++];
    link.click();
    const row=cell.closest('tr');
    const visible=cell.getClientRects().length?row:article(link).querySelector('[data-source-row="'+row.dataset.diffRow+'"]');
    visible?.scrollIntoView({block:'center'});
    visible?.animate([{outline:'2px solid var(--rv-accent)'},{outline:'2px solid transparent'}],1500);
    counter.textContent=match+' / '+hits.length;
  }
  find.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)next()};
  button(tools,'次を検索',next);
  button(tools,'解除',()=>{query=code=path.value=find.value=status.value=counter.textContent=type.value='';order.selectedIndex=0;order.onchange()});
  function modal(title){
    const dialog=add(document.body,'dialog',null,'rv rv-modal');
    const bar=add(dialog,'div',null,'rv-bar');
    add(bar,'span',title);
    button(bar,'閉じる',()=>dialog.close());
    dialog.onclose=()=>dialog.remove();
    dialog.showModal();
    return dialog;
  }
  button(panel,'ファイル別の処理結果',()=>{
    const child=window.open('','_blank','popup,width=900,height=600');
    if(!child)return;
    window.addEventListener('pagehide',()=>child.close(),{once:true});
    child.document.title='ファイル別の処理結果';
    child.document.head.append(document.querySelector('style').cloneNode(true));
    const d=child.document.body;
    d.className='rv';
    d.style.padding='16px';
    add(d,'h2',child.document.title);
    grid(d,['ファイル','状態','理由'],JSON.parse(report.querySelector('.process-results').textContent));
  });
  for(const link of links){
    const art=article(link),data=art.querySelector('.sheet-values');
    if(!data)continue;
    button(art.querySelector('.file-header'),'シート差分表',()=>{
      const d=modal('シート差分表　'+art.dataset.path);
      const [left,right]=JSON.parse(data.textContent).map(x=>x||{});
      const own=(obj,k)=>Object.hasOwn(obj,k);
      const rows=Array.from(new Set([...Object.keys(left),...Object.keys(right)])).sort(new Intl.Collator('ja',{numeric:true}).compare).map(key=>{
        const [addr,...parts]=key.split(' / ');
        return [addr,parts.join(' / '),!own(left,key)?'追加':!own(right,key)?'削除':left[key]===right[key]?'同一':'変更',left[key]??'',right[key]??''];
      });
      const bar=add(d,'div',null,'rv-bar'),kind=add(bar,'select'),label=add(bar,'label'),only=add(label,'input');
      kind.setAttribute('aria-label','シート項目');
      for(const name of new Set(['すべて','シート情報',...rows.map(x=>x[1])]))kind.add(new Option(name,name));
      only.type='checkbox';const mainOnly=art.querySelector('.only');
      only.checked=mainOnly.checked;label.append(' 差分のみ');
      const box=add(d,'div'),info=add(d,'pre');
      function draw(){
        box.replaceChildren();
        const filtered=rows.filter(r=>(!only.checked||r[2]!=='同一')&&(kind.value==='すべて'||kind.value===r[1]||
          kind.value==='シート情報'&&['シート','ブック'].includes(r[0])));
        const names=['番地・範囲','項目','状態','基準','比較対象'];
        grid(box,names,filtered,i=>{
          info.textContent=i==null?'':JSON.stringify(Object.fromEntries(names.map((k,c)=>[k,filtered[i][c]])),null,2);
        },(i,c)=>{
          const row=filtered[i];
          if(c>2&&row[1]==='値'&&row[c].startsWith('"'))try{return JSON.parse(row[c])}catch{}
        });
      }
      only.onchange=()=>{mainOnly.checked=only.checked;mainOnly.onchange();draw()};
      kind.onchange=draw;
      draw();
    });
  }
  document.addEventListener('keydown',e=>{
    if(report.hidden||document.querySelector('dialog[open]')||e.isComposing)return;
    if((e.ctrlKey||e.metaKey)&&e.key==='f'){e.preventDefault();find.focus()}
  });
  return link=>(!query||[article(link).dataset.path,source(link)[1]].some(v=>v.toLowerCase().includes(query)))&&
    (!type.value||String(source(link)[0])===type.value)&&
    (!status.value||status.value===link.parentNode.dataset.status||status.value==='comment'&&
    article(link).querySelector('.line-comment'));
}

// 元の構文色は残し、言語を手動変更したときだけトークンを作り直す。
function setupLanguage(article) {
  const menu=article.querySelector('.language');
  const keywords={
    VBA:'sub end function public private dim as integer long string set new if then else for each to next option explicit true false nothing return const select case while do loop byval byref exit with object variant',
    SQL:'select from where order by group having insert into values delete update set join left right outer on as case when then else end null is not and or distinct union create table alter drop limit',
    JSON:'true false null',
    Python:'def return if elif else for in while break continue class try except finally import from as with true false none not and or lambda yield async await pass',
    JavaScript:'let var const function for if else break continue case switch new class extends return true false null undefined this async await import export from try catch finally throw'
  };
  for(const name of [...Object.keys(keywords),'プレーンテキスト']) {
    if(name!==menu.options[0].text)menu.add(new Option(name,name));
  }
  menu.onchange=()=>{
    article.querySelectorAll('.manual-syntax').forEach(s=>s.replaceWith(...s.childNodes));
    article.querySelectorAll('[data-original-token]').forEach(s=>{
      s.className=s.dataset.originalToken;
      delete s.dataset.originalToken;
    });
    if(!menu.selectedIndex)return;
    for(const s of article.querySelectorAll('[class^="syntax-"]')){
      s.dataset.originalToken=s.className;s.className='';
    }
    const name=menu.value;
    if(!keywords[name])return;
    const words=new Set(keywords[name].split(' '));
    const tokens= name==='VBA'? /'.*|"(?:[^"]|"")*"|\w+/g :
      name==='SQL'? /--.*|'(?:[^']|'')*'|"[^"]*"|\w+/g :
      /"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\/\/.*|#.*|\w+/g;
    for(const code of article.querySelectorAll('td.code code')){
      const walker=document.createTreeWalker(code,NodeFilter.SHOW_TEXT), nodes=[];
      for(let t=walker.nextNode();t;t=walker.nextNode())if(!t.parentElement.closest('button'))nodes.push(t);
      for(const t of nodes){
        const fragment=document.createDocumentFragment();
        let last=0;
        for(const match of t.data.matchAll(tokens)){
          const v=match[0];
          const color=words.has(v.toLowerCase())?'keyword':
            /^(--|#|\/\/)/.test(v)||(name==='VBA'&&v[0]==="'")?'comment':
            /^["']/.test(v)?'string':null;
          if(!color)continue;
          const span=document.createElement('span');
          span.className='syntax-'+color+' manual-syntax';
          span.textContent=v;
          fragment.append(t.data.slice(last,match.index),span);
          last=match.index+v.length;
        }
        if(last){fragment.append(t.data.slice(last));t.replaceWith(fragment)}
      }
    }
  };
}
