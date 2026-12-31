(() => {
  'use strict';
  const tr=(key,args)=>window.BayI18n.t('shell',key,args);
  const ht=(key,args)=>tr(key,args).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  // Only this local vocabulary reaches the panel. Events never supply display text or destinations.
  const groups = [
    ['exchange',tr('交流'),{direct:tr('私聊'),group:tr('群聊')},'M20.5 14a4 4 0 0 1-4 4H10l-6 3v-5Q3 15 3 13V8a4 4 0 0 1 4-4h9.5a4 4 0 0 1 4 4z M8 11h.2m3.8 0h.2m3.8 0h.2'],
    ['collaboration',tr('协作'),{assigned:tr('派单'),discussion:tr('讨论'),submitted:tr('提交'),returned:tr('退回'),approved:tr('验收')},'M9 6H5v15h14V6h-4 M9 4h6v4H9z M8.5 14l2.5 2.5 4.8-5'],
    ['archive-room',tr('记忆库'),{memo:tr('记忆变更')},'M4 5h6l2 2h9v12H3V5z M8 12h8m-8 3h5'],
    ['transit',tr('暂存区'),{mail:tr('收件')},'M3 5h18v14H3z M3 6l9 7 9-7']
  ];
  const states={current:tr('已核对'),off:tr('未订阅'),offline:tr('暂时离线'),resync:tr('需回来源核对'),paused:tr('已暂停'),denied:tr('暂不可用')};
  const svg=d=>`<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
  const bell=svg('M5.5 10a6.5 6.5 0 0 1 13 0c0 3 .5 4 2 6l.1 1H3.4l.1-1c1.5-2 2-3 2-6M10 20a2.5 2.5 0 0 0 4 0M12 2v1.4');
  const clock=t=>typeof t==='string'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(t);
  const count=n=>Number.isSafeInteger(n)&&n>=0;
  const snapshot=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s);
  function destination(mid,target){
    if(!target||typeof target!=='object'||Object.keys(target).length!==1)return null;
    if(mid==='archive-room'&&target.shared===true)return {shared:true};
    const id=target.id;
    return typeof id==='string'&&(mid==='transit'?/^[0-9a-f]{64}$/:/^[0-9a-f]{32}$/).test(id)?{id}:null;
  }
  const valid=(m,p=m?.prefs)=>m && count(m.revision) && p &&
    ['enabled','popup','quiet'].every(k=>typeof p[k]==='boolean') && clock(p.start) && clock(p.end) &&
    Array.isArray(p.categories) && p.categories.every(k=>typeof k==='string'&&groups.some(g=>Object.hasOwn(g[2],k))) &&
    m.snapshots && typeof m.snapshots==='object' && !Array.isArray(m.snapshots) &&
    Array.isArray(m.sources) && m.sources.length<=groups.length && new Set(m.sources.map(s=>s?.module)).size===m.sources.length &&
    m.sources.every(s=>s && groups.some(g=>g[0]===s.module) && typeof s.state==='string' && Object.hasOwn(states,s.state) &&
      Array.isArray(s.pending) && Number.isFinite(s.updated) && s.updated>=0 && s.updated<1e11 &&
      (s.state!=='current'||!s.pending.length||snapshot(m.snapshots.all)&&snapshot(m.snapshots[s.module]))) &&
    typeof m.pop==='boolean' && count(m.stats?.merged) && count(m.stats?.failures);
  const equal=(a,b)=>['enabled','popup','quiet','start','end'].every(k=>a[k]===b[k]) &&
    String([...a.categories].sort())===String([...b.categories].sort());
  function muted({quiet,start,end}){
    const now=new Date().toTimeString().slice(0,5);
    return quiet && (start<end?now>=start&&now<end:now>=start||now<end);
  }
  let previous;
  function mount({host,api,go,alias}){
    previous?.();
    const trigger=document.createElement('button'), panel=document.createElement('dialog'), toast=document.createElement('button');
    trigger.id='noticeOpen';
    trigger.type=toast.type='button';
    trigger.innerHTML=bell;
    trigger.title=tr('消息中心');
    trigger.setAttribute('aria-label',tr('消息中心'));
    trigger.setAttribute('aria-haspopup','dialog');
    trigger.setAttribute('aria-controls','noticeDialog');
    trigger.setAttribute('aria-expanded','false');
    host.append(trigger);
    toast.id='noticeToast';
    toast.hidden=true;
    toast.innerHTML=bell+'<span aria-live="polite"></span>';
    panel.id='noticeDialog';
    panel.setAttribute('aria-labelledby','noticeTitle');
    panel.innerHTML=`
      <div class="nt-top">
        <h2 id="noticeTitle">${ht('消息中心')}</h2><small id="noticeState"></small>
        <button type="button" id="noticeRefresh" aria-label="${ht('手动刷新')}">${svg('M20 4v6h-6M4 20v-6h6 M20 10A8.2 8.2 0 0 0 5 7 M4 14a8.2 8.2 0 0 0 15 3')}${ht('刷新')}</button>
        <button type="button" id="noticeClose" aria-label="${ht('关闭消息中心')}" autofocus>${svg('M6 6l12 12M6 18L18 6')}</button>
      </div>
      <p id="noticeError" role="alert" hidden></p>
      <div class="nt-content" hidden>
        <div class="nt-brief"><div><b id="noticeHeadline"></b><p id="noticeHint"></p></div>
          <button type="button" id="noticeClear">${ht('全部清除')}</button></div>
        <div class="nt-list">${groups.map(([mid,label,,path])=>`
          <div class="nt-row" data-mid="${mid}">
            <i>${svg(path)}</i><b>${label}</b><span></span>
            <button type="button" data-clear="${mid}" aria-label="${ht('清除{section}提醒',{section:label})}" hidden>${ht('清除')}</button>
            <button type="button" data-source="${mid}" aria-label="${ht('查看来源，')}${label}">${ht('查看')}${svg('M9 5l7 7-7 7')}</button>
          </div>`).join('')}</div>
        <details id="noticeSettings"><summary>${ht('订阅设置')}</summary>
          <form id="noticeForm" novalidate autocomplete="off">
            <label class="nt-switch"><input type="checkbox" id="noticeEnabled" role="switch">${ht('开启提醒')}</label>
            ${groups.map(([mid,label,choices])=>`<div class="nt-choices" data-group="${mid}" role="group" aria-label="${label}">
              <b>${label}</b><div>${Object.entries(choices).map(([k,v])=>`<label><input type="checkbox" name="category" value="${k}">${v}</label>`).join('')}</div></div>`).join('')}
            <div class="nt-options">
              <label><input type="checkbox" id="noticePopup">${ht('在应用内弹出提示')}</label>
              <label><input type="checkbox" id="noticeQuiet" aria-controls="noticeTimes">${ht('免打扰时段')}</label>
            </div>
            <div id="noticeTimes" hidden>
              <label>${ht('从')}<input type="time" id="noticeStart" required></label>
              <label>${ht('到')}<input type="time" id="noticeEnd" required></label>
              <small>${ht('按本机时间，可跨午夜。起止相同表示全天。')}</small>
            </div>
          </form>
        </details>
        <details id="noticeDiagnostics"><summary>${ht('运行情况')}</summary>
          <div class="nt-diag"><p id="noticeStats"></p><p id="noticeTimesLog"></p>
            <button type="button" id="noticeReset">${ht('清除订阅和记录')}</button></div>
        </details>
      </div>
      <div class="nt-foot">
        <small id="noticeStatus" role="status"></small>
        <button type="button" id="noticePause" hidden></button>
        <button type="button" id="noticeDiscard" hidden>${ht('撤销修改')}</button>
        <button type="submit" form="noticeForm" id="noticeSave" hidden>${ht('保存设置')}</button>
      </div>
      <div class="nt-question" hidden>
        <p role="alert" id="noticeQuestion"></p>
        <div><button type="button" id="noticeCancel">${ht('取消')}</button><button type="button" id="noticeConfirm"></button></div>
      </div>`;
    document.body.append(panel,toast);
    const q=s=>panel.querySelector(s), get=k=>q('#notice'+k), boxes=[...panel.querySelectorAll('[name=category]')];
    let model, base, dirty=false, writing=false, closed=false, stale=true, ask='', busy, timeout, ticker, hide;
    let resetRevision=0, conflict=false;
    const live=()=>!closed&&trigger.isConnected&&panel.isConnected;
    const front=()=>live()&&document.visibilityState==='visible'&&document.hasFocus();
    const foreground=()=>front()&&!document.querySelector('dialog[open]');
    const source=mid=>model?.sources.find(s=>s.module===mid);
    const say=text=>{ get('Status').textContent=text; };
    function error(text=''){
      get('Error').textContent=text;
      get('Error').hidden=!text;
    }
    function dot(value){
      trigger.toggleAttribute('data-pending',value);
      trigger.title=value?tr('消息中心 · 有更新'):tr('消息中心');
      trigger.setAttribute('aria-label',trigger.title);
    }
    function dismiss(){
      clearTimeout(hide);
      toast.hidden=true;
      toast.querySelector('span').textContent='';
    }
    function form(){
      return {enabled:get('Enabled').checked,categories:boxes.filter(b=>b.checked).map(b=>b.value),
        popup:get('Popup').checked,quiet:get('Quiet').checked,start:get('Start').value,end:get('End').value};
    }
    function load(p){
      base=p;
      dirty=conflict=false;
      for(const k of ['Enabled','Quiet','Popup'])get(k).checked=p[k.toLowerCase()];
      get('Start').value=p.start;get('End').value=p.end;
      for(const b of boxes)b.checked=p.categories.includes(b.value);
    }
    function controls(){
      panel.toggleAttribute('data-writing',writing);
      panel.toggleAttribute('data-dirty',dirty);
      panel.setAttribute('aria-busy',String(!!busy));
      get('Refresh').disabled=!!busy||!!ask;
      get('Close').disabled=writing;
      get('Times').hidden=!get('Quiet').checked;
      get('Pause').hidden=dirty||!model?.prefs.categories.length;
      get('Save').hidden=get('Discard').hidden=!dirty;
      get('Discard').disabled=writing;
      get('Save').disabled=writing||stale||conflict;
      get('Pause').disabled=get('Clear').disabled=get('Reset').disabled=writing||stale||dirty;
      for(const el of get('Form').querySelectorAll('input'))el.disabled=writing;
      for(const b of panel.querySelectorAll('[data-source],[data-clear]')){
        const s=source(b.dataset.source||b.dataset.clear);
        b.disabled=dirty||writing||stale||!s||s.state==='denied';
      }
    }
    function render(pop=false){
      const p=model.prefs;
      if(!dirty)load(p);
      let pending=false, uncertain=false;
      const paused=!p.enabled&&p.categories.length&&model.revision!==resetRevision;
      const times=[];
      for(const [mid,label,categories] of groups){
        const s=source(mid),row=q('[data-mid="'+mid+'"]');
        const denied=!s||s.state==='denied';
        q('[data-group="'+mid+'"]').hidden=denied;
        row.hidden=denied||(!p.enabled&&!paused)||!p.categories.some(k=>Object.hasOwn(categories,k));
        if(row.hidden){
          if(denied&&p.categories.some(k=>Object.hasOwn(categories,k)))uncertain=true;
          row.removeAttribute('data-pending');
          row.querySelector('span').textContent='';
          row.querySelector('[data-clear]').hidden=true;
          continue;
        }
        const changed=p.enabled&&s.state==='current'&&s.pending.some(k=>typeof k==='string'&&Object.hasOwn(categories,k)&&p.categories.includes(k));
        pending ||= changed;
        uncertain ||= !['current','off'].includes(s.state);
        row.toggleAttribute('data-pending',changed);
        row.querySelector('span').textContent=changed?tr('有变化，请查看'):paused?tr('已暂停'):states[s.state];
        row.querySelector('[data-clear]').hidden=!changed;
        const date=new Date(s.updated*1000);
        times.push(label+' '+(s.updated?date.toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}):tr('尚未核对')));
      }
      get('State').textContent=p.enabled?(muted(p)?tr('免打扰'):tr('已开启')):paused?tr('已暂停'):tr('未开启');
      get('Pause').textContent=p.enabled?tr('暂停提醒'):paused?tr('重新启用'):tr('开启提醒');
      get('Headline').textContent=pending?tr('有更新，回来源查看'):!p.enabled?(paused?tr('已保留订阅选择'):tr('选择你关心的变化')):
        uncertain?tr('部分来源待核对'):tr('暂时没有新提醒');
      get('Hint').textContent=pending?tr('清除只移除本机提示，不改变消息或任务状态。'):
        p.enabled?tr('仅在前台核对。具体状态以来源页面为准。'):paused?tr('可以随时重新启用，或直接查看来源。'):tr('选好类别后开启提醒。只有本机前台会核对更新。');
      get('Clear').hidden=!pending;
      get('Stats').textContent=tr('本小时合并 ')+model.stats.merged+tr(' 次 · 核对失败 ')+model.stats.failures+tr(' 次');
      get('TimesLog').textContent=times.length?tr('最近核对  ')+times.join('　'):tr('尚无核对记录');
      dot(front()&&pending);
      q('.nt-brief').hidden=!front();
      if(!pending||!p.popup||muted(p))dismiss();
      else if(pop&&foreground()){
        dismiss();toast.hidden=false;toast.querySelector('span').textContent=tr('有更新，打开消息中心查看');
        hide=setTimeout(dismiss,4500);
      }
      controls();
    }
    function stop(){
      clearTimeout(ticker);clearTimeout(timeout);
      busy?.abort();busy=null;
    }
    function schedule(){
      clearTimeout(ticker);
      if(front()&&model?.prefs.enabled&&!stale&&!ask&&!dirty&&!busy){
        ticker=setTimeout(()=>{if(front())request('refresh',{},true);},5000);
      }
    }
    async function request(action,extra={},automatic=false){
      if(!live()||writing||ask)return;
      const write=['clear','save','reset','open'].includes(action);
      if(write&&(stale||!model))return;
      if(action==='clear'&&!snapshot(model.snapshots[extra.module]))return;
      stop();
      const ctrl=busy=new AbortController(), focus=foreground();
      const args={action,...extra};
      if(write&&action!=='open')args.revision=model.revision;
      if(action==='clear')args.snapshot=model.snapshots[extra.module];
      if(action==='refresh')args.foreground=focus;
      writing=write;
      controls();
      if(!automatic){error();say(write?tr('正在确认…'):tr('正在核对…'));}
      let jump=false,target=null;
      try{
        const data=await Promise.race([api('notices',args,{signal:ctrl.signal}),new Promise((_,reject)=>{
          timeout=setTimeout(()=>{ctrl.abort();reject(Error());},15000);
        })]);
        if(!live()||busy!==ctrl)return;
        if(!valid(data)||(data.alias!==undefined&&data.alias!==alias))throw Error();
        const first=!model;
        if(dirty&&!write&&data.revision!==model?.revision)conflict=true;
        if(action==='reset')resetRevision=data.revision;
        model=data;stale=false;
        if(action==='save'||action==='reset')dirty=false;
        if(first||action==='reset'||action==='save')get('Settings').open=!model.prefs.enabled;
        if(action==='reset')get('Diagnostics').open=false;
        q('.nt-content').hidden=false;
        render(action==='refresh'&&focus&&data.pop);
        error(conflict?tr('订阅已在其他窗口变更，请撤销修改后重新选择。'):'');
        if(dirty)say(tr('尚未保存'));
        else if(!automatic||get('Status').textContent===tr('正在核对…'))say(({save:tr('设置已保存'),clear:tr('已清除本机提醒'),reset:tr('已清除本机订阅和记录')})[action]||tr('仅在本机提醒'));
        if(action==='open'){
          if(!source(extra.module)||source(extra.module).state==='denied'||!front())throw Error();
          target=destination(extra.module,data.target);
          jump=true;
        }
      }catch(reason){
        if(!live()||busy!==ctrl)return;
        stale=true;dismiss();dot(false);
        q('.nt-list').hidden=true;
        get('Clear').hidden=true;
        get('State').textContent=tr('待核对');
        get('Headline').textContent=tr('暂时无法核对提醒');
        get('Hint').textContent=tr('可回来源页面手动查看。');
        say('');
        error(action==='clear'&&reason?.status===409?tr('提醒已变化，未清除。请刷新后重新核对。'):tr('未能确认结果，请刷新后再试。'));
      }finally{
        if(live()&&busy===ctrl){
          clearTimeout(timeout);busy=null;writing=false;
          q('.nt-list').hidden=stale||!front();
          controls();schedule();
        }
      }
      if(action==='status'&&model?.prefs.enabled&&panel.open&&front()&&!stale)return request('refresh',{},true);
      if(jump&&live()){
        panel.close();
        try{await go(extra.module==='archive-room'?'memory':extra.module,target);}catch{if(live()){show();error(tr('未能打开来源，请稍后重试。'));}}
      }
    }
    function confirm(kind=''){
      ask=kind;
      q('.nt-question').hidden=!kind;
      q('.nt-content').inert=q('.nt-foot').inert=!!kind;
      controls();schedule();
      if(!kind)return;
      get('Question').textContent=kind==='reset'?tr('清除本机的订阅、提醒和核对位置？原消息和任务会保留。'):tr('放弃尚未保存的订阅修改？');
      get('Confirm').textContent=kind==='reset'?tr('确认清除'):tr('放弃修改');
      get('Cancel').focus();
    }
    function show(e){
      e?.stopPropagation();
      if(!live()||panel.open)return;
      dismiss();
      trigger.focus({preventScroll:true});trigger.setAttribute('aria-expanded','true');
      panel.showModal();
      get('Settings').open=!!model&&!model.prefs.enabled;
      get('Diagnostics').open=false;
      q('.nt-content').scrollTop=0;
      request(model?.prefs.enabled?'refresh':'status');
    }
    trigger.onclick=toast.onclick=show;
    get('Refresh').onclick=()=>request('refresh');
    get('Clear').onclick=()=>request('clear',{module:'all'});
    get('Pause').onclick=()=>request('save',{prefs:{...form(),enabled:!model.prefs.enabled}});
    get('Reset').onclick=()=>confirm('reset');
    get('Cancel').onclick=()=>{const from=ask;confirm();get(from==='reset'?'Reset':'Close').focus();};
    get('Confirm').onclick=()=>{
      const from=ask;confirm();
      if(from==='reset')request('reset');
      else{load(model.prefs);controls();panel.close();}
    };
    get('Discard').onclick=()=>{load(model.prefs);if(!stale)error();controls();schedule();say(tr('已撤销修改'));get('Settings').querySelector('summary').focus();};
    get('Close').onclick=()=>{if(ask)get('Cancel').click();else if(dirty)confirm('discard');else panel.close();};
    get('Form').oninput=e=>{
      if(!base||writing)return;
      if(e.target.name==='category'&&!base.enabled&&!dirty)get('Enabled').checked=true;
      dirty=conflict||!equal(form(),base);
      if(!stale&&!conflict)error();
      say(dirty?tr('尚未保存'):tr('仅在本机提醒'));
      controls();schedule();
    };
    get('Form').onsubmit=e=>{
      e.preventDefault();e.stopPropagation();
      if(!dirty||writing||stale||conflict)return;
      const prefs=form();
      if(prefs.enabled&&!prefs.categories.length){
        get('Settings').open=true;error(tr('请至少选一个提醒类别。'));boxes.find(b=>!b.closest('[hidden]'))?.focus();return;
      }
      if(!prefs.quiet){prefs.start=base.start;prefs.end=base.end;}
      if(!clock(prefs.start)||!clock(prefs.end)){
        get('Settings').open=true;error(tr('请填写完整的免打扰时段。'));get(clock(prefs.start)?'End':'Start').focus();return;
      }
      request('save',{prefs});
    };
    DeskUI.dismissOutside(panel,()=>!writing&&(ask||!dirty),
      ()=>ask?get('Cancel').click():panel.close());
    panel.onclick=e=>{
      e.stopPropagation();
      if(writing||dirty||ask)return;
      const b=e.target.closest('button');
      if(b?.dataset.source)request('open',{module:b.dataset.source});
      if(b?.dataset.clear)request('clear',{module:b.dataset.clear});
    };
    panel.onkeydown=e=>{
      e.stopPropagation();
      if(e.key==='Escape'&&(ask||dirty||writing)){
        e.preventDefault();
        if(ask)get('Cancel').click();
      }
    };
    panel.oncancel=e=>{
      if(writing||dirty||ask)e.preventDefault();
      if(ask)get('Cancel').click();
    };
    panel.onclose=()=>{
      if(!live()||panel.open)return;
      trigger.setAttribute('aria-expanded','false');
      if(!writing){stop();confirm();schedule();}
    };
    function blur(){
      dismiss();dot(false);clearTimeout(ticker);
      q('.nt-list').hidden=q('.nt-brief').hidden=true;
      if(!writing){stop();controls();}
    }
    function focus(){
      if(!front())return blur();
      if(!busy&&!ask)request(model?.prefs.enabled?'refresh':'status',{},true);
    }
    const events=new AbortController();
    for(const [target,type,fn] of [[window,'focus',focus],[window,'blur',blur],[document,'visibilitychange',focus],[window,'pagehide',blur]]){
      target.addEventListener(type,fn,{signal:events.signal});
    }
    request('status',{},true);
    return previous=()=>{
      if(closed)return;
      closed=true;stop();dismiss();events.abort();
      if(panel.open)panel.close();
      panel.remove();trigger.remove();toast.remove();
    };
  }
  window.NoticeDesk={mount};
})();
