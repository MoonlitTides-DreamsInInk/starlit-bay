(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const states = {
    enabled:     ['已启用', '正在进入书桌', '档案室已就绪。'],
    disabled:    ['已停用', '档案室已停用', '已保存的资料仍在。启用档案室后可以继续查看。'],
    uninstalled: ['未安装', '欢迎回到幻星湾。', '从模块管理选择 .hxwmod 文件。你可以先安装任意一个模块。'],
    unavailable: ['未安装', '欢迎回到幻星湾。', '从模块管理选择 .hxwmod 文件。你可以先安装任意一个模块。'],
    failed:      ['运行中断', '档案室暂时不可用', '本机底座仍在运行。可以单独重启档案室。'],
    stopping:    ['停用中', '正在停用档案室', '本机底座会保持运行。'],
    starting:    ['启动中', '正在启动档案室', '准备好后将自动回到书桌。'],
    recovering:  ['恢复中', '正在恢复档案室', '本机底座仍在运行。恢复后将自动回到书桌。']
  };
  const dialogs = el('baseConfirm');
  const {candidate} = DeskUI;
  const member = el('baseMember');
  el('baseEdition').textContent = candidate ? '单机正式版' : '合成体验';
  el('baseVersion').textContent = (candidate ? '单机正式版' : '桌面体验版') + ' 1.2.0';
  if (candidate) {
    member.remove();
    document.title = '幻星湾 · 单机正式版';
  }
  let unmountAccounts, unmountHelp, unmountNotices, ticket = '', notified=false;
  let timer, generation = 0, loading = false, changing = false, locked = false;
  const set = (id, value) => {
    if (el(id).textContent !== value) el(id).textContent = value;
  };
  function disableControls() {
    for (const id of ['baseEnable','baseRestart','baseExit','baseExitConfirm','baseExitCancel']) el(id).disabled = locked || changing;
    el('baseRefresh').disabled = locked || changing || loading;
    member.disabled = candidate || locked || changing;
    el('desktopModules').disabled=locked||changing||el('desktopModules').hidden;
    el('bayManualOpen').disabled=locked||changing||!unmountHelp;
  }
  function invalidate(message, auth) {
    delete el('baseDesk').dataset.connected;
    set('baseHealth', auth ? '本次连接已失效' : '等待本机服务');
    set('baseTitle', '未能核对模块状态');
    set('baseHint', message);
    set('baseNotice', '');
    el('baseQueue').hidden = true;
    el('baseEnable').hidden = el('baseRestart').hidden = true;
    document.querySelectorAll('#baseDesk [data-module]').forEach(row => {
      row.dataset.state = 'unknown';
      row.querySelector('.badge').textContent = '未知';
      for(const b of row.querySelectorAll('button'))b.hidden=true;
    });
    if (auth) {
      locked = true;
      window.DesktopModules?.clear();el('desktopModules').hidden=true;
      unmountAccounts?.();unmountHelp?.();unmountNotices?.();ticket = '';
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
        throw Object.assign(Error(message),{status:res.status,auth:res.status===401 || res.status===403});
      }
      return await res.json();
    } finally { clearTimeout(timeout); }
  }

  function render(data) {
    const archive = data.modules?.find(item => item.id === 'archive-room');
    if (data.api !== 1 || !DeskUI.sameEdition(data) || (candidate ? data.alias!=='star' : !data.synthetic) ||
        !archive || !Object.hasOwn(states,archive.status)) throw Error();
    const current = archive.status;
    const alias=data.alias||el('baseDesk').dataset.persona;
    const owner=alias==='star';
    if (data.alias && data.labels && Object.hasOwn(data.labels,data.alias)) {
      el('baseProfile').hidden=false;
      if (candidate) {
        el('baseProfile').textContent='管理员 · '+data.labels.star;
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
      if(!unmountAccounts&&!['starting','enabled'].includes(current)){
        unmountAccounts=window.BayAccounts?.mount({api:request,alias:data.alias,names:data.labels,after:el('baseProfile')});
      }
      if(!unmountHelp && current!=='enabled' && current!=='starting') unmountHelp=window.BayHelp14?.mount(request);
      if(!unmountNotices && current!=='enabled' && current!=='starting'){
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
    const [,title,hint] = states[current];
    if(data.warning)set('baseNotice',data.warning);
    const queue = [];
    if (Number.isSafeInteger(data.pending) && data.pending > 0) queue.push(data.pending+' 条待补写');
    if (Number.isSafeInteger(data.held) && data.held > 0) queue.push(data.held+' 条待核对');
    set('baseQueue',queue.length ? '当前身份的暂存请求中有 '+queue.join('、')+'，尚未确认写入档案室。' : '');
    if(data.queueAvailable===false)set('baseQueue','部分暂存内容无法核验，请保留当前数据目录。');
    el('baseQueue').hidden = queue.length === 0 && data.queueAvailable!==false;
    el('baseDesk').dataset.connected = 'yes';
    el('baseArchive').dataset.state = current;
    set('baseHealth','本机底座运行正常');
    const welcome = current==='uninstalled'||current==='unavailable';
    const name=data.labels?.[alias]||'';
    set('baseTitle', welcome&&name ? name+'，'+title : title);
    const hasSide=data.modules.some(row=>row.id!=='archive-room'&&row.status==='enabled');
    set('baseHint',welcome
      ? (owner ? (hasSide?'已启用的模块可以独立使用。打开模块管理可安装、更新或卸载。':hint)
        : '可直接打开已启用的模块。安装或管理模块请联系所有者。') : hint);
    for(const row of document.querySelectorAll('#baseDesk [data-module]')){
      const item=data.modules.find(entry=>entry.id===row.dataset.module);
      const state=row.dataset.state=item?.status||'unknown';
      row.querySelector('.badge').textContent=Object.hasOwn(states,state)?states[state][0]:'未知';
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
      jump.textContent=missing?'安装…':state==='enabled'?'打开':state==='disabled'?'启用':'重试';
      jump.setAttribute('aria-label',jump.textContent.replace('…','')+item.label);
      jump.onclick=async()=>{
        if(changing||locked)return;
        if(missing)return window.DesktopModules.choose(item.id);
        if(state==='enabled'){
          if(window.bayModulesHasDraft?.()){
            set('baseNotice','请先在模块管理里复制并清空工具输入。');return;
          }
          return location.replace('/'+item.id);
        }
        jump.disabled=true;
        try{
          await request('module_control',{id:item.id,action:'enable'});
          window.DesktopModules?.changed?.(item.id);await refresh();
        }
        catch(e){set('baseNotice',e.message||'未能启动，请核对模块文件。');}
        finally{jump.disabled=false;}
      };
    }
    el('baseEnable').hidden = !owner || current !== 'disabled';
    el('baseRestart').hidden = !owner || current !== 'failed';
    if (current==='enabled' && data.active==='archive-room') {
      if(document.querySelector('dialog[open]')||window.bayModulesHasDraft?.()){
        set('baseHint',window.bayModulesHasDraft?.()?'请先在模块管理里保存并清空工具输入，再进入书桌。':'关闭面板后，将自动进入书桌。');
        return 1200;
      }
      locked = true;
      location.reload();
      return;
    }
    return ['starting','recovering','stopping','enabled'].includes(current) ? 480 : 4500;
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
      if (!locked && !notified) {
        notified=true;
        window.chrome?.webview?.postMessage('desk:ready');
      }
    } catch (e) {
      if (turn!==generation || dialogs.open) return;
      invalidate(e.auth ? '请关闭窗口，重新打开幻星湾。' : '稍后会再次尝试，也可以手动刷新。', e.auth);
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
      set('baseNotice','模块管理里还有工具输入，请先复制并清空。');return;
    }
    generation++;
    clearTimeout(timer);
    loading=false;
    changing=true;
    disableControls();
    set('baseNotice',action==='exit' ? '正在退出并停服…' : '正在提交请求，稍候会重新核对。');
    try {
      if (action==='exit') {
        await request('exit');
        locked=true;
        sessionStorage.removeItem('arc.session');
        dialogs.close();
      } else {
        await request('module_control',{id:'archive-room',action});
        window.DesktopModules?.changed?.('archive-room');
        locked=true;
        location.reload();
      }
    } catch (e) {
      if (e.auth) invalidate('请关闭窗口，重新打开幻星湾。',true);
      else {
        set('baseNotice','操作结果未确认，请先刷新核对。');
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
      set('baseNotice','切换身份前，请先在模块管理里复制并清空工具输入。');return;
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
      unmountAccounts?.();unmountHelp?.();unmountNotices?.();sessionStorage.setItem('arc.session',result.ticket);
      location.reload();
    } catch {
      event.target.value=el('baseDesk').dataset.persona;
      changing=false;
      set('baseNotice','暂时无法切换这位合成成员，请核对授权。');
      disableControls();
      timer=setTimeout(refresh,4500);
    }
  };
  el('baseRefresh').onclick=refresh;
  el('baseEnable').onclick=()=>control('enable');
  el('baseRestart').onclick=()=>control('restart');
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
    invalidate('请从幻星湾.exe 启动工作台。',true);
  }
})();
