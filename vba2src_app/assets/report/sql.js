(() => {
  const {add, button, grid, copy} = ReportUI;
  const data = JSON.parse(document.getElementById('sql-data').textContent).objects;
  const root = document.getElementById('extract');
  const bar = add(root, 'div', null, 'rv-bar');
  add(bar, 'strong', '対象オブジェクト');
  const select = add(bar, 'select');
  select.setAttribute('aria-label', '対象オブジェクト');
  data.forEach((obj,i) => select.add(new Option(obj.入力,i)));
  const count = add(bar, 'span');
  select.onchange = () => render();
  button(bar, '↓', () => {
    select.selectedIndex = (select.selectedIndex+1) % data.length;
    render();
  }).title = '次のオブジェクトへ';
  const layout = add(root, 'div', null, 'rv-layout');
  const nav = add(layout, 'aside', null, 'rv-tabs');
  const host = add(layout, 'div');
  function render(name,raw=false) {
    const obj = data[select.selectedIndex];
    count.textContent = (select.selectedIndex+1)+' / '+data.length;
    nav.replaceChildren();
    host.replaceChildren();
    const sides = obj.比較対象 ? ['基準','比較対象'] : ['基準'];
    const files = [...new Set(sides.flatMap(k=>Object.keys(obj[k].ファイル)))];
    name = files.includes(name) ? name : files[0];
    for (const f of files)
      button(nav,f,()=>render(f)).classList.toggle('active',name===f);
    const tools = add(host,'div',null,'rv-bar');
    add(tools,'strong',name);
    if(name.endsWith('.json'))
      button(tools,raw?'表で表示':'JSONで表示',()=>render(name,!raw));
    if(obj.比較対象) {
      const lines = JSON.parse(document.getElementById('sql-diff').textContent)[select.selectedIndex][name];
      const changes = lines.filter(row=>row[0]!=='equal');
      const diff = add(host,'details');
      diff.open = changes.length>0;
      add(diff,'summary','差分 '+changes.length+' 行');
      if(changes.length) grid(diff,['基準','比較対象'],changes.map(r=>r.slice(1)));
    }
    for(const side of sides) {
      const src=obj[side], body=src.ファイル[name];
      const row=add(host,'div',null,'rv-bar');
      add(row,'strong',(obj.比較対象?side+'　':'')+src.名前);
      add(row,'small',src.変更日時 || '');
      if(body==null){add(host,'p','対象ファイルなし');continue}
      if(Array.isArray(body) && !raw) {
        const cols=[...new Set(body.flatMap(r=>Object.keys(r)))];
        if(!cols.length) add(host,'p','該当なし');
        else grid(host,cols,body.map(r=>cols.map(k=>r[k]??'')));
      } else {
        const text=typeof body==='string'?body:JSON.stringify(body,null,2);
        const b=button(row,'全てコピー',()=>copy(text,b));
        grid(host,['行','本文'],text.split('\n').map((line,i)=>[i+1,line]));
      }
    }
  }
  render();
})();
