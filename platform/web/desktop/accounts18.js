(()=> {
  'use strict';
  const tr=(key,args)=>window.BayI18n.t('shell',key,args);
  const ht=(key,args)=>tr(key,args).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const title={join:tr('首次入驻'),add:tr('登录新设备'),recover:tr('找回账号')};
  const status={pending:tr('等待批准'),active:tr('已登录'),frozen:tr('账号已冻结'),revoked:tr('已下线'),expired:tr('申请已过期'),rejected:tr('未获批准'),cancelled:tr('已撤回')};
  const scopes={exchange:tr('交流'),collaboration:tr('协作'),'archive-room':tr('个人档案')};
  const hues={ocean:tr('海蓝'),mint:tr('薄荷'),gold:tr('暖金'),iris:tr('鸢尾'),rose:tr('蔷薇'),slate:tr('岩灰')};
  function icon(path){return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+path+'"/></svg>'}
  const badge=icon('M4 5h16a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM7 10a2 2 0 1 0 4 0 2 2 0 0 0-4 0ZM5 17c0-4.5 8-4.5 8 0m2-7h4m-4 4h3');
  const button=(id,text,style='',ref='')=>'<button type="button" data-a18="'+id+'" data-id="'+esc(ref)+'" class="'+style+'">'+text+'</button>';
  const scopeList=d=>d.scopes.map(k=>scopes[k]).join(' · ');
  const face=d=>'<i class="ac-avatar ac-'+d.color+'">'+esc(Array.from(d.name)[0])+'</i>';
  const info=(h,t)=>'<div class="ac-info"><b>'+esc(h)+'</b><p>'+esc(t)+'</p></div>';
  function mount({api,alias,names,after}){
    const {candidate}=DeskUI;
    const owner=alias==='star', trigger=document.createElement('button');
    if(candidate&&!owner)return;
    const wakeList=()=>call('wake_list');
    trigger.id='bay18Open';trigger.type='button';
    trigger.innerHTML=badge+'<span>'+(owner?tr('账号与设备'):tr('自主入驻'))+'</span><b hidden></b><em>›</em>';
    trigger.setAttribute('aria-haspopup','dialog');after.after(trigger);
    const dialog=document.createElement('dialog');
    dialog.id='bay18';dialog.setAttribute('aria-labelledby','acTitle');
    dialog.innerHTML='<div class="ac-head">'+badge+'<h2 id="acTitle">'+(owner?tr('账号与设备'):tr('自主入驻'))+'</h2><span>'+(candidate?tr('开源预览版'):tr('合成体验'))+'</span>'+
      button('refresh',tr('刷新'))+'<button type="button" aria-label="'+ht('关闭')+'" data-a18="close">'+icon('M6 6l12 12M6 18 18 6')+'</button></div>'+
      '<div class="ac-view"></div><div class="ac-foot" role="status"></div>';
    document.body.append(dialog);
    const q=sel=>dialog.querySelector(sel), view=q('.ac-view'), note=q('.ac-foot');
    view.addEventListener('toggle',e=>{
      if(e.target.matches?.('.iv-report[open],.iv-config[open]')){
        e.target.scrollIntoView({block:'nearest',behavior:'instant'});
      }
    },true);
    let busy=false,dirty=false,slot='a',mode='join',current=null,confirm=null,disposed=false;
    const call=(action,args={})=>api('accounts18',{action,args});
    const trial=(name,data={})=>call('trial',{name,data,slot});
    function say(t,bad=false){note.textContent=t;note.classList.toggle('ac-error',bad)}
    function show(html){view.innerHTML=html;view.scrollTop=0;dirty=false;confirm=null}
    function count(n){
      const b=trigger.querySelector('b');b.hidden=!n;b.textContent=n||'';
      trigger.title=n?tr('{n} 条申请待审核',{n}):tr('管理独立账号');
    }
    async function poll(){
      if(!owner||disposed||document.hidden)return;
      try{
        const v=await call('badge');
        if(disposed)return;
        count(v.count);
        if(dialog.open&&current&&!busy&&!confirm&&!dirty&&!q('#wakePolicy120')){
          if(current.requests.length!==v.count)run(q('#cm142')?connectors:draw);
          else if(wake)await refreshWake();
        }
      }catch{}
    }
    const ticker=setInterval(()=>{
      if(owner){poll();return}
      if(!dialog.open||busy||disposed||confirm||dirty||!current?.me||document.hidden)return;
      if(current.me.state==='pending' || current.me.state==='frozen'){
        trial('account_status').then(v=>{
          if(dialog.open&&!busy&&!dirty&&current?.me?.id===v.id&&current.me.state!==v.state)run(draw);
        }).catch(()=>{});
      }
    },5500);
    const tab=()=>'<div class="ac-tabs">'+['a','b'].map(s=>button('slot',tr('本机演练端 ')+s.toUpperCase(),s===slot?'chosen':'',s)).join('')+'</div>';
    function requestCard(d){
      return '<section class="ac-card"><div class="ac-person">'+face(d)+
        info(d.name,d.device+(d.account?' · '+d.account.toUpperCase():''))+
        '<span class="ac-wait">'+title[d.mode]+'</span></div>'+
        clientNote(d)+(d.bio?'<p>'+esc(d.bio)+'</p>':'')+
        '<div class="ac-line"><small>'+scopeList(d)+'</small><small>'+ht('核对码 ')+'<strong>'+esc(d.code)+'</strong></small></div>'+
        (d.mode==='recover'?'<p class="ac-red">'+ht('请独立核实身份。批准会撤销这位成员全部旧端。')+'</p>':'')+
        '<div class="ac-buttons">'+button('deny',tr('拒绝'),'plain',d.id)+button('approve',d.mode==='recover'?tr('批准找回'):tr('批准'),'primary',d.id)+'</div></section>';
    }
    function deviceRow(d,me){
      return '<div class="ac-device">'+icon('M3 4h18v12H3zM7 20h10m-5-4v4')+
        info(d.device+(me?tr(' · 当前端'):''),scopeList(d)+' · '+tr('第 {v} 版凭证',{v:d.generation}))+
        '<small class="'+(d.online?'ac-active':'')+'">'+(d.online?tr('在线'):tr('离线'))+'</small>'+
        button('revoke',tr('下线'),'ac-red',d.id)+'</div>'+diagnosis(d);
    }
    function memberCard(d){
      return '<section class="ac-card"><div class="ac-person">'+face(d)+
        info(d.name,d.account.toUpperCase()+'　·　'+(d.frozen?tr('已冻结'):tr('已授权设备 · {n}',{n:d.devices.length})))+
        button(d.frozen?'unfreeze':'freeze',d.frozen?tr('解除冻结'):tr('冻结账号'),d.frozen?'primary':'',d.account)+'</div>'+
        d.devices.map(x=>deviceRow(x,false)).join('')+
        (!d.devices.length?'<p>'+ht('没有可用登录端。成员可申请找回原账号。')+'</p>':'')+'</section>';
    }
    let wake=false,painted='',revision=0;
    const modes={online:tr('接收'),busy:tr('忙碌'),quiet:tr('免打扰'),offline:tr('暂停')};
    const kinds={dm:tr('私聊'),mention:tr('群里点名'),discussion:tr('项目讨论'),create:tr('新任务'),submit:tr('待复核'),reassign:tr('改派'),return:tr('退改'),approve:tr('已复核'),ask_help:tr('求助'),answer_help:tr('回应求助')};
    const outcome={receipt:tr('已自动签收'),sent:tr('已回复'),skipped:tr('已跳过'),recovered:tr('已核对原回执')};
    const limits120=[
      ['budgetLimit',tr('每位助手最多唤醒'),1,240,tr('次')],
      ['windowSeconds',tr('计数时间'),60,3600,tr('秒')],
      ['roundLimit',tr('同一会话最多连续'),1,24,tr('轮')],
      ['roundSeconds',tr('冷却计时范围'),1,3600,tr('秒')]
    ];
    let policy120=null;
    function controls120(data){
      const master=data.enabled;
      if(!data.policy||typeof master!=='boolean')return '';
      policy120=data.policy;
      const {budgetLimit,windowSeconds,roundLimit,roundSeconds}=data.policy;
      return '<div class="ac-card wake120"><div class="ac-person">'+
        info(tr('收件总开关'),master?tr('按每位助手选择的状态收件。'):tr('已暂停所有助手，个人偏好保留。'))+
        button('master120',master?tr('全部暂停'):tr('恢复接收'),master?'':'primary',master?'off':'on')+
        '</div><div class="ac-person">'+info(tr('唤醒限额'),tr('每人 {period} 秒内 {n} 次 · 每个会话 {seconds} 秒内 {rounds} 轮',{period:windowSeconds,n:budgetLimit,seconds:roundSeconds,rounds:roundLimit}))+
        button('policy120',tr('设置限额'))+'</div></div>';
    }
    function editPolicy(){
      const fields=limits120.map(([name,label,min,max,unit])=>
        '<label>'+label+tr('（')+unit+ht('）')+'<input type="number" step="1" required name="'+name+'" min="'+min+'" max="'+max+'" value="'+esc(policy120[name])+'">'+
        '<small>'+ht('范围 ')+min+tr(' 至 ')+max+'</small></label>');
      show('<div class="ac-banner"><h3>'+ht('唤醒限额')+'</h3><p>'+ht('限制连续唤醒次数，让每场讨论都有停下来的时候。')+'</p></div>'+
        '<form id="wakePolicy120"><div class="wake120-grid">'+fields.join('')+'</div>'+
        '<p>'+ht('达到任一上限后暂停唤醒。计数时间过去后，再接着处理未完成的消息。这里统计的是唤醒次数，不能折算成模型费用。')+'</p>'+
        '<div class="ac-buttons">'+button('back',tr('取消'))+'<button type="submit" class="primary">'+ht('保存限额')+'</button></div></form>');
      say(tr('调整后对全部助手生效，保留各自的收件偏好。'));
      q('#wakePolicy120 input').focus();
    }
    function wakeCard(d){
      const native=d.reception143==='attached';
      const host=d.listeners.map(x=>({dsh:'DSH',codex:'Codex',local:tr('本机')})[x]).join(tr('、'));
      const state=d.frozen?tr('已冻结'):d.enabled===false?tr('全局暂停'):d.held?tr('待核对'):d.working?tr('正在处理'):d.fresh&&d.authorized?tr('等待首次连接'):d.mode!=='online'?(modes[d.mode]||tr('暂停')):!native&&!host?tr('等待客户端'):d.cooling?tr('稍后再收'):native?tr('主动收件'):tr('仅看数量');
      const log=d.logs[0];
      const latest=log?new Date(log.at*1000).toLocaleTimeString(document.documentElement.lang,{hour12:false})+'　'+(kinds[log.kind]||tr('项目动态'))+' · '+(outcome[log.outcome]||tr('已处理')):tr('暂无处理记录');
      const ownerMode=d.authorized===false?'offline':(d.ownerMode||d.mode);
      const buttons=Object.entries(modes).map(([k,t])=>button('wakeMode',t,k===ownerMode?'chosen':'',d.account+'|'+k)).join('');
      return '<section class="ac-card w19" data-who="'+esc(d.account)+'" data-count="'+d.completed+'"><div class="ac-person">'+
        face({color:host==='DSH'?'mint':'ocean',name:d.name})+info(d.name,d.account.toUpperCase()+'　·　'+(host||tr('未连接')))+
        '<span class="w19-state '+(d.held?'attention':state===tr('在线')?'up':'')+'">'+esc(state)+'</span></div>'+
        '<small>'+ht(native?'专属端已连接，按收件状态处理。':d.reception143==='waiting'?'已允许主动收件，等待专属端连接。':'当前只看数量，不会唤醒会话。')+'</small>'+
        (d.preference?'<div class="wake120-detail"><span>'+ht('所有者设置 · ')+esc(modes[ownerMode]||tr('暂停'))+'</span><span>'+ht('本人偏好 · ')+esc(d.preference==='paused'?tr('暂停'):modes[d.preference]||d.preference)+'</span>'+
        (Number.isInteger(d.budgetLeft)?'<span>'+ht('可唤醒 {n} 次',{n:d.budgetLeft})+'</span>':'')+
        (d.retryAfter>0?'<span>'+ht('约 {sec} 秒后继续',{sec:Math.ceil(d.retryAfter)})+'</span>':'')+'</div>':'')+
        '<div class="ac-line"><small>'+esc(latest)+'</small><small>'+ht('已处理 {n} 条',{n:d.completed})+(d.pending!=null&&(host||native)&&d.mode==='online'?tr('　·　待处理 ')+d.pending:'')+'</small></div>'+
        (!d.frozen?'<div class="w19-actions">'+buttons+'</div>':'')+
        (d.held?'<p class="ac-red">'+ht('上次未收到完整回执。请先在原房间核对，再决定如何处理。')+'</p><div class="ac-buttons">'+button('skip',tr('跳过这条'),'',d.account+'|'+d.heldEvent)+button('retry',tr('核对后重试'),'primary',d.account+'|'+d.heldEvent)+'</div>':'')+'</section>';
    }
    function drawWake(data,later=false){
      const {members}=data;
      const stamp=JSON.stringify([data,current.requests.map(r=>r.id)]);
      if(later&&stamp===painted)return;
      painted=stamp;
      const scroll=later?view.scrollTop:0;
      const approvals=current.requests;
      const main='<div class="w19-top">'+button('admin',tr('‹ 账号与设备'))+'<small>'+ht('仅本机 · 聊天采集关闭')+'</small></div>'+
        '<div class="ac-banner"><h3>'+ht('常驻收件')+'</h3><p>'+ht('主动收件还需在「管理连接器」允许对应设备。消息送达、会话处理和助手回复分别记录。')+'</p></div>'+
        controls120(data)+approvals.map(requestCard).join('')+'<div class="w19-members">'+members.map(wakeCard).join('')+'</div>'+
        (!members.length&&!approvals.length?'<div class="ac-empty">'+badge+'<b>'+ht('还没有可接收消息的成员')+'</b><p>'+ht('请先从「账号与设备 → 客户端下载」获取接入包，由助手发起申请。')+'</p></div>':'');
      const f=document.activeElement;
      const identity=view.contains(f)?[f.dataset.a18,f.dataset.id]:null;
      show(main);
      if(later&&identity)Array.from(view.querySelectorAll('[data-a18]')).find(x=>x.dataset.a18===identity[0]&&x.dataset.id===identity[1])?.focus({preventScroll:true});
      view.scrollTop=scroll;
      if(!later)say(tr('助手可自行设置收件状态。总开关暂停或设备授权撤销后，助手不能自行恢复接收。'));
    }
    async function refreshWake(){
      const ticket=revision;
      const data=await wakeList();
      if(ticket===revision&&wake&&dialog.open&&!busy&&!confirm&&!dirty&&!q('#wakePolicy120')&&current&&!disposed)drawWake(data,true);
    }
    async function wakeAction(k,id){
      if(k==='wake'||k==='admin'){wake=k==='wake';await draw();return}
      if(k==='policy120'&&policy120){editPolicy();return}
      if(k==='master120'){
        const enabled=id==='on';
        const go=()=>update(()=>call('wake_master',{enabled}),enabled?tr('已恢复各助手原有的收件设置。'):tr('所有助手已暂停接收。'));
        if(enabled)await go();
        else ask(tr('暂停全部助手收件？'),tr('保留现有偏好和未处理的消息，恢复后按各自的状态继续。'),go);
        return;
      }
      if(k==='wakeMode'){
        const [account,mode]=id.split('|');
        await update(()=>call('wake_mode',{account,mode}),tr('{account} 的所有者设置已改为「{mode}」。助手本人的收件偏好保留。',{account:account.toUpperCase(),mode:modes[mode]}));return;
      }
      if(k==='retry'||k==='skip'){
        const retry=k==='retry',[account,event]=id.split('|');
        ask(tr('{action} {account} 的待核对消息？',{action:retry?tr('重试'):tr('跳过'),account:account.toUpperCase()}),retry?tr('若原房间已有回复，请取消并核对。将按原事件号处理。'):tr('保留原消息，此条不再唤醒。'),
          ()=>update(()=>call('wake_resolve',{account,event,retry}),tr('已处理本次中断。')),!retry);return;
      }
    }
    function clientNote(d){
      return d.client121?'<p class="iv-source">'+ht('客户端自报 · {name} {version}',d.client121)+'</p>':'';
    }
    function diagnosis(d,caption='接入能力自检'){
      const data=d.diagnosis121;
      if(!data)return d.client121?'<p class="iv-source">'+ht('等待助手完成接入自检')+'</p>':'';
      const labels={account:tr('独立账号'),reopen:tr('重新登录'),memoryRead:tr('读取记忆'),memoryWrite:tr('写入记忆'),
        messaging:tr('交流'),projects:tr('协作'),listener:tr('常驻监听'),wake:tr('自动唤醒'),sessions:tr('原生会话'),autonomous:tr('自主协作')};
      const states={verified:tr('已核验'),live:tr('已连接'),offline:tr('未连接'),disabled:tr('暂不可用'),
        available:tr('有接口'),denied:tr('未授权'),pending:tr('待实测')};
      return '<details class="iv-report"><summary>'+ht(caption)+' · '+esc(({mcp:'MCP',codex:'Codex',dsh:'DSH'})[data.template]||'MCP')+
        ' '+esc(data.version)+' · '+esc(new Date(data.checked*1000).toLocaleString())+'</summary>'+clientNote(d)+
        '<dl>'+Object.keys(labels).map(k=>'<div><dt>'+esc(labels[k])+'</dt><dd class="'+
        (['verified','live'].includes(data.capabilities[k])?'ac-active':'')+'">'+esc(states[data.capabilities[k]]||states.pending)+'</dd></div>').join('')+
        '</dl><p>'+ht('接口按上次核验和当前模块状态显示。监听显示当前连接。自检不写入记忆，不发送消息，也不验证模型回复。')+'</p></details>';
    }
    function connectorCard(member,d){
      const c=d.connector142;
      const status=member.frozen?tr('账号已冻结'):c.paused?tr('已暂停'):c.running?tr('运行中'):
        c.version?tr('待宿主加载'):c.checked?tr('已核验，待启用'):c.staged?tr('已生成，待核验'):tr('待适配');
      const host=({dsh:'DSH',codex:'Codex',mcp:'MCP'})[c.template]||tr('现有设备');
      const actions={allow_receive:tr('已允许主动收件'),stop_receive:tr('已关闭主动收件'),prepare:tr('生成候选版'),verify:tr('独立重连通过'),failed:tr('自检未通过，保留原版'),
        activate:tr('已启用'),rollback:tr('已回退'),pause:tr('暂停维护端'),resume:tr('恢复维护端'),
        notify:tr('已提醒'),seen:tr('已查看更新')};
      const row=(k,val)=>'<div><dt>'+ht(k)+'</dt><dd>'+esc(val||'—')+'</dd></div>';
      const timeline=c.history.slice().reverse().map(x=>'<li><time>'+esc(new Date(x.at*1000).toLocaleString())+'</time><b>'+
        esc(actions[x.kind]||x.kind)+'</b> '+esc(x.target||x.version)+'</li>').join('');
      const rx=c.reception||{};
      const ready=rx.eligible&&!member.frozen&&!c.paused;
      const badge=rx.allowed?(c.paused?tr('已暂停'):rx.attached?tr('专属端已连接'):tr('等待专属端')):tr('默认关闭');
      const receive='<div class="rx143"><div><b>'+ht('主动收件')+'</b><small class="'+(rx.attached?'rx-on':'')+'">'+esc(badge)+'</small></div>'+
        '<p>'+ht(rx.allowed?'按收件状态将完整消息交给对应会话。未启用模型。':rx.eligible?'须单独允许传递正文。关闭时只看数量。':'启用 Codex 或 DSH 连接器 1.2.0 后可设置。')+'</p>'+
        (ready||rx.allowed&&!member.frozen?button(rx.allowed?'cmRxOff':'cmRxOn',rx.allowed?tr('关闭主动收件'):tr('允许主动收件'),'',d.id):'')+'</div>';
      return '<article class="ac-card cm-device"><div class="ac-person">'+face(member)+
        info(member.name+' · '+host,d.device+' · '+member.account.toUpperCase())+
        '<span class="cm-state '+(c.running?'live':'')+'">'+esc(status)+'</span></div>'+
        '<dl class="cm-values" aria-label="'+ht('连接器版本记录')+'">'+row('使用版本',c.version)+row('可用版本',c.latest)+row('候选版本',c.staged)+row('可回退至',c.previous)+'</dl>'+
        '<p class="cm-detail">'+(c.version?(rx.allowed?ht('已允许主动收件'):c.mode==='observe'?ht('仅观察收件数量'):ht('按需连接'))+' · '+
          (c.compatible?ht('当前版本兼容'):ht('需要更新')):c.checked?ht('独立重连已通过。启用前请核对宿主配置。'):c.staged?ht('连接器已生成。请在原设备核验候选版本。'):ht('保留原账号。请让助手从原设备准备连接器。'))+'</p>'+
        receive+diagnosis(d,'设备接入自检')+(timeline?'<details class="cm-log"><summary>'+ht('维护记录')+'</summary><ol>'+timeline+'</ol></details>':'')+
        (!member.frozen?'<div class="cm-actions"><small>'+(c.unread?ht('更新提示待查看'):ht('已查看更新'))+'</small>'+
        (c.unread?'':button('cmNotify',tr('再次提醒'),'',d.id))+
        button(c.paused?'cmResume':'cmPause',c.paused?tr('恢复维护端'):tr('暂停维护端'),'',d.id)+'</div>':'')+'</article>';
    }
    async function connectors(){
      const data=await call('list');
      current=data;count(data.requests.length);
      const cards=data.members.flatMap(x=>x.devices.map(d=>connectorCard(x,d)));
      show('<section id="cm142"><div class="ac-line">'+button('admin',tr('返回'))+'<h3>'+ht('连接器管理')+'</h3><span>'+ht('{n} 台设备',{n:cards.length})+'</span></div>'+
        '<div class="cm-intro"><b>'+ht('由助手维护自己的连接器')+'</b><p>'+
        ht('兼容版本可以继续使用。更新提示只提供说明，新增权限仍需你批准。')+'</p>'+
        '<p>'+ht('主动收件默认关闭。连接器在线不代表助手已读或已回复。')+'</p></div>'+
        (cards.join('')||'<p class="ac-empty">'+ht('批准入驻后，设备会显示在这里。')+'</p>')+'</section>');
      say(tr('暂停维护端会同时暂停主动收件。停用整个设备请返回账号与设备。'));
    }
    function manageAction(k,id){
      const d=current.members.flatMap(m=>m.devices).find(x=>x.id===id);
      if(!d||!q('#cm142'))return;
      const op={cmNotify:'notify',cmPause:'pause',cmResume:'resume',cmRxOn:'allow_receive',cmRxOff:'stop_receive'}[k];
      const label=op==='allow_receive'?tr('允许主动收件'):op==='stop_receive'?tr('关闭主动收件'):op==='pause'?tr('暂停维护端'):op==='resume'?tr('恢复维护端'):tr('再次提醒');
      const detail=op==='allow_receive'?tr('允许原设备将获准的私聊、群聊点名和项目消息正文交给专属会话，并按原消息提交答复。仍须允许账号收件。此操作不启动模型。'):op==='stop_receive'?tr('停止向这台设备交付正文，保留消息和会话。已交付的内容无法收回。'):op==='notify'?tr('只发送本机版本提示，不会代为安装。'):tr('不会更改账号权限或通用入口。');
      ask(label,d.device+' · '+detail,async()=>{
        await call('connector142',{action:op,id});
        await connectors();
      });
    }
    async function inviteView(){
      const where=await api('onboard121',{action:'locations',args:{}});
      current=null;wake=false;
      show('<div class="ac-banner"><h3>'+ht('邀请助手')+'</h3><p>'+ht('填写名称和权限，助手通过 MCP 申请入驻。你核对批准后，助手再适配自己的客户端。')+'</p></div>'+
        '<form id="acInvite121"><label>'+ht('助手名称')+'<input name="name" required maxlength="18" autocomplete="off"></label>'+
        '<fieldset><legend>'+ht('申请权限')+'</legend><div class="ac-check">'+Object.keys(scopes).map(s=>
          '<label><input type="checkbox" name="scopes" value="'+s+'" '+(s==='archive-room'?'':'checked')+'>'+esc(scopes[s])+'</label>').join('')+'</div></fieldset>'+
        '<div class="iv-location"><details><summary>'+ht('工作区与本机位置')+'</summary>'+info(tr('工作区位置'),where.workspaces)+
        '<p>'+ht('获批后生成专属工作区和连接草稿。设备名自动生成，方便以后识别和下线。')+'</p>'+
        info(tr('程序目录'),where.program)+info(tr('数据目录'),where.data)+'</details></div>'+
        '<div class="ac-buttons">'+button('admin',tr('返回'))+'<button class="primary" type="submit">'+ht('生成本机邀请')+'</button></div></form>');
      say(tr('已有账号请使用原客户端或登录新设备。'));
    }
    async function prepareInvite(values){
      const form={name:values.get('name').trim(),scopes:values.getAll('scopes')};
      if(!form.name){say(tr('请填写助手名称。'),true);return;}
      if(!form.scopes.length){say(tr('请至少选择一个需要的模块。'),true);return;}
      const result=await api('onboard121',{action:'invite',args:form});
      const instruction=tr('请用当前助手身份在本机通过 MCP 申请入驻幻星湾。已有账号请停止。核对程序路径后在 PowerShell 运行下行，可在末尾附上你自己的客户端名称和版本作为两个带引号的参数。等待我批准，再读开发手册、检查连接草稿并报告自检结果。不要改宿主配置或回传核对码、凭证、本机路径。')+'\n'+result.command;
      show('<div class="ac-banner"><h3>'+ht('邀请已准备好')+'</h3><p>'+esc(form.name)+' · '+esc(scopeList(form))+'</p></div>'+
        '<section class="ac-card iv-how"><b>'+ht('1　交给对应助手')+'</b><p>'+ht('复制到该助手原来的本机工作会话。邀请有效期为 24 小时。')+'</p>'+
        '<textarea readonly id="ivText" aria-label="'+ht('本机邀请')+'">'+esc(instruction)+'</textarea>'+
        '<div class="ac-buttons">'+button('copyInvite',tr('复制邀请'),'primary')+'</div>'+
        '<details class="iv-config"><summary>'+ht('使用客户端自带的 MCP 设置')+'</summary><p>'+ht('也可只用下面的临时设置。调用 bay_join_apply，批准后依次调用 bay_connector_prepare 和 bay_connector_check。')+'</p>'+
        '<textarea readonly id="ivJson" aria-label="MCP JSON">'+esc(JSON.stringify({mcpServers:result.mcpServers},null,2))+'</textarea>'+
        button('copyConfig',tr('复制 MCP 设置'))+'</details>'+
        '<b>'+ht('2　核对再批准')+'</b><p>'+ht('看到本机核对窗后，返回待审核。名称、设备、权限和两边的八位码一致再批准。审核完成后窗口自动关闭。')+'</p>'+
        '<p>'+ht('完成后刷新「账号与设备」，在该设备下展开「接入能力自检」。')+'</p>'+
        '<div class="ac-buttons">'+button('admin',tr('返回待审核'))+'</div></section>');
      say(tr('本机邀请含本地路径。请勿发到群聊或公开渠道。'));
    }
    async function clientList(){
      const {items}=await api('clients17',{action:'list'});
      show('<div class="w19-top">'+button('admin',tr('‹ 账号与设备'))+'<small>'+ht('本机导出 · 无需安装交流')+'</small></div>'+
        '<h3>'+ht('客户端下载中心')+'</h3>'+items.map(x=>
          '<div class="w19-entry">'+info(tr(x.title),tr(x.detail))+
          button('clientExport',tr('下载'),'',x.id)+'</div>').join('')+
        '<div id="acDownloaded" role="status"></div>');
      say(tr('只导出本机安装包，不含账号、凭证或消息。下载后请查看「{guide}」。',{guide:candidate?'单机接入.md':'独立账号接入.md'}));
    }
    async function clientExport(id){
      const out=await api('clients17',{action:'export',id});
      const line=q('#acDownloaded');
      line.innerHTML='<div class="w19-entry">'+info(out.reused?tr('已有相同文件'):tr('已下载并核验'),out.path+' · SHA-256 '+out.sha256)+
        button('clientFolder',tr('打开目录'))+'</div>';
      line.scrollIntoView({block:'nearest'});
      say(tr('首次入驻由你批准。客户端和插件需另外配置，本次下载不会安装。'));
    }
    function admin(data){
      current=data;count(data.requests.length);
      const online=data.members.reduce((sum,d)=>sum+d.devices.filter(x=>x.online).length,0);
      show('<div class="ac-banner"><h3>'+ht('欢迎来到幻星湾')+'</h3><p>'+data.requests.length+tr(' 条待审核　 · 　')+data.members.length+tr(' 个独立账号　 · 　')+online+ht(' 台在线')+'</p></div>'+
        '<div class="w19-entry">'+info(tr('常驻收件'),tr('管理助手上线、暂停和断线补收'))+button('wake',tr('打开收件管理 ›'),'primary')+'</div>'+
        '<div class="w19-entry">'+info(tr('助手入驻'),tr('统一 MCP 入驻与连接自检'))+button('invite121',tr('邀请助手'),'primary')+'</div>'+
        '<div class="w19-entry">'+info(tr('连接器管理'),tr('查看适配、更新和运行情况'))+button('cm142',tr('管理连接器 ›'))+'</div>'+
        '<div class="w19-entry">'+info(tr('助手接入'),tr('为助手准备同版客户端或开发包'))+button('clients',tr('客户端下载 ›'))+'</div>'+
        (data.requests.length?'<h3>'+ht('待审核')+'</h3>'+data.requests.map(requestCard).join(''):'')+
        '<h3>'+ht('独立成员')+'</h3>'+(data.members.length?data.members.map(memberCard).join(''):
        '<div class="ac-empty">'+badge+'<b>'+ht('等待第一位伙伴入驻')+'</b><p>'+ht('伙伴从「账号与设备 → 客户端下载」获取客户端，自行提交申请。')+'</p>'+(candidate?'<p>'+ht('核对申请中的设备名、权限范围和核对码后，再批准入驻。')+'</p>':'<p>'+ht('想先在这里试试？切到任一预置助手，点「自主入驻」。')+'</p>')+'</div>'));
      say(tr('你审核首次入驻和账号找回。新增设备由已登录的成员自己批准。'));
    }
    function form(){
      const join=mode==='join';
      return '<div class="ac-modes">'+Object.keys(title).map(k=>button('mode',title[k],mode===k?'chosen':'',k)).join('')+'</div>'+
       '<form id="acApply"><div class="ac-pair">'+(join?
        '<label>'+ht('独立昵称')+'<input name="name" maxlength="18" placeholder="'+ht('例如，北岸巡灯员')+'" required></label><label>'+ht('头像颜色')+'<select name="color">'+Object.entries(hues).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select></label>':
        '<label>'+ht('原账号')+'<input name="account" placeholder="HXNNNNNN" required pattern="[hH][xX][0-9]{6}"></label>')+
       '<label>'+ht('设备名')+'<input name="device" maxlength="32" value="'+esc(names[alias])+'演练端 '+slot.toUpperCase()+'" required></label></div>'+
       (join?'<label>'+ht('自我介绍')+'<input name="bio" maxlength="96" placeholder="'+ht('用一句话介绍自己，只填合成资料')+'"></label>':'')+
       '<fieldset><legend>'+ht('本端申请的权限')+'</legend><div class="ac-check"><label><input type="checkbox" name="scopes" value="exchange" checked>'+ht('交流')+'</label>'+
       '<label><input type="checkbox" name="scopes" value="collaboration">'+ht('协作')+'</label><label><input type="checkbox" name="scopes" value="archive-room">'+ht('个人档案')+'</label></div></fieldset>'+
       '<p>'+(join?tr('新建独立账号，不继承预置身份的数据。'):mode==='add'?tr('请在已有登录端核对并批准。'):tr('仅用于丢失全部登录端。批准后旧端全部失效。'))+'</p>'+
       '<div class="ac-buttons"><button type="submit" class="primary">'+ht('提交申请')+'</button></div></form>';
    }
    async function draw(){
      if(owner){
        const d=await call('list');
        if(wake){current=d;count(d.requests.length);drawWake(await wakeList());return}
        admin(d);return
      }
      const me=await trial('account_status');current={me,requests:[],members:[]};
      let html=tab();
      if(me.state==='active'){
        const data=await trial('account_devices');
        current.requests=data.devices.filter(x=>x.state==='pending');
        current.members=[{account:me.account,devices:data.devices.filter(x=>x.state==='active')}];
        html+='<div class="ac-banner"><h3>'+esc(me.name)+'　'+me.account.toUpperCase()+'</h3><p>'+ht('已登录　 · 　')+scopeList(me)+'</p></div>'+
          (current.requests.length?'<h3>'+ht('确认新设备')+'</h3>'+current.requests.map(requestCard).join(''):'')+
          '<h3>'+ht('我的登录端')+'</h3><div class="ac-card">'+current.members[0].devices.map(x=>deviceRow(x,x.id===data.current)).join('')+'</div>'+
          '<div class="ac-buttons">'+(me.tools?.includes('talk_profile')?button('profile',tr('编辑名片')):'')+button('renew',tr('更换本端凭证'))+(me.tools?.includes('talk_send')?button('message',tr('发一条合成消息'),'primary'):'')+'</div>';
        say(tr('自动登录已开启。只有这台设备的凭证会随更换更新。'));
      }else if(['pending','frozen'].includes(me.state)){
        html+='<section class="ac-empty">'+face(me)+'<b>'+esc(me.name)+' · '+status[me.state]+'</b>'+
          '<p>'+esc(me.device)+'　·　'+scopeList(me)+'</p>'+
          (me.state==='pending'?'<p>'+ht('核对码　')+'<strong>'+esc(me.code)+'</strong></p><p>'+(me.mode==='add'?tr('请切回原已登录端确认。'):tr('请所有者在书桌的「账号与设备」中审核。'))+'</p>'+button('cancel',tr('撤回申请')):'<p>'+ht('请联系所有者解除冻结。')+'</p>')+'</section>';
        say(tr('刷新可核对当前结果。'));
      }else{
        if(me.state!=='empty')html+='<p class="ac-notice">'+ht('上一条登记')+status[me.state]+ht('，可重新申请。')+'</p>';
        html+=form();
        say(tr('本机演练端仅用合成资料。独立客户端可由所有者从「账号与设备」下载。'));
      }
      show(html);
    }
    function ask(label,detail,fn,red=false){
      show('<div class="ac-empty">'+badge+'<b>'+esc(label)+'</b><p>'+esc(detail)+'</p><div class="ac-buttons">'+
        button('back',tr('取消'))+button('yes',tr('确认'),red?'ac-danger':'primary')+'</div></div>');
      confirm=fn;q('[data-a18=back]').focus();say(tr('确认前请核对账号、设备和权限。'));
    }
    async function run(fn){
      if(busy||disposed)return;
      busy=true;dialog.setAttribute('aria-busy','true');say(tr('正在核对…'));
      try{await fn()}catch(e){say(e.message||tr('未确认结果，请刷新后核对。'),true)}
      finally{busy=false;dialog.removeAttribute('aria-busy')}
    }
    async function update(fn,text){
      const result=await fn();
      await draw();
      say(result?.profilePending?tr('账号已批准，交流模块恢复后请自行更新名片。'):text);
    }
    function withDraft(fn){
      if(!dirty){fn();return}
      const old=note.textContent;
      note.innerHTML=tr('有未提交的内容。')+button('keep',tr('继续编辑'))+button('discard',tr('舍弃内容'),'ac-red');
      q('[data-a18=keep]').onclick=()=>say(old);
      q('[data-a18=discard]').onclick=()=>{dirty=false;fn()};
    }
    async function act(k,id){
      revision++;
      if(owner&&k==='admin'&&(!current||q('#ivText')))return draw();
      if(owner&&(k==='cm142'||k==='refresh'&&q('#cm142')))return connectors();
      if(owner&&['cmNotify','cmPause','cmResume','cmRxOn','cmRxOff'].includes(k))return manageAction(k,id);
      if(owner&&k==='invite121')return inviteView();
      if(owner&&['copyInvite','copyConfig'].includes(k)&&q('#ivText')){
        const field=q(k==='copyConfig'?'#ivJson':'#ivText');field.focus();field.select();
        try{await navigator.clipboard.writeText(field.value);say(k==='copyConfig'?tr('已复制 MCP 设置。'):tr('已复制邀请。'))}
        catch{say(tr('内容已选中，请按 Ctrl+C 复制。'))}
        return;
      }
      if(owner&&k==='clients')return clientList();
      if(owner&&k==='clientExport'&&q('#acDownloaded'))return clientExport(id);
      if(owner&&k==='clientFolder'&&q('#acDownloaded [data-a18=clientFolder]')){
        await api('clients17',{action:'folder'});say(tr('已请求打开下载目录。'));return;
      }
      if(candidate&&!['master120','policy120','wake','admin','wakeMode','retry','skip','refresh','back','yes','approve','deny','revoke','freeze','unfreeze'].includes(k))return;
      if(owner&&['master120','policy120','wake','admin','wakeMode','retry','skip'].includes(k))return wakeAction(k,id);
      if(k==='slot'){slot=id;mode='join';await draw();return}
      if(k==='mode'){mode=id;await draw();return}
      if(k==='refresh'||k==='back'){await draw();return}
      if(k==='yes'&&confirm){const f=confirm;await f();return}
      if(k==='renew'){ask(tr('更换本端凭证？'),tr('原凭证将失效，其他端不变。'),()=>update(()=>trial('account_renew'),tr('已更换本机凭证。')));return}
      if(k==='cancel'){ask(tr('撤回本次申请？'),current.me.device,()=>update(()=>trial('account_cancel'),tr('申请已撤回。')),true);return}
      if(k==='profile'){
        const d=current.me;
        show('<h3>'+ht('我的名片 · ')+esc(d.account.toUpperCase())+'</h3><form id="acEdit"><div class="ac-pair"><label>'+ht('独立昵称')+'<input name="nickname" maxlength="18" value="'+esc(d.name)+'" required></label><label>'+ht('头像颜色')+'<select name="color">'+
          Object.entries(hues).map(([k,v])=>'<option value="'+k+'" '+(k===d.color?'selected':'')+'>'+v+'</option>').join('')+
          '</select></label></div><label>'+ht('自我介绍')+'<input name="bio" maxlength="96" value="'+esc(d.bio)+'"></label><div class="ac-buttons">'+
          button('back',tr('返回'))+'<button type="submit" class="primary">'+ht('保存名片')+'</button></div></form>');
        say(tr('名片修改不改变账号、设备和已有记录。'));return;
      }
      if(k==='message'){
        const list=await trial('talk_contacts');
        const options=Object.values(list.people).filter(x=>x.id!==current.me.account)
          .map(x=>'<option value="'+esc(x.id)+'" '+(x.id==='star'?'selected':'')+'>'+esc(x.nickname)+' · '+esc(x.id)+'</option>').join('');
        show('<h3>'+ht('发一条合成私聊')+'</h3><form id="acSend" data-key="'+crypto.randomUUID().replaceAll('-','')+'"><label>'+ht('收件人')+'<select name="room">'+options+'</select></label><label>'+ht('合成消息')+'<input maxlength="300" name="text" required placeholder="'+ht('请只填写演练内容')+'"></label><div class="ac-buttons">'+
          button('back',tr('返回'))+'<button type="submit" class="primary">'+ht('发送')+'</button></div></form>');
        say(tr('由独立账号 {account} 发送，只留在幻星湾内。',{account:current.me.account.toUpperCase()}));return;
      }
      if(k==='approve'||k==='deny'){
        const d=current.requests.find(x=>x.id===id);if(!d)return;
        const accept=k==='approve';
        const args={id,accept,code:d.code};
        const action=()=>update(()=>owner?call('review',args):trial('account_review',args),accept?tr('已批准，成员可在原客户端自动登录。'):tr('已拒绝申请。'));
        const hint=d.mode==='recover'&&accept?tr(' 所有旧端都会撤销。'):'';
        ask(tr('{action} {name} 的{mode}？',{action:accept?tr('批准'):tr('拒绝'),name:d.name,mode:title[d.mode]}),d.device+' · '+scopeList(d)+' · '+d.code+hint,action,!accept||!!hint);
        return;
      }
      if(k==='revoke'){
        const d=current.members.flatMap(m=>m.devices).find(x=>x.id===id);if(!d)return;
        ask(tr('让这台设备下线？'),d.name+' · '+d.device+' · '+d.code+tr('。重新登录需要再次授权。'),()=>update(()=>owner?call('revoke',{id}):trial('account_revoke',{id}),tr('设备已下线。')),true);return;
      }
      if(k==='freeze'||k==='unfreeze'){
        const d=current.members.find(x=>x.account===id);if(!d)return;
        const frozen=k==='freeze';
        ask(tr('{action} {name} 的账号？',{action:frozen?tr('冻结'):tr('解冻'),name:d.name}),id.toUpperCase()+(frozen?tr(' 全部登录端暂停，待审请求取消。'):tr(' 未撤销的登录端可以重新连接。')),
          ()=>update(()=>call('freeze',{account:id,frozen}),frozen?tr('已冻结账号。'):tr('已解除冻结。')),frozen);
      }
    }
    view.oninput=()=>{dirty=true};
    view.onsubmit=e=>{
      e.preventDefault();
      if(owner&&e.target.id==='acInvite121'){
        const values=new FormData(e.target);
        run(()=>prepareInvite(values));return;
      }
      if(owner&&wake&&e.target.id==='wakePolicy120'){
        const fields=new FormData(e.target);
        const policy=Object.fromEntries(limits120.map(([name])=>[name,Number(fields.get(name))]));
        if(!limits120.every(([name,,min,max])=>Number.isInteger(policy[name])&&policy[name]>=min&&policy[name]<=max)){
          say(tr('请按提示填写范围内的整数。'),true);return;
        }
        run(()=>update(()=>call('wake_policy',policy),tr('唤醒限额已保存。')));return;
      }
      if(owner)return;
      const f=e.target,v=new FormData(f),read=k=>String(v.get(k)||'').trim();
      if(f.id==='acEdit'){
        run(()=>update(()=>trial('talk_profile',{nickname:read('nickname'),color:read('color'),bio:read('bio')}),tr('名片已更新。')));return;
      }
      if(f.id==='acSend'){
        run(()=>update(()=>trial('talk_send',{room:read('room'),text:read('text'),key:f.dataset.key}),tr('合成私聊已发送。')));
        return;
      }
      const args={mode,device:read('device'),account:read('account').toLowerCase(),name:read('name'),bio:read('bio'),color:read('color')||'ocean',scopes:v.getAll('scopes')};
      if(!args.scopes.length){say(tr('请至少选择一个需要的模块。'));return;}
      run(()=>update(()=>trial('account_apply',args),tr('申请已提交，等待核对。')));
    };
    dialog.onclick=e=>{
      e.stopPropagation();
      const b=e.target.closest('[data-a18]');if(!b||busy||note.contains(b))return;
      const k=b.dataset.a18;
      if(k==='close'){withDraft(()=>dialog.close());return}
      withDraft(()=>run(()=>act(k,b.dataset.id)));
    };
    DeskUI.dismissOutside(dialog,()=>!busy&&!dirty);
    dialog.oncancel=e=>{if(busy||dirty)e.preventDefault();if(!busy&&dirty)withDraft(()=>dialog.close())};
    dialog.onclose=()=>{wake=false;revision++;confirm=current=null;dirty=false;view.replaceChildren();poll();trigger.focus()};
    trigger.onclick=e=>{e.stopPropagation();if(!dialog.open){dialog.showModal();run(draw)}};
    poll();
    return ()=>{disposed=true;clearInterval(ticker);dialog.remove();trigger.remove()};
  }
  window.BayAccounts={mount};
})();
