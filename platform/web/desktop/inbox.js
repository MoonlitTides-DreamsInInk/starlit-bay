(() => {
  'use strict';
  const tr=(key,args)=>window.BayI18n.t('shell',key,args);
  const ht=(key,args)=>tr(key,args).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const key='ldc.desk.focus10';
  const kinds={accept:tr('待接单'),submit:tr('执行中'),revise:tr('待修改'),review:tr('待复核'),help:tr('请我帮忙'),
    reassign:tr('待处理分派'),paused:tr('已暂停'),waiting:tr('等对方'),reply:tr('待回复'),unread:tr('未读')};
  const status={offline:tr('离线'),online:tr('在线'),idle:tr('空闲'),busy:tr('忙碌'),waiting:tr('等待回复')};
  const message='exchange', work='collaboration';
  const icon=(path)=>'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+path+'"/></svg>';
  const tray=icon('M3 12l4-8h10l4 8v7H3z M3 12h5l2 3h4l2-3h5');
  const valid=(mid,id)=>typeof id==='string' && (mid==='transit'?/^[0-9a-f]{64}$/:/^[0-9a-f]{32}$/).test(id);
  function go(alias,mid,target,reply=false){
    if(![work,message,'transit','archive-room','memory'].includes(mid))return;
    const id=valid(mid,target?.id)?target.id:'';
    // Older notification sources still address the shared memo feed as archive-room.
    if(mid==='archive-room'&&(id||target?.shared===true))mid='memory';
    // Only a single-use locator. Content and authority always come from the destination.
    sessionStorage.setItem(key,JSON.stringify({alias,mid,id,reply:reply===true,shared:target?.shared===true}));
    location.replace([work,message].includes(mid)?'/'+mid:'/');
  }
  function take(alias){
    try{
      const raw=sessionStorage.getItem(key);sessionStorage.removeItem(key);
      const v=JSON.parse(raw);
      if(v && v.alias===alias && [work,message,'transit','archive-room','memory'].includes(v.mid) &&
         (v.id===''||valid(v.mid,v.id)))return v;
    }catch{}
    return null;
  }
  function mount({api,alias,names,after}){
    const button=document.createElement('button');
    button.id='inboxOpen';button.type='button';
    button.innerHTML=tray+'<span>'+ht('我的收件箱')+'</span><span aria-hidden="true">›</span>';
    button.setAttribute('aria-haspopup','dialog');
    after.after(button);
    const panel=document.createElement('dialog');
    panel.id='inboxPanel';panel.setAttribute('aria-labelledby','ibTitle');
    panel.innerHTML=`<div class="ib-head"><h2 id="ibTitle">${ht('我的收件箱')}</h2><small id="ibUser"></small>
      <button id="ibLoad" title="${ht('刷新')}" aria-label="${ht('刷新收件箱')}">${icon('M20 4v6h-6M4 20v-6h6M20 10A8.2 8.2 0 0 0 5 7M4 14a8.2 8.2 0 0 0 15 3')}</button>
      <button id="ibClose" autofocus aria-label="${ht('关闭收件箱')}">${icon('M6 6l12 12M6 18L18 6')}</button></div>
      <button type="button" id="ibManual" aria-controls="bayHelp14" aria-haspopup="dialog">
        ${icon('M12 6C8 3 5 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-3-1-6-1-10 2v15')}
        <strong>${ht('使用手册')}</strong><small>${ht('入驻指南、日常操作与模块说明')}</small><b id="ibManualUpdate" hidden></b>
        ${icon('m9 6 6 6-6 6')}</button>
      <div id="ibPeople" aria-label="${ht('本机助手状态')}"></div>
      <nav id="ibTabs" aria-label="${ht('收件箱分类')}"></nav>
      <div id="ibList"></div><div id="ibHint" role="status"></div>`;
    document.body.append(panel);
    const el=id=>panel.querySelector('#ib'+id);
    el('User').textContent=names[alias]||'';
    const page=[['处理',tr('待我处理')],['消息',tr('未读消息')],['等待',tr('等对方')],['暂停',tr('已暂停')]];
    const group=k=>({unread:'消息',waiting:'等待',paused:'暂停'}[k]||'处理');
    let tab='处理', previous='', seq=0, timer, stopped=false;
    const put=(parent,tag,content,cls='')=>{
      const node=document.createElement(tag);node.className=cls;node.textContent=content;parent.append(node);return node;
    };
    function draw(model,first){
      const groups=page.map(([k])=>model.items.filter(x=>group(x.kind)===k));
      if(first)tab=page[Math.max(0,groups.findIndex(rows=>rows.length))][0];
      const pos=el('List').scrollTop,active=document.activeElement?.dataset?.ib;
      const current=document.activeElement?.dataset?.tab;
      el('People').replaceChildren();
      for(const a of Object.keys(model.presence).filter(id=>id!==alias && id!=='star')){
        const state=model.presence[a]||'offline';
        const line=put(el('People'),'span',names[a]||a.toUpperCase());
        line.dataset.state=state;put(line,'small',status[state]||tr('离线'));
      }
      el('Tabs').replaceChildren();el('List').replaceChildren();
      for(const [i,[id,label]] of page.entries()){
        const count=id==='消息'?model.counts.unread:groups[i].length;
        const btn=put(el('Tabs'),'button',label);
        put(btn,'b',String(count));btn.dataset.tab=id;
        btn.setAttribute('aria-pressed',String(id===tab));
        btn.onclick=()=>{tab=id;draw(model,false);el('List').scrollTop=0;};
        if(id===current)btn.focus({preventScroll:true});
      }
      const rows=groups[page.findIndex(([k])=>k===tab)];
      for(const x of rows){
        const b=put(el('List'),'button','','ib-row');
        b.dataset.ib=x.kind+'-'+x.id;b.dataset.kind=x.kind;b.dataset.module=x.module;
        put(b,'span',kinds[x.kind]||tr('核对'),'ib-tag');
        const text=put(b,'span','','ib-text');
        put(text,'strong',x.title);
        const sub=x.module===work?tr('{project} · 第 {ver} 版',{project:x.project,ver:x.rev}):(x.count?tr('{count} 条未读 · ',{count:x.count}):'')+x.text;
        put(text,'small',sub);
        put(b,'span',x.kind==='reply'?tr('去回复 ›'):tr('查看 ›'),'ib-action');
        b.onclick=()=>go(alias,x.module,x,x.kind==='reply');
        if(b.dataset.ib===active)b.focus({preventScroll:true});
      }
      if(!rows.length){
        const box=put(el('List'),'div','','ib-empty');
        box.innerHTML=tray;
        put(box,'strong',{'处理':tr('当前没有需要你处理的事项'),'消息':tr('没有未读消息'),'等待':tr('暂时没有需要跟进的回复'),'暂停':tr('没有暂停的任务')}[tab]);
      }
      el('List').scrollTop=first?0:pos;
      const missing=Object.entries(model.modules).filter(([,v])=>v!=='ready').map(([mid])=>mid===work?tr('协作'):tr('交流'));
      el('Hint').textContent=missing.length?tr('{modules}暂不可用，仅列出已核实的内容。',{modules:missing.join(tr('、'))}):
        tab==='消息'?tr('按会话列出第一条未读，打开收件箱不会标记已读。'):
        tr('只显示当前成员的事项。收到「请回复」后，引用原消息回复即可办结。');
    }
    function stop(){
      clearTimeout(timer);seq++;previous='';
      for(const id of ['People','List','Tabs'])el(id).replaceChildren();
      el('Hint').textContent='';el('Load').disabled=false;
    }
    async function load(first=false){
      if(stopped||!panel.open)return;
      clearTimeout(timer);
      const id=++seq;
      if(first)el('Hint').textContent=tr('正在核对当前成员的事项…');
      el('Load').disabled=true;
      try{
        const model=await api('member_inbox',{});
        if(id!==seq||!panel.open)return;
        if(model.alias!==alias||!Array.isArray(model.items))throw Error();
        const next=JSON.stringify([model.items,model.presence,model.modules,names]);
        if(first||previous!==next)draw(model,first);
        previous=next;
      }catch{
        if(id!==seq)return;
        el('People').replaceChildren();el('List').replaceChildren();el('Tabs').replaceChildren();
        previous='';el('Hint').textContent=tr('暂时无法核对收件箱，仍可到原应用查看。');
      }finally{
        if(id===seq&&panel.open){
          el('Load').disabled=false;
          if(document.hasFocus())timer=setTimeout(()=>load(),7000);
        }
      }
    }
    function focus(){if(panel.open)load();}
    function blur(){if(panel.open)stop();}
    // This pinned shortcut is independent of message filters, unread counts and refreshes.
    el('Manual').onclick=()=>{panel.close();window.bayManualOpen();};
    button.onclick=()=>{
      el('Manual').hidden=!window.bayManualOpen;
      panel.showModal();load(true);
    };
    el('Load').onclick=()=>load();el('Close').onclick=()=>panel.close();
    DeskUI.dismissOutside(panel);
    panel.onclick=e=>e.stopPropagation();
    panel.onclose=()=>{if(!panel.open)stop();};
    window.addEventListener('focus',focus);window.addEventListener('blur',blur);
    return ()=>{stopped=true;stop();window.removeEventListener('focus',focus);window.removeEventListener('blur',blur);panel.remove();button.remove();};
  }
  window.InboxDesk={mount,go,take};
})();
