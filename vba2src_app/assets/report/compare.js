function updateFileTree(report, active, count) {
  const tree=report.querySelector('nav');
  tree.querySelector('h2').textContent='ファイル（'+count+'）';
  for(const node of tree.querySelectorAll('.branch').values()){
    node.hidden=!node.querySelector('li[data-status]:not([hidden])');
    if(active && node.contains(active))node.firstElementChild.open=true;
  }
}
function buildFileTree(root,links) {
  const {add}=ReportUI;
  const collapsed=new Set([...root.querySelectorAll('details:not([open])')].map(d=>d.dataset.path));
  const parents=new Map([['',root]]);
  root.replaceChildren();
  for(const link of links){
    const path=document.getElementById(link.hash.slice(1)).dataset.path;
    let parent=root, key='';
    for(const part of path.split('/').slice(0,-1)){
      key+='/'+part;
      if(!parents.has(key)){
        const branch=add(parent,'li',null,'branch');
        const folder=add(branch,'details');
        folder.dataset.path=key;
        folder.open=!collapsed.has(key);
        const label=add(folder,'summary',part);
        if(document.getElementById('sql-data')){
          const kind=document.getElementById(link.hash.slice(1)).dataset.type;
          label.prepend(Object.assign(document.createElement('b'),{className:'sql-kind',textContent:kind}));
        }
        parents.set(key,add(folder,'ol'));
      }
      parent=parents.get(key);
    }
    parent.append(link.parentNode);
  }
  links.splice(0,links.length,...root.querySelectorAll('a'));
}
function setupReport(report, links, refresh) {
  const {add,button,search,grid}=ReportUI;
  const list=report.querySelector('.list-header');
  const panel=add(list,'div',null,'rv');
  const tools=add(panel,'div',null,'rv-bar');
  let query='',code='',match=0;
  const article=link=>document.getElementById(link.hash.slice(1));
  const info=JSON.parse(report.querySelector('.source-info').textContent);
  const source=link=>info[link.hash.slice(1)];
  const order=add(tools,'select');
  const options=add(tools,'details');
  add(options,'summary','絞り込み');
  const selected=new Set(), groups=[];
  const sourceKey=link=>source(link).slice(0,2).join('/');
  const sqlNode=document.getElementById('sql-data');
  const sql=sqlNode && JSON.parse(sqlNode.textContent);
  if(sql)for(const link of links){
    const [i]=sql.index[article(link).dataset.path];
    const obj=sql.objects[i].基準;
    info[link.hash.slice(1)]=[0,sql.objects[i].入力,obj.変更日時,obj.サイズ];
  }
  const categories=sql?['SQLオブジェクト']:['通常ファイル','Officeファイル'];
  for(const [kind,label] of categories.entries()){
    const entries=new Map(links.filter(l=>source(l)[0]===kind).map(l=>[sourceKey(l),source(l)[1]]));
    const group=add(options,'details');
    const heading=add(group,'summary');
    const all=add(heading,'input');
    all.type='checkbox';all.checked=entries.size>0;all.disabled=!entries.size;
    all.setAttribute('aria-label',label);
    heading.append(label+' ('+entries.size+')');
    const items=[];
    function sync(){
      const n=items.filter(i=>i.checked).length;
      all.checked=n>0 && n===items.length;
      all.indeterminate=n>0 && n<items.length;
    }
    for(const [key,path] of entries){
      const row=add(group,'label');
      const input=add(row,'input');
      input.type='checkbox';input.checked=true;input.value=key;
      row.append(path);items.push(input);selected.add(key);
      input.onchange=()=>{if(input.checked)selected.add(key);else selected.delete(key);sync();refresh()};
    }
    function check(on){
      for(const item of items){
        item.checked=on;
        if(on)selected.add(item.value);else selected.delete(item.value);
      }
      sync();
    }
    all.onchange=()=>{check(all.checked);refresh()};
    groups.push(check);
  }
  order.setAttribute('aria-label','ファイルの並び順');
  ['出力順','名前（昇順）','名前（降順）','変更日時（新しい順）','変更日時（古い順）','サイズ（大きい順）','サイズ（小さい順）']
    .forEach(name=>order.add(new Option(name)));
  const original=new Map(links.map((link,i)=>[link,i]));
  const root=list.nextElementSibling;
  function sortTree(){
    const by=order.selectedIndex;
    links.sort((a,b)=>{
      if(!by)return original.get(a)-original.get(b);
      const x=source(a),y=source(b),key=Math.ceil(by/2);
      if(x[key]==null||y[key]==null)return (x[key]==null)-(y[key]==null);
      const diff=key===1?x[1].localeCompare(y[1],'ja',{numeric:true}):key===2?Date.parse(y[2])-Date.parse(x[2]):y[3]-x[3];
      return (by%2?diff:-diff)||original.get(a)-original.get(b);
    });
    buildFileTree(root,links);
  }
  order.selectedIndex=1;
  sortTree();
  order.onchange=()=>{sortTree();refresh()};
  tools.append(list.querySelector('label'));
  const path=search(options,'ファイル名を検索',q=>{query=q;refresh()});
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
  const fullSearch=add(panel,'details');
  add(fullSearch,'summary','全ファイルを検索');
  const find=search(fullSearch,'コードを検索',q=>{code=q;match=0});
  const counter=add(fullSearch,'small');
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
  find.onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter'&&!e.isComposing)next()};
  button(fullSearch,'次を検索',next);
  button(options,'解除',()=>{query=code=path.value=find.value=status.value=counter.textContent='';groups.forEach(check=>check(true));order.selectedIndex=1;order.onchange()});
  function modal(title){
    const dialog=add(document.body,'dialog',null,'rv rv-modal');
    const bar=add(dialog,'div',null,'rv-bar');
    add(bar,'span',title);
    button(bar,'閉じる',()=>dialog.close());
    dialog.onclose=()=>dialog.remove();
    dialog.showModal();
    return dialog;
  }
  if(!sql&&!report.classList.contains('text-only'))button(report.querySelector('header.report'),'ファイル別の処理結果',()=>{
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
    if(sql && art.dataset.path.endsWith('.json')){
      const [i,file]=sql.index[art.dataset.path];
      const {基準:left,比較対象:right}=sql.objects[i];
      button(art.querySelector('.file-header'),'表で比較',()=>{
        const d=modal(file);
        const sides=[left,right].map(obj=>obj.ファイル[file]||[]);
        const key=file==='権限.json'?'ロール名':'項目名';
        const cols=[...new Set(sides.flat().flatMap(Object.keys))].filter(k=>k!==key);
        const maps=sides.map(rows=>new Map(rows.map(r=>[r[key],r])));
        const rows=[];
        for(const name of new Set(sides.flat().map(r=>r[key]))){
          for(const col of cols){
            const values=maps.map(m=>m.get(name)?.[col]??'');
            rows.push([name,col,...values,values[0]===values[1]?'同一':'変更']);
          }
        }
        const label=add(d,'label'),only=add(label,'input');
        only.type='checkbox';only.checked=art.querySelector('.only').checked;
        label.append(' 差分のみ表示');
        const view=add(d,'div');
        only.onchange=()=>{
          view.replaceChildren();
          grid(view,[key,'項目','基準　'+left.名前,'比較対象　'+right.名前,'状態'],
               rows.filter(r=>!only.checked||r[4]==='変更'));
        };
        only.onchange();
      });
    }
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
    if((e.ctrlKey||e.metaKey)&&e.key==='f'){e.preventDefault();if(report.matches('.text-only,.detached'))report.querySelector('article:not([hidden]) .find-code')?.click();else{fullSearch.open=true;find.focus()}}
  });
  return link=>(!query||[article(link).dataset.path,source(link)[1]].some(v=>v.toLowerCase().includes(query)))&&
    selected.has(sourceKey(link))&&
    (!status.value||status.value===link.parentNode.dataset.status||status.value==='comment'&&
    article(link).querySelector('.line-comment'));
}
