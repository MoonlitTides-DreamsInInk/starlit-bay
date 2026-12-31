(function(){
'use strict';
const arcT = (source, values) => window.BayI18n.t('archive-room', source, values);
const arcHT = (source, values) => String(arcT(source, values) ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));

// The owner supplies only the active private space. No cached folder data crosses identities.
let env=null, byId=new Map(), order=[], collapsed=new Set(), dialog=null, epoch=0, busy=false;
const h=s=>env.esc(s);
const glyph=k=>env.icon(k);
const dots='<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="19" cy="12" r="1.7"/></svg>';
const nameOf=id=>byId.get(id)?.name||arcT("未分类");
function pathOf(id){
 const path=[];
 while(id&&byId.has(id)){
  const node=byId.get(id);path.push(node.name);id=node.parent;
 }
 return path.reverse().join(' / ');
}
function branch(id){
 const found=new Set([id]);
 for(const x of order)if(found.has(x.parent))found.add(x.id);
 return found;
}
function expand(id){
 while(id&&byId.has(id)){collapsed.delete(id);id=byId.get(id).parent;}
}
function collect(){
 const {nodes,links}=env.tree;
 byId=new Map(nodes.map(n=>[n.id,{...n,kids:[],count:0,depth:0}]));
 const roots=[];
 for(const node of byId.values()){
  const parent=byId.get(node.parent);
  (parent?parent.kids:roots).push(node);
 }
 let unsorted=0;
 for(const item of env.items){
  if(item.status==='paused')continue;
  const folder=byId.get(links[item.id]);
  if(folder)folder.count++;
  else unsorted++;
 }
 order=[];
 const remaining=roots.reverse();
 while(remaining.length){
  const node=remaining.pop();
  order.push(node);
  for(let k=node.kids.length-1;k>=0;k--){
   const child=node.kids[k];child.depth=node.depth+1;remaining.push(child);
  }
 }
 for(let j=order.length-1;j>=0;j--){
  const item=order[j],parent=byId.get(item.parent);
  if(parent)parent.count+=item.count;
 }
 return unsorted;
}
function row(item){
 const {id,name,count,depth,kids}=item;
 const open=!collapsed.has(id),selected=id===env.current;
 const canManage=env.canWrite&&id!=='unsorted';
 const arrow=kids.length?`<button type="button" data-folder-action="toggle" data-id="${id}" aria-expanded="${open}" aria-label="${open?arcT("收起"):arcT("展开")}${h(name)}" class="fd-arrow">${glyph('right')}</button>`:'<span class="fd-indent"></span>';
 const edit=canManage?`<button type="button" class="fd-more" data-folder-action="manage" data-id="${id}" aria-label="${arcHT("管理目录")} ${h(name)}" title="${arcHT("管理目录")}">${dots}</button>`:'';
 return `<div class="fd-row fd-d${Math.min(3,depth)}${selected?' fd-selected':''}">${arrow}
  <button type="button" class="fd-choose" data-folder-select="${id}" title="${h(pathOf(id)||name)}"${selected?' aria-current="page"':''}>
  ${glyph(id==='unsorted'?'all':'folder')}<span class="clip">${h(name)}</span><small>${count}</small></button>${edit}</div>`;
}
function draw(){
 const unsorted=collect();
 let html=`<div class="fd-title"><h3>${arcHT("我的目录")}</h3>${env.canWrite?`<button class="bare" type="button" data-folder-action="create" aria-label="${arcHT("新建一级分类")}" title="${arcHT("新建一级分类")}">${glyph('plus')}</button>`:''}</div>`;
 html+=row({id:'unsorted',name:arcT("未分类"),count:unsorted,depth:0,kids:[]});
 let skipBelow=Infinity;
 for(const node of order){
  if(node.depth>skipBelow)continue;
  skipBelow=collapsed.has(node.id)?node.depth:Infinity;
  html+=row(node);
 }
 env.root.innerHTML=html;
}
function render(incoming){
 if(!incoming?.root)return;
 const previous=env?.current;
 env=incoming;
 collect();
 if(env.current!==previous)expand(env.current);
 if(!env.canWrite&&dialog?.open)dialog.close();
 draw();
 env.root.onclick=e=>{
  const btn=e.target.closest('button');
  if(!btn)return;
  e.preventDefault();e.stopPropagation();
  const {folderSelect,folderAction,id}=btn.dataset;
  if(folderAction==='toggle'){
   if(collapsed.has(id))collapsed.delete(id);else collapsed.add(id);
   draw();env.root.querySelector(`[data-folder-action="toggle"][data-id="${id}"]`)?.focus({preventScroll:true});
  }else if(folderSelect)env.select(folderSelect);
  else if(env.canWrite&&folderAction==='create')show('create');
  else if(env.canWrite&&folderAction==='manage')show('manage',id);
 };
}
function clear(){
 epoch++;busy=false;
 if(dialog){dialog.close();dialog.remove();dialog=null;}
 if(env){env.root.replaceChildren();env.root.onclick=null;}
 env=null;byId.clear();order=[];collapsed.clear();
}
function organize(ids){
 if(!env?.canWrite||busy||!Array.isArray(ids)||!ids.length)return;
 const filtered=[...new Set(ids)];
 const visible=new Set(env.items.filter(i=>i.status!=='paused').map(i=>i.id));
 if(filtered.some(id=>!visible.has(id)))return env.toast(arcT("档案已变动，请刷新后重新选择。"));
 show(order.length?'assign':'create','',filtered);
}
function options(current,exclude,unfiled){
 const choices=[['',unfiled?arcT("未分类"):arcT("顶层（一级分类）")]];
 for(const n of order)if(!exclude.has(n.id))choices.push([n.id,pathOf(n.id)]);
 return choices.map(([id,name])=>`<option value="${id}"${id===current?' selected':''}>${h(name)}</option>`).join('');
}
function menuItem(op,symbol,label,warning=false){
 return `<button type="button" class="fd-command${warning?' fd-warning':''}" data-fd="${op}">${glyph(symbol)}${label}${glyph('right')}</button>`;
}
function show(mode,id='',ids=null,suggest=''){
 if(!env?.canWrite||busy)return;
 if(!dialog){
  dialog=document.createElement('dialog');
  dialog.id='folderDialog';dialog.setAttribute('aria-labelledby','fdHeading');
  document.body.append(dialog);
  DeskUI.dismissOutside(dialog,()=>!busy&&!dialog.querySelector('input,select,textarea'));
  dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
  dialog.addEventListener('close',()=>{if(dialog&&!dialog.open){dialog.replaceChildren();dialog.onclick=dialog.onsubmit=null;}});
 }
 const node=byId.get(id),revision=env.tree.revision;
 const enteredEpoch=epoch;
 if(id&&!node)return env.toast(arcT("目录已改变，请重新选择。"));
 const prior=ids?.length===1?env.tree.links[ids[0]]||'':null;
 const folder=mode==='create'?id:mode==='move'?node.parent:suggest||prior||'';
 const isBatch=mode==='assign'&&ids.length>1;
 const destination=mode==='assign';
 let title='',area='',action='',back='';
 if(mode==='manage'){
  title=arcT("管理目录");
  area=`<p class="fd-path">${h(pathOf(id))}</p>`+menuItem('create','plus',arcT("新建子目录"))+menuItem('rename','edit',arcT("重命名"))+menuItem('move','folder',arcT("移动目录"))+menuItem('delete','close',arcT("删除目录"),true);
 }else if(mode==='delete'){
  title=arcT("删除目录？");
  const removed=branch(id);
  const count=Object.values(env.tree.links).filter(k=>removed.has(k)).length;
  area=`<p class="fd-path">${h(pathOf(id))}</p><p>${arcHT("本目录")}${removed.size>1?arcT("及下方 ")+(removed.size-1)+arcT(" 个子目录"):''}${arcHT("将被删除。")}${count?count+arcT(" 条档案移回「未分类」，正文和历史版本都会保留。"):arcT("档案正文会保留。")}</p>`;
  action=arcT("删除目录");
 }else{
  if(mode==='create'){title=id?arcT("新建子目录"):arcT("新建一级分类");action=ids?arcT("创建并继续"):arcT("创建");}
  if(mode==='rename'){title=arcT("重命名目录");action=arcT("保存");}
  if(mode==='move'){title=arcT("移动目录");action=arcT("移动");}
  if(destination){title=isBatch?`${arcHT("整理")} ${ids.length} ${arcHT("条档案")}`:arcT("整理档案");action=arcT("确定归类");}
  if(destination){
   const note=isBatch?arcT("所选档案将统一移到目标目录，正文保持不变。"):arcT("当前位置　")+(pathOf(prior)||arcT("未分类"));
   area=`<p class="fd-path">${h(note)}</p>`;
  }else if(ids){
   area=`<p class="fd-path">${arcHT("先创建目录，再确认档案的归属。")}</p>`;
  }else if(id)area=`<p class="fd-path">${h(pathOf(id))}</p>`;
  if(mode==='create'||mode==='rename'){
   area+=`<label for="fdName" class="field">${arcHT("目录名称")}<input id="fdName" name="name" maxlength="64" required autocomplete="off" placeholder="${arcHT("填写目录名称")}" value="${mode==='rename'?h(node.name):''}"></label>`;
  }
  if(mode!=='rename'){
   const noChoice=isBatch&&!suggest;
   area+=`<label for="fdParent" class="field">${destination?arcT("目标目录"):arcT("上级目录")}<select id="fdParent" name="parent">${noChoice?`<option value="?" disabled selected>${arcHT("选择一个位置")}</option>`:''}${options(folder,mode==='move'?branch(id):new Set(),destination)}</select></label>`;
  }
  if(destination)area+=`<button type="button" class="link" data-fd="create">${glyph('plus')}${arcHT("新建目录")}</button>`;
 }
 if(mode!=='manage'&&id&&!ids)back=`<button type="button" class="bare" aria-label="${arcHT("返回目录选项")}" data-fd="manage">`+glyph('back')+'</button>';
 dialog.innerHTML=`<form id="fdForm"><div class="spread dialoghead"><div class="line">${back}<h2 id="fdHeading">${title}</h2></div>
 <button type="button" class="bare" data-fd="cancel" aria-label="${arcHT("关闭")}">${glyph('close')}</button></div>
 <div class="inside">${area}<p class="error" id="fdError" hidden role="alert"></p></div>
 ${action?`<div class="bottom"><button type="button" data-fd="cancel" class="quiet">${arcHT("取消")}</button>
 <button id="fdSubmit" class="primary${mode==='delete'?' fd-danger':''}" type="submit">${action}</button></div>`:''}</form>`;
 const form=dialog.querySelector('form');
 const field=name=>form.elements.namedItem(name);
 const error=msg=>{const e=form.querySelector('#fdError');e.hidden=false;e.textContent=msg;};
 dialog.onclick=e=>{
  e.stopPropagation();
  if(busy)return;
  const next=e.target.closest('button')?.dataset.fd;
  if(next==='cancel')dialog.close();
  else if(next)show(next,id,ids);
 };
 dialog.onsubmit=async e=>{
  e.preventDefault();e.stopPropagation();
  if(busy||!action)return;
  if(revision!==env.tree.revision)return error(arcT("其他窗口已更新目录。请关闭此框，重新选择操作。"));
  const args={revision,key:crypto.randomUUID().replaceAll('-','')};
  if(['move','delete','rename'].includes(mode))args.id=id;
  if(field('name'))args.name=field('name').value;
  if(field('parent'))args[destination?'folder':'parent']=field('parent').value;
  if(destination){
   args.ids=ids;
   if(args.folder==='?')return error(arcT("请先选择目录。"));
  }
  const button=form.querySelector('#fdSubmit');
  busy=true;button.disabled=true;button.textContent=arcT("保存中…");
  let result;
  try{
   result=await env.api('folder_'+mode,args);
   if(enteredEpoch!==epoch)return;
   dialog.close();
   env.tree=result;
   collect();expand(destination?args.folder:result.id);
   const removed=env.current&&env.current!=='unsorted'&&!byId.has(env.current);
   draw();
   busy=false;
   if(removed)env.select('unsorted');
   await env.refresh();
   if(enteredEpoch!==epoch)return;
   if(mode==='create'&&ids&&byId.has(result.id)){
    show('assign','',ids,result.id);return;
   }
   const message={create:arcT("目录已创建。"),rename:arcT("已更新目录名称。"),move:arcT("目录已移动。"),delete:arcT("已删除目录，原文保留。"),assign:args.folder?arcT("已放入「{folder}」。",{folder:nameOf(args.folder)}):arcT("档案已移回未分类。")};
   env.toast(message[mode]);
  }catch(err){
   if(enteredEpoch!==epoch)return;
   if(dialog?.open&&form.isConnected)error(err.message||arcT("保存未确认，请刷新核对。"));
   else env?.toast(arcT("请刷新后核对目录。"));
  }finally{
   if(enteredEpoch===epoch){busy=false;button.disabled=false;button.textContent=action;}
  }
 };
 if(!dialog.open)dialog.showModal();
 const first=field('name')||field('parent')||form.querySelector('[data-fd="create"]')||form.querySelector('[data-fd="cancel"]');
 first?.focus();if(mode==='rename')first.select();
};
function timeline(items){
 const fmt=new Intl.DateTimeFormat(document.documentElement.lang||'zh-CN',
  {year:'numeric',month:'long',day:'numeric',weekday:'short'});
 const days=new Map();
 for(const item of items){
  const day=fmt.format(item.at);
  if(!days.has(day))days.set(day,[]);
  days.get(day).push(item);
 }
 return Array.from(days,([date,rows])=>`<section class="archive-day"><h3>${h(date)}</h3>${Library.editableRows(rows)}</section>`).join('');
}
window.FolderUI=Object.freeze({render,organize,clear,timeline});
})();
