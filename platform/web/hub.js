(() => {
  'use strict';
  const tr = (key, values) => window.BayI18n.t('base', key, values);
  const $=s=>document.querySelector(s), root=$('#hubView');
  const mid=location.pathname.slice(1), token=sessionStorage.getItem('arc.session');
  const incoming=sessionStorage.getItem('ldc.selected');
  sessionStorage.removeItem('ldc.selected');
  const member=$('#hubMember'), alertBox=$('#hubToast'), form=$('#hubArchive form');
  const {candidate}=DeskUI;
  const roster={};
  const edition=candidate?tr('单机正式版'):tr('合成体验');
  $('#hubEdition').textContent=edition;
  document.title=tr('幻星湾')+' · '+(mid==='collaboration'?tr('协作'):tr('交流'))+' · '+edition;
  const changes=new BroadcastChannel('desktop-modules-05'), room=new BroadcastChannel('room-v2');
  const writes=new Set(['send','seen','profile','group','preference','post','project','create','accept','discuss','submit','approve','return','decline','request_reassign','reassign','keep','pause','resume','ask_help','answer_help']);
  const key=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');
  let unmountHelp,unmountNotices,page, current, refreshTimer, closed=false, archived, busy=false, pending, saving=false, toastTimer, checking=false;
  const available=k=>!!current?.available[k];
  let changedVersion=false;
  function markChanged(){
    if(changedVersion||closed)return;
    changedVersion=true;
    const tab=$('#hubBar [data-go="/'+mid+'"]');
    tab.textContent=tr('重开{module}',{module:mid==='exchange'?tr('交流'):tr('协作')});
    tab.title=tr('这个模块发生了变化，重新打开后可继续使用。');
    tab.disabled=false;
    toast(tr('此模块已变更，请保留草稿，再点上方「{tab}」。',{tab:tab.textContent}));
  }
  async function reopen(){
    if(saving||busy||closed||!await leave())return;
    busy=true;
    try{
      const view=await request('desktop_modules');
      location.replace(view.modules.some(m=>m.id===mid&&m.status==='enabled')?'/'+mid:'/');
    }catch(e){toast(e.message);}
    finally{busy=false;}
  }
  function toast(text){
    alertBox.textContent=text;alertBox.hidden=false;
    clearTimeout(toastTimer);toastTimer=setTimeout(()=>alertBox.hidden=true,3300);
  }
  async function request(op,data={}){
    const ctrl=new AbortController(),limit=setTimeout(()=>ctrl.abort(),30000);
    try{
      const res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Archive':token||''},
        body:JSON.stringify({...data,op}),cache:'no-store',signal:ctrl.signal});
      const value=await res.json();
      if(!res.ok)throw Object.assign(new Error(tr(value.error||'请求未确认')),{status:res.status});
      return value;
    }catch(e){
      if(e.status)throw e;
      throw Error(tr('未收到确认，重试时请保留原来的内容。'));
    }finally{clearTimeout(limit);}
  }
  async function api(action,args={}){
    if(changedVersion)throw Error(tr('此模块已变更，请保留草稿后重新打开。'));
    const r=await request('suite',{module:mid,action,args});
    if(writes.has(action))changes.postMessage(mid);
    return r;
  }
  window.hubHasDraft=()=>!!(busy||saving||page?.dirty?.()||document.querySelector('dialog[open]:not(#hubLeave):not(#bayHelp14)'));
  function leave(){
    if(!page?.dirty?.())return Promise.resolve(true);
    const d=$('#hubLeave'); if(d.open)return Promise.resolve(false);
    d.returnValue='';d.showModal();
    return new Promise(resolve=>d.addEventListener('close',()=>resolve(d.returnValue==='yes'),{once:true}));
  }
  $('#hubStay').onclick=()=>$('#hubLeave').close();
  $('#hubDiscard').onclick=()=>$('#hubLeave').close('yes');
  function finish(){
    if(closed)return;
    unmountHelp?.();unmountNotices?.();closed=true;clearTimeout(refreshTimer);room.close();changes.close();page?.dispose?.();
    if($('#hubArchive').open)$('#hubArchive').close();
    root.replaceChildren();
  }
  function failed(message){
    if(closed)return;
    finish();member.disabled=true;
    const card=document.createElement('div'), link=document.createElement('button');
    card.className='hub-loading';card.textContent=message;link.textContent=tr('返回工作台');
    link.onclick=()=>location.replace('/');card.append(link);root.append(card);
  }
  function nav(){
    for(const b of $('#hubBar nav').children){
      const url=b.dataset.go;
      b.disabled=!!(url!=='/'&&!available(url.slice(1)));
      if(url===location.pathname)b.setAttribute('aria-current','page');
      b.onclick=async()=>{
        if(url===location.pathname){if(changedVersion)await reopen();return;}
        if(await leave())location.replace(url);
      };
    }
  }
  async function toTask(id){
    if(available('collaboration')&&await leave()){
      sessionStorage.setItem('ldc.selected',id);location.replace('/collaboration');
    }
  }
  function archive(id){
    if(!available('memory'))return toast(tr('请先启用记忆库。'));
    form.reset();pending=null;archived=id;
    $('#hubMsg').textContent='';
    $('#hubNote').textContent=tr('只保存到{name}的私人记忆。请自行填写要点，原文和讨论记录不会随附。',{name:current.labels[current.alias]});
    $('#hubArchive').showModal();
  }
  $('#hubCancel').onclick=()=>$('#hubArchive').close();
  $('#hubArchive').oncancel=e=>{if(saving)e.preventDefault()};
  // Cancelling the leave prompt keeps its parent draft.
  DeskUI.dismissOutside($('#hubArchive'),()=>!saving&&!pending&&!DeskUI.edited(form)&&
    !form.elements.title.value&&!form.elements.text.value);
  DeskUI.dismissOutside($('#hubLeave'),()=>!saving);
  form.onsubmit=async e=>{
    e.preventDefault();if(saving)return;
    if(!available('memory')){$('#hubMsg').textContent=tr('请先启用记忆库。');return;}
    const data=Object.fromEntries(new FormData(form));
    const stamp=JSON.stringify(data);
    if(pending?.stamp!==stamp)pending={stamp,key:key()};
    saving=true;for(const el of form.elements)el.disabled=true;
    try{
      const result=await api('handoff',{id:archived,key:pending.key,...data});
      if(closed)return;
      $('#hubArchive').close();form.reset();
      if(result.confirmed){room.postMessage('update');toast(tr('已存入{name}的私人记忆',{name:current.labels[current.alias]}));}
      else toast(tr('底座已接收，记忆保存尚待核对，请查看模块面板。'));
    }catch(e){$('#hubMsg').textContent=e.message;}
    finally{saving=false;for(const el of form.elements)el.disabled=false;}
  };
  async function status(){
    const data=await request('suite_status',{module:mid});
    if(!DeskUI.sameEdition(data)||(candidate&&data.alias!=='star')||(current&&current.alias!==data.alias))
      throw Object.assign(Error(tr('本次身份已变化，请重新进入。')),{status:403});
    const labelsChanged=JSON.stringify(roster)!==JSON.stringify(data.labels);
    if(labelsChanged){
      for(const key in roster)delete roster[key];
      Object.assign(roster,data.labels);
    }
    const changed=current&&(labelsChanged||current.activity!==data.activity||current.projectActivity!==data.projectActivity||JSON.stringify(current.presence)!==JSON.stringify(data.presence)||JSON.stringify(current.available)!==JSON.stringify(data.available));
    current=data;nav();return changed;
  }
  async function refresh(force=false){
    if(closed||!page)return;
    if(checking){if(force)schedule();return;}
    checking=true;
    try{
      const changed=await status();
      if(!closed&&!changedVersion&&(force||changed))await page.refresh();
    }catch(e){
      if(e.status===503&&(changedVersion||window.hubHasDraft()))markChanged();
      else if(e.status===401||e.status===403||e.status===503)failed(e.message);
      else toast(e.message);
    }
    finally{checking=false;}
  }
  function schedule(){clearTimeout(refreshTimer);refreshTimer=setTimeout(()=>refresh(true),140);}
  changes.onmessage=e=>{
    if(e.data?.kind==='business-version'){
      // Recheck authorization normally, without replacing an unsent draft.
      if(e.data.id===mid)markChanged();
      refresh();return;
    }
    if(e.data===mid||e.data==='changed')schedule();
  };
  room.onmessage=e=>{if(e.data==='exit')failed(tr('工作台已关闭。'))};
  window.addEventListener('focus',()=>refresh(true));
  window.addEventListener('pagehide',finish);
  $('#hubNew').onclick=()=>window.open('/#'+token,'_blank','noopener');
  if(!candidate)member.onchange=async()=>{
    const target=member.value;member.value=current.alias;
    if(busy||target===current.alias||!await leave())return;
    busy=true;member.disabled=true;
    try{
      const {ticket}=await request('suite_switch',{target});
      sessionStorage.setItem('arc.session',ticket);finish();location.reload();
    }catch(e){toast(e.message);busy=false;member.disabled=false;}
  };
  function load(css){
    return new Promise((resolve,reject)=>{
      const el=document.createElement(css?'link':'script');
      if(css){el.rel='stylesheet';el.href='/'+mid+'.css';}
      else el.src='/'+mid+'.js';
      el.onload=resolve;el.onerror=()=>reject(Error(tr('未能加载模块界面。')));
      document.head.append(el);
    });
  }
  async function start(){
    if(!['exchange','collaboration'].includes(mid)||!/^[a-f0-9]{64}$/.test(token||''))throw Error(tr('请从本机工作台进入。'));
    await Promise.all([status(),load(true),load(false)]);
    if(candidate){
      const owner=document.createElement('span');
      owner.id='hubOwner';owner.textContent=current.labels.star;owner.title=tr('管理员 · {name}',{name:current.labels.star});
      member.replaceWith(owner);
    }else{
      member.replaceChildren(...Object.entries(current.labels).filter(([k])=>!k.startsWith('hx')).map(([k,label])=>new Option(label,k)));
      member.value=current.alias;
      member.hidden=false;
    }
    const focus=window.InboxDesk?.take(current.alias);
    const focusId=focus?.mid===mid?focus.id:'';
    let source=null;
    if(!focusId&&incoming&&mid==='collaboration'){
      try{source=await api('origin',{id:incoming});}
      catch{toast(tr('无法核对本条消息，已取消转任务。'));}
    }
    const module=mid==='exchange'?window.LdcExchange:window.LdcCollaboration;
    page=await module.mount({root,request,presence:()=>current?.presence||{},alias:current.alias,labels:roster,key,available,api,toast,archive,toTask,source,focusId,wantReply:Boolean(focusId&&focus.reply)});
    unmountHelp=window.BayHelp14?.mount(request);
    unmountNotices=window.NoticeDesk?.mount({api:request,alias:current.alias,host:$('#noticeHost'),
      go:async (target,ref)=>{
        if(target===mid&&!ref?.id){await refresh(true);return;}
        if(!await leave()||closed)return;
        if(window.InboxDesk){InboxDesk.go(current.alias,target,ref);return;}
        if(target==='transit')sessionStorage.setItem('noticeDestination',current.alias);
        location.replace(['exchange','collaboration'].includes(target)?'/'+target:'/');
      }});
    if(!candidate)member.disabled=false;
    setInterval(()=>refresh(),3200);
  }
  start().catch(e=>failed(e.message));
})();
