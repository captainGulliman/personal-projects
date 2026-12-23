'use strict';
window.addEventListener('DOMContentLoaded',()=>{
const $=s=>document.querySelector(s),all=s=>Array.from(document.querySelectorAll(s)),read=id=>JSON.parse($('#'+id).textContent),esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const sizes=@@SIZES@@;
const pages=read('data'),images=read('media'),by=Object.fromEntries(pages.map(p=>[p.id,p])),groups=[...new Set(pages.map(p=>p.g))],inGroup=g=>pages.filter(p=>p.g===g)
const course=@@COURSE@@
const volumes=[...new Set(pages.map(p=>p.v))]
const vol=Object.fromEntries(volumes.map(v=>[v,esc(course.volumes[v])]))
const ch=g=>esc(course.groups[g]), vn=v=>'第'+v+'册'
const label=p=>vn(p.v)+' · '+ch(p.g)+' · '+course.pageLabel+' '+p.i
const example=p=>p.practice||/例题|原题|变式|推导|演算/.test(title(p)+p.s)
const backupId='study-book/v1/'+course.id
let S=read('seed'),key=backupId+':'+location.pathname+':'+(S.uid||'original'),saving=true
try{S=JSON.parse(localStorage.getItem(key))||S}catch{saving=false}
for(let k of ['edit','notes','stars','level','positions'])S[k]??={}
const text=p=>S.edit[p.id]?.b??p.b,title=p=>S.edit[p.id]?.t??p.t,paths={
menu:'M3 4h18v16H3zM9 4v16M5.5 8h1M5.5 11h1',outline:'M3 4h18v16H3zM15 4v16M17.5 8h1M17.5 11h1',search:'M20 20l-5-5M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0',home:'M3 10l9-7 9 7v11h-6v-7H9v7H3z',book:'M12 6Q7 3 2 5v15q5-2 10 1 5-3 10-1V5Q17 3 12 6v15',sum:'M19 7V4H5l8 8-8 8h14v-3',pen:'M4 16L17 3l4 4L8 20l-5 1zM14 6l4 4',star:'M12 3l3 6 6 1-4.5 4.5 1 6.5-5.5-3-5.5 3 1-6.5L3 10l6-1z',note:'M5 3h14v14l-4 4H5zM9 8h6M9 12h6M14 21v-5h5',moon:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12z',save:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',close:'M6 6l12 12M18 6 6 18',arrow:'M3 12h17M14 6l6 6-6 6',check:'M4 12l5 5L20 6',list:'M9 6h12M9 12h12M9 18h12M3 6h1M3 12h1M3 18h1'}
const icon=k=>'<svg aria-hidden="true" viewBox="0 0 24 24" class="ic"><path d="'+paths[k]+'"/></svg>',btn=(a,k,t,c='icon')=>'<button class="'+c+'" data-act="'+a+'" title="'+t+'" aria-label="'+t+'">'+(k?icon(k):'')+(c.split(' ').includes('icon')?'':t)+'</button>',ln=(id,t,c='')=>'<a class="'+c+'" href="#'+id+'">'+t+'</a>'
document.body.innerHTML='<header>'+btn('menu','menu','左侧目录','icon panel')+ln('home','<svg viewBox="0 0 36 36"><rect width="36" height="36" rx="9" fill="#076e68"/><path d="M7 10l11 5 11-5v16l-11 4-11-4zM18 15v15M7 10l11-4 11 4" fill="none" stroke="white" stroke-width="1.7"/><path d="M12 8l11 5" stroke="#8ef9da" stroke-width="2"/></svg>'+esc(course.name)+'','logo')+'<span class="hint hide">'+esc(course.subtitle)+'</span><button class="search" data-act="search" aria-label="全文搜索">'+icon('search')+'<span>搜索知识点、公式、例题</span><kbd>Ctrl K</kbd></button><div class="tools">'+btn('smaller','','A−','hide iconfont')+btn('larger','','A+','hide iconfont')+btn('theme','moon','切换深浅色')+btn('backup','save','备份与导出')+btn('outline','outline','右侧目录','icon panel')+'</div></header><nav id="leftNav"></nav><main></main><aside id="rightNav"></aside><dialog></dialog>'
let active='',mode='',group='',timer,obs,dialog=$('dialog'),ready=false,restore=null
function toast(t){let el=$('.toast')||document.body.appendChild(document.createElement('div'));el.className='toast';el.textContent=t;clearTimeout(timer);timer=setTimeout(()=>el.remove(),3600)}
function save(){try{localStorage.setItem(key,JSON.stringify(S));saving=true}catch{if(saving)toast('浏览器保存失败，请导出备份');saving=false}}

const sides={menu:['nav',820,'左侧目录'],outline:['aside',1140,'右侧目录']}
let prefs={}
try{prefs=JSON.parse(localStorage.getItem(key+'-panels'))||{}}catch{}
function syncPanels(){
 document.body.classList.toggle('noRail',mode!=='home'&&mode!=='read')
 for(const [act,[sel,limit,name]] of Object.entries(sides)){
  const panel=$(sel),button=$('[data-act="'+act+'"]'),small=innerWidth<=limit
  const open=small?panel.classList.contains('show'):!prefs[act]
  document.body.classList.toggle('hide-'+act,!small&&!open)
  button.title=(open?'收起':'展开')+name
  button.setAttribute('aria-label',button.title)
  button.setAttribute('aria-controls',panel.id)
  button.setAttribute('aria-expanded',String(open))
 }
}
function dismissPanels(){for(const sel of ['nav','aside'])$(sel).classList.remove('show');syncPanels()}
function togglePanel(act){
 const [sel,limit]=sides[act],panel=$(sel)
 if(innerWidth<=limit){
  let open=!panel.classList.contains('show')
  dismissPanels();panel.classList.toggle('show',open);syncPanels()
 }else{
  const anchor=all('main article,main .volume,main .result').find(e=>e.getBoundingClientRect().bottom>105)
  const part=anchor&&Array.from(anchor.querySelectorAll('summary,p,.display,figure,tr')).find(e=>e.getBoundingClientRect().bottom>100&&e.offsetHeight)
  const ref=part||anchor,top=ref?.getBoundingClientRect().top
  prefs[act]=!prefs[act]
  try{localStorage.setItem(key+'-panels',JSON.stringify(prefs))}catch{}
  syncPanels()
  if(ref&&scrollY>10)window.scrollBy(0,ref.getBoundingClientRect().top-top)
 }
 if(act==='menu'&&panel.offsetWidth){
  let on=$('nav a.on');if(on)panel.scrollTop+=on.getBoundingClientRect().top-210
 }
}
for(const limit of [820,1140])matchMedia('(max-width: '+limit+'px)').addEventListener('change',dismissPanels)
function theme(){document.documentElement.classList.toggle('dark',!!S.dark);document.documentElement.style.setProperty('--size',(S.size||18)+'px')}
function nav(){let out=[['home','home','课程总览'],['formulas','sum','公式速查'],['practice','pen','例题与推导'],['mine','star','我的复习']].map(([id,k,t])=>ln(id,icon(k)+t,mode==id?'on':'')).join('')+'<hr>'
for(let v of volumes){
out+='<small>'+vn(v)+'　/　'+vol[v]+'</small>'
for(let g of groups.filter(g=>g.split('-')[0]==v)){
let n=g.split('-')[1],a=inGroup(g),open=group==g
out+='<details '+(open?'open':'')+'><summary class="'+(open?'on':'')+'"><i>'+(+n?'L'+n.padStart(2,'0'):n=='F'?'导读':n=='S'?'速记':n=='M'?'预备':esc(n))+'</i>'+ch(g)+'</summary>'+a.map(p=>ln(p.id,(S.level[p.id]==2?'✓ ':S.level[p.id]==1?'◌ ':'')+esc(title(p)),p.id==active?'on':'')).join('')+'</details>'}}
$('nav').innerHTML=out
let on=$('nav a.on');if(on)$('nav').scrollTop+=on.getBoundingClientRect().top-230
}
function svg(b,v='0 0 140 110'){return '<svg viewBox="'+v+'" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">'+b+'</svg>'}
const dot=(x,y,c,r=4)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'" stroke="none"/>',line=(x,y,u,v,c)=>'<path d="M'+x+' '+y+'L'+u+' '+v+'" stroke="'+c+'"/>'
function art(n){let a='',c='#128a81',d='#da8b47',e='#83acae'
if(n===1){a=line(16,90,126,90,e)+line(16,16,16,90,e)+line(21,84,122,22,c);for(let i=0;i<15;i++)a+=dot(26+i*6.4,78-3.6*i+13*Math.sin(i*2.6),i%4?c:d,3)}
if(n===2){let A=[[20,34],[20,76]],B=[[69,15],[69,42],[69,68],[69,95]],C=[[119,54]];for(let [x,y] of [...A,...C])for(let [u,v]of B)a+=line(x,y,u,v,e);for(let [x,y]of [...A,...B,...C])a+=dot(x,y,x==69?c:d,6)}
if(n===3){for(let i=0;i<3;i++){let x=32+i*38,y=[67,32,76][i],color=[c,d,'#5882bd'][i];for(let j=0;j<15;j++)a+=dot(x+Math.sin(j*5)*Math.sqrt(j)*5,y+Math.cos(j*5)*Math.sqrt(j)*4,color,2.8);a+='<circle cx="'+x+'" cy="'+y+'" r="24" stroke="'+color+'" stroke-dasharray="3 4"/>'}}
return svg(a)}
function wave(){let b='';for(let i=0;i<22;i++){let y=56+i*6;b+='<path stroke="#65cbb8" opacity="'+(.3+i*.018)+'" stroke-width="1.2" d="M0 '+(y+53)+'C80 '+(y+95)+' 111 '+(y-121)+' 203 '+(y-18)+'S340 '+(220-i*8)+' 400 39"/>'}return svg(b+dot(203,98,'#ffce90',5)+dot(105,121,'#c9ffec',4),'0 0 380 230')}
function home(){
 const last=by[S.last], done=pages.filter(p=>S.level[p.id]==2).length
 const blocks=volumes.map((v,i)=>{
   const chapters=groups.filter(g=>g.split('-')[0]===v)
   const links=chapters.map(g=>ln(inGroup(g)[0].id,ch(g))).join('')
   return '<section class="volume"><div class="art">'+art(i%3+1)+'</div><div><div class="voltitle"><b>'+vn(v)+'</b><h3>'+vol[v]+'</h3><small>'+pages.filter(p=>p.v===v).length+' 节</small></div><div class="chips">'+links+'</div></div></section>'
 })
 $('main').innerHTML='<div class="hero">'+wave()+'<div class="eyebrow">STUDY BOOK　 /　'+volumes.length+' 册 · '+pages.length+' 节</div><h1>'+esc(course.name)+'</h1><p>'+esc(course.subtitle)+'</p>'+ln(last?.id||pages[0].id,(last?'继续阅读':'开始阅读')+icon('arrow'),'primary')+ln('practice','例题与推导','btn')+'</div><h2>课程目录</h2>'+blocks.join('')
 $('aside').innerHTML='<div><div class="rtitle">复习进度</div>已掌握　'+done+' / '+pages.length+'<div class="bar"><b style="width:'+100*done/pages.length+'%"></b></div>'+ln('mine','查看收藏与笔记 →')+'<hr><div class="rtitle">重点直达</div>'+course.shortcuts.map(id=>ln(id,esc(title(by[id])))).join('')+'</div>'
}
function math(s,d){try{return katex.renderToString(s,{displayMode:d,output:'html',strict:false,trust:false})}catch{return '<mark class="error">'+esc(s)+'</mark>'}}
function inline(s,p){return s.split(/(\$[^$\n]+\$)/g).map((x,i)=>i%2?math(x.slice(1,-1),false):esc(x).replace(/\[([a-zA-Z0-9-]+)／([^\]]+)\]/g,(_,k,t)=>ln(p.v+'-'+k,t+' · '+(by[p.v+'-'+k]?.i||'?'))).replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>')).join('')}
function body(p,b=text(p),fold=S.fold){let out='',tag='',step=false,seq=0
function close(){if(tag)out+=tag;tag=''}
for(let raw of b.split('\n')){
let l=raw.trim();if(!l)continue
if(l.startsWith('|')){if(!tag.includes('table')){close();out+='<div class="table"><table>';tag='</table></div>'}out+='<tr>'+l.slice(1).split(/(?<!\\)\|/).map(x=>'<td>'+inline(x,p)+'</td>').join('')+'</tr>';continue}
if(l.startsWith('~')){if(!tag.includes('pre')){close();out+='<pre>';tag='</pre>'}out+=esc(raw.slice(1))+'\n';continue}
close();let m=l.match(/^!\[(.*?)\]\(assets\/([a-zA-Z0-9._-]+)\)$/)
if(m&&images[m[2]])out+='<figure><img loading="lazy" data-src="'+m[2]+'" alt="'+esc(m[1])+'"><figcaption>'+esc(m[1])+'　<button data-act="pin">固定对照 ↗</button></figcaption></figure>'
else if(l.startsWith('###')){if(step)out+='</details>';step=true;out+='<details '+(fold?'':'open')+'><summary id="h'+p.id+'-'+seq+++'">'+inline(l.slice(3).trim(),p)+'</summary>'}
else if(l.startsWith('$$')&&l.endsWith('$$'))out+='<div class="display">'+math(l.slice(2,-2),true)+'</div>'
else if(l.startsWith('>'))out+='<blockquote>'+inline(l.slice(1),p)+'</blockquote>'
else out+='<p>'+inline(l,p)+'</p>'
}
close();return out+(step?'</details>':'')}
function loadPics(el){el.querySelectorAll('img[data-src]').forEach(img=>{let [w,h]=sizes[img.dataset.src]||[1200,800];img.width=w;img.height=h;img.src=images[img.dataset.src];img.oncontextmenu=null})}
function actions(p){return btn('edit','pen','编辑','')+btn('note','note',S.notes[p.id]?'笔记 · 1':'笔记','')+btn('star','star',S.stars[p.id]?'已收藏':'收藏',S.stars[p.id]?'on':'')+'<select aria-label="掌握程度">'+['未标记','待复习','已掌握'].map((t,i)=>'<option value="'+i+'" '+(i==S.level[p.id]?'selected':'')+'>'+t+'</option>').join('')+'</select>'+btn('toggle','list','折叠 / 展开','')+(example(p)?btn('mask','','遮住解答',''):'')}
function article(p){return '<article id="'+p.id+'"><div class="meta"><span class="tag">'+vn(p.v)+' · '+esc(course.pageLabel)+' '+p.i+'</span>'+esc(p.s)+'</div><h2>'+esc(title(p))+'</h2><div class="actions">'+actions(p)+'</div><div class="note" '+(!S.notes[p.id]?'hidden':'')+'>'+esc(S.notes[p.id]||'')+'</div><div class="body">'+body(p)+'</div></article>'}
function rail(p){let a=inGroup(group),i=a.indexOf(p),el=document.getElementById(p.id),steps=Array.from(el.querySelectorAll('summary'))
$('aside').innerHTML='<div><div class="rtitle">本节目录　'+(i+1)+' / '+a.length+'</div>'+ln(p.id,esc(title(p)),'on')+steps.map(h=>ln(h.id,esc(h.textContent))).join('')+'<hr><div class="rtitle">全书速查</div>'+ln('practice','例题与推导')+ln('formulas','公式速查')+'<hr>'+btn('fold','list',S.fold?'展开全章':'折叠全章','soft')+'<hr>'+ln('home','返回课程总览')+'</div>'
all('nav a.on').forEach(a=>a.classList.remove('on'));let a1=$('nav a[href="#'+p.id+'"]');if(a1){a1.classList.add('on');let r=a1.getBoundingClientRect();if(r.bottom>innerHeight||r.top<80)$('nav').scrollTop+=r.top-180}}


let listFilter='全部',scrollWait,version=0
let oldWidth=innerWidth;
window.addEventListener("resize",()=>{if(oldWidth===innerWidth)return;oldWidth=innerWidth;if(!group||!active)return;let id=active,offset=S.positions[id]||0;ready=false;jump(id,offset);requestAnimationFrame(()=>{if(active===id){jump(id,offset);ready=true;scrollTrack()}})});
function scrollTrack(){if(innerWidth!==oldWidth||!ready||!group)return
let a=all('article'),el=a.find(x=>x.getBoundingClientRect().bottom>120)||a.at(-1);if(!el)return
if(active!==el.id){active=el.id;rail(by[active])}
S.last=active;S.positions[active]=Math.max(0,Math.round(94-el.getBoundingClientRect().top))
let now=Array.from(el.querySelectorAll('summary')).filter(x=>x.getBoundingClientRect().top<155).at(-1)
all('aside a[href^="#h"]').forEach(a=>a.classList.toggle('on',a.hash=='#'+now?.id))
clearTimeout(scrollWait);scrollWait=setTimeout(save,350)}
function jump(id,offset=0){let el=document.getElementById(id);if(el){if(el.tagName=='SUMMARY'){el.parentElement.open=true;el.closest('.body').classList.remove('masked','hiddenBody')}window.scrollBy(0,el.getBoundingClientRect().top-88+offset)}}
function go(hash,keep=false){ready=false;let ver=++version;let id=hash||'home',pid=id.startsWith('h')&&id!=='home'?id.slice(1,id.lastIndexOf('-')):id,p=by[pid]
if(dialog.open)dialog.close();dismissPanels()
if(!p){group='';active='';mode=['formulas','mine','practice'].includes(id)?id:'home';syncPanels();nav();$('aside').innerHTML='';if(mode=='home')home();else{listFilter='全部';catalog()}window.scrollTo(0,0);return}
let old=group;group=p.g;mode='read';active=p.id;syncPanels()
if(group!=old||keep){
let a=inGroup(group),next=pages[pages.indexOf(a.at(-1))+1]
$('main').innerHTML='<div class="eyebrow">'+vn(p.v)+'　 /　'+vol[p.v]+'</div><h1>'+(+group.split('-')[1]?'L'+group.split('-')[1]+'　':'')+ch(group)+'</h1><div class="sub">'+a.length+' 个小节　 ·　 '+btn('fold','list',S.fold?'展开全章':'折叠全章','soft')+'</div>'+a.map(article).join('')+(next?ln(next.id,'下一章　'+ch(next.g)+' →','primary'):'')
loadPics($('main'));nav()}
rail(p);let offset=restore===p.id?S.positions[p.id]||0:0;restore=null
jump(id,offset);document.fonts.ready.then(()=>{if(ver===version){jump(id,offset);ready=true;scrollTrack()}})
}
function visit(id){if(location.hash.slice(1)==id)go(id);else location.hash=id}
const aliases=course.aliases
function search(q,arr=pages){q=q.trim().toLowerCase();if(!q)return arr
let words=[q];for(let a of aliases){let w=a.split(' ');if(w.includes(q)||a.endsWith(' '+q))words.push(...w.filter(x=>/[^\x00-\x7f]/.test(x)||x.length>2))}
return arr.map(p=>{let head=(title(p)+' '+p.s+' '+ch(p.g)).toLowerCase(),b=(text(p)+' '+(S.notes[p.id]||'')).toLowerCase()
let score=title(p).toLowerCase().includes(q)?14:head.includes(q)?9:b.includes(q)?6:words.some(w=>head.includes(w))?4:words.some(w=>b.includes(w))?2:0
return [score,p]}).filter(r=>r[0]).sort((a,b)=>b[0]-a[0]).map(r=>r[1])}
function result(p,q=''){let s=(S.notes[p.id]||'')+' '+text(p).replace(/!\[.*?\]\(.*?\)|###|\$|[|]/g,' ').replace(/\s+/g,' '),i=Math.max(0,s.toLowerCase().indexOf(q.toLowerCase())-24)
return ln(p.id,'<small>'+label(p)+(S.stars[p.id]?'　★':'')+(S.level[p.id]==2?'　已掌握':S.level[p.id]==1?'　待复习':'')+'</small><strong>'+esc(title(p))+'</strong><p>'+esc(s.slice(i,i+95))+'…</p>','result')}
function catalog(){let mine=mode=='mine',f=mode=='formulas',filters=mine?['全部','收藏','笔记','待复习','已掌握','已编辑']:['全部',...volumes.map(vn)]
$('main').innerHTML='<div class="eyebrow">STUDY BOOK　 /　学习工具</div><h1>'+({mine:'我的复习',formulas:'公式速查',practice:'例题与推导'})[mode]+'</h1><div class="sub">'+(mine?'点击标题返回正文，在各小节标记掌握程度。':f?'按章节查阅公式，点击标题回到原推导。':'可先折叠步骤，独立演算后逐项展开。')+'</div><div class="actions">'+filters.map(t=>'<button data-filter="'+t+'" class="'+(listFilter==t?'on':'')+'">'+t+'</button>').join('')+(!mine?btn('fold','list',S.fold?'默认折叠':'默认展开','soft'):'')+'</div><input id="filter" style="width:100%;background:var(--side);color:inherit;padding:12px;border:1px solid var(--line);border-radius:6px" placeholder="在当前列表搜索"><div id="matches"></div>'
function show(){let a=pages.filter(p=>mine?([S.stars,S.notes,{}, {},S.edit].some(m=>m[p.id])||S.level[p.id])&&(listFilter=='全部'||[0,S.stars[p.id],S.notes[p.id],S.level[p.id]==1,S.level[p.id]==2,S.edit[p.id]][filters.indexOf(listFilter)]):(listFilter=='全部'||listFilter==vn(p.v))&&(f?p.g.endsWith('-S'):example(p)||/原题|例题|推导|练习|算例|自拟/.test(title(p)+p.s)))
let q=$('#filter').value,a1=search(q,a)
$('#matches').innerHTML='<div class="sub">'+a1.length+' 项</div>'+a1.map(p=>f?'<article>'+ln(p.id,'<span class="tag">'+label(p)+'</span><h2>'+esc(title(p))+' ↗</h2>')+'<div class="body">'+body(p,text(p),false)+'</div></article>':result(p,q)).join('')
loadPics($('#matches'))}
$('#filter').oninput=show;show()}
function modal(t,h,c=''){dialog.className=c;dialog.innerHTML='<div class="dh"><h3>'+esc(t)+'</h3>'+btn('close','close','关闭')+'</div>'+h;dialog.showModal();dialog.scrollTop=0}
function find(){modal('全书搜索','<input id="query" placeholder="输入中文、英文、公式源码或笔记内容"><div class="hint" id="count"></div><div class="hits"></div>')
let q=$('#query');q.focus();q.oninput=()=>{let a=search(q.value);$('#count').textContent=q.value?'共 '+a.length+' 项，回车打开第一项':'试试章节标题、术语或公式'
$('.hits').innerHTML=(q.value?a:course.shortcuts.map(id=>by[id])).map(p=>result(p,q.value)).join('');$('.hits').scrollTop=0};q.oninput();q.onkeydown=e=>{if(e.key==='Enter')$('.hits a')?.click()}}
function edit(p,note){let prev=text(p)
modal((note?'个人笔记 · ':'编辑正文 · ')+label(p),(note?'':'<input id="heading" aria-label="标题"><p class="hint">每行一段　### 小标题　**强调**　$行内公式$　$$独立公式$$　|单元格|单元格　保留原图片路径</p>')+'<div class="'+(note?'':'split')+'"><textarea id="writing" spellcheck="false" aria-label="内容"></textarea>'+(note?'':'<div class="body preview"></div>')+'</div><div class="dh"><small class="hint" id="feedback">保存在本浏览器，跨设备请导出副本。</small>'+(!note?btn('reset','','还原该页','btn'):'')+btn('commit','check','保存','primary')+'</div>',note?'':'edit')
let area=$('#writing');area.value=note?S.notes[p.id]||'':prev
if(!note){$('#heading').value=title(p)
area.oninput=()=>{let el=$('.preview');el.innerHTML=body(p,area.value,false);loadPics(el);$('#feedback').textContent=el.querySelector('.error')?'公式有误，请检查标黄部分':'实时预览 · 保存在本浏览器'};area.oninput()
$('[data-act=reset]').onclick=()=>{area.value=p.b;$('#heading').value=p.t;area.oninput()}}
area.focus();function commit(){if(note)S.notes[p.id]=area.value.trim()
else{if(!area.value.trim()||!$('#heading').value.trim()||$('.preview .error')){$('#feedback').textContent='请检查空白标题、正文或公式';return}
S.edit[p.id]={t:$('#heading').value.trim(),b:area.value}
if(S.edit[p.id].t===p.t&&area.value===p.b)delete S.edit[p.id]}
save();dialog.close();go(p.id,true);toast(saving?'已保存到本浏览器 · 可导出 HTML 副本':'本地保存失败，请立即导出副本')}
$('[data-act=commit]').onclick=commit;area.onkeydown=e=>{if(e.ctrlKey&&e.key==='s'){e.preventDefault();commit()}}}
function zoom(img){modal(img.alt,'<div class="scroll"><img alt="讲义原图"></div><p class="hint">点击图片切换原始尺寸　·　Esc 关闭</p>','zoom');let a=$('.zoom img');a.src=img.src;a.onclick=()=>a.classList.toggle('big')}
function download(parts,name,type){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob(parts,{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000)}
function backup(){modal('备份与导出','<p>编辑、笔记、收藏和进度默认保存在当前浏览器。移动 HTML、清理浏览器或换设备前，请先导出。</p><div class="actions">'+btn('html','save','导出含修改的离线 HTML','primary')+btn('json','save','备份学习记录','btn')+btn('md','book','导出正文 Markdown','btn')+'</div><hr><p class="hint">恢复学习记录会替换当前的正文改动、笔记、收藏和进度。请选择本手册导出的 JSON 文件。分享 HTML 前请注意其中也会包含个人笔记。</p><input id="import" type="file" accept=".json"><div class="hint" id="message"></div>')
$('#import').onchange=async e=>{try{let f=e.target.files[0];if(!f)return
let d=JSON.parse(await f.text());if(d.format!==backupId||!d.state)throw 1
let a=d.state,n={dark:!!a.dark,fold:!!a.fold,size:Math.max(14,Math.min(+a.size||18,26)),positions:{},uid:S.uid}
for(let k of ['edit','notes','level','stars']){n[k]={};for(let [id,val] of Object.entries(a[k])){if(!Object.hasOwn(by,id)||!(k=='edit'?typeof val.b=='string'&&typeof val.t=='string':k=='notes'?typeof val=='string':k=='level'?[0,1,2].includes(val):typeof val=='boolean'))throw 1;n[k][id]=val}}
if(Object.hasOwn(by,a.last))n.last=a.last
for(let [id,x] of Object.entries(a.positions||{}))if(Object.hasOwn(by,id)&&Number.isFinite(x))n.positions[id]=x
if(confirm('要用此备份替换本浏览器中的学习记录吗？')){S=n;save();theme();go(active||mode,true);toast(saving?'已恢复备份':'请导出副本保存')}}catch{$('#message').textContent='文件无效，请选择本手册导出的 JSON 备份。'}}}
function exportData(act){
if(act=='md')return download([pages.map(p=>'## '+p.id.slice(p.v.length+1)+' | '+p.i+' | '+title(p)+' | '+p.s+'\n\n'+text(p)).join('\n\n')],course.id+'-Study.md','text/markdown')
if(act=='json')return download([JSON.stringify({format:backupId,state:S})],course.id+'-backup.json','application/json')
let arr=['<!doctype html><html lang="zh-CN"><head>']
for(let el of document.head.children){if(el.id=='seed')arr.push('<script id="seed" type="application/json">'+JSON.stringify({...S,uid:Date.now()}).replaceAll('<','\\u003c')+'<\/script>')
else if(el.id=='media')arr.push('<script id="media" type="application/json">',el.textContent,'<\/script>')
else arr.push(el.outerHTML)}
arr.push('</head><body></body></html>');download(arr,course.id+'-Study-copy.html','text/html')}
document.addEventListener('click',e=>{
let a=e.target.closest('a[href^="#"]');if(a){e.preventDefault();if(dialog.classList.contains('edit')&&dialog.open)return;let id=a.hash.slice(1);if(mode=='home'&&id==S.last)restore=id;visit(id);return}
if(e.target.matches('.body img,.pin img')){zoom(e.target);return}
let filter=e.target.closest('[data-filter]');if(filter){listFilter=filter.dataset.filter;catalog();return}
let b=e.target.closest('[data-act]');if(!b){if(!e.target.closest('nav,aside'))dismissPanels();return}
let act=b.dataset.act,el=b.closest('article'),p=el&&by[el.id]
switch(act){
case 'search':find();break
case 'close':dialog.close();break
case 'menu':case 'outline':togglePanel(act);break
case 'theme':S.dark=!S.dark;theme();save();break
case 'larger':case 'smaller':S.size=Math.max(14,Math.min(26,(S.size||18)+(act=='larger'?1:-1)));theme();if(group)jump(active);save();toast('正文字号 '+S.size);break
case 'note':case 'edit':edit(p,act=='note');break
case 'star':S.stars[p.id]=!S.stars[p.id];save();el.querySelector('.actions').innerHTML=actions(p);break
case 'mask':{let d=el.querySelector('.body');b.textContent=d.classList.toggle('masked')?'查看解答':'遮住解答';break}
case 'toggle':{let steps=el.querySelectorAll('details');if(!steps.length){el.querySelector('.body').classList.toggle('hiddenBody');break}let open=!steps[0].open;steps.forEach(d=>d.open=open);break}
case 'fold':S.fold=!S.fold;save();if(group)go(active,true);else{catalog();toast(S.fold?'打开例题时默认折叠步骤':'默认展开步骤')}break
case 'backup':backup();break
case 'html':case 'md':case 'json':exportData(act);break
case 'pin':$('.pin')?.remove();let div=document.createElement('div');div.className='pin';div.innerHTML=btn('unpin','close','取消固定')+'<span class="hint">原图对照 · 拖右下角缩放</span>';div.append(b.closest('figure').querySelector('img').cloneNode());document.body.append(div);break
case 'unpin':$('.pin')?.remove();break
}})
document.addEventListener('change',e=>{if(e.target.matches('.actions select')){let p=e.target.closest('article');S.level[p.id]=+e.target.value;save();nav();toast(e.target.selectedOptions[0].text)}})
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()=='k'){e.preventDefault();if(!dialog.open)find()}if(e.key=='Escape'&&!dialog.open)dismissPanels()})
window.addEventListener('scroll',scrollTrack,{passive:true});window.addEventListener('pagehide',save);window.onhashchange=()=>go(location.hash.slice(1))
theme();go(location.hash.slice(1));if(!saving)toast('此环境不支持自动保存，使用导出保留修改')
})

