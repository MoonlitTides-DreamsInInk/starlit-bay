(() => {
  'use strict';
  const tr = (key, values) => window.BayI18n.t('base', key, values);
  const el = id => document.getElementById(id);
  const states = {
    enabled:tr('已启用'), disabled:tr('已停用'), uninstalled:tr('未安装'), unavailable:tr('未安装'),
    failed:tr('运行中断'), stopping:tr('停用中'), starting:tr('启动中'), recovering:tr('恢复中')
  };
  const onDesk = id => id==='archive-room' || id==='memory';
  const inTransition = item => ['starting','recovering','stopping'].includes(item.status);
  const dialogs = el('baseConfirm');
  const {candidate} = DeskUI;
  if(candidate)window.chrome?.webview?.addEventListener('message',event=>{
    if(typeof event.data!=='string'||!/^history125:(on|off)(:refresh)?$/.test(event.data))return;
    const label=document.querySelector('#baseEdition ~ span:last-child');
    if(label)label.textContent=event.data.startsWith('history125:on')?
        (document.documentElement.lang==='en'?'Following selected chats':'跟随所选会话'):tr('采集关闭');
  });
  const member = el('baseMember');
  const quick = el('bayQuickStart');
  let welcomed = false;
  const desk=el('baseDesk');
  const preparing=()=>desk.hasAttribute('data-preparing');
  const waitUntil=performance.now()+12000;
  function showCatalog(){
    // Start hidden in markup as well, even before stylesheets reach WebView.
    desk.querySelector('main').hidden=false;
    desk.querySelector('footer').hidden=false;
    desk.removeAttribute('data-preparing');
  }
  quick.onclick = () => {
    if (!quick.hidden && !quick.disabled && !locked && !changing) window.BayWelcome?.open();
  };
  el('baseEdition').textContent = candidate ? tr('单机正式版') : tr('合成体验');
  el('baseVersion').textContent = (candidate ? tr('单机正式版') : tr('桌面体验版')) + ' 1.2.5';
  if (candidate) {
    member.remove();
    document.title = tr('幻星湾 · 单机正式版');
  }
  let unmountAccounts, unmountHelp, unmountNotices, unmountInbox, ticket = '', notified=false;
  let timer, generation = 0, loading = false, changing = false, locked = false;
  const set = (id, value) => {
    if (el(id).textContent !== value) el(id).textContent = value;
  };
  function disableControls() {
    for (const id of ['baseEnable','baseRestart','baseExit','baseExitConfirm','baseExitCancel']) el(id).disabled = locked || changing;
    el('baseRefresh').disabled = locked || changing || loading;
    member.disabled = candidate || locked || changing;
    quick.disabled = locked || changing || quick.hidden;
    el('desktopModules').disabled=locked||changing||el('desktopModules').hidden;
    el('bayManualOpen').disabled=locked||changing||!unmountHelp;
  }
  function invalidate(message, auth) {
    showCatalog();
    delete el('baseDesk').dataset.connected;
    quick.hidden = true;
    set('baseHealth', auth ? tr('本次连接已失效') : tr('等待本机服务'));
    set('baseTitle', tr('未能核对模块状态'));
    set('baseHint', message);
    set('baseNotice', '');
    el('baseQueue').hidden = true;
    el('baseEnable').hidden = el('baseRestart').hidden = true;
    document.querySelectorAll('#baseDesk [data-module]').forEach(row => {
      row.dataset.state = 'unknown';
      row.querySelector('.badge').textContent = tr('未知');
      for(const b of row.querySelectorAll('button'))b.hidden=true;
    });
    if (auth) {
      locked = true;
      window.DesktopModules?.clear();el('desktopModules').hidden=true;
      unmountInbox?.();unmountAccounts?.();unmountHelp?.();unmountNotices?.();ticket = '';
      window.Transit?.invalidate();
      sessionStorage.removeItem('arc.session');
      dialogs.close();
    }
    disableControls();
  }

  async function request(op, args={}) {
    const ctrl = new AbortController();
    const timeout = setTimeout(() => ctrl.abort(), op === 'desktop_modules' ? 10000 : 40000);
    try {
      const res = await fetch('/api', {
        method:'POST', headers:{'Content-Type':'application/json','X-Archive':ticket},
        body: JSON.stringify({op,...args}), cache:'no-store', signal:ctrl.signal
      });
      if (!res.ok) {
        const message=(await res.json().catch(()=>({}))).error||'本次操作未完成，请重新核对。';
        throw Object.assign(Error(tr(message)),{status:res.status,auth:res.status===401 || res.status===403});
      }
      return await res.json();
    } finally { clearTimeout(timeout); }
  }

  function render(data) {
    if (data.api !== 1 || !DeskUI.sameEdition(data) || (candidate ? data.alias!=='star' : !data.synthetic) ||
        !Array.isArray(data.modules) || !data.alias || !data.labels || !Object.hasOwn(data.labels,data.alias)) throw Error();
    const alias=data.alias;
    const owner=alias==='star';
    const archive=data.modules.find(item=>item.id==='archive-room');
    // Older packages provided both desk capabilities under the Archive ID.
    const ready=!!data.active && (data.hasArchive || data.hasMemory || onDesk(data.active));
    const held=document.querySelector('dialog[open]') || window.bayModulesHasDraft?.();
    // A deferred worker start is not an empty installation. Keep the native
    // splash until either the full desk loads or there is a real state to show.
    if (ready && !held) {
      locked = true;
      location.reload();
      return;
    }
    if (preparing() && !held && performance.now()<waitUntil &&
        data.modules.some(item=>onDesk(item.id)&&inTransition(item))) return 250;
    if (preparing())sessionStorage.removeItem('bay.desk.view');
    showCatalog();
    quick.hidden = !(owner && typeof window.BayWelcome?.open==='function');
    if (!ready) {
      el('baseProfile').hidden=false;
      if (candidate) {
        el('baseProfile').textContent=tr('管理员 · {name}', {name:data.labels.star});
        el('baseProfile').title=data.labels.star;
      } else {
        if (!member.options.length) for(const [alias,label] of Object.entries(data.labels))member.add(new Option(label,alias));
        member.value=data.alias;
      }
      el('baseDesk').dataset.persona=data.alias;
      if(owner&&el('desktopModules').hidden&&window.DesktopModules){
        DesktopModules.mountBase({api:request,alias,refresh});
        el('desktopModules').hidden=false;
      }
      if(!unmountAccounts){
        unmountAccounts=window.BayAccounts?.mount({api:request,alias:data.alias,names:data.labels,after:el('baseProfile')});
      }
      if(!unmountInbox){
        unmountInbox=window.InboxDesk?.mount({api:request,alias,names:data.labels,after:el('baseProfile')});
      }
      if(!unmountHelp) unmountHelp=window.BayHelp14?.mount(request);
      if(!unmountNotices){
        unmountNotices=window.NoticeDesk?.mount({api:request,alias:data.alias,host:el('noticeHost'),go:(mid,target)=>{
          if(mid==='transit')window.Transit?.open(target?.id);
          else if(window.InboxDesk)InboxDesk.go(data.alias,mid,target);
          else if(['exchange','collaboration'].includes(mid))location.replace('/'+mid);
          else location.replace('/');
        }});
        const focus=window.InboxDesk?.take(data.alias);
        if(focus?.mid==='transit')window.Transit?.open(focus.id);
        if(sessionStorage.getItem('noticeDestination')===data.alias){
          sessionStorage.removeItem('noticeDestination');window.Transit?.open();
        }
      }
    }
    window.Transit?.notify(data.alerts);
    if(data.warning)set('baseNotice',tr(data.warning));
    const queue = [];
    if (Number.isSafeInteger(data.pending) && data.pending > 0) queue.push(tr('{count} 条待补写', {count:data.pending}));
    if (Number.isSafeInteger(data.held) && data.held > 0) queue.push(tr('{count} 条待核对', {count:data.held}));
    set('baseQueue',queue.length ? tr('当前身份的暂存请求中有 {queue}，尚未确认写入记忆库。', {queue:queue.join(document.documentElement.lang==='en' ? ', ' : '、')}) : '');
    if(data.queueAvailable===false)set('baseQueue',tr('部分暂存内容无法核验，请保留当前数据目录。'));
    el('baseQueue').hidden = queue.length === 0 && data.queueAvailable!==false;
    el('baseDesk').dataset.connected = 'yes';
    set('baseHealth',tr('本机底座运行正常'));
    const name=data.labels[alias];
    set('baseTitle',name ? tr('欢迎回到幻星湾，{name}。',{name}) : tr('我的书桌'));
    const running=data.modules.some(row=>row.status==='enabled');
    let hint=tr('可直接打开已启用的模块。安装或管理模块请联系所有者。');
    if(owner){
      if(running)hint=tr('已启用的模块可以独立使用。打开模块管理可安装、更新或卸载。');
      else if(data.modules.some(row=>row.status==='disabled'||row.status==='failed'))
        hint=tr('已保存的内容仍然保留。启用相应模块即可继续使用。');
      else hint=quick.hidden ? tr('从模块管理选择 .hxwmod 文件。你可以先安装任意一个模块。')
        : tr('通过「快速开始」安装四个模块，也可以在「模块管理」中单独选装。');
    }
    set('baseHint',hint);
    for(const row of document.querySelectorAll('#baseDesk [data-module]')){
      const item=data.modules.find(entry=>entry.id===row.dataset.module);
      const state=row.dataset.state=item?.status||'unknown';
      row.querySelector('.badge').textContent=Object.hasOwn(states,state)?states[state]:tr('未知');
      const heading=row.querySelector('h3');
      if(!heading.querySelector('small'))heading.append(document.createElement('small'));
      heading.querySelector('small').textContent=item?.version||'';
      const missing=state==='uninstalled'||state==='unavailable';
      const isArchive=row.id==='baseArchive';
      let jump=row.querySelector('.module-action');
      if(!jump){
        jump=document.createElement('button');
        jump.type='button';jump.className='module-action';row.append(jump);
      }
      jump.hidden=missing?!owner||el('desktopModules').hidden
        :isArchive||!(state==='enabled'||owner&&['disabled','failed'].includes(state));
      if(jump.hidden)continue;
      jump.classList.toggle('dm-choose',missing);
      jump.textContent=missing?tr('安装…'):state==='enabled'?tr('打开'):state==='disabled'?tr('启用'):tr('重试');
      jump.setAttribute('aria-label',tr('{action} · {module}', {action:jump.textContent.replace('…',''), module:tr(item.label)}));
      jump.onclick=async()=>{
        if(changing||locked)return;
        if(missing)return window.DesktopModules.choose(item.id);
        if(state==='enabled'){
          if(window.bayModulesHasDraft?.()){
            set('baseNotice',tr('请先在模块管理里复制并清空工具输入。'));return;
          }
          if(onDesk(item.id))return location.reload();
          return location.replace('/'+item.id);
        }
        jump.disabled=true;
        try{
          await request('module_control',{id:item.id,action:'enable'});
          window.DesktopModules?.changed?.(item.id);await refresh();
        }
        catch(e){set('baseNotice',e.message||tr('未能启动，请核对模块文件。'));}
        finally{jump.disabled=false;}
      };
    }
    el('baseEnable').hidden = !owner || archive?.status !== 'disabled';
    el('baseRestart').hidden = !owner || archive?.status !== 'failed';
    if (!ready && !welcomed && !quick.hidden && !document.querySelector('dialog[open]') && !window.bayModulesHasDraft?.()) {
      welcomed = true;
      window.BayWelcome?.auto(data);
    }
    if (ready) {
      set('baseHint',window.bayModulesHasDraft?.()?tr('请先在模块管理里保存并清空工具输入，再进入书桌。'):tr('关闭面板后，将自动进入书桌。'));
      return 1200;
    }
    return data.modules.some(inTransition) ? 480 : 4500;
  }

  async function refresh() {
    if (locked || changing || loading || dialogs.open) return;
    clearTimeout(timer);
    const turn = ++generation;
    loading = true;
    disableControls();
    let delay=5500;
    try {
      const data = await request('desktop_modules');
      if (turn!==generation || dialogs.open) return;
      set('baseNotice','');
      delay=render(data);
      if (!locked && !notified && !preparing()) {
        notified=true;
        window.chrome?.webview?.postMessage('desk:ready');
      }
    } catch (e) {
      if (turn!==generation || dialogs.open) return;
      invalidate(e.auth ? tr('请关闭窗口，重新打开幻星湾。') : tr('稍后会再次尝试，也可以手动刷新。'), e.auth);
    } finally {
      if (turn===generation) {
        loading=false;
        disableControls();
        if (!locked && !dialogs.open) timer=setTimeout(refresh,delay);
      }
    }
  }

  async function control(action) {
    if (locked || changing) return;
    if(action!=='exit'&&window.bayModulesHasDraft?.()){
      set('baseNotice',tr('模块管理里还有工具输入，请先复制并清空。'));return;
    }
    generation++;
    clearTimeout(timer);
    loading=false;
    changing=true;
    disableControls();
    set('baseNotice',action==='exit' ? tr('正在退出并停服…') : tr('正在提交请求，稍候会重新核对。'));
    try {
      if (action==='exit') {
        await request('exit');
        locked=true;
        sessionStorage.removeItem('arc.session');
        dialogs.close();
      } else {
        await request('module_control',{id:'archive-room',action});
        window.DesktopModules?.changed?.('archive-room');
        timer=setTimeout(refresh,0);
      }
    } catch (e) {
      if (e.auth) invalidate(tr('请关闭窗口，重新打开幻星湾。'),true);
      else {
        set('baseNotice',tr('操作结果未确认，请先刷新核对。'));
        timer=setTimeout(refresh,4500);
      }
      dialogs.close();
    } finally {
      changing=false;
      disableControls();
    }
  }

  if (!candidate) member.onchange=async event=>{
    if (locked || changing || dialogs.open || document.querySelector('#transitDialog[open]'))return;
    if(window.bayModulesHasDraft?.()){
      event.target.value=el('baseDesk').dataset.persona;
      set('baseNotice',tr('切换身份前，请先在模块管理里复制并清空工具输入。'));return;
    }
    const target=event.target.value;
    generation++;
    clearTimeout(timer);
    changing=true;
    loading=false;
    disableControls();
    try{
      const result=await request('base_switch',{target});
      if(!/^[a-f0-9]{64}$/.test(result.ticket))throw Error();
      locked=true;
      window.Transit?.invalidate();
      unmountInbox?.();unmountAccounts?.();unmountHelp?.();unmountNotices?.();sessionStorage.setItem('arc.session',result.ticket);
      location.reload();
    } catch {
      event.target.value=el('baseDesk').dataset.persona;
      changing=false;
      set('baseNotice',tr('暂时无法切换这位合成成员，请核对授权。'));
      disableControls();
      timer=setTimeout(refresh,4500);
    }
  };
  el('baseRefresh').onclick=refresh;
  el('baseEnable').onclick=()=>control('enable');
  el('baseRestart').onclick=()=>control('enable');
  el('baseExit').onclick=()=>{clearTimeout(timer);dialogs.showModal();};
  el('baseExitCancel').onclick=()=>dialogs.close();
  el('baseExitConfirm').onclick=()=>control('exit');
  DeskUI.dismissOutside(dialogs,()=>!changing);
  dialogs.oncancel=e=>{ if (changing) e.preventDefault(); };
  dialogs.onclose=()=>{if(!loading&&!locked&&!changing) {clearTimeout(timer);timer=setTimeout(refresh,500);}};
  window.addEventListener('focus',refresh);

  try {
    ticket = location.hash.slice(1) || sessionStorage.getItem('arc.session') || '';
    if (location.hash) history.replaceState(null,'','/');
    if (!/^[a-f0-9]{64}$/.test(ticket)) throw Error();
    sessionStorage.setItem('arc.session',ticket);
    refresh();
  } catch {
    invalidate(tr('请从幻星湾.exe 启动工作台。'),true);
  }
})();
