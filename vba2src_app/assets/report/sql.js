(() => {
  const {add, button, grid, preview, search} = ReportUI;
  const objects = JSON.parse(document.getElementById('sql-data').textContent).objects;
  const root = document.getElementById('extract');
  const tools = add(root, 'div', null, 'rv-bar');
  const count = add(tools, 'span', objects.length + ' オブジェクト');
  const query = search(tools, 'オブジェクト・本文を検索', filter);
  const layout = add(root, 'div', null, 'rv-layout rv-objects');
  const nav = add(layout, 'aside', null, 'rv-tabs');
  const host = add(layout, 'div');
  const entries = objects.map(({基準:obj,入力}, i) => {
    const b = button(nav, 入力, () => render(i));
    b.prepend(Object.assign(document.createElement('b'), {textContent:obj.種類}));
    return {b, text:(入力+' '+JSON.stringify(obj)).toLowerCase()};
  });
  function filter(q) {
    const hits = entries.filter(({b,text}) => !(b.hidden = !text.includes(q)));
    count.textContent = hits.length + ' / ' + entries.length + ' オブジェクト';
    if (hits.length) hits[0].b.click();
    else host.replaceChildren();
  }
  function render(index, name, raw=false) {
    const obj = objects[index].基準;
    entries.forEach(({b},i) => b.classList.toggle('active',i===index));
    host.replaceChildren();
    const heading = add(host,'div',null,'rv-bar');
    add(heading,'strong',obj.名前);
    add(heading,'small',[obj.接続先,obj.変更日時].filter(Boolean).join('  ·  '));
    const tabs = add(host,'div',null,'rv-tabs');
    const files = Object.keys(obj.ファイル);
    const q = query.value.toLowerCase();
    name ??= files.find(k => JSON.stringify(obj.ファイル[k]).toLowerCase().includes(q)) || files[0];
    for(const f of files)
      button(tabs,f,()=>render(index,f)).classList.toggle('active',name===f);
    const body = obj.ファイル[name];
    if(Array.isArray(body))
      button(tabs,raw?'テーブルで表示':'JSONで表示',()=>render(index,name,!raw));
    const pane = add(host,'div');
    if(Array.isArray(body) && !raw) {
      const cols = [...new Set(body.flatMap(r=>Object.keys(r)))];
      if(!cols.length) add(pane,'p','該当なし');
      else grid(pane,cols,body.map(r=>cols.map(k=>r[k]??'')));
    } else preview(pane,body,q,'sql');
  }
  render(0);
})();
