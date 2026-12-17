(() => {
  const {add,grid,button,search,copy,string} = ReportUI;
  const data=JSON.parse(document.getElementById('vba2src-extraction').textContent);
  const root=document.getElementById('extract');
  const pages=['概要','VBAソース','参照設定','条件付きコンパイル','Excelシート','フォーム','抽出データ'];
  const tabs=['値','数式','結合','入力規則','条件付き書式','保護','名前定義'];
  let source=0,project=0,page=0,sheet=0,tab=0,files,info,projects,index,host,nav;
  const normalize=p=>String(p||'').replaceAll('\\','/').replace(/^\.?\//,'');
  const read=p=>files[normalize(p)]??'';
  const json=(name,prefix='')=>{
    const folder=prefix?normalize(prefix).replace(/\/$/,'')+'/':'';
    return JSON.parse(read(folder+name+'.json')||read(folder+'設定情報/'+name+'.json')||'{}');
  };
  const lines=kind=>(read(normalize(index.シート一覧?.[sheet]?.保存先)+'/'+kind+'.jsonl')||'')
    .split('\n').filter(s=>s.trim()).map(s=>JSON.parse(s));
  function choose(row,title,items,current,change) {
    if (!items.length) return;
    add(row,'strong',title);
    if(items.length===1){add(row,'span',items[0]);return}
    const el=add(row,'select');
    el.setAttribute('aria-label',title);
    items.forEach((name,i)=>el.add(new Option(name,i)));
    el.selectedIndex=current;
    el.onchange=()=>change(el.selectedIndex);
  }
  function buttons(parent,names,active,action){
    parent.replaceChildren();
    names.forEach((name,i)=>button(parent,name,()=>action(i)).classList.toggle('active',i===active));
  }
  function init(){
    root.replaceChildren();
    files=data[source].files;
    info=json('入力情報');
    projects=info.プロジェクト一覧||[];
    index=json('Excelシート/シート一覧');
    const top=add(root,'div',null,'rv-bar');
    choose(top,'対象ファイル',data.map(x=>x.name),source,i=>{source=i;project=sheet=0;init()});
    if(data.length>1) {
      add(top,'small',(source+1)+' / '+data.length);
      button(top,'↓',()=>{source=(source+1)%data.length;project=sheet=0;init()}).title='次のファイルへ';
    }
    const bar=add(root,'div',null,'rv-bar');
    choose(bar,'プロジェクト',projects.map(p=>json('プロジェクト情報',p.保存先接頭辞).名前||p.識別子),project,i=>{project=i;render()});
    const find=search(bar,'抽出データを横断検索',()=>{});
    const hits=add(root,'div');
    function runSearch(){
      hits.replaceChildren();
      const q=find.value.toLowerCase();
      if(!q)return;
      const rows=[];
      for(const [path,body] of Object.entries(files))
        body.split('\n').forEach((line,i)=>{if(line.toLowerCase().includes(q))rows.push([path,i+1,line])});
      button(hits,'検索を閉じる',()=>{find.value='';hits.replaceChildren()});
      grid(hits,['相対パス','行','一致箇所'],rows,i=>{
        if(i==null)return;
        page=6;render(rows[i][0],q);
      });
    }
    find.onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter'&&!e.isComposing)runSearch()};
    button(bar,'検索',runSearch);
    const layout=add(root,'div',null,'rv-layout');
    nav=add(layout,'aside',null,'rv-tabs');
    host=add(layout,'div');
    render();
  }
  function preview(parent,content,q=''){
    parent.replaceChildren();
    if(content==null)return;
    const text=typeof content==='string'?content:JSON.stringify(content,null,2);
    const row=add(parent,'div',null,'rv-bar');
    let matches=[],current=0;
    const find=search(row,'本文を検索',paint);
    const count=add(row,'span');
    function jump(n){
      current=(n+matches.length)%matches.length||0;
      count.textContent=matches.length?(current+1)+' / '+matches.length:'0 件';
      matches[current]?.scrollIntoView({block:'nearest'});
    }
    button(row,'前へ',()=>jump(current-1));button(row,'次へ',()=>jump(current+1));
    const b=button(row,'全文コピー',()=>copy(text,b));
    const view=add(parent,'div',null,'rv-code');
    const pre=add(view,'pre');
    const map=add(view,'canvas');
    map.width=100;map.height=500;map.tabIndex=0;map.title='本文の表示位置';
    map.setAttribute('aria-label',map.title);
    const rows=text.split('\n');
    map.hidden=rows.length<18;
    function drawMap(){
      if(map.hidden)return;
      const ctx=map.getContext('2d');
      ctx.clearRect(0,0,100,500);
      const step=Math.max(1,Math.ceil(rows.length/500));
      ctx.fillStyle=getComputedStyle(pre).color;
      ctx.globalAlpha=.4;
      for (let i=0;i<rows.length;i+=step){
        const line=rows[i];
        ctx.fillRect(line.length-line.trimStart().length,i*500/rows.length,line.trim().length,Math.min(3,500*step/rows.length));
      }
      ctx.fillStyle=getComputedStyle(parent).getPropertyValue('--rv-accent');
      ctx.globalAlpha=.24;
      ctx.fillRect(0,pre.scrollTop*500/pre.scrollHeight,100,Math.max(4,pre.clientHeight*500/pre.scrollHeight));
    }
    map.onpointerdown=e=>{pre.scrollTop=e.offsetY/map.clientHeight*pre.scrollHeight-pre.clientHeight/2};
    map.onkeydown=e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();pre.scrollTop+=e.key==='ArrowDown'?100:-100}};
    pre.onscroll=drawMap;
    requestAnimationFrame(drawMap);
    function paint(query){
      matches=[];pre.replaceChildren();
      const fragment=document.createDocumentFragment();
      rows.forEach((line,i)=>{
        add(fragment,'span',i+1,'ln');
        if(query){
          const lower=line.toLowerCase();
          let from=0,pos;
          while((pos=lower.indexOf(query,from))>=0){
            fragment.append(line.slice(from,pos));
            matches.push(add(fragment,'mark',line.slice(pos,pos+query.length)));
            from=pos+query.length;
          }
          fragment.append(line.slice(from));
        } else {
          for(const token of line.split(/('.*$|"(?:""|[^"])*"|\b(?:Sub|Function|If|Then|Else|End|As|Public|Private|Dim|Const|For|Next|Set|Option|Explicit|ByVal|ByRef|Select|Case|With|Return)\b)/ig).entries()){
            const [k,v]=token;
            if(k%2&&!v.startsWith('"'))add(fragment,'span',v,v.startsWith("'")?'comment':'kw');
            else fragment.append(v);
          }
        }
        fragment.append('\n');
      });
      pre.append(fragment);if(query)jump(0);else count.textContent='';
    }
    find.value=q;paint(q);
    find.onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter'&&!e.isComposing)jump(current+1)};
  }
  function render(path,query){
    buttons(nav,pages,page,i=>{page=i;render()});
    host.replaceChildren();
    const p=projects[project]||{}, get=name=>json(name,p.保存先接頭辞);
    const meta=get('プロジェクト情報'), protection=get('保護情報'), names=json('名前定義一覧');
    const modules=get('モジュール一覧').モジュール一覧||[], defs=names.名前定義一覧||[];
    function table(head,rows,show,clip){
      const box=add(host,'div'),detail=add(host,'div');
      return grid(box,head,rows,i=>preview(detail,i==null?null:show?.(i)),clip);
    }
    function list(head,entries,values,show){
      table(head,entries.map(values),i=>show?show(entries[i]):entries[i]);
    }
    switch(page){
      case 0:{
        const metrics=add(host,'div',null,'rv-metrics');
        const ok=modules.filter(x=>x.ソース取得状態==='取得済み').length;
        for(const title of ['取得状態　'+(info.取得状態||'不明'),'VBA　'+(info.VBA有無||'不明'),
          'モジュール　'+(ok===modules.length?ok:ok+' / '+modules.length)+' 件','名前定義　'+defs.length+' 件'])add(metrics,'span',title);
        const rows=[['対象ファイル',info.元ファイル名],['ファイル形式',info.ファイル形式],['プロジェクト名',meta.名前||p.識別子],
          ['説明',meta.説明],['コードページ',meta.コードページ],['VBA保護状態',protection.VBA保護状態],
          ['名前定義の取得状態',names.取得状態],['シート / コードネーム',(meta.シート一覧||[]).map(x=>x.表示名+' ('+x.コードネーム+')').join(' / ')]];
        if(protection.VBA保護状態==='あり')rows.push(['VBAパスワード',protection.一致したパスワード||'不明']);
        for(const [k,v] of Object.entries(info))if(/診断|失敗|注意/.test(k))rows.push([k,v]);
        table(['項目','値'],rows.map(([k,v])=>[k,v||'—']));
        break;
      }
      case 1:list(['モジュール名','種類','取得状態'],modules,x=>[x.名前,x.種類,x.ソース取得状態],x=>read(x.保存ファイル));break;
      case 2:list(['表示名','保存パス'],get('参照設定').参照設定一覧||[],x=>[String(x.表示名||x.名前||'').replace(/[\r\n]+/g,' '),x.保存パス||x.外部プロジェクト相対パス]);break;
      case 3:{
        const constants=get('条件付きコンパイル引数');
        list(['定数名','設定値'],constants.設定一覧||[],x=>[x.名前,x.設定値],x=>({...x,元の値:constants.元の値,Unicode原文:constants.Unicode原文}));
        if(!constants.設定一覧?.length&&constants.元の値)preview(add(host,'div'),constants);
        break;
      }
      case 4:{
        buttons(add(host,'div',null,'rv-tabs'),tabs,tab,i=>{tab=i;render()});
        const kind=tabs[tab];
        if(kind==='名前定義'){
          list(['名前','適用範囲','シート','参照範囲'],defs,x=>[x.名前,x.適用範囲,x.適用先シート名,x.参照先の保存式]);break;
        }
        const bar=add(host,'div',null,'rv-bar'),sheets=index.シート一覧||[],s=sheets[sheet];
        choose(bar,'シート',sheets.map(x=>x.シート名),sheet,i=>{sheet=i;render()});
        add(bar,'span',s?'可視状態：'+s.表示状態+' ・ '+s.取得状態:index.取得状態||'未取得');
        if(tab<2){
          const cells=lines('セル').filter(x=>kind in x||(!tab&&!('数式' in x)));
          const format=v=>v?.型==='真偽値'?(v.値==='1'?'TRUE':'FALSE'):v?.値;
          const rows=cells.map(x=>[x.番地,tab?x.数式?.式??x.数式:format(x.値),['メモ','コメント','リンク'].filter(k=>k in x).join('、')]);
          const result=table(['セル番地',kind,'付加情報'],rows,i=>cells[i],(i,j)=>tab&&j===1?format(cells[i].計算結果):null);
          result.field.placeholder='番地・内容を検索';
        } else if(kind==='保護'){
          const rows=[['ブック',index.ブックの保護],['シート',s?.保護]].filter(x=>x[1]!=null);
          table(['対象','設定'],rows,i=>rows[i][1]);
        } else {
          const ranges=lines('範囲').filter(x=>x.項目===kind);
          if(kind==='条件付き書式')list(['適用範囲','ルール数','ルールの種類'],ranges,x=>[x.範囲,x.設定.length,x.設定.map(r=>r.ルール?.type||'不明').join('、')]);
          else list(['範囲','設定'],ranges,x=>[x.範囲,x.設定]);
        }
        break;
      }
      case 5:list(['ユーザーフォーム名','取得状態'],meta.フォーム一覧||[],x=>[x.名前,x.取得状態],x=>read(x.保存ファイル));break;
      case 6:{
        const keys=Object.keys(files),box=add(host,'div'),detail=add(host,'div');
        const result=grid(box,['相対パス'],keys.map(x=>[x]),i=>preview(detail,i==null?null:files[keys[i]],query));
        if(path)result.find(path);
      }
    }
  }
  document.addEventListener('keydown',e=>{
    if((e.ctrlKey||e.metaKey)&&e.key==='f'){
      e.preventDefault();
      root.querySelector('input[type=search]').focus();
    }
  });
  init();
})();