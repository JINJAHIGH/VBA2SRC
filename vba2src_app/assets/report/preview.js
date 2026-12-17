ReportUI.preview = function preview(parent,content,q='',language='vba'){
    const {add,button,search,copy}=ReportUI;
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
          const tokens=language==='sql'
            ? /(--.*$|'(?:''|[^'])*'|\b(?:CREATE|ALTER|PROC|PROCEDURE|TABLE|VIEW|FUNCTION|BEGIN|END|SELECT|FROM|WHERE|INSERT|UPDATE|DELETE|INTO|JOIN|ON|SET|USE|GO|AS|NULL|NOT|AND|OR|ORDER|BY|GROUP|RETURN|DECLARE|IF|ELSE|VALUES)\b)/ig
            : /('.*$|"(?:""|[^"])*"|\b(?:Sub|Function|If|Then|Else|End|As|Public|Private|Dim|Const|For|Next|Set|Option|Explicit|ByVal|ByRef|Select|Case|With|Return)\b)/ig;
          for(const token of line.split(tokens).entries()){
            const [k,v]=token;
            if(k%2&&!v.startsWith('"')&&!(language==='sql'&&v.startsWith("'")))add(fragment,'span',v,(v.startsWith("'")||v.startsWith("--"))?'comment':'kw');
            else fragment.append(v);
          }
        }
        fragment.append('\n');
      });
      pre.append(fragment);if(query)jump(0);else count.textContent='';
    }
    find.value=q;paint(q);
    find.onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter'&&!e.isComposing)jump(current+1)};
  };
