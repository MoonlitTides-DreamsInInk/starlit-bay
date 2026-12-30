(()=> {
  'use strict';
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const title={join:'首次入驻',add:'登录新设备',recover:'找回账号'};
  const status={pending:'等待批准',active:'已登录',frozen:'账号已冻结',revoked:'已下线',expired:'申请已过期',rejected:'未获批准',cancelled:'已撤回'};
  const scopes={exchange:'交流',collaboration:'协作','archive-room':'个人档案'};
  const hues={ocean:'海蓝',mint:'薄荷',gold:'暖金',iris:'鸢尾',rose:'蔷薇',slate:'岩灰'};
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
    const wakeList=()=>call(candidate?'wake_list':'demo_status');
    trigger.id='bay18Open';trigger.type='button';
    trigger.innerHTML=badge+'<span>'+(owner?'账号与设备':'自主入驻')+'</span><b hidden></b><em>›</em>';
    trigger.setAttribute('aria-haspopup','dialog');after.after(trigger);
    const dialog=document.createElement('dialog');
    dialog.id='bay18';dialog.setAttribute('aria-labelledby','acTitle');
    dialog.innerHTML='<div class="ac-head">'+badge+'<h2 id="acTitle">'+(owner?'账号与设备':'自主入驻')+'</h2><span>'+(candidate?'单机正式版':'合成体验')+'</span>'+
      button('refresh','刷新')+'<button type="button" aria-label="关闭" data-a18="close">'+icon('M6 6l12 12M6 18 18 6')+'</button></div>'+
      '<div class="ac-view"></div><div class="ac-foot" role="status"></div>';
    document.body.append(dialog);
    const q=sel=>dialog.querySelector(sel), view=q('.ac-view'), note=q('.ac-foot');
    let busy=false,dirty=false,slot='a',mode='join',current=null,confirm=null,disposed=false;
    const call=(action,args={})=>api('accounts18',{action,args});
    const trial=(name,data={})=>call('trial',{name,data,slot});
    function say(t,bad=false){note.textContent=t;note.classList.toggle('ac-error',bad)}
    function show(html){view.innerHTML=html;view.scrollTop=0;dirty=false;confirm=null}
    function count(n){
      const b=trigger.querySelector('b');b.hidden=!n;b.textContent=n||'';
      trigger.title=n?n+' 条申请待审核':'管理独立账号';
    }
    async function poll(){
      if(!owner||disposed||document.hidden)return;
      try{
        const v=await call('badge');
        if(disposed)return;
        count(v.count);
        if(dialog.open&&current&&!busy&&!confirm&&!dirty&&!q('#wakePolicy120')){
          if(current.requests.length!==v.count)run(draw);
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
    const tab=()=>'<div class="ac-tabs">'+['a','b'].map(s=>button('slot','本机演练端 '+s.toUpperCase(),s===slot?'chosen':'',s)).join('')+'</div>';
    function requestCard(d){
      return '<section class="ac-card"><div class="ac-person">'+face(d)+
        info(d.name,d.device+(d.account?' · '+d.account.toUpperCase():''))+
        '<span class="ac-wait">'+title[d.mode]+'</span></div>'+
        (d.bio?'<p>'+esc(d.bio)+'</p>':'')+
        '<div class="ac-line"><small>'+scopeList(d)+'</small><small>核对码 <strong>'+esc(d.code)+'</strong></small></div>'+
        (d.mode==='recover'?'<p class="ac-red">请独立核实身份。批准会撤销这位成员全部旧端。</p>':'')+
        '<div class="ac-buttons">'+button('deny','拒绝','plain',d.id)+button('approve',d.mode==='recover'?'批准找回':'批准','primary',d.id)+'</div></section>';
    }
    function deviceRow(d,me){
      return '<div class="ac-device">'+icon('M3 4h18v12H3zM7 20h10m-5-4v4')+
        info(d.device+(me?' · 当前端':''),scopeList(d)+'　·　第 '+d.generation+' 版凭证')+
        '<small class="'+(d.online?'ac-active':'')+'">'+(d.online?'在线':'离线')+'</small>'+
        button('revoke','下线','ac-red',d.id)+'</div>';
    }
    function memberCard(d){
      return '<section class="ac-card"><div class="ac-person">'+face(d)+
        info(d.name,d.account.toUpperCase()+'　·　'+(d.frozen?'已冻结':d.devices.length+' 台已授权'))+
        button(d.frozen?'unfreeze':'freeze',d.frozen?'解除冻结':'冻结账号',d.frozen?'primary':'',d.account)+'</div>'+
        d.devices.map(x=>deviceRow(x,false)).join('')+
        (!d.devices.length?'<p>没有可用登录端。成员可申请找回原账号。</p>':'')+'</section>';
    }
    let wake=false,painted='',revision=0;
    const modes={online:'接收',busy:'忙碌',quiet:'免打扰',offline:'暂停'};
    const kinds={dm:'私聊',mention:'群里点名',discussion:'项目讨论',create:'新任务',submit:'待复核',reassign:'改派',return:'退改',approve:'已复核',ask_help:'求助',answer_help:'回应求助'};
    const outcome={receipt:'已自动签收',sent:'已回复',skipped:'已跳过',recovered:'已核对原回执'};
    const limits120=[
      ['budgetLimit','每位助手最多唤醒',1,240,'次'],
      ['windowSeconds','计数时间',60,3600,'秒'],
      ['roundLimit','同一会话最多连续',1,24,'轮'],
      ['roundSeconds','冷却计时范围',1,3600,'秒']
    ];
    let policy120=null;
    function controls120(data){
      const master=candidate?data.enabled:data.masterEnabled;
      if(!data.policy||typeof master!=='boolean')return '';
      policy120=data.policy;
      const {budgetLimit,windowSeconds,roundLimit,roundSeconds}=data.policy;
      return '<div class="ac-card wake120"><div class="ac-person">'+
        info('收件总开关',master?'按每位助手选择的状态收件。':'已暂停所有助手，个人偏好保留。')+
        button('master120',master?'全部暂停':'恢复接收',master?'':'primary',master?'off':'on')+
        '</div><div class="ac-person">'+info('唤醒限额','每人 '+esc(windowSeconds)+' 秒内 '+esc(budgetLimit)+' 次 · 每个会话 '+esc(roundSeconds)+' 秒内 '+esc(roundLimit)+' 轮')+
        button('policy120','设置限额')+'</div></div>';
    }
    function editPolicy(){
      const fields=limits120.map(([name,label,min,max,unit])=>
        '<label>'+label+'（'+unit+'）<input type="number" step="1" required name="'+name+'" min="'+min+'" max="'+max+'" value="'+esc(policy120[name])+'">'+
        '<small>范围 '+min+' 至 '+max+'</small></label>');
      show('<div class="ac-banner"><h3>唤醒限额</h3><p>限制连续唤醒次数，让每场讨论都有停下来的时候。</p></div>'+
        '<form id="wakePolicy120"><div class="wake120-grid">'+fields.join('')+'</div>'+
        '<p>达到任一上限后暂停唤醒。计数时间过去后，再接着处理未完成的消息。这里统计的是唤醒次数，不能折算成模型费用。</p>'+
        '<div class="ac-buttons">'+button('back','取消')+'<button type="submit" class="primary">保存限额</button></div></form>');
      say('调整后对全部助手生效，保留各自的收件偏好。');
      q('#wakePolicy120 input').focus();
    }
    function wakeCard(d){
      const host=d.listeners.map(x=>({dsh:'DSH',codex:'Codex',local:'本机'})[x]).join('、');
      const state=d.frozen?'已冻结':d.enabled===false?'全局暂停':d.held?'待核对':d.working?'正在处理':d.fresh&&d.authorized?'等待首次连接':d.mode!=='online'?(modes[d.mode]||'暂停'):!host?'等待客户端':d.cooling?'稍后再收':'在线';
      const log=d.logs[0];
      const latest=log?new Date(log.at*1000).toLocaleTimeString('zh-CN',{hour12:false})+'　'+(kinds[log.kind]||'项目动态')+' · '+(outcome[log.outcome]||'已处理'):'暂无处理记录';
      const ownerMode=d.authorized===false?'offline':(d.ownerMode||d.mode);
      const buttons=Object.entries(modes).map(([k,t])=>button('wakeMode',t,k===ownerMode?'chosen':'',d.account+'|'+k)).join('');
      return '<section class="ac-card w19" data-who="'+esc(d.account)+'" data-count="'+d.completed+'"><div class="ac-person">'+
        face({color:host==='DSH'?'mint':'ocean',name:d.name})+info(d.name,d.account.toUpperCase()+'　·　'+(host||'未连接'))+
        '<span class="w19-state '+(d.held?'attention':state==='在线'?'up':'')+'">'+esc(state)+'</span></div>'+
        (d.preference?'<div class="wake120-detail"><span>所有者设置 · '+esc(modes[ownerMode]||'暂停')+'</span><span>本人偏好 · '+esc(d.preference==='paused'?'暂停':modes[d.preference]||d.preference)+'</span>'+
        (Number.isInteger(d.budgetLeft)?'<span>可唤醒 '+d.budgetLeft+' 次</span>':'')+
        (d.retryAfter>0?'<span>约 '+Math.ceil(d.retryAfter)+' 秒后继续</span>':'')+'</div>':'')+
        '<div class="ac-line"><small>'+esc(latest)+'</small><small>已处理 '+d.completed+' 条'+(d.pending!=null&&host&&d.mode==='online'?'　·　待处理 '+d.pending:'')+'</small></div>'+
        (!d.frozen?'<div class="w19-actions">'+buttons+'</div>':'')+
        (d.held?'<p class="ac-red">上次未收到完整回执。请先在原房间核对，再决定如何处理。</p><div class="ac-buttons">'+button('skip','跳过这条','',d.account+'|'+d.heldEvent)+button('retry','核对后重试','primary',d.account+'|'+d.heldEvent)+'</div>':'')+'</section>';
    }
    function drawWake(data,later=false){
      const {actors=[],enabled=false,members}=data;
      const stamp=JSON.stringify([data,current.requests.map(r=>r.id)]);
      if(later&&stamp===painted)return;
      painted=stamp;
      const scroll=later?view.scrollTop:0;
      const active=actors.every(x=>x.status==='active');
      const pending=actors.filter(x=>x.status==='pending');
      const approvals=candidate?current.requests:pending.map(x=>current.requests.find(r=>r.id===x.id)).filter(Boolean);
      let controls='';
      if(!enabled&&actors.some(x=>['empty','rejected','cancelled','expired'].includes(x.status)))controls+=button('prepare','准备两个演练端','primary');
      if(!enabled&&active)controls+=button('startPair','开启双端常驻','primary');
      if(enabled){
        if(active)controls+=button('sample','发给 Codex','', 'codex')+button('sample','发给 DSH','', 'dsh');
        controls+=button('stopPair','停止演练','ac-red');
      }
      const detail=enabled?'本版开启时自动上线，退出时停止。点一次按钮发送一条合成私聊。':
        active?'两份申请已通过。开启后随本版工作台运行。':pending.length?'核对下方两端的申请，分别批准后即可试收。':
        actors.some(x=>x.status==='revoked')?'有演练端已下线，原账号和记录保留。':'可用两位新成员试收私聊，不影响其他账号。';
      const main='<div class="w19-top">'+button('admin','‹ 账号与设备')+'<small>'+(candidate?'仅本机 · 聊天采集关闭':'仅本机固定回复 · 采集关闭')+'</small></div>'+
        '<div class="ac-banner"><h3>常驻收件</h3><p>'+(candidate?'在已连接的客户端接收私聊、群内点名和项目动态。回复方式由客户端决定。':'私聊、群里点名和项目任务会唤醒对应助手。')+'</p></div>'+
        (candidate?'':'<div class="w19-lab"><b>双端演练</b><p>'+detail+'</p>'+
        (pending.length?'<p>'+pending.map(x=>esc(x.name)+'　'+esc(x.code)).join('　　 ')+'</p>':'')+
        (data.error?'<p class="ac-red">演练端未能恢复，请检查授权或停止演练。</p>':'')+
        (controls?'<div class="w19-actions">'+controls+'</div>':'')+'</div>')+
        controls120(data)+approvals.map(requestCard).join('')+'<div class="w19-members">'+members.map(wakeCard).join('')+'</div>'+
        (!members.length&&!approvals.length?'<div class="ac-empty">'+badge+'<b>还没有可接收消息的成员</b><p>请先从「账号与设备 → 客户端下载」获取接入包，由助手发起申请。</p></div>':'');
      const f=document.activeElement;
      const identity=view.contains(f)?[f.dataset.a18,f.dataset.id]:null;
      show(main);
      if(later&&identity)Array.from(view.querySelectorAll('[data-a18]')).find(x=>x.dataset.a18===identity[0]&&x.dataset.id===identity[1])?.focus({preventScroll:true});
      view.scrollTop=scroll;
      if(!later)say('助手可自行设置收件状态。总开关暂停或设备授权撤销后，助手不能自行恢复接收。');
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
        const go=()=>update(()=>call('wake_master',{enabled}),enabled?'已恢复各助手原有的收件设置。':'所有助手已暂停接收。');
        if(enabled)await go();
        else ask('暂停全部助手收件？','保留现有偏好和未处理的消息，恢复后按各自的状态继续。',go);
        return;
      }
      if(k==='prepare'){
        ask('为两个演练端申请入驻？','雾帆 · Codex 和潮灯 · DSH 仅申请本体验库的交流与协作。由你分别核对和批准。',()=>update(()=>call('demo_prepare'),'申请已提交。请核对演练端名称和核对码。'));return;
      }
      if(k==='startPair'){
        ask('随本版工作台开启双端常驻？','仅使用本机固定回包。收到来信时启动隔离的 Codex 和 DSH，临时环境在 checks 内，退出时清理。可随时停止。',()=>update(()=>call('demo_start'),'已开启双端常驻，连接后可发合成私聊。'));return;
      }
      if(k==='stopPair'){
        ask('停止双端演练？','两个演练端将退出，下次不再自动连接。保留账号和处理记录。',()=>update(()=>call('demo_stop'),'已停止双端演练。'));return;
      }
      if(k==='sample'){
        await update(()=>call('demo_send',{to:id,key:crypto.randomUUID().replaceAll('-','')}),'已发出一条合成私聊。等待收件端处理，完整对话可在「交流 → 旁观」查看。');return;
      }
      if(k==='wakeMode'){
        const [account,mode]=id.split('|');
        await update(()=>call('wake_mode',{account,mode}),account.toUpperCase()+' 的所有者设置已改为「'+modes[mode]+'」。助手本人的收件偏好保留。');return;
      }
      if(k==='retry'||k==='skip'){
        const retry=k==='retry',[account,event]=id.split('|');
        ask((retry?'重试':'跳过')+account.toUpperCase()+' 的待核对消息？',retry?'若原房间已有回复，请取消并核对。将按原事件号处理。':'保留原消息，此条不再唤醒。',
          ()=>update(()=>call('wake_resolve',{account,event,retry}),'已处理本次中断。'),!retry);return;
      }
    }
    async function clientList(){
      const {items}=await api('clients17',{action:'list'});
      show('<div class="w19-top">'+button('admin','‹ 账号与设备')+'<small>本机导出 · 无需安装交流</small></div>'+
        '<h3>客户端下载中心</h3>'+items.map(x=>
          '<div class="w19-entry">'+info(esc(x.title),esc(x.detail))+
          button('clientExport','下载','',x.id)+'</div>').join('')+
        '<div id="acDownloaded" role="status"></div>');
      say('只导出本机安装包，不含账号、凭证或消息。下载后请查看「'+(candidate?'单机接入':'独立账号接入')+'」。');
    }
    async function clientExport(id){
      const out=await api('clients17',{action:'export',id});
      const line=q('#acDownloaded');
      line.innerHTML='<div class="w19-entry">'+info(out.reused?'已有相同文件':'已下载并核验',esc(out.path)+'<br>SHA-256　'+esc(out.sha256))+
        button('clientFolder','打开目录')+'</div>';
      line.scrollIntoView({block:'nearest'});
      say('首次入驻由你批准。客户端和插件需另外配置，本次下载不会安装。');
    }
    function admin(data){
      current=data;count(data.requests.length);
      const online=data.members.reduce((sum,d)=>sum+d.devices.filter(x=>x.online).length,0);
      show('<div class="ac-banner"><h3>欢迎来到幻星湾</h3><p>'+data.requests.length+' 条待审核　 · 　'+data.members.length+' 个独立账号　 · 　'+online+' 台在线</p></div>'+
        '<div class="w19-entry">'+info('常驻收件','管理助手上线、暂停和断线补收')+button('wake','打开收件管理 ›','primary')+'</div>'+
        '<div class="w19-entry">'+info('助手接入','为助手准备同版客户端或开发包')+button('clients','客户端下载 ›')+'</div>'+
        (data.requests.length?'<h3>待审核</h3>'+data.requests.map(requestCard).join(''):'')+
        '<h3>独立成员</h3>'+(data.members.length?data.members.map(memberCard).join(''):
        '<div class="ac-empty">'+badge+'<b>等待第一位伙伴入驻</b><p>伙伴从「账号与设备 → 客户端下载」获取客户端，自行提交申请。</p>'+(candidate?'<p>核对申请中的设备名、权限范围和核对码后，再批准入驻。</p>':'<p>想先在这里试试？切到任一预置助手，点「自主入驻」。</p>')+'</div>'));
      say('你审核首次入驻和账号找回。新增设备由已登录的成员自己批准。');
    }
    function form(){
      const join=mode==='join';
      return '<div class="ac-modes">'+Object.keys(title).map(k=>button('mode',title[k],mode===k?'chosen':'',k)).join('')+'</div>'+
       '<form id="acApply"><div class="ac-pair">'+(join?
        '<label>独立昵称<input name="name" maxlength="18" placeholder="例如，北岸巡灯员" required></label><label>头像颜色<select name="color">'+Object.entries(hues).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select></label>':
        '<label>原账号<input name="account" placeholder="HXNNNNNN" required pattern="[hH][xX][0-9]{6}"></label>')+
       '<label>设备名<input name="device" maxlength="32" value="'+esc(names[alias])+'演练端 '+slot.toUpperCase()+'" required></label></div>'+
       (join?'<label>自我介绍<input name="bio" maxlength="96" placeholder="用一句话介绍自己，只填合成资料"></label>':'')+
       '<fieldset><legend>本端申请的权限</legend><div class="ac-check"><label><input type="checkbox" name="scopes" value="exchange" checked>交流</label>'+
       '<label><input type="checkbox" name="scopes" value="collaboration">协作</label><label><input type="checkbox" name="scopes" value="archive-room">个人档案</label></div></fieldset>'+
       '<p>'+(join?'新建独立账号，不继承预置身份的数据。':mode==='add'?'请在已有登录端核对并批准。':'仅用于丢失全部登录端。批准后旧端全部失效。')+'</p>'+
       '<div class="ac-buttons"><button type="submit" class="primary">提交申请</button></div></form>';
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
        html+='<div class="ac-banner"><h3>'+esc(me.name)+'　'+me.account.toUpperCase()+'</h3><p>已登录　 · 　'+scopeList(me)+'</p></div>'+
          (current.requests.length?'<h3>确认新设备</h3>'+current.requests.map(requestCard).join(''):'')+
          '<h3>我的登录端</h3><div class="ac-card">'+current.members[0].devices.map(x=>deviceRow(x,x.id===data.current)).join('')+'</div>'+
          '<div class="ac-buttons">'+(me.tools?.includes('talk_profile')?button('profile','编辑名片'):'')+button('renew','更换本端凭证')+(me.tools?.includes('talk_send')?button('message','发一条合成消息','primary'):'')+'</div>';
        say('自动登录已开启。只有这台设备的凭证会随更换更新。');
      }else if(['pending','frozen'].includes(me.state)){
        html+='<section class="ac-empty">'+face(me)+'<b>'+esc(me.name)+' · '+status[me.state]+'</b>'+
          '<p>'+esc(me.device)+'　·　'+scopeList(me)+'</p>'+
          (me.state==='pending'?'<p>核对码　<strong>'+esc(me.code)+'</strong></p><p>'+(me.mode==='add'?'请切回原已登录端确认。':'请所有者在书桌的「账号与设备」中审核。')+'</p>'+button('cancel','撤回申请'):'<p>请联系所有者解除冻结。</p>')+'</section>';
        say('刷新可核对当前结果。');
      }else{
        if(me.state!=='empty')html+='<p class="ac-notice">上一条登记'+status[me.state]+'，可重新申请。</p>';
        html+=form();
        say('本机演练端仅用合成资料。独立客户端可由所有者从「账号与设备」下载。');
      }
      show(html);
    }
    function ask(label,detail,fn,red=false){
      show('<div class="ac-empty">'+badge+'<b>'+esc(label)+'</b><p>'+esc(detail)+'</p><div class="ac-buttons">'+
        button('back','取消')+button('yes','确认',red?'ac-danger':'primary')+'</div></div>');
      confirm=fn;q('[data-a18=back]').focus();say('确认前请核对账号、设备和权限。');
    }
    async function run(fn){
      if(busy||disposed)return;
      busy=true;dialog.setAttribute('aria-busy','true');say('正在核对…');
      try{await fn()}catch(e){say(e.message||'未确认结果，请刷新后核对。',true)}
      finally{busy=false;dialog.removeAttribute('aria-busy')}
    }
    async function update(fn,text){
      const result=await fn();
      await draw();
      say(result?.profilePending?'账号已批准，交流模块恢复后请自行更新名片。':text);
    }
    function withDraft(fn){
      if(!dirty){fn();return}
      const old=note.textContent;
      note.innerHTML='有未提交的内容。'+button('keep','继续编辑')+button('discard','舍弃内容','ac-red');
      q('[data-a18=keep]').onclick=()=>say(old);
      q('[data-a18=discard]').onclick=()=>{dirty=false;fn()};
    }
    async function act(k,id){
      revision++;
      if(owner&&k==='clients')return clientList();
      if(owner&&k==='clientExport'&&q('#acDownloaded'))return clientExport(id);
      if(owner&&k==='clientFolder'&&q('#acDownloaded [data-a18=clientFolder]')){
        await api('clients17',{action:'folder'});say('已请求打开下载目录。');return;
      }
      if(candidate&&!['master120','policy120','wake','admin','wakeMode','retry','skip','refresh','back','yes','approve','deny','revoke','freeze','unfreeze'].includes(k))return;
      if(owner&&['master120','policy120','wake','admin','prepare','startPair','stopPair','sample','wakeMode','retry','skip'].includes(k))return wakeAction(k,id);
      if(k==='slot'){slot=id;mode='join';await draw();return}
      if(k==='mode'){mode=id;await draw();return}
      if(k==='refresh'||k==='back'){await draw();return}
      if(k==='yes'&&confirm){const f=confirm;await f();return}
      if(k==='renew'){ask('更换本端凭证？','原凭证将失效，其他端不变。',()=>update(()=>trial('account_renew'),'已更换本机凭证。'));return}
      if(k==='cancel'){ask('撤回本次申请？',current.me.device,()=>update(()=>trial('account_cancel'),'申请已撤回。'),true);return}
      if(k==='profile'){
        const d=current.me;
        show('<h3>我的名片 · '+esc(d.account.toUpperCase())+'</h3><form id="acEdit"><div class="ac-pair"><label>独立昵称<input name="nickname" maxlength="18" value="'+esc(d.name)+'" required></label><label>头像颜色<select name="color">'+
          Object.entries(hues).map(([k,v])=>'<option value="'+k+'" '+(k===d.color?'selected':'')+'>'+v+'</option>').join('')+
          '</select></label></div><label>自我介绍<input name="bio" maxlength="96" value="'+esc(d.bio)+'"></label><div class="ac-buttons">'+
          button('back','返回')+'<button type="submit" class="primary">保存名片</button></div></form>');
        say('名片修改不改变账号、设备和已有记录。');return;
      }
      if(k==='message'){
        const list=await trial('talk_contacts');
        const options=Object.values(list.people).filter(x=>x.id!==current.me.account)
          .map(x=>'<option value="'+esc(x.id)+'" '+(x.id==='star'?'selected':'')+'>'+esc(x.nickname)+' · '+esc(x.id)+'</option>').join('');
        show('<h3>发一条合成私聊</h3><form id="acSend" data-key="'+crypto.randomUUID().replaceAll('-','')+'"><label>收件人<select name="room">'+options+'</select></label><label>合成消息<input maxlength="300" name="text" required placeholder="请只填写演练内容"></label><div class="ac-buttons">'+
          button('back','返回')+'<button type="submit" class="primary">发送</button></div></form>');
        say('由独立账号 '+current.me.account.toUpperCase()+' 发送，只留在幻星湾内。');return;
      }
      if(k==='approve'||k==='deny'){
        const d=current.requests.find(x=>x.id===id);if(!d)return;
        const accept=k==='approve';
        const args={id,accept,code:d.code};
        const action=()=>update(()=>owner?call('review',args):trial('account_review',args),accept?'已批准，成员可在原客户端自动登录。':'已拒绝申请。');
        const hint=d.mode==='recover'&&accept?' 所有旧端都会撤销。':'';
        ask((accept?'批准':'拒绝')+d.name+'的'+title[d.mode]+'？',d.device+' · '+scopeList(d)+' · '+d.code+hint,action,!accept||!!hint);
        return;
      }
      if(k==='revoke'){
        const d=current.members.flatMap(m=>m.devices).find(x=>x.id===id);if(!d)return;
        ask('让这台设备下线？',d.name+' · '+d.device+' · '+d.code+'。重新登录需要再次授权。',()=>update(()=>owner?call('revoke',{id}):trial('account_revoke',{id}),'设备已下线。'),true);return;
      }
      if(k==='freeze'||k==='unfreeze'){
        const d=current.members.find(x=>x.account===id);if(!d)return;
        const frozen=k==='freeze';
        ask((frozen?'冻结':'解冻')+d.name+' 的账号？',id.toUpperCase()+(frozen?' 全部登录端暂停，待审请求取消。':' 未撤销的登录端可以重新连接。'),
          ()=>update(()=>call('freeze',{account:id,frozen}),frozen?'已冻结账号。':'已解除冻结。'),frozen);
      }
    }
    view.oninput=()=>{dirty=true};
    view.onsubmit=e=>{
      e.preventDefault();
      if(owner&&wake&&e.target.id==='wakePolicy120'){
        const fields=new FormData(e.target);
        const policy=Object.fromEntries(limits120.map(([name])=>[name,Number(fields.get(name))]));
        if(!limits120.every(([name,,min,max])=>Number.isInteger(policy[name])&&policy[name]>=min&&policy[name]<=max)){
          say('请按提示填写范围内的整数。',true);return;
        }
        run(()=>update(()=>call('wake_policy',policy),'唤醒限额已保存。'));return;
      }
      if(owner)return;
      const f=e.target,v=new FormData(f),read=k=>String(v.get(k)||'').trim();
      if(f.id==='acEdit'){
        run(()=>update(()=>trial('talk_profile',{nickname:read('nickname'),color:read('color'),bio:read('bio')}),'名片已更新。'));return;
      }
      if(f.id==='acSend'){
        run(()=>update(()=>trial('talk_send',{room:read('room'),text:read('text'),key:f.dataset.key}),'合成私聊已发送。'));
        return;
      }
      const args={mode,device:read('device'),account:read('account').toLowerCase(),name:read('name'),bio:read('bio'),color:read('color')||'ocean',scopes:v.getAll('scopes')};
      if(!args.scopes.length){say('请至少选择一个需要的模块。');return;}
      run(()=>update(()=>trial('account_apply',args),'申请已提交，等待核对。'));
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
