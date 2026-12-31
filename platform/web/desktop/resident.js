(() => {
  'use strict';
  const tr=(source,params)=>window.BayI18n.t('aux',source,params);
  // Escape translated UI labels before inserting them into static markup.
  const escapeLabel=text=>text.replaceAll('&','&amp;').replaceAll('<','&lt;')
    .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
  const ht=source=>escapeLabel(tr(source));
  const who={xi:'助手丙',ink:'助手甲',desk:tr('幻星湾')};
  const modes={running:tr('监听中'),paused:tr('已暂停'),expired:tr('授权过期'),idle:tr('未开通'),revoked:tr('已撤销')};
  const stages={begin:tr('准备中'),greeting:tr('等待问候回复'),propose:tr('助手丙拟定分工'),offer:tr('协商分工'),assigned:tr('等待接单'),active:tr('清点中'),result:tr('核对合计'),done:tr('已完成'),deferred:tr('已暂缓'),hold:tr('待复核')};
  function mount({api,icon,after}) {
    const trigger=document.createElement('button');
    trigger.id='residentOpen';
    trigger.type='button';
    trigger.setAttribute('aria-haspopup','dialog');
    trigger.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="2.1"/><path d="M7.6 7.7a6.1 6.1 0 0 0 0 8.6m8.8 0a6.1 6.1 0 0 0 0-8.6M4.7 5a10 10 0 0 0 0 14m14.6 0a10 10 0 0 0 0-14"/></svg>${ht('常驻协作')}`+icon('right');
    after.after(trigger);
    const dlg=document.createElement('dialog');
    dlg.id='residentPanel';
    dlg.setAttribute('aria-labelledby','residentHeading');
    dlg.innerHTML=`<header><div><h2 id="residentHeading">${ht('常驻协作')}</h2><p>${ht('助手甲与助手丙 · 本机合成演练')}</p></div>
      <button type="button" class="bare" data-do="close" aria-label="${ht('关闭常驻协作')}">×</button></header>
      <div class="rs-main"><div class="rs-presence"><strong data-el="mode"></strong><span data-el="ink"></span><span data-el="xi"></span><small data-el="count"></small></div>
      <p class="rs-feedback" data-el="note" role="status"></p>
      <div class="rs-actions"><button class="border" data-job="greeting">${ht('发个问候')}</button><button class="primary" data-job="ink">${ht('助手甲发起巡灯')}</button><button class="border" data-job="xi">${ht('助手丙发起巡灯')}</button></div>
      <div class="rs-log"><div class="rs-list" data-el="list" aria-label="${ht('最近活动')}"></div>
      <section><h3 data-el="title"></h3><p data-el="sub"></p><ol data-el="events"></ol></section></div>
      </div><footer><small data-el="expires"></small><button class="quiet" data-do="pause">${ht('暂停')}</button><button class="quiet" data-do="revoke">${ht('撤销监听')}</button></footer>
      <div class="rs-confirm" hidden><p>${ht('撤销后停止新接单，并移除等待中的任务。已有对话、项目和 A、B 的个人记忆授权保留。重新开启需要另行授权。')}</p><button class="border" data-do="cancel">${ht('取消')}</button><button class="primary" data-do="confirm">${ht('确认撤销')}</button></div>`;
    document.body.append(dlg);
    const el=k=>dlg.querySelector('[data-el="'+k+'"]');
    const btn=k=>dlg.querySelector('[data-do="'+k+'"]');
    const box=dlg.querySelector('.rs-confirm');
    const jobs=[...dlg.querySelectorAll('[data-job]')];
    let selected='',active=null,latest='',busy=false,reading=false,retired=false,timer,generation=0;
    const view=(data,force=false)=>{
      const running=data.mode==='running'&&!data.error;
      el('mode').textContent=data.error?tr('待处理'):modes[data.mode];
      for(const [id,online] of [['ink',data.ink&&running],['xi',data.peer]]){
        el(id).textContent=online?tr('{name}在线',{name:who[id]}):tr('{name}未连接',{name:who[id]});
        el(id).dataset.online=String(online);
      }
      el('count').textContent=tr('已收 {count} 次回应 · 排队 {waiting} 项',{count:data.count,waiting:data.waiting});
      el('expires').textContent=data.end&&['running','paused'].includes(data.mode)?
        tr('试用至 ')+new Date(data.end*1000).toLocaleString(document.documentElement.lang,{month:'long',day:'numeric',hour:'2-digit',minute:'2-digit'}):tr('仅限本次合成副本');
      el('note').textContent=data.error||(!running?(data.mode==='paused'?tr('已暂停。继续后按原进度处理。'):tr('监听未启用。个人记忆授权可在助手接入里查看。')):
        data.peer?tr('按本机规则回应合成事件。不会读取聊天或调用模型。'):tr('等待助手丙的 DSH 连接。未处理的消息会保留。'));
      jobs.forEach(b=>b.disabled=busy||!running||data.waiting>=5||!box.hidden);
      btn('pause').hidden=btn('revoke').hidden=!['running','paused'].includes(data.mode);
      btn('pause').textContent=running?tr('暂停'):tr('继续');
      btn('pause').disabled=btn('revoke').disabled=busy||!box.hidden;
      const rows=[data.current,...data.recent].filter(Boolean);
      const stamp=JSON.stringify(rows);
      if(!force&&latest===stamp)return;
      latest=stamp;
      const chosen=rows.find(x=>x.id===selected)||rows[0];
      el('list').replaceChildren(...rows.map(item=>{
        const b=document.createElement('button');
        const t=document.createElement('b'),info=document.createElement('small');
        t.textContent=item.title;info.textContent=stages[item.stage];
        b.append(t,info);
        b.setAttribute('aria-pressed',String(item===chosen));
        b.onclick=()=>{selected=item.id;view(active,true);};
        return b;
      }));
      el('title').textContent=chosen?.title||tr('等待第一条消息');
      el('sub').textContent=chosen?(chosen.summary||stages[chosen.stage])+(chosen.counter?tr(' · 调整过分工'):''):tr('发个问候，或选一位助手先提分工。');
      el('events').replaceChildren(...(chosen?.events||[]).map(evt=>{
        const li=document.createElement('li'),by=document.createElement('b'),txt=document.createElement('span');
        by.textContent=who[evt.who];txt.textContent=evt.text;li.dataset.actor=evt.who;
        li.append(by,txt);return li;
      }));
      el('events').scrollTop=el('events').scrollHeight;
    };
    async function sync(action='status',args={}){
      const write=action!=='status';
      if(retired||busy||(!write&&reading)||!dlg.open)return;
      if(write){busy=true;generation++;if(active)view(active);}else reading=true;
      const seq=generation;
      try{
        const data=await api('resident_xi',{action,...args});
        if(!retired&&seq===generation&&dlg.open){
          active=data;
          if(write)selected='';
          view(data);
        }
      }catch(err){
        if(seq===generation&&!retired&&dlg.open)el('note').textContent=err.message||tr('未能刷新，请稍后再试。');
      }finally{
        if(write){busy=false;if(!retired&&dlg.open&&active){
          const note=el('note').textContent;view(active);el('note').textContent=note;
        }}else reading=false;
      }
    }
    trigger.onclick=()=>{
      if(retired||dlg.open)return;
      latest='';selected='';box.hidden=true;active=null;el('note').textContent=tr('正在核对连接…');
      jobs.forEach(b=>b.disabled=true);btn('pause').disabled=btn('revoke').disabled=true;
      dlg.showModal();sync();timer=setInterval(()=>sync(),2000);
    };
    jobs.forEach(b=>b.onclick=()=>sync('add',{kind:b.dataset.job,key:crypto.randomUUID().replaceAll('-','')}));
    btn('pause').onclick=()=>sync(active.mode==='paused'||active.error?'resume':'pause');
    btn('revoke').onclick=()=>{box.hidden=false;view(active);btn('cancel').focus();};
    btn('cancel').onclick=()=>{box.hidden=true;view(active);};
    btn('confirm').onclick=()=>{box.hidden=true;sync('revoke');};
    btn('close').onclick=()=>{if(!busy)dlg.close();};
    DeskUI.dismissOutside(dlg,()=>!busy);
    dlg.oncancel=e=>{if(busy)e.preventDefault();};
    dlg.onclose=()=>{clearInterval(timer);generation++;};
    return ()=>{retired=true;clearInterval(timer);generation++;dlg.remove();trigger.remove();};
  }
  window.BayResident={mount};
})();
