'use strict';
const $=s=>document.querySelector(s);
const candidate=DeskUI.candidate;
// Allow one new same-origin fetch in the original cascade position when a
// parallel cold start has left a stylesheet unavailable.
document.addEventListener('DOMContentLoaded',()=>{
  for(const link of document.querySelectorAll('head link[rel="stylesheet"]')){
    if(link.sheet||!link.href||new URL(link.href).origin!==location.origin)continue;
    link.replaceWith(link.cloneNode(true));
  }
},{once:true});
document.title='幻星湾 · 档案室 · '+(candidate?'单机正式版':'合成体验');
$('#roomEdition').textContent=candidate?'单机正式版':'合成体验';
$('.lab').title=candidate?'本机正式库，聊天采集已关闭':'本机独立示例库，仅限合成资料';
if(candidate){
 const resume=$('[data-act=assistant]');
 resume.querySelector('.word').textContent='我的续接';
 resume.setAttribute('aria-label','我的续接');
 resume.title='仅查看当前管理员的私人记忆';
 $('#agentPanel').setAttribute('aria-label','我的续接');
}
const icons={
 filter:'M3 6h9m4 0h5 M3 12h3m4 0h11 M3 18h10m4 0h4M12 4v4M7 10v4M15 16v4',
 book:'M12 6C8 3 5 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-3-1-6-1-10 2v15',
 home:'M3 10 12 3l9 7v10H3z M9 20v-7h6v7',
 all:'M3 8h18v13H3z M2 3h20v5H2z M9 12h6',
 note:'M5 4h11l4 4v13H5z M15 4v5h5 M9 13h7 M9 17h5',
 heart:'M12 21C10 19 2 13 2 8A5 5 0 0 1 12 6 5 5 0 0 1 22 8C22 13 14 19 12 21Z',
 chat:'M20 12c0 4-4 7-9 7l-6 2 1-4c-2-1-3-3-3-6a9 8 0 0 1 18 0z M7 10h9 M7 14h5',
 folder:'M2 6a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z M2 10h20',
 pause:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M10 9v6M14 9v6',
 menu:'M3 5h18M3 12h18M3 19h18',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
 window:'M8 8h13v13H8z M5 16H3V3h13v2 M11 15l6-6m-4 0h4v4',
 plus:'M12 4v16M4 12h16',close:'M6 6l12 12M18 6 6 18',
 exit:'M10 4H4v16h6 M8 12h13m-5-5 5 5-5 5',
 right:'m9 6 6 6-6 6',back:'m15 5-7 7 7 7', arrow:'M5 12h14m-6-6 6 6-6 6',
 check:'m4 12 5 5L20 6',todo:'M20 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11M8 11l4 4 9-10',
 spark:'M12 3q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9M19 2v5M16.5 4.5h5',
 flag:'M6 21V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17l-6-4z',
 history:'M3 4v6h6 M3 10a9 9 0 1 1 1 7 M12 7v6l4 2',
 edit:'M4 16 16 4a3 3 0 0 1 4 4L8 20l-5 1z M14 6l4 4',
 download:'M12 3v12m-5-5 5 5 5-5 M4 16v5h16v-5',
 link:'M10 13a4 4 0 0 1 0-6l3-3a5 5 0 0 1 7 7l-2 2 M14 11a4 4 0 0 1 0 6l-3 3a5 5 0 0 1-7-7l2-2',
 star:'m12 2 3 6.4 7 1-5 4.8 1.2 7L12 18l-6.2 3.2 1.2-7L2 9.4l7-1z',
 tag:'M3 4a1 1 0 0 1 1-1h8l9 9a1.4 1.4 0 0 1 0 2l-7 7a1.4 1.4 0 0 1-2 0l-9-9z M8 7a1 1 0 1 0 0 2 1 1 0 0 0 0-2',
 settings:'M10 3h4l1 3 3-.4 2 3-2 2v2.8l2 2-2 3-3-.4-1 3h-4l-1-3-3 .4-2-3 2-2V11L4 9l2-3L9 6z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 6v6l4 2',
 share:'M8 11l8-5M8 13l8 5 M8 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0M22 5a3 3 0 1 1-6 0 3 3 0 0 1 6 0M22 19a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
};
const icon=k=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7" aria-hidden="true"><path d="${icons[k]||icons.book}"/></svg>`;
document.querySelectorAll('[data-i]').forEach(n=>n.innerHTML=icon(n.dataset.i));
const esc=s=>String(s??'').replace(/[&<>"']/g,t=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[t]));
const key=()=>crypto.randomUUID().replaceAll('-','');
const stamp=t=>new Intl.DateTimeFormat('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(t));
const meta={
 '待办':['todo','task'],'约定':['flag','pledge'],'偏好':['heart','like'],
 '原话':['chat','quote'],'资料':['note','doc'],'笔记':['book','memo']};
const viewmap={
 home:['我的书桌','home'],mem:['记忆库','spark'],chat:['对话记录','chat'],docs:['资料库','folder'],
 favorite:['收藏','star'],tags:['标签','tag'],timeline:['时间线','history'],all:['全部档案','all'],pause:['已停用','pause']
};
const states={live:'有效',done:'已完成',pending:'待确认',review:'需复核',paused:'已停用'};
const canMem=k=>!['资料','原话'].includes(k);
const find=$('#find'),board=$('#board'),viewer=$('#viewer'),editor=$('#editor'),ask=$('#ask'),notice=$('#notice');
if('showPopover' in notice)notice.popover='manual';
let token=location.hash.slice(1)||sessionStorage.getItem('arc.session');
if(location.hash){history.replaceState(null,'','/');sessionStorage.setItem('arc.session',token);}
let active=true,view='home',topic='',filter='全部',query='',all=[],next=[],hits=[],canWrite=false;
// A navigation cancels pending heartbeats. The departing page no longer owns
// the window's session and must not clear it under the destination page.
window.addEventListener('pagehide',e=>{if(!e.persisted)active=false;});
let serial=0,readSeq=0,stack=[],focusDoc=null,formState=null,busy=false,debounce,timer,askFn,channel;
const toast=msg=>{
 clearTimeout(timer);
 notice.textContent=msg;
 if(notice.showPopover){
  if(notice.matches(':popover-open'))notice.hidePopover();
  notice.showPopover();
 }
 timer=setTimeout(()=>{if(notice.hidePopover)notice.hidePopover();notice.textContent=''},3400);
};
const tell=e=>toast(e.message||'暂时无法连接。');
function leave(msg){
 if(!active)return;window.Transit?.invalidate();DesktopModules.clear();window.Organize11?.clear();Library.clear();active=false;sessionStorage.removeItem('arc.session');
 all=[];next=[];hits=[];stack=[];focusDoc=null;formState=null;
 for(const d of [viewer,editor,ask]){d.close();d.innerHTML='';}
 $('#shell').innerHTML=`<section class="blocked"><img width="42" src="/mark.svg" alt=""><h2>档案室已关闭</h2><p>${esc(msg)}</p></section>`;
}
async function api(op,args={},options={}){
 if(!active)throw Error('本次连接已结束。');
 let res;
 try{res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Archive':token||''},body:JSON.stringify({...args,op}),cache:'no-store',signal:options.signal});}
 catch{throw Error('连接中断，请确认启动窗口仍在运行。');}
 const data=await res.json();
 if(!res.ok){
  if(active&&!['accounts18','harness15','resident_xi','notices','link','member_inbox'].includes(op)&&data.fallback){
   if(editor.open){toast('档案室正在恢复。编辑仍保留，请稍后再核对。');}
   else{active=false;DesktopModules.fallback();}
  }
  // A member or a source may be restricted independently of this desktop sign-in.
  if(active&&op==='member_memory120'&&res.status===403){
   try{
    const state=await api('alive');
    if(!DeskUI.sameEdition(state)||state.alias!==Library.alias())leave('本次身份已变化，请重新进入。');
   }catch{if(active)leave('连接或授权已改变，请重新打开档案室。');}
  }else if(active&&!['accounts18','harness15','resident_xi','crew','notices','link','member_inbox'].includes(op)&&
    ([401,403].includes(res.status)||res.status===404&&!['memory','member_memory120'].includes(op)))leave('连接或授权已改变，请重新打开档案室。');
  throw Object.assign(Error(data.error||'读取失败。'),{status:res.status});
 }
 return data;
}
function match(x,k){
 return k==='pause'?x.status==='paused':x.status!=='paused'&&
 (k==='mem'?canMem(x.kind):k==='chat'?x.kind==='原话':k==='docs'?x.kind==='资料':k==='topic'?x.topic===topic:k==='folder'?Library.inFolder(x):
  k==='favorite'?MemoryRoom.mark(x)?.favorite:k==='tags'?MemoryRoom.mark(x)?.tags.length:true);
}
function hilite(t,term=query){
 if(!term)return esc(t);
 const safe=term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
 return String(t).split(new RegExp('('+safe+')','ig')).map((part,i)=>i%2?`<mark>${esc(part)}</mark>`:esc(part)).join('');
}
function badge(x){
 return x.status==='live'?'':`<span class="pill ${x.status==='done'?'fine':x.status==='paused'?'':'warn'}">${states[x.status]}</span>`;
}
function tile(x){
 const [glyph,cls]=meta[x.kind];
 return `<span class="tile ${cls}">${icon(glyph)}</span>`;
}
function originLine(x,body){
 if(!x.source&& !x.linked)return body;
 const same=x.title===body||x.title.endsWith(' · '+body);
 if(!same)return body;
 const doc=x.source&&all.find(item=>item.id===x.source.id);
 if(doc)return '出自《'+doc.title+'》 · 第 '+(x.source.index+1)+(doc.kind==='原话'?' 句':' 行');
 return x.status==='pending'?'待核对原文 · '+x.topic:'来自个人档案 · '+x.topic;
}
function row(x,full=false){
 return `<button class="entry" data-open="${x.id}" data-index="${x.index??0}">${tile(x)}
 <span class="body"><b>${MemoryRoom.labels(x,full)}${hilite(x.title,x.term||query)}</b><small>${full?esc(x.kind)+' · '+hilite(x.topic,x.term||query)+'　':''}${hilite((full||query?x.snippet:originLine(x,x.snippet))||'仅保留在已停用列表中',x.term||query)}</small></span>
 ${badge(x)}<span class="tail">${full?(x.matches?x.matches+' 处匹配':(x.history_date||stamp(x.at))):esc(x.kind)}</span></button>`;
}
function section(title,target,label='查看全部'){
 return `<div class="sectionBar"><h2>${title}</h2>${target==='mem'?(window.Organize11?.entry('desk')||''):''}<button class="link" data-view="${target}">${label}${icon('right')}</button></div>`;
}
function blank(s){return `<div class="empty">${icon('book')}<p>${esc(s)}</p></div>`;}
function drawNav(){
 const nav=k=>{
  const [label,i]=viewmap[k];
  const size=['mem','chat','docs'].includes(k)?`<small>${all.filter(x=>match(x,k)).length}</small>`:'';
  return `<button class="nav" data-view="${k}" ${view===k&&(!query||MemoryRoom.inSummaries())?'aria-current="page"':''}>${icon(i)}${label}${size}</button>`;
 };
 $('#views').innerHTML=['home','mem','chat','docs'].map(nav).join('');
 $('#shortcuts').innerHTML=['favorite','tags','timeline','all'].map(nav).join('');
 const paused=$('.room-options [data-view="pause"]');
 if(view==='pause'&&!query)paused.setAttribute('aria-current','page');else paused.removeAttribute('aria-current');
 const topics=[...new Set(all.filter(x=>match(x,'all')).map(x=>x.topic))];
 $('#subjects').hidden=!topics.length;
 $('#topics').innerHTML=topics.map((t,i)=>`<button class="nav" data-topic="${esc(t)}" ${view==='topic'&&topic===t&&!query?'aria-current="page"':''}><i class="dot d${i%4}"></i><span class="clip">${esc(t)}</span></button>`).join('');
 $('#new').disabled=!canWrite;
}
function drawHome(){
 const todo=next[0];
 const live=all.filter(x=>match(x,'all'));
 const facts=live.filter(x=>['偏好','约定'].includes(x.kind)&&x.status==='live').slice(0,4);
 const due=live.filter(x=>['pending','review'].includes(x.status));
 const hero=todo?`<div class="eyebrow">${icon('history')}接着上次 <span>·</span> ${esc(todo.topic)}</div>
 <h2>${esc(todo.title)}</h2><p>${esc(originLine(todo,todo.text))}</p>
 <div class="line"><button class="light" data-open="${todo.id}">继续查看${icon('arrow')}</button>
 ${canWrite?`<button class="trans" data-finish="${todo.id}">${icon('check')}标为完成</button>`:''}${MemoryRoom.jotButton()}</div>`:
 `<div class="eyebrow">${icon('spark')} 我的私人空间</div><h2>暂时没有待办</h2><p>${candidate&&!live.length?'点「记一笔」，把下次想接着做的事记成待办。':'可以回看之前的约定，或记下想接着做的事。'}</p><div class="line"><button class="light" data-view="mem">查看记忆${icon('arrow')}</button>${MemoryRoom.jotButton()}</div>`;
 return `<section class="hero">${hero}</section>
 <div class="columns"><section>${section('最近归档','all')}${live.slice(0,6).map(x=>row(x)).join('')||blank('还没有档案。')}</section>
 <section class="extra">${section('约定与偏好','mem','记忆库')}
 ${MemoryRoom.desk()}
 ${due.length?`<button class="mini" data-review="1">${icon('flag')}　${due.length} 条记忆等你核对 ${icon('right')}</button>`:''}
 ${facts.map(x=>`<button class="mini" data-open="${x.id}"><span class="line"><span class="tag ${meta[x.kind][1]}">${icon(meta[x.kind][0])}${x.kind}</span><span class="clip">${esc(x.topic)}</span></span><b>${esc(x.title)}</b><p>${esc(originLine(x,x.snippet))}</p></button>`).join('')||blank('已确认的约定和偏好会出现在这里。')}</section></div>`;
}
function paint(){
 MemoryRoom.keepFocus();
 drawNav();Library.side();
 const searched=Library.isSearch();
 const onDesk=!searched&&view==='home';
 const title=$('#title');
 title.classList.toggle('welcome',onDesk);
 title.textContent=onDesk ? (candidate ? (stampSeen?.labels?.star || '您')+'，欢迎回到幻星湾。' : '欢迎回到幻星湾。')
                          : searched?'搜索结果':Library.caption();
 $('#memoryBar').innerHTML=MemoryRoom.bar()+(window.Organize11?.entry('mem')||'');
 if(MemoryRoom.standalone()){board.innerHTML=MemoryRoom.panel();return;}
 if(onDesk){board.innerHTML=drawHome();return;}
 const items=searched?hits:MemoryRoom.visible();
 const opts=searched||['all','topic','folder','favorite','tags','timeline'].includes(view)?['全部','原话','约定','偏好','待办','笔记','资料']:['全部'];
 const set=items.filter(x=>filter==='全部'||filter===x.kind||filter==='待核对'&&['review','pending'].includes(x.status)||filter==='已完成'&&x.status==='done');
 const addDoc=!searched&&view==='docs'&&canWrite;
 const shown=!searched||Library.isGlobal()?opts:['chat','docs'].includes(view)?['全部']:view==='mem'?['全部','约定','偏好','待办','笔记']:opts;
 const tools=!searched&&view==='mem'?'':`<div class="tools">${shown.length>1?shown.map(k=>`<button data-filter="${k}" aria-pressed="${k===filter}" class="chip ${k===filter?'on':''}">${k}</button>`).join(''):''}<span class="spacer"></span>
 <small>共 ${searched?Library.count():set.length} 条</small>${!searched&&view==='chat'?(window.Organize11?.entry('chat')||''):''}${addDoc?'<button class="border" data-act="newdoc">添加文本资料</button>':''}</div>`;
 if($('#memoryCount'))$('#memoryCount').textContent='共 '+set.length+' 条';
 board.innerHTML=tools+`<section class="results">${(!searched&&view==='timeline'?MemoryRoom.timeline(set):Library.editableRows(set))||blank(searched?'没有找到相符的内容。换一个关键词试试。':MemoryRoom.empty())}</section>${Library.pages()}`;
}
let stampSeen=null, readyList=false;
function changed(state){
 return !stampSeen||state.writable!==canWrite||state.generation!==stampSeen.generation||
        state.changes!==stampSeen.changes||state.alias!==stampSeen.alias||state.stamp!==stampSeen.stamp||
        JSON.stringify(state.labels)!==JSON.stringify(stampSeen.labels);
}
async function ping(){
 const state=await api('alive');
 if(!DeskUI.sameEdition(state)||(candidate&&state.alias!=='star'))throw Error('本次身份已变化，请重新进入。');
 if(state.labels&&state.alias===Library.alias()){
   const roster=Library.labels();
   for(const id of Object.keys(roster))if(!Object.hasOwn(state.labels,id))delete roster[id];
   Object.assign(roster,state.labels);
 }
 DesktopModules.activity?.(state.activity);
 window.Transit?.notify(state.alerts);
 return state;
}
async function refresh(local=false){
 const seq=++serial;
 const valid=()=>active&&seq===serial;
 board.setAttribute('aria-busy','true');
 try{
  let state;
  if(local===true&&readyList){
   state=await ping();
   if(!valid())return;
   if(!changed(state)){
    const result=Library.isSearch()?await api(Library.searchOp(),Library.args()):null;
    if(!valid())return;
    hits=result?.items||[];
    Library.paramsReady(result);paint();return;
   }
  }
  const pending=Library.isSearch()?api(Library.searchOp(),Library.args()):null;
  const [records,tree,memories,resume,status,sub]=await Promise.all([
    api('list'),api('folder_list'),MemoryRoom.load(),api('resume'),state||ping(),pending]);
  if(!valid())return;
  Library.treeReady(tree);
  all=records.items;canWrite=records.writable;window.Organize11?.recheck();
  MemoryRoom.accept(memories);
  hits=sub?.items||[];next=resume.next_steps||[];Library.paramsReady(sub);
  stampSeen=status;readyList=!!memories;
  paint();
 }finally{if(valid())board.removeAttribute('aria-busy');}
}
function go(k,t='',f='全部'){
 clearTimeout(debounce);Library.reset(k==='folder'?t:'');MemoryRoom.reset(k,t);view=k;topic=k==='topic'?t:'';query='';filter=f;find.value='';document.body.classList.remove('menu');
 scrollTo(0,0);refresh(true).catch(tell);
}
const closeBut=which=>`<button class="bare" aria-label="关闭" data-close="${which}">${icon('close')}</button>`;
function sourceBox(src,link=true){
 return `<section class="source"><div class="line"><small>${esc(src.who||'资料')} · ${src.kind==='原话'?'第 '+(src.index+1)+' 句':'第 '+(src.index+1)+' 行'} · 第 ${src.number} 版</small></div>
 <p class="reading">${hilite(src.text)}</p>${link?`<button class="link" data-source="1">${icon('link')}${esc(src.title)}${icon('right')}</button>`:`<small>${esc(src.title)}</small>`}</section>`;
}
const btn=(act,label,i='',type='border')=>`<button class="${type}" data-act="${act}">${i?icon(i):''}${label}</button>`;
function buildDoc(x,info){
 const old=x.version!==x.selected;
 const source=x.kind==='资料'||x.kind==='原话';
 const canEdit=canWrite&&!old;
 const current=info.index;
 const hit=source&&!old&&!info.relink&&query&&hits.find(r=>r.id===x.id&&r.version===x.selected);
 const points=hit?.parts||[];
 const where=points.indexOf(current);
 const focusText=t=>hilite(t,hit?.term||query);
 const resultControls=points.length>1?`<div class="match-nav" aria-label="跳转匹配段落">
 <button class="link" data-line="${points[where<1?points.length-1:where-1]}" aria-label="上一处匹配" title="上一处匹配">↑</button>
 <small>${where>=0?where+1:'–'} / ${points.length}${hit.matches>points.length?'＋':''}</small>
 <button class="link" data-line="${points[(where+1)%points.length]}" aria-label="下一处匹配" title="下一处匹配">↓</button></div>`:'';
 const take=i=>canEdit?`<button class="link" data-take="${i}">${info.relink?'选为新出处':'提炼记忆'}</button>`:'';
 const status=badge(x);
 const version=x.history.length>1?`<select id="versions" aria-label="资料版本">${x.history.map((v,i)=>`<option ${x.selected===v.id?'selected':''} value="${v.id}">${i===0?'当前版':'历史版本'} · ${x.history.length-i} / ${x.history.length}</option>`).join('')}</select>`:'';
 const chat=x.lines.map((p,i)=>`<section class="talk ${p.who==='助手甲'?'':'user'} ${i===current?'current':''}" id="part-${i}">
 <div class="spread"><span class="line"><b>${esc(p.who)}</b><small>${esc(p.when)}</small></span>${take(i)}</div><p class="reading">${focusText(p.text)}</p></section>`).join('');
 const documentLines=()=>{
  // Large documents expand in pages, including the page containing a citation.
  const parts=x.text.split('\n'),start=Math.max(0,Math.floor(Math.max(0,current)/60)*60),end=Math.min(parts.length,start+60);
  const jump=(at,label)=>`<button class="link" data-line="${at}">${label}</button>`;
  return (start?jump(start-60,'上一页'):'')+parts.slice(start,end).map((v,n)=>{
   const i=start+n;
   return `<section class="para ${i===current?'current':''}" id="part-${i}"><div class="spread"><small>第 ${i+1} 行</small>${v.trim()?take(i):''}</div><p class="reading">${focusText(v)}</p></section>`;
  }).join('')+(end<parts.length?jump(end,'下一页'):'');
 };
 let actions='';
 if(canEdit){
  if(x.status==='pending')actions+=btn('confirm','确认记忆','check','primary');
  if(x.status==='review')actions+=btn('relink','核对新版本','link','primary');
  if(x.kind==='待办'&&['live','done'].includes(x.status))actions+=x.status==='live'?btn('finish','标为完成','check','primary'):btn('undo','重新打开','history');
  if(x.kind!=='原话'&&['live','pending'].includes(x.status))actions+=btn('edit',x.kind==='资料'?'修订资料':'编辑','edit');
 }
 if(source&&!old&&!info.relink)actions+=window.Organize11?.entry('source',x)||'';
 if(x.kind==='资料')actions+=btn('export','导出文本','download');
 if(canEdit)actions+=btn('pause','停用','pause','quiet');
 return `<div class="spread dialoghead"><div class="line">${stack.length>1?btn('back','返回','back','quiet'):''}${tile(x)}<b>${esc(x.kind)}</b>${status}</div>${resultControls}${closeBut('viewer')}</div>
 <section class="inside">
 <h2>${esc(x.title_at_version)}</h2><div class="meta">${x.history_date?'合成历史 · '+esc(x.history_date)+' · ':''}${esc(x.topic)} · ${x.id.slice(0,8)} · 第 ${x.display_number} 版 ${version}</div>
 ${Library.detailFolder(x)}
 ${!old&&!info.relink?MemoryRoom.detail(x):''}
 ${x.kind==='资料'&&x.attachment?`<div class="file-strip"><span>${icon('note')}${esc(x.attachment.name)}</span><button class="quiet" data-attachment="${esc(x.id)}">另存附件</button></div>`:''}
 ${x.kind==='资料'&&x.attachment_unavailable?'<p class="memory-alert">附件暂时不可用，请保留原件。仍可查看资料正文。</p>':''}
 ${info.relink?'<div class="source">请为原记忆选择一行新出处，之后还需确认记忆内容。</div>':''}
 ${old?'<p class="footnote">正在查看引用时的历史版本。</p>':''}
 ${x.status==='review'?'<div class="source">出处已更新。这条记忆暂停续接，请核对新版本。</div>':x.status==='pending'?'<p class="footnote">核对下方原文并确认后，约定、偏好和待办才会用于续接。</p>':''}
 ${x.kind==='原话'?chat:x.kind==='资料'?documentLines():`<div class="reading">${focusText(x.text)}</div>`}
 ${x.source?'<h3 class="footnote">当时的出处</h3>'+sourceBox(x.source):''}
 <div class="actions">${actions}</div>
 ${source&&x.related.length?'<h3 class="footnote">关联记忆</h3>'+x.related.map(d=>row(d)).join(''):''}
 </section>`;
}
async function openRecord(id,index=-1,version='',replace=false,relink=null){
 const saved=all.find(x=>x.id===id);
 if(saved?.status==='paused'){
  if(canWrite)confirmBox('恢复这份档案？','恢复后可以再次查阅。与旧版本绑定的记忆需要重新核对。','恢复',()=>change('restore',saved));
  return;
 }
 const info={id,index,version,relink};
 const seq=++readSeq;
 const opening=!viewer.open;
 if(opening){
  stack=[];focusDoc=null;
  viewer.innerHTML='<div class="spread dialoghead"><b>档案详情</b>'+closeBut('viewer')+
    '</div><section class="inside loading-detail" role="status"><span>正在打开…</span><i></i><i></i><i></i></section>';
  viewer.showModal();
 }
 try{
  const x=await api('read',{id,version});
  if(seq!==readSeq||!active||!viewer.open)return;
  if(replace&&stack.length)stack.pop();
  stack.push(info);
  showDetail(x,info);
 }catch(e){
  if(seq!==readSeq||!viewer.open)return;
  if(opening)viewer.close();
  throw e;
 }
}
function showDetail(data,info){
 focusDoc=data;
 viewer.innerHTML=buildDoc(data,info);
 viewer.scrollTop=0;viewer.querySelector('[data-close]').focus({preventScroll:true});
 const marker=viewer.querySelector('.current mark')||viewer.querySelector('.current')||viewer.querySelector('.reading mark');
 if(marker&&marker.getBoundingClientRect().top>viewer.clientHeight*.65)viewer.scrollTop=Math.max(0,marker.getBoundingClientRect().top-200);
}
function confirmBox(title,copy,yes,action){
 askFn=action;
 ask.innerHTML=`<div class="inside"><h2>${esc(title)}</h2><p class="muted">${esc(copy)}</p></div><div class="bottom"><button class="quiet" data-close="ask">取消</button>${btn('accept',esc(yes),'','primary')}</div>`;
 ask.showModal();
}
function newForm(doc=null,source=null,file=false){
 const kind=doc?.kind||(file?'资料':source?'约定':'笔记');
 const opts=doc?[kind]:source?['约定','待办','偏好','笔记']:['笔记','约定','待办','偏好','资料'];
 formState={doc,source,file:doc?.filename||'',key:key()};
 const topics=[...new Set(all.map(x=>x.topic))];
 editor.innerHTML=`<form id="recordForm">
 <div class="spread dialoghead"><h2 id="edtitle">${doc?(file?'修订资料':'编辑记忆'):source?'从原文提炼记忆':file?'添加文本资料':'记一笔'}</h2>${closeBut('editor')}</div>
 <div class="inside">${source?sourceBox(source,false):''}
 <label class="field">类型<select name="kind" id="kind" ${doc?'disabled':''}>${opts.map(k=>`<option ${k===kind?'selected':''}>${k}</option>`).join('')}</select></label>
 <label class="field" id="fileLine" ${kind==='资料'?'':'hidden'}>选择文本文件<input id="txtFile" type="file" accept=".txt,.md"><small>可直接填写正文，或选择不超过 1 MiB 的 UTF-8 TXT、Markdown ${candidate?'':'合成'}文件。</small></label>
 <label class="field">标题<input name="title" maxlength="90" placeholder="方便以后找到的名字" required value="${esc(doc?.title||'')}"></label>
 <label class="field">主题<input name="topic" maxlength="28" list="knownTopics" placeholder="选已有主题，或填写新主题" value="${esc(doc?.topic||(source?focusDoc.topic:topic))}"></label>
 <datalist id="knownTopics">${topics.map(t=>`<option value="${esc(t)}"></option>`).join('')}</datalist>
 <label class="field">${source?'提炼的内容':'正文'}<textarea name="text" required rows="5" placeholder="${source?'写下你的理解，原话会单独保留。':candidate?'写下要保留的内容，重要资料请另存原件。':'仅填写合成示例，请勿放入真实聊天或重要原件。'}">${esc(doc?.text||'')}</textarea></label>
 <div class="error" id="formError" hidden></div></div>
 <div class="bottom"><button class="quiet" data-close="editor">取消</button>${doc||source?'':'<button id="keepDraft" type="button" class="quiet" title="只暂存标题与正文，可在暂存区继续编辑">存为草稿</button>'}<button class="primary" type="submit" id="save">${source||doc?.source?'保存待确认':'保存到私人空间'}</button></div></form>`;
 const draft=$('#keepDraft');
 if(draft){
  draft.hidden=!['笔记','待办'].includes(kind);
  draft.onclick=e=>{e.preventDefault();e.stopPropagation();stashDraft(draft);};
 }
 editor.showModal();editor.scrollTop=0;
 editor.querySelector('[name=title]').focus({preventScroll:true});
}
function errorForm(msg){const x=$('#formError');x.textContent=msg;x.hidden=false;x.scrollIntoView({block:'nearest'});}
async function stashDraft(button){
 const s=formState;
 if(busy||!s||s.doc||s.source||!['笔记','待办'].includes($('#kind').value))return;
 const fields=$('#recordForm').elements;
 const title=fields.namedItem('title').value.trim()||'未命名草稿',text=fields.namedItem('text').value;
 if(!text.trim()||text.length>4000)return errorForm('请先填写 1 至 4000 字的草稿内容。');
 const body=JSON.stringify([title,text]);
 if(s.savedBody===body)return toast('这份草稿已在暂存区。');
 if(s.attempt?.body!==body)s.attempt={body,request_id:key()};
 const args={title,text,important:false,request_id:s.attempt.request_id};
 const params=s.draft ? {action:'revise',id:s.draft.id,rev:s.draft.rev,args}
                      : {action:'put',args:{...args,kind:'draft'}};
 busy=true;button.disabled=true;$('#save').disabled=true;
 try{
  s.draft=await api('transit',params);
  s.savedBody=body;
  if(!editor.open||formState!==s)return;
  $('#formError').hidden=true;
  const notice=new BroadcastChannel('ldc-transit-05');
  notice.postMessage('refresh');notice.close();
  toast('标题和正文已存入暂存区，可继续编辑。');
 }catch(e){if(editor.open&&s===formState)errorForm(e.message);}
 finally{busy=false;button.disabled=false;if($('#save'))$('#save').disabled=false;}
}
async function saveForm(){
 if(busy||!formState)return;
 const f=$('#recordForm').elements,s=formState;
 const fields={kind:$('#kind').value,title:f.namedItem('title').value,topic:f.namedItem('topic').value,text:f.namedItem('text').value};
 if(fields.kind==='资料'&&s.file){
  fields.filename=s.file;
  const before=s.original??s.doc?.text;
  if(before?.replace(/\r\n?/g,'\n')===fields.text)fields.text=before;
 }
 if(s.doc)Object.assign(fields,{id:s.doc.id,etag:s.doc.etag});
 if(s.source)fields.source={id:s.source.id,version:s.source.version,index:s.source.index};
 busy=true;$('#save').disabled=true;
 try{
  const result=await api(s.doc?'edit':'create',{key:s.key,...fields});
  if(editor.open)editor.close();
  channel?.postMessage('update');
  await refresh();
  await openRecord(result.id,-1,'',!!s.doc);
  const extra=result.organized;
  toast(extra?.unavailable?'资料已保存，可在记忆库重试整理。':extra?.created||extra?.more||extra?.review?
    '资料已保存，'+extra.created+' 条要点待核对。'+(extra.more||extra.review?'请在整理记忆中查看其他候选。':''):
    s.source||s.doc?.source?'已保存，确认后可用于续接。':'已保存到私人空间。');
 }catch(e){if(editor.open)errorForm(e.message);else tell(e);}
 finally{busy=false;if($('#save'))$('#save').disabled=false;}
}
async function change(op,x,extra={}){
 if(busy)return;
 busy=true;
 try{
  await api(op,{id:x.id,etag:x.etag,key:key(),...extra});
  channel?.postMessage('update');
  await refresh();
  if(viewer.open)viewer.close();
  if(op==='relink')await openRecord(x.id);
  toast(({finish:'已完成，不再提醒。',pause:'已停用，关联记忆已暂停使用。',restore:'已恢复。',confirm:'记忆已确认。',relink:'已更新出处，请重新确认。',undo:'已放回待办。'})[op]);
 }finally{busy=false;}
}
function take(i){
 const x=focusDoc,bind=stack.at(-1)?.relink;
 const p=x.kind==='资料'?{text:x.text.split('\n')[i]}:x.lines[i];
 const source={id:x.id,version:x.selected,index:i};
 if(bind){
  confirmBox('改用这一行作为依据？',p.text.slice(0,180),'改绑出处',()=>change('relink',bind,{source}));
 }else newForm(null,{...source,title:x.title,number:x.display_number,kind:x.kind,...p});
}
function exportText(){
 const x=focusDoc,a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([x.text],{type:'text/plain;charset=utf-8'}));
 a.download=x.title_at_version.replace(/[<>:"/\\|?*\x00-\x1f]/g,'_')+'-v'+x.display_number+'.txt';
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
async function handle(b){
 const d=b.dataset;
 if(d.close){if(!busy)$('#'+d.close).close();return;}
 if(d.view)return go(d.view);
 if(d.topic)return go('topic',d.topic);
 if(d.filter){filter=d.filter;Library.resetSearch();if(Library.isSearch())return refresh(true);paint();return;}
 if(d.review)return go('mem','','待核对');
 if(d.open)return openRecord(d.open,Library.isSearch()?Number(d.index):-1);
 if(d.finish)return change('finish',all.find(v=>v.id===d.finish));
 if(d.take!==undefined)return take(Number(d.take));
 if(d.source)return openRecord(focusDoc.source.id,focusDoc.source.index,focusDoc.source.version);
 if(d.line!==undefined){stack.at(-1).index=Number(d.line);showDetail(focusDoc,stack.at(-1));return;}
 switch(d.act){
 case 'assistant':return Library.launch();
 case 'menu':document.body.classList.toggle('menu');break;
 case 'new':newForm();break;
 case 'newdoc':newForm(null,null,true);break;
 case 'edit':newForm(focusDoc,null,focusDoc.kind==='资料');break;
 case 'window':window.open('/#'+token,'_blank','noopener');break;
 case 'exit':confirmBox(candidate?'退出并停服？':'退出本次体验？','将关闭本工作台的所有窗口，未保存的编辑会丢失。已保存的内容仍保留在当前库中。','退出并停服',async()=>{
   if(candidate&&document.documentElement.classList.contains('integrated')&&window.chrome?.webview){window.chrome.webview.postMessage('frame:exit');return;}
   await api('exit');channel?.postMessage('exit');leave('已发送停服请求。请等待工作台自动退出。');
 });break;
 case 'back':{stack.pop();const x=stack.at(-1);if(x)return openRecord(x.id,x.index,x.version,true,x.relink);viewer.close();break;}
 case 'accept':ask.close();return askFn();
 case 'pause':{const x=focusDoc;confirmBox('停用这条档案？','正文和关联记忆会退出搜索与续接，当前版本的收藏和标签也会失效。可以在「已停用」里恢复档案。独立分享的摘要请另行撤回。','确认停用',()=>change('pause',x));break;}
 case 'finish':case 'undo':case 'confirm':return change(d.act,focusDoc);
 case 'relink':return openRecord(focusDoc.source.id,focusDoc.source.index,'',false,focusDoc);
 case 'export':exportText();break;
 }
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button,[data-act]');
 if(!b||b.disabled||b.id==='save'||b.id==='applyFilter'||b.closest('#folders,#profileSheet,.fd-dialog'))return;
 if(busy && !b.dataset.view && !b.dataset.topic && !['window','menu'].includes(b.dataset.act)){e.preventDefault();return;}
 e.preventDefault();
 handle(b).catch(tell);
});
document.addEventListener('submit',e=>{e.preventDefault();if(e.target.id==='recordForm')saveForm();});
document.addEventListener('change',async e=>{
 try{
 if(e.target.id==='kind'){
  $('#fileLine').hidden=e.target.value!=='资料';
  if($('#keepDraft'))$('#keepDraft').hidden=!['笔记','待办'].includes(e.target.value);
 }
 if(e.target.id==='versions')await openRecord(focusDoc.id,-1,e.target.value,true);
 if(e.target.id==='txtFile'){
  const file=e.target.files[0],s=formState;if(!file)return;
  if(!/\.(txt|md)$/i.test(file.name)||file.size>1048576){e.target.value='';return errorForm('请选择不超过 1 MiB 的 TXT 或 Markdown 示例。');}
  const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
  if(s!==formState||e.target.files[0]!==file)return;
  if(!text.trim()||text.includes('\0'))return errorForm('请提供非空 UTF-8 文本。');
  s.file=file.name;s.original=text;
  const fields=$('#recordForm').elements;
  if(!fields.namedItem('title').value)fields.namedItem('title').value=file.name.replace(/\.[^.]*$/,'').slice(0,90);
  fields.namedItem('text').value=text;$('#formError').hidden=true;
 }
 }catch(err){if(editor.open)errorForm('读取失败，请检查文本是否为 UTF-8。');else tell(err);}
});
for(const d of [editor,viewer,ask])d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
viewer.addEventListener('close',()=>{if(!viewer.open){readSeq++;focusDoc=null;stack=[];viewer.innerHTML='';}});
editor.addEventListener('close',()=>{if(!editor.open){formState=null;editor.innerHTML='';}});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape')document.body.classList.remove('menu');
 if(((e.key.toLowerCase()==='k'&&(e.ctrlKey||e.metaKey))||(e.key==='/'&&!e.target.closest('input,select,textarea')))&&!document.querySelector('dialog[open]')){
  e.preventDefault();find.focus();find.select();
 }
});
// The record editor always requires an explicit close.
DeskUI.dismissOutside(viewer,()=>!busy&&!editor.open&&!ask.open);
DeskUI.dismissOutside(ask,()=>!busy);
DeskUI.dismissOutside($('#agentPanel'),()=>!busy);
DeskUI.dismissOutside($('#filters'),()=>!busy&&!DeskUI.edited($('#criteria-form')));
function search(){
 serial++;clearTimeout(debounce);
 debounce=setTimeout(()=>{query=find.value.trim();Library.resetSearch();filter='全部';scrollTo(0,0);refresh(true).catch(tell);},115);
}
find.addEventListener('input',e=>{if(!e.isComposing)search();});
find.addEventListener('compositionend',search);
async function reconcile(){
 if(!active||busy)return;
 try{
  await refresh();
  if(viewer.open&&focusDoc){
   const found=all.find(x=>x.id===focusDoc?.id);
   if(!found||found.status==='paused'||found.etag!==focusDoc.etag||found.status!==focusDoc.status){
    if(editor.open)editor.close();
    viewer.close();toast('另一窗口更新了档案，请重新打开。');
   }
  }
 }catch(e){if(active&&!editor.open)leave('无法重新核对当前身份，请重新打开幻星湾。');}
}
async function start(){
 if(!/^[a-f0-9]{64}$/.test(token||''))return leave('请双击「幻星湾.exe」打开工作台。');
 let last=await Library.init();
 window.Transit?.notify(last.alerts);
 async function openArchive(t){
  if(!t?.id){document.querySelector('[data-view=mem]')?.click();return;}
  try{
   await refresh();
   if(!active)return;
   if(!all.some(x=>x.id===t.id&&x.status!=='paused'))return toast('这份档案已经变化，请在记忆库重新核对。');
   await openRecord(t.id);
  }catch{toast('未能重新核对来源，请从记忆库查看。');}
 }
 // Queue the desk before ancillary badges, without delaying their mounting.
 const firstPaint=refresh();
 DesktopModules.mount({api,icon,alias:last.alias,names:last.labels,openArchive,onFallback:()=>{active=false;channel?.close();}});
 channel=new BroadcastChannel('room-v2');
 channel.onmessage=e=>{if(e.data==='update')reconcile();if(e.data==='exit')leave('已在另一个窗口退出。');};
 await firstPaint;
 window.chrome?.webview?.postMessage('desk:ready');
 const focus=window.InboxDesk?.take(last.alias);
 if(focus?.mid==='archive-room')await openArchive(focus);
 if(focus?.mid==='transit')window.Transit?.open(focus.id);
 let checking=false;
 async function heartbeat(){
  if(!active||busy||checking)return;
  checking=true;
  try{
   const state=await ping();
   if(active&&!busy&&changed(state))await reconcile();
  }catch{if(active&&!editor.open)leave('本地连接已结束，请重新启动档案室。');}
  finally{checking=false;}
 }
 window.addEventListener('focus',heartbeat);
 document.querySelector('#crewDialog')?.addEventListener('close',heartbeat);
 window.addEventListener('transit-delivered',()=>{channel?.postMessage('update');reconcile();});
 setInterval(heartbeat,6500);
}
start().catch(e=>{if(active)leave(e.message);});

;(() => {
  'use strict';
  document.addEventListener('keydown', event => {
    if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
        event.key.toLowerCase() !== 'k' || event.repeat || event.defaultPrevented ||
        event.isComposing || event.keyCode === 229 || document.querySelector('dialog[open]')) return;
    const input = document.getElementById('find');
    if (!input || input.disabled || input.readOnly) return;
    
    if (!input.getClientRects().length) return;
    event.preventDefault();
    input.focus();
    input.select();
  });
})();
