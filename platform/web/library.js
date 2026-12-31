(function(){
'use strict';
const arcT = (source, values) => window.BayI18n.t('desk', source, values);
const arcHT = (source, values) => String(arcT(source, values) ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));

let alias='ink',labels={},tree={revision:'',nodes:[],links:{}},folder='',options={},globalScope=false,mode='search',offset=0,total=0,limit=30;
let chosen=new Set(),batch=false,swapping=false,more=false,agentSeq=0;
const paths=()=>Object.fromEntries(tree.nodes.map(n=>[n.id,n]));
function folderName(id){
 if(id==='unsorted'||!id)return arcT("未分类");
 const nodes=paths(),names=[];
 while(nodes[id]){names.unshift(nodes[id].name);id=nodes[id].parent;}
 return names.join(' / ');
}
function inFolder(x){
 const id=tree.links[x.id];
 if(folder==='unsorted')return !id;
 if(!id||!folder)return false;
 const nodes=paths();
 let k=id;
 while(nodes[k]){if(k===folder)return true;k=nodes[k].parent;}
 return false;
}
function reset(id=''){
 folder=id;options={};globalScope=false;offset=0;mode='search';chosen.clear();batch=false;
}
function resetSearch(){offset=0;chosen.clear();batch=false;}
function isSearch(){return !deskMemory.inSummaries()&&!!(query||Object.values(options).some(Boolean));}
function isLimited(){return ['topic','folder','chat','docs'].includes(view)||view==='mem'&&deskMemory.privateSearch();}
function caption(){
 return view==='topic'?topic:view==='folder'?folderName(folder):viewmap[view]?.[0]||arcT("我的档案");
}
function args(){
 const body={q:query,parts:true,offset,limit,...options};
 if(filter!=='全部'&&meta[filter])body.kind=filter;
 if(!globalScope){
   if(view==='folder')body.folder=folder;
   if(view==='topic')body.topic=topic;
   if(view==='chat')body.kind='原话';
   if(view==='docs')body.kind='资料';
   if(view==='mem'&&deskMemory.privateSearch()&&!body.kind)body.kind='记忆';
 }
 return body;
}
function paramsReady(data){total=data?.total||0;more=!!data?.more;}
async function init(){
 const space=await api('space');
 if(!DeskUI.sameEdition(space)||(DeskUI.candidate&&space.alias!=='star'))throw Error(arcT("本次身份已变化，请重新进入。"));
 alias=space.alias;labels=space.labels;return space;
}
async function switchTo(id){
 if(DeskUI.candidate||swapping||id===alias)return;
 swapping=true;
 try{
  const dest=await api('switch',{target:id});
  if(!/^[a-f0-9]{64}$/.test(dest.ticket))throw Error(arcT("无法打开这个身份。"));
  sessionStorage.setItem('arc.session',dest.ticket);
  serial++;readSeq++;active=false;document.body.classList.remove('menu');
  DesktopModules.clear();clear();channel?.close();document.body.replaceChildren();
  location.reload();
 }catch(e){swapping=false;throw e;}
}
function clear(){
 agentSeq++;deskMemory.clear();ProfileUI.clear();if(deskFeatures.archive)FolderUI.clear();tree={nodes:[],links:{}};chosen.clear();
 for(const dlg of [$('#filters'),$('#agentPanel')])if(dlg){dlg.close();dlg.replaceChildren();}
}
async function afterFiling(){
 chosen.clear();batch=false;
 if(viewer.open)viewer.close();
 channel?.postMessage('update');
 await refresh();
}
function treeReady(data){
 tree=data;
 if(folder&&folder!=='unsorted'&&!tree.nodes.some(x=>x.id===folder)){
  folder='unsorted';offset=0;chosen.clear();toast(arcT("原目录已移除，请核对未分类档案。"));
 }
}
function side(){
 if(!canWrite){batch=false;chosen.clear();}
 ProfileUI.render({root:$('.profile'),api,alias,labels,switchTo,toast,esc,icon,canWrite});
 if(deskFeatures.archive)FolderUI.render({root:$('#folders'),api,tree,items:all,current:folder,select:id=>go('folder',id),refresh:afterFiling,toast,esc,icon,canWrite});
 const sub=view==='folder'||view==='topic'?caption():'';
 find.placeholder=sub?arcT("搜索「{scope}」…",{scope:sub}):arcT("搜原话、记忆、资料…");
 if(view==='mem'&&isLimited())find.placeholder=arcT("搜索全部私人记忆…");
 if(globalScope||['tags','timeline','favorite','mem'].includes(view)&&!isLimited())find.placeholder=arcT("搜索全部私人档案…");
 if(!sub||globalScope){
  if(!deskFeatures.archive)find.placeholder=arcT("搜索全部私人记忆…");
  if(!deskFeatures.memory)find.placeholder=arcT("搜索原话和资料…");
 }
 if(deskMemory.inSummaries())find.placeholder=deskMemory.searchHint();
 find.setAttribute('aria-label',find.placeholder.replace('…',''));
 $('#newwin').title=arcT("在新窗口打开{member}的档案",{member:labels[alias]});
 $('#searchbar').innerHTML=controls();
}
function controls(){
 if(deskMemory.standalone())return '';
 if(view==='pause'&&!query)return '';
 if(view==='home'&&!isSearch())return '';
 const opts=Object.values(options).filter(Boolean).length;
 const scope=isLimited()&&isSearch()?`<button class="link scope-toggle" data-lib="scope">${globalScope?arcT("限当前范围"):arcT("搜全部私人档案")}</button>`:'';
 const memory=view==='mem'&&!isSearch();
 return `<div class="criteria${memory?' memory-criteria':''}"><div class="bar-buttons">
 ${memory?deskMemory.kindFilter():''}
 ${query?`<div class="modes"><button data-lib="search" aria-pressed="${mode==='search'}">${arcHT("精确查找")}</button><button data-lib="recall" aria-pressed="${mode==='recall'}">${icon('spark')}${arcHT("帮我回想")}</button></div>`:''}
 <button class="border" data-lib="filter">${icon('filter')}${arcHT("筛选")}${opts?' ('+opts+')':''}</button>
 ${opts?`<button class="link" data-lib="clear">${arcHT("清除条件")}</button>`:''}${scope}
 <span class="spacer"></span>${deskFeatures.archive&&canWrite?`<button class="quiet" data-lib="batch">${batch?arcT("取消整理"):icon('folder')+arcT("整理档案")}</button>`:''}
 ${memory?`<small id="memoryCount">${esc($('#memoryCount')?.textContent)}</small>`:''}
 </div>${isSearch()?`<div class="criteria-help">${esc(isLimited()&&!globalScope?caption():arcT("全部私人档案"))} · ${mode==='recall'&&query?arcT("按相关程度排序，仅含有效内容"):arcT("按最近更新排序")}${opts?' · '+esc(Object.values(options).filter(Boolean).join(' / ')):''}</div>`:''}
 ${batch?`<div class="select-bar"><button class="link" data-lib="selectall">${arcHT("选中本页")}</button><span>${arcHT("已选 {n} 条",{n:chosen.size})}</span><span class="spacer"></span><button class="primary" data-lib="file" ${chosen.size?'':'disabled'}>${arcHT("移入目录")}</button></div>`:''}</div>`;
}
function editableRows(list){
 return list.map(x=>batch?`<div class="batchItem"><input type="checkbox" class="pickRecord" data-record="${x.id}" aria-label="${arcHT("选择")} ${esc(x.title)}" ${chosen.has(x.id)?'checked':''}>${row(x,true)}</div>`:row(x,true)).join('');
}
function pages(){
 if(!isSearch()||!(more||offset))return '';
 return `<div class="pagebar"><button class="border" data-lib="prev" ${offset?'':'disabled'}>${arcHT("上一页")}</button><small>${arcHT("第 {n} 页",{n:Math.floor(offset/limit)+1})}</small><button class="border" data-lib="next" ${more?'':'disabled'}>${arcHT("下一页")}</button></div>`;
}
function filters(){
 const dialog=$('#filters');
 const authors=[...new Set(all.flatMap(x=>x.status==='paused'?[]:x.authors))];
 const topics=[...new Set(all.filter(x=>x.status!=='paused').map(x=>x.topic))];
 const select=(k,label,values)=>`<label class="field">${label}<select name="${k}"><option value="">${arcHT("不限")}</option>${values.map(v=>`<option ${v===options[k]?'selected':''} value="${esc(v)}">${esc(v)}</option>`).join('')}</select></label>`;
 dialog.innerHTML=`<form id="criteria-form"><div class="spread dialoghead"><h2>${arcHT("筛选档案")}</h2>${closeBut('filters')}</div>
 <div class="inside">${view==='topic'&&!globalScope?'':select('topic',arcT("主题"),topics)}
 ${select('author',arcT("发言人或记录来源"),authors)}
 <div class="datepair"><label class="field">${arcHT("更新自")}<input type="date" name="from" value="${esc(options.from)}"></label><label class="field">${arcHT("更新至")}<input type="date" name="to" value="${esc(options.to)}"></label></div>
 <small>${DeskUI.candidate||!deskFeatures.archive?arcT("按更新时间查找。"):arcT("导入的对话按原日期查找，其他档案按更新时间查找。")}${arcHT("可按发言人筛选。")}</small>
 </div><div class="bottom"><button type="button" class="quiet" data-close="filters">${arcHT("取消")}</button><button class="primary" id="applyFilter" type="submit">${arcHT("应用筛选")}</button></div></form>`;
 dialog.querySelector('form').onsubmit=ev=>{
  ev.stopPropagation();ev.preventDefault();
  const next=Object.fromEntries(new FormData(ev.target));
  if(next.from&&next.to&&next.from>next.to){toast(arcT("结束日期应晚于或等于开始日期。"));return;}
  options=next;filter='全部';resetSearch();dialog.close();refresh().catch(tell);
 };
 dialog.showModal();
}
async function launch(){
 if(!deskFeatures.memory)return;
 const d=$('#agentPanel');
 const seq=++agentSeq;
 const head=`<div class="spread dialoghead"><h2>${DeskUI.candidate?arcT("我的续接"):arcT("助手续接")}</h2>${closeBut('agentPanel')}</div>`;
 d.innerHTML=head+`<div class="inside"><p>${arcHT("正在启动独立进程，核对当前身份和有效记忆…")}</p></div>`;
 if(!d.open)d.showModal();
 try{
  const response=await api('assistant_preview');
  if(seq!==agentSeq||!d.open)return;
  const seen=new Set();
  function evidence(ref){
   if(!deskFeatures.archive||!ref)return '';
   const line=arcHT(ref.kind==='原话'?"第 {n} 句":"第 {n} 行",{n:Number(ref.index)+1});
   return `<button class="link pilot-source" data-lib="pilotSource" data-key="${esc(ref.id)}" data-version="${esc(ref.version)}" data-index="${Number(ref.index)}">
      ${icon('link')}<span class="clip">${esc(ref.title)}</span>${line}${icon('right')}</button>`;
  }
  function item(list,label,instant=false){
   const rows=list.map(x=>{
    const version=esc(x.version||all.find(r=>r.id===x.id)?.version);
    if(seen.has(x.id))return `<button class="link pilot-duplicate" data-lib="pilotOpen" data-version="${version}" data-key="${esc(x.id)}">${esc(x.title)}${icon('right')}</button>`;
    seen.add(x.id);
    return `<button class="mini" ${instant?'data-memory="open-instant"':'data-lib="pilotOpen"'} data-version="${version}" data-key="${esc(x.id)}">
      ${x.topic?`<small>${esc(x.topic)}</small>`:''}<b>${esc(x.title)}</b><span class="pilot-text">${esc(originLine(x,x.text))}${x.truncated?'…':''}</span>
      </button>${evidence(x.evidence)}`;
   }).join('');
   return `<div class="pilot-section"><h3>${label}</h3>${rows||`<p class="muted">${arcHT("暂无可续接的记录")}</p>`}</div>`;
  }
  const headItems=item(response.next_steps,arcT("最近待办"))+item(response.decisions,arcT("最近约定或偏好"));
  const layers=[['instant',arcT("即时暂存")],['core',arcT("核心记忆")],['long',arcT("长期记忆")],['recent',arcT("近期记忆")]];
  const groups=layers.map(([k,label])=>{
   const extra=(response[k]||[]).filter(x=>!seen.has(x.id));
   return extra.length?item(extra,label,k==='instant'):'';
  }).join('');
  d.innerHTML=head+`<div class="inside"><span class="tagline">${icon('check')}${esc(response.label)} ${arcHT("· 已读取私人空间")}</span>
    ${headItems}${groups}
    <p class="footnote">${arcHT("刚刚由本机独立进程读取，每类最多显示一条。")}${response.instant_count>0?`${arcHT("有")} ${Number(response.instant_count)} ${arcHT("条暂记可续接。")}`:''}${DeskUI.candidate?arcT("仅显示本人的内容，不读取其他助手的私人记忆。"):arcT("本次仅使用合成数据，未接入日常聊天窗口。")}</p>
    <button class="border" data-lib="again">${icon('history')}${arcHT("再读一次")}</button></div>`;
 }catch(e){if(d.open&&seq===agentSeq)d.innerHTML=head+`<div class="inside">${esc(e.message)}</div>`;}
}
function detailFolder(x){
 if(!deskFeatures.archive)return '';
 return `<div class="file-strip"><span>${icon('folder')}${esc(folderName(tree.links[x.id]))}</span>${canWrite?`<button class="link" data-lib="organize" data-key="${x.id}">${arcHT("整理到…")}</button>`:''}</div>`;
}
async function handleClick(b){
 const v=b.dataset.lib;
 if(!deskFeatures.archive&&['pilotSource','organize','file','batch','selectall'].includes(v))return;
 if(!deskFeatures.memory&&['pilotSource','pilotOpen','again'].includes(v))return;
 if(v==='filter')return filters();
 if(v==='again')return launch();
 if(v==='pilotOpen'){$('#agentPanel').close();return openRecord(b.dataset.key);}
 if(v==='pilotSource'){$('#agentPanel').close();return openRecord(b.dataset.key,Number(b.dataset.index),b.dataset.version);}
 if(v==='organize')return FolderUI.organize([b.dataset.key]);
 if(v==='file')return FolderUI.organize([...chosen]);
 if(v==='batch'){batch=!batch;chosen.clear();paint();return;}
 if(v==='selectall'){
  const list=[...document.querySelectorAll('.pickRecord')];
  list.forEach(x=>chosen.add(x.dataset.record));paint();return;
 }
 if(['search','recall'].includes(v)){mode=v;resetSearch();}
 if(v==='clear'){options={};resetSearch();}
 if(v==='scope'){globalScope=!globalScope;delete options.topic;filter='全部';resetSearch();}
 if(v==='prev'||v==='next'){offset=Math.max(0,offset+(v==='prev'?-limit:limit));scrollTo(0,0);}
 await refresh();
}
document.getElementById('agentPanel').addEventListener('close',e=>{
 if(!e.target.open){agentSeq++;e.target.replaceChildren();}
});
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-lib]');
 if(!b)return;
 e.preventDefault();e.stopImmediatePropagation();
 handleClick(b).catch(tell);
});
document.addEventListener('change',e=>{
 if(!e.target.matches('.pickRecord'))return;
 const id=e.target.dataset.record;
 if(e.target.checked)chosen.add(id);else chosen.delete(id);
 $('#searchbar').innerHTML=controls();
});
window.Library={init,clear,inFolder,reset,resetSearch,isSearch,args,paramsReady,caption,treeReady,side,editableRows,pages,launch,detailFolder,
 searchOp:()=>query&&mode==='recall'?'recall':'search',count:()=>total,isGlobal:()=>globalScope||!isLimited(),alias:()=>alias,labels:()=>labels};
})();
