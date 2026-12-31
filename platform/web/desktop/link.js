(() => {
  'use strict';
  const tr=(source,params)=>window.BayI18n.t('aux',source,params);
  // Escape translated UI labels before inserting them into static markup.
  const escapeLabel=text=>text.replaceAll('&','&amp;').replaceAll('<','&lt;')
    .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
  const ht=source=>escapeLabel(tr(source));
  function bindingTime(date){
    return date.toLocaleString(document.documentElement.lang,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
  }
  const names={ink:'助手甲',yue:'助手乙',xi:'助手丙'};
  const modes={read:tr('只读'),talk:tr('交流'),work:tr('协作')};
  const reported={ready:tr('已适配'),needs_approval:tr('需管理员确认'),unsupported:tr('暂不支持')};
  const handoff=[
    tr('欢迎接入幻星湾。请先核对你的运行环境支持哪些本机接入和新会话启动方式。'),
    tr('请使用本人获准的独立身份，保留现有权限。需要安装、修改设置或信任启动命令时，先请管理员确认。'),
    tr('能连接时，先用 member_me 核对本人，再用 bay_help 查看入驻指南和获准的工具。仅用合成内容验证新会话读取和重连。'),
    tr('请回复可用方式、已验证的步骤和仍需协助之处。若未连通，说明卡在哪一步即可。请勿发送本机路径、口令、配置或聊天原文。')
  ].join('\n');
  const states={idle:tr('未连接'),waiting:tr('等待客户端'),pending:tr('待你确认'),online:tr('已连接'),saved:tr('已记住，未连接')};
  const labels={exchange:tr('交流'),collaboration:tr('任务')};
  const reconnect=tr('保持工作台运行，用原配置启动客户端即可自动重连。到期或权限变更后需重新配对。');
  const svg=d=>`<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
  const plug=svg('M8 7V3m8 4V3M5 8h14v3a7 7 0 0 1-14 0zM12 18v3');
  const copy=svg('M9 8h11v13H9z M5 16H4V3h11v1');
  const label=(kind,id)=>`<label><input type="radio" name="linkMode" id="link${id}" value="${kind}" ${kind==='read'?'checked':''}><b>${escapeLabel(modes[kind])}</b><span id="link${id}Scope"></span></label>`;
  const line=x=>typeof x==='string'&&!/[\x00-\x1f\x7f]/.test(x);
  const count=x=>Number.isSafeInteger(x)&&x>=0;
  const bound=x=>x?.remember&&['online','saved'].includes(x.state);
  const persistent=x=>x?.daily?.auto14===true&&x.daily.persistent===true;
  const configurable=x=>!x?.daily&&['waiting','saved'].includes(x?.state);
  const localPath=x=>/^[A-Za-z]:[\\/][^:*?"<>|]+$/.test(x)&&!/[\\/]\.{1,2}(?:[\\/]|$)/.test(x);
  const workspace=x=>line(x)&&x.length<=360&&localPath(x)&&!/[!%&^$'\x60\u2018-\u201b\u2028\u2029]/.test(x)&&!/[\\/]{2}/.test(x)&&!/[. ](?:[\\/]|$)/.test(x);
  function dailyBinding(x){
    const d=x.daily;
    if(!d||x.state!=='saved'||!x.remember||!x.memory||
       x.command||x.args.length||!workspace(d.work)||![d.starts,d.tools,d.auto].every(count))return false;
    if(d.auto14===true){
      if(d.mode!==x.mode||typeof d.persistent!=='boolean'||(d.persistent&&x.remember_seconds!==0)||
         (d.mode==='personal')!==(x.sources.length===0)||!count(d.last_seen)||d.last_seen>8640000000000000||
         !Array.isArray(d.capabilities)||!d.capabilities.every(v=>line(v)&&/^[a-z][a-z0-9_]{0,62}$/.test(v)))return false;
      if(d.report!=null&&(!['codex','other'].includes(d.report.harness)||
         !line(d.report.result)||!Object.hasOwn(reported,d.report.result)))return false;
    }else if('auto14' in d||'persistent' in d||x.mode!=='read'||x.sources.length)return false;
    const t=d.config;
    return typeof t==='string'&&t.length<=32768&&!/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(t)&&
      t.startsWith('[mcp_servers.ldc_daily14]\n')&&t.includes('daily12.py')&&t.includes(x.channel)&&
      t.includes(JSON.stringify(d.work))&&t.includes('\n[[hooks.SessionStart]]\n')&&
      t.includes('\n[[hooks.Stop]]\n')===x.memory_write;
  }
  // The public launch recipe in desktop/links.py is the only data copied. Never
  // forward additional command switches or fields from a pairing response.
  function launchable({command,args,channel,remember}){
    const [flags,option,encoding,script,key,target,channelKey,publicId]=args;
    return localPath(command)&&/[\\/]python\.exe$/i.test(command)&&args.length===8&&flags==='-IBu'&&
      option==='-X'&&encoding==='utf8'&&localPath(script)&&/[\\/]assistant09\.py$/i.test(script)&&
      (remember?key==='--home'&&localPath(target):key==='--port'&&/^[1-9]\d{0,4}$/.test(target)&&Number(target)<=65535)&&
      channelKey==='--channel'&&publicId===channel;
  }
  function valid(x,alias){
    if(!x||x.alias!==alias||x.label!==names[alias]||!line(x.state)||!line(x.mode)||!Object.hasOwn(states,x.state)||
       !(Object.hasOwn(modes,x.mode)||(x.mode==='personal'&&x.daily?.auto14===true))||
       ![x.memory,x.memory_write,x.remember].every(v=>typeof v==='boolean')||(x.memory_write&&!x.memory)||
       !Array.isArray(x.sources)||!x.sources.every(s=>line(s)&&Object.hasOwn(labels,s))||new Set(x.sources).size!==x.sources.length||
       ![x.calls,x.seconds,x.remember_seconds].every(count)||x.remember_seconds>(bound(x)?604800:0)||
       !line(x.command)||!Array.isArray(x.args)||!x.args.every(line)||!line(x.channel)||!line(x.code))return false;
    if(x.state==='idle')return !('daily' in x)&&!x.channel&&!x.code&&!x.seconds&&!x.remember&&!x.memory&&x.mode==='read'&&!x.command&&!x.args.length;
    return /^[a-f0-9]{32}$/.test(x.channel)&&(x.state==='pending'?/^[A-F0-9]{8}$/.test(x.code):!x.code)&&
      (x.state==='saved'?x.remember&&x.seconds===0:x.seconds<=(x.state==='online'?600:120))&&
      (x.mode==='talk'?x.sources.length===1&&x.sources[0]==='exchange':
        x.mode==='work'?x.sources.includes('collaboration'):x.sources.length>0||x.memory)&&
      ('daily' in x?dailyBinding(x):launchable(x));
  }
  function scopeLabel(scope,mode){
    return mode==='read'?tr('{scope}只读',{scope}):tr('{scope}可读写',{scope});
  }
  function access(x){
    if(x.daily){
      const scope=[x.memory_write?(x.alias==='xi'?tr('仅可记录一条潮汐演练待办'):tr('个人记忆可记短要点')):tr('个人记忆只读')];
      for(const id of x.sources)scope.push(scopeLabel(labels[id],x.mode));
      if(!x.sources.length)scope.push(tr('不开放交流与任务'));
      return scope.join(' · ');
    }
    const scope=Object.entries(labels).map(([id,name])=>x.sources.includes(id)?scopeLabel(name,x.mode):tr('不开放{scope}',{scope:name}));
    scope.push(x.memory_write?tr('可查看本人档案、主动记录私人工作记忆'):x.memory?tr('本人档案只读'):tr('不开放档案'));
    return scope.join(' · ');
  }
  let previous;
  function mount({host,api,alias:viewer}){
    previous?.();
    const candidate=document.documentElement.dataset.edition==='candidate';
    if(!host||(candidate?viewer!=='star':!Object.hasOwn(names,viewer)))return ()=>{};
    let alias=candidate?'':viewer;
    const who='<span class="lk-who">'+(names[alias]||ht('助手'))+'</span>';
    const warning=candidate?tr('同一 Windows 账户下的其他程序也能使用这个助手身份。'):tr('同一 Windows 账户下的其他程序也能使用这个合成身份。');
    const trigger=document.createElement('button'),panel=document.createElement('dialog');
    trigger.type='button';
    trigger.id='linkOpen';
    trigger.innerHTML=plug+ht('助手接入')+svg('M9 5l7 7-7 7');
    trigger.setAttribute('aria-haspopup','dialog');
    trigger.setAttribute('aria-controls','linkDialog');
    trigger.setAttribute('aria-expanded','false');
    host.append(trigger);
    panel.id='linkDialog';
    panel.setAttribute('aria-labelledby','linkTitle');
    panel.setAttribute('aria-describedby','linkScope');
    panel.innerHTML=`
      <div class="lk-top">
        <h2 id="linkTitle">${ht('助手接入')}</h2>
        <button id="linkRefresh" type="button" class="quiet">${svg('M20 4v6h-6M4 20v-6h6 M20 10A8.2 8.2 0 0 0 5 7 M4 14a8.2 8.2 0 0 0 15 3')}${ht('刷新')}</button>
        <button id="linkClose" type="button" class="bare" aria-label="${ht('关闭助手接入')}" autofocus>${svg('M6 6l12 12M6 18L18 6')}</button>
      </div>
      <p id="linkError" role="alert" hidden></p>
      <div class="lk-body">
        ${candidate?`<div class="lk-assistants" role="group" aria-label="${ht('选择要管理的助手')}">
          <span>${ht('管理助手')}</span>
          <button type="button" id="linkPickInk" aria-pressed="false">助手甲</button>
          <button type="button" id="linkPickYue" aria-pressed="false">助手乙</button>
        </div>`:''}
        <div class="lk-member">
          <i>${plug}</i>
          <div><b id="linkMember">${names[alias]||ht('请选择一位助手')}</b><span id="linkState" role="status"></span>
          <p id="linkScope">${candidate?ht('两位助手的授权和个人记忆相互独立。'):ht('本机合成成员 · 不接入真实聊天，不调用模型')}</p></div>
          <div id="linkClock" hidden><small></small><b id="linkTime" role="timer"></b></div>
        </div>
        <p id="linkAccess" hidden></p>
        <p id="linkBinding" hidden></p>
        <div class="lk-choice" id="linkChoice" role="group" aria-label="${ht('接入方式')}" hidden>
          <button type="button" id="linkAuto" aria-pressed="true" aria-controls="linkDailySetup">${ht('自动接入')}</button>
          <button type="button" id="linkGeneral" aria-pressed="false" aria-controls="linkSetup">${ht('通用配对')}</button>
          <button type="button" id="linkDaily" aria-pressed="false" aria-controls="linkDailySetup">${ht('日常续接')}</button>
        </div>
        <section id="linkDailySetup" hidden>
          <label for="linkDailyPath">${ht('助手工作目录')}</label>
          <textarea id="linkDailyPath" rows="1" dir="ltr" autocomplete="off" spellcheck="false" placeholder="${ht('粘贴本机已有文件夹的完整路径')}" aria-describedby="linkDailyHint"></textarea>
          <p id="linkDailyHint"></p>
          <div id="linkAutoFields" hidden>
            <div class="lk-selects">
              <label>${ht('接入范围')}<select id="linkAutoMode" aria-describedby="linkAutoScope">
                <option value="personal">${ht('仅个人记忆')}</option>
                <option value="read">${ht('个人记忆与查看工作')}</option>
                <option value="talk">${ht('个人记忆与交流')}</option>
                <option value="work">${ht('个人记忆与协作')}</option>
              </select></label>
              <label>${ht('绑定期限')}<select id="linkAutoTerm">
                <option value="week">${ht('7 天')}</option>
                <option value="permanent">${ht('长期，直至撤销')}</option>
              </select></label>
            </div>
            <p id="linkAutoScope"></p>
          </div>
          <label class="lk-check"><input type="checkbox" id="linkDailyWrite" aria-describedby="linkDailyEffect">${ht('允许助手记录合成短要点')}</label>
          <p id="linkDailyEffect"></p>
          <div class="lk-duration">
            <p id="linkDailyPolicy"></p>
            <p class="lk-warn">${escapeLabel(warning)}</p>
            <label class="lk-check"><input type="checkbox" id="linkDailyConfirm"><span id="linkDailyConsent"></span></label>
          </div>
        </section>
        <section id="linkDailyStatus" hidden>
          <h3 id="linkDailyHeading"></h3>
          <p id="linkDailyWork" dir="ltr"></p>
          <div class="lk-stats" aria-label="${ht('本轮工作台统计')}">
            <div><b id="linkDailyStarts"></b>${ht('启动读取')}</div>
            <div><b id="linkDailyTools"></b>${ht('工具调用')}</div>
            <div><b id="linkDailyAuto"></b>${ht('新增待核对')}</div>
          </div>
          <p id="linkDailyEvidence"></p>
          <p id="linkReport" hidden></p>
          <p id="linkDailyNext"></p>
          <details id="linkDailyPreview">
            <summary>${ht('查看 Codex 配置预览')}</summary>
            <textarea id="linkDailyConfig" aria-label="${ht('Codex 配置预览')}" rows="4" spellcheck="false" readonly></textarea>
            <div class="lk-row">
              <small>${ht('含本机路径，请勿分享。')}</small>
              <button type="button" id="linkDailyCopy" class="quiet">${copy}${ht('复制 TOML')}</button>
            </div>
          </details>
          <p class="lk-warn">${escapeLabel(warning)}${ht('接入后，摘要会随请求交给该会话的模型。')}</p>
        </section>
        <section id="linkSetup" hidden>
          <p>${ht('此处用于预置成员配对。已批准的独立账号请在「账号与设备」管理收件，无需重复配对。仅使用合成资料。')}</p>
          <fieldset><legend>${ht('交流与任务权限')}</legend>
            ${label('read','Read')}${label('talk','Talk')}${label('work','Work')}
          </fieldset>
          <label class="lk-check"><input type="checkbox" id="linkMemory"><span>${ht('允许查看')}${who}${ht('本人的档案（只读）')}</span></label>
          <label class="lk-check"><input type="checkbox" id="linkMemoryWrite" aria-describedby="linkWriteHint" disabled>${ht('允许助手主动记录私人工作记忆')}</label>
          <p id="linkWriteHint"></p>
          <div class="lk-duration">
            <label class="lk-check"><input type="checkbox" id="linkRemember" aria-describedby="linkDuration"><span>${ht('在本机记住')}${who}${ht('的绑定 7 天')}</span></label>
            <p id="linkDuration"></p>
            <p id="linkWarning" hidden>${escapeLabel(warning)}</p>
          </div>
        </section>
        <section id="linkWaiting" hidden>
          <details id="linkBay17" hidden>
            <summary>${ht('使用下载的交流客户端')}</summary>
            <p>${ht('解压后在客户端目录打开 PowerShell。先核对下面的本机参数，再运行这条命令，核对码只在本机使用。不要发送参数或截图。')}</p>
            <textarea readonly id="linkBay17Pair" aria-label="${ht('仅本机的配对命令')}" spellcheck="false" rows="5"></textarea>
            <p>${ht('核准后再启动客户端。下面是 DSH 插件的绑定字段，默认关闭。工作台不会修改插件设置。')}</p>
            <textarea readonly id="linkBay17Fields" aria-label="${ht('本机插件绑定字段')}" spellcheck="false" rows="6"></textarea>
          </details>
          <div class="lk-row"><h3 id="linkConfig">${ht('在客户端设置 MCP stdio')}</h3>
            <button id="linkCopy" type="button" class="quiet">${copy}${ht('复制 JSON')}</button>
          </div>
          <p id="linkSetupHint">${ht('在本机客户端填入下面两项并启动。工作台不会修改个人配置。')}</p>
          <div class="lk-row"><label for="linkCommand">${ht('启动程序')}</label>
            <button type="button" class="quiet" id="linkCopyCommand" aria-label="${ht('复制启动程序')}">${copy}${ht('复制')}</button></div>
          <textarea id="linkCommand" rows="2" readonly spellcheck="false"></textarea>
          <div class="lk-row"><label for="linkArgs">${ht('参数（JSON 数组）')}</label>
            <button type="button" class="quiet" id="linkCopyArgs" aria-label="${ht('复制参数')}">${copy}${ht('复制')}</button></div>
          <textarea id="linkArgs" rows="3" readonly spellcheck="false"></textarea>
          <p id="linkStatusHint">${ht('启动后，在该客户端调用 ')}<code>link_status</code>${ht(' 查看核对码。现在还没有授权。')}</p>
        </section>
        <section id="linkPending" hidden>
          <h3>${ht('核对客户端申请')}</h3>
          <p>${ht('在你启动的客户端调用 ')}<code>link_status</code>${ht('，逐位核对它显示的短码。')}</p>
          <strong id="linkCode"></strong>
          <label class="lk-check"><input type="checkbox" id="linkConfirm" aria-describedby="linkAccess linkBinding linkCode">${ht('已核对来源和权限，两端短码一致')}</label>
          <p>${ht('如果短码不同，或你没有发起申请，请点「取消接入」。')}</p>
        </section>
        <section id="linkOnline" hidden>
          <h3>${ht('本次连接')}</h3>
          <div class="lk-row"><span>${ht('工具调用')}</span><b id="linkCalls"></b></div>
          <p id="linkSession"></p>
          <p>${ht('已提交的操作可能继续完成，结果请回对应页面查看。')}</p>
        </section>
        <div id="linkGuides">
          <div class="lk-guide-actions">
            <button type="button" id="linkGuide" class="quiet">${ht('入驻指南')}</button>
            <button type="button" id="linkManual" class="quiet">${ht('使用手册')}</button>
            <button type="button" id="linkHandoff" class="quiet" aria-controls="linkLetter" aria-expanded="false">${ht('离线转交')}</button>
          </div>
          <div id="linkLetter" hidden>
            <p>${ht('助手暂时连不上时，可先把这段说明转给它。未包含本机配置和身份凭据。')}</p>
            <textarea id="linkLetterText" aria-label="${ht('离线入驻说明')}" rows="5" readonly spellcheck="false"></textarea>
            <div class="lk-row">
              <small id="linkLetterNote" role="status"></small>
              <button type="button" id="linkLetterCopy" class="quiet">${copy}${ht('复制转交说明')}</button>
            </div>
          </div>
        </div>
      </div>
      ${candidate?`<div id="linkDecision" class="lk-foot" hidden>
        <p id="linkPrompt" role="alert"></p>
        <button type="button" id="linkBack" class="border">${ht('返回')}</button>
        <button type="button" id="linkRevokeYes" class="border">${ht('确认撤销')}</button>
        <button type="button" id="linkSwitchYes" class="primary">${ht('放弃更改并切换')}</button>
      </div>`:''}
      <div class="lk-foot" id="linkActions">
        <small id="linkNote" role="status"></small>
        <button id="linkStop" type="button" class="border" hidden></button>
        <button id="linkRevoke" type="button" class="border" hidden></button>
        <button id="linkStart" type="button" class="primary" hidden>${ht('开始配对')}${svg('M4 12h16m-6-6 6 6-6 6')}</button>
        <button id="linkDailyBind" type="button" class="primary" hidden disabled>${ht('绑定并预览配置')}</button>
        <button id="linkApprove" type="button" class="primary" hidden disabled>${ht('同意接入 10 分钟')}</button>
      </div>`;
    document.body.append(panel);
    const get=id=>panel.querySelector('#link'+id);
    const active=()=>panel.open&&panel.isConnected&&trigger.isConnected;
    const foreground=()=>active()&&!paused&&!document.hidden;
    const announce=(id,msg)=>{if(get(id).textContent!==msg)get(id).textContent=msg;};
    const remaining=()=>persistent(model)?Infinity:Math.max(0,Math.ceil((expires-Date.now())/1000));
    const pad=n=>String(n).padStart(2,'0');
    let model=null,writing='',reader,poll,tick,timeout,expires=0,generation=0,copySerial=0;
    let paused=false,recheck=false,wasActive=false,flow='auto14',draft,decision;
    const body=panel.querySelector('.lk-body');
    function editing(){
      if(model?.state==='pending')return get('Confirm').checked;
      return model?.state==='idle'&&(!get('Read').checked||get('Memory').checked||get('Remember').checked||
        !!get('DailyPath').value||get('DailyWrite').checked||get('DailyConfirm').checked||
        get('AutoMode').value!=='personal'||get('AutoTerm').value!=='week');
    }
    function selectAssistant(next){
      cancel();clearTimeout(tick);
      draft=null;wasActive=recheck=false;
      alias=next;flow='auto14';
      for(const [id,key] of [['PickInk','ink'],['PickYue','yue']]){
        get(id).setAttribute('aria-pressed',String(alias===key));
      }
      announce('Member',names[alias]||tr('请选择一位助手'));
      for(const span of body.querySelectorAll('.lk-who'))span.textContent=names[alias]||tr('助手');
      get('Error').hidden=true;
      render(null);
      if(alias)request();
    }
    function confirmAction(target){
      // Approval is scoped to the visible member and grant. A poll can supersede either.
      decision={target,channel:model?.channel};
      const revoke=target==='revoke';
      announce('Prompt',revoke?tr('撤销{name}的本机绑定？下次接入需要重新授权。',{name:names[alias]}):
        tr('切换到{next}将清除{name}尚未提交的设置。',{next:names[target],name:names[alias]}));
      get('SwitchYes').hidden=revoke;
      get('RevokeYes').hidden=!revoke;
      get('Actions').hidden=body.inert=true;
      get('Decision').hidden=false;
      disabled();
      get('Back').focus({preventScroll:true});
    }
    function dismissDecision(){
      if(!decision)return;
      decision=null;
      get('Decision').hidden=true;
      get('Actions').hidden=body.inert=false;
      announce('Prompt','');
    }
    const pathValue=()=>get('DailyPath').value.trim();
    const settings=()=>({flow,path:get('DailyPath').value,write:get('DailyWrite').checked,
      mode:get('AutoMode').value,term:get('AutoTerm').value});
    const autoScopes=()=>{
      const talk=model?.sources.includes('exchange'),work=model?.sources.includes('collaboration');
      const scope=[talk?tr('交流'):'',work?tr('任务'):''].filter(Boolean).join(tr('和'));
      return {
        personal:tr('可查本人的记忆要点和对应出处，不开放交流和任务。'),
        read:scope&&(tr('可以查看{scope}，无权发送消息或更改任务。',{scope})),
        talk:talk?tr('允许收发消息和标记已读，不开放任务。'):'',
        work:work?(talk?tr('允许收发消息、管理群聊和名片、标记已读并处理任务。'):tr('允许查看并处理任务，不开放交流。')):''
      };
    };
    function dailyOptions(){
      get('DailyConfirm').checked=false;
      const invalid=!!pathValue()&&!workspace(pathValue());
      get('DailyPath').setAttribute('aria-invalid',String(invalid));
      announce('DailyHint',invalid?tr('请检查盘符、路径或特殊字符，不能选根目录或网络路径。'):
        flow==='auto14'?tr('首次配置后，在此目录新开会话即可按授权续接。每个目录只绑定一位助手。'):
        tr('仅此目录有效。请选择普通文件夹，每个目录只绑定一位成员。'));
      const scopes=autoScopes();
      for(const opt of get('AutoMode').options)opt.disabled=!scopes[opt.value];
      if(!scopes[get('AutoMode').value])get('AutoMode').value='personal';
      announce('AutoScope',scopes[get('AutoMode').value]);
      const long=flow==='auto14'&&get('AutoTerm').value==='permanent';
      announce('DailyConsent',long?tr('确认{name}的目录与权限，长期绑定直至撤销',{name:names[alias]}):tr('确认{name}的目录与权限，在本机绑定 7 天',{name:names[alias]}));
      announce('DailyPolicy',flow==='auto14'?
        tr('只生成配置预览。接入后，授权摘要会随请求交给该会话的模型。'):
        tr('只绑定{name}的个人记忆，不开放交流与任务。接入后，记忆摘要会随请求交给该会话的模型。',{name:names[alias]}));
      announce('DailyEffect',get('DailyWrite').checked?
        tr('可记笔记、待办。另开启「自动整理」后，每轮结束可整理已存的合成档案，供你核对。'):
        tr('个人记忆默认只读，不采集聊天原文。'));
      disabled();
    }
    function choose(value){
      flow=value;
      const daily=flow!=='general';
      const idle=model?.state==='idle';
      get('Choice').hidden=!idle;
      get('General').setAttribute('aria-pressed',String(!daily));
      get('Daily').setAttribute('aria-pressed',String(flow==='daily'));
      get('Auto').setAttribute('aria-pressed',String(flow==='auto14'));
      get('AutoFields').hidden=flow!=='auto14';
      get('Setup').hidden=get('Start').hidden=!idle||daily;
      get('DailySetup').hidden=get('DailyBind').hidden=!idle||!daily;
    }
    function setup(sources){
      const talk=sources.includes('exchange'),work=sources.includes('collaboration');
      announce('ReadScope',talk&&work?tr('查看交流和任务'):talk?tr('查看交流'):work?tr('查看任务'):tr('请勾选本人档案，或启用交流、协作后刷新'));
      announce('TalkScope',talk?tr('收发消息、管理群聊和名片、标记已读，不开放任务'):tr('交流未启用或无权访问'));
      announce('WorkScope',work?(talk?tr('收发消息、管理群聊和名片、标记已读并处理任务'):tr('查看和处理任务，不开放交流')):tr('协作未启用或无权访问'));
    }
    function options(){
      const memory=get('Memory').checked,remember=get('Remember').checked;
      if(!memory)get('MemoryWrite').checked=false;
      const writeHint=tr('可新增本人的笔记、待办。约定和偏好须有出处并经人工确认。');
      announce('WriteHint',memory?writeHint+(model?.sources.length?'':tr('未开放交流或任务，无法关联工作来源。')):tr('先允许查看本人档案，才能单独开启记录权限。'));
      announce('Duration',remember?tr('2 分钟内核对短码。工作台运行时，用原配置启动客户端可自动重连，随时可撤销。'):
        tr('一次接入一个本机客户端。2 分钟内核对短码，同意后可用 10 分钟。'));
      get('Warning').hidden=!remember;
      get('Remember').setAttribute('aria-describedby',remember?'linkDuration linkWarning':'linkDuration');
      disabled();
    }
    function disabled(){
      const blocked=!!writing||!model||!foreground();
      const daily=flow!=='general';
      panel.toggleAttribute('data-writing',!!writing);
      panel.setAttribute('aria-busy',String(!!reader||!!writing));
      get('Close').disabled=!!writing;
      get('Refresh').disabled=!alias||!!writing||!!reader||!!decision||!foreground();
      const pauseGuide=!!writing||!!decision||!foreground();
      get('Guide').disabled=get('Manual').disabled=pauseGuide||!window.BayHelp14?.open;
      get('Handoff').disabled=get('LetterCopy').disabled=pauseGuide;
      if(candidate)get('PickInk').disabled=get('PickYue').disabled=!!writing||!!decision||!foreground();
      const busy=blocked||model.state!=='idle';
      const locked=busy||daily;
      get('Auto').disabled=get('General').disabled=get('Daily').disabled=busy;
      get('AutoMode').disabled=get('AutoTerm').disabled=busy||flow!=='auto14';
      get('DailyPath').disabled=get('DailyWrite').disabled=busy||!daily;
      get('DailyConfirm').disabled=busy||!daily||!workspace(pathValue())||
        flow==='auto14'&&(!autoScopes()[get('AutoMode').value]||!get('AutoTerm').value);
      get('DailyBind').disabled=get('DailyConfirm').disabled||!get('DailyConfirm').checked;
      get('DailyCopy').disabled=blocked||!model.daily||!remaining();
      get('Read').disabled=get('Memory').disabled=get('Remember').disabled=locked;
      get('MemoryWrite').disabled=locked||!get('Memory').checked;
      get('Talk').disabled=locked||!model.sources.includes('exchange');
      get('Work').disabled=locked||alias==='xi'||!model.sources.includes('collaboration');
      if(alias==='xi'){
        get('Daily').disabled=get('Read').disabled=get('Memory').disabled=get('MemoryWrite').disabled=true;
        get('AutoMode').disabled=get('AutoTerm').disabled=true;
        if(!daily&&model?.state==='idle')get('Talk').checked=true;
      }
      get('Start').disabled=locked||!(model.sources.length||get('Memory').checked);
      get('Stop').disabled=blocked||model.state==='idle'||bound(model);
      get('Revoke').disabled=blocked||!bound(model);
      get('Confirm').disabled=blocked||model?.state!=='pending'||!remaining();
      get('Approve').disabled=get('Confirm').disabled||!get('Confirm').checked;
      for(const el of get('Waiting').querySelectorAll('button'))el.disabled=blocked||!configurable(model)||!remaining();
    }
    function clean(){
      dismissDecision();
      copySerial++;
      get('Command').value=get('Args').value='';
      get('Bay17').open=false;
      get('Bay17').hidden=true;
      get('Bay17Pair').value=get('Bay17Fields').value='';
      get('Confirm').checked=false;
      get('Read').checked=true;
      get('Memory').checked=get('MemoryWrite').checked=get('Remember').checked=false;
      get('AutoMode').value='personal';
      get('AutoTerm').value='week';
      get('Letter').hidden=get('Report').hidden=true;
      get('LetterText').value='';
      get('Handoff').setAttribute('aria-expanded','false');
      announce('LetterNote','');
      announce('Report','');
      get('DailyPath').value=get('DailyConfig').value='';
      get('DailyWrite').checked=get('DailyConfirm').checked=get('DailyPreview').open=false;
      for(const text of ['Work','Starts','Tools','Auto','Heading','Evidence','Next','Consent','Policy'])announce('Daily'+text,'');
      announce('Code','');
      announce('Access','');
      announce('Binding','');
      announce('Time','');
      announce('Calls','');
    }
    function clock(){
      clearTimeout(tick);
      if(!foreground()||!model||model.state==='idle')return;
      if(persistent(model)){
        announce('Time',tr('直至撤销'));
        return;
      }
      const n=remaining();
      if(!n){
        render(null,'expired');
        return;
      }
      const days=Math.floor(n/86400),hours=Math.floor(n%86400/3600),minutes=Math.floor(n%3600/60);
      announce('Time',days?days+tr(' 天')+(hours?' '+hours+tr(' 时'):''):
        hours?hours+tr(' 时')+(minutes?' '+minutes+tr(' 分'):''):pad(minutes)+':'+pad(n%60));
      tick=setTimeout(clock,Math.max(1,Math.min(1000,expires-Date.now())));
    }
    function render(next,phase='loading',started=Date.now()){
      const old=model, state=!alias?'choose':next?.state||phase;
      // Consent is local to the exact grant on screen, including changes from another window.
      const changed=!old||!next||old.sources.join()!==next.sources.join()||
        old.daily?.work!==next.daily?.work||old.daily?.config!==next.daily?.config||
        old.daily?.persistent!==next.daily?.persistent||old.daily?.auto14!==next.daily?.auto14||
        ['state','channel','code','mode','memory','memory_write','remember'].some(k=>old[k]!==next[k]);
      if(changed){
        clean();
        body.scrollTop=0;
        announce('Note',state==='idle'?tr('不会自动修改 Codex 设置'):next?.daily?tr('仅预览，未自动安装配置'):bound(next)?tr('收起面板后仍保留绑定'):
          state==='online'?tr('收起面板后仍保持连接'):state==='waiting'||state==='pending'?tr('收起面板后仍会等待'):
          state==='expired'?tr('请刷新核对接入状态'):'');
      }
      model=next;
      panel.dataset.state=state;
      announce('State',!alias?'':next?.daily?.auto14?tr('自动接入已绑定'):next?.daily?tr('日常续接已绑定'):states[state]||({loading:tr('正在核对…'),paused:tr('已隐藏接入信息'),expired:tr('已到期，待核对')})[state]||tr('状态待核对'));
      get('Actions').hidden=!alias||!!decision;
      const activeGrant=!!next&&state!=='idle';
      get('Clock').hidden=get('Access').hidden=!activeGrant;
      get('Binding').hidden=!next?.remember;
      get('Stop').hidden=!activeGrant||bound(next);
      get('Revoke').hidden=!bound(next);
      get('DailyStatus').hidden=!next?.daily;
      if(activeGrant)flow=next.daily?.auto14?'auto14':next.daily?'daily':'general';
      if(next&&draft){
        if(state==='idle'){
          flow=draft.flow;
          get('DailyPath').value=draft.path;
          get('DailyWrite').checked=draft.write;
          get('AutoMode').value=draft.mode;
          get('AutoTerm').value=draft.term;
          announce('Note',tr('只预览配置，不修改 Codex 设置'));
        }
        draft=null;
      }
      choose(flow);
      get('Waiting').hidden=!configurable(next);
      get('Pending').hidden=get('Approve').hidden=state!=='pending';
      get('Online').hidden=state!=='online';
      if(state==='idle'&&changed){
        setup(next.sources);options();dailyOptions();
        if(writing==='revoke')announce('Note',tr('已撤销绑定'));
        else if(writing==='stop')announce('Note',old?.state==='online'?tr('连接已断开'):tr('已取消接入'));
        else if(wasActive)announce('Note',tr('接入已结束或失效，请重新配对'));
      }
      if(next)wasActive=activeGrant;
      if(activeGrant){
        expires=started+(bound(next)?next.remember_seconds:next.seconds)*1000;
        get('Clock').querySelector('small').textContent=persistent(next)?tr('长期绑定'):bound(next)?tr('绑定剩余'):state==='online'?tr('授权剩余'):tr('配对剩余');
        announce('Access',access(next));
        announce('Stop',state==='online'?tr('断开连接'):tr('取消接入'));
        if(bound(next)){
          const end=new Date(expires);
          announce('Binding',persistent(next)?tr('可随时撤销。身份、权限或工作目录变更后需重新核对。'):
            tr('本机绑定将于 {time} 到期。',{time:bindingTime(end)})+
            (next.daily?tr('请保持工作台运行，撤销后将停止新的访问。'):reconnect));
          announce('Revoke',state==='online'?tr('撤销绑定并断开'):tr('撤销绑定'));
        }else if(next.remember)announce('Binding',tr('同意后在本机记住 7 天，可随时撤销。')+warning);
        if(next.daily){
          const d=next.daily;
          get('DailyPreview').hidden=alias==='xi';
          announce('DailyHeading',d.auto14?(alias==='xi'?tr('DSH 联调 · '):tr('自动接入 · '))+tr('{count} 项已授权工具',{count:d.capabilities.length}):tr('日常续接'));
          announce('DailyWork',d.work);
          announce('DailyStarts',tr('{count} 次',{count:d.starts}));
          announce('DailyTools',tr('{count} 次',{count:d.tools}));
          announce('DailyAuto',tr('{count} 条',{count:d.auto}));
          if(d.auto14){
            const at=new Date(d.last_seen);
            const when=bindingTime(at);
            announce('DailyEvidence',d.last_seen?tr('本轮最近成功调用于 {time}。计数仅代表请求已返回。',{time:when}):tr('本轮还没有收到助手请求。'));
            announce('DailyNext',alias==='xi'?(next.memory_write?tr('测试会话 A 记录合成待办，B 只续接。两端调用都计入工具调用。'):tr('助手丙的 DSH 测试入口仅读取合成资料。')):
              d.starts?tr('请在新会话核对合成记忆，确认首轮是否正确续接。'):
              tr('请先核对下方配置，按入驻指南完成本机设置，再到这个目录新开会话验证。'));
            get('Report').hidden=!d.report;
            announce('Report',d.report?tr('助手自报 · ')+(d.report.harness==='codex'?'Codex':tr('其他客户端'))+' · '+reported[d.report.result]:'');
          }else announce('DailyEvidence',tr('仅统计本次工作台运行期间的接入。日常聊天首轮续接仍待验证。'));
        }
        if(configurable(next)){
          const useKit=!candidate&&next.remember&&next.mode==='talk'&&!next.memory;
          get('Bay17').hidden=!useKit;
          if(useKit){
            const quote=s=>"'"+s.replaceAll("'","''")+"'";
            const root=next.args[3].slice(0,-'/assistant09.py'.length);
            const fields={root,home:next.args[5],identity:next.alias,channel:next.channel};
            const cmd="& "+quote(next.command)+" -IBu -X utf8 '.\\bay17.py' "+Object.entries(fields).map(([k,v])=>'--'+k+' '+quote(v)).join(' ')+' --transport pair';
            if(get('Bay17Pair').value!==cmd)get('Bay17Pair').value=cmd;
            const snippet=JSON.stringify({enabled:false,...fields},null,2);
            if(get('Bay17Fields').value!==snippet)get('Bay17Fields').value=snippet;
          }
          announce('Config',state==='saved'?tr('重连配置 · MCP stdio'):tr('在客户端设置 MCP stdio'));
          get('SetupHint').hidden=get('StatusHint').hidden=state==='saved';
          const args=JSON.stringify(next.args);
          if(get('Command').value!==next.command)get('Command').value=next.command;
          if(get('Args').value!==args)get('Args').value=args;
        }
        if(state==='pending'){
          announce('Code',next.code);
          announce('Approve',next.remember?tr('同意并记住 7 天'):tr('同意接入 10 分钟'));
        }
        if(state==='online'){
          announce('Calls',tr('{count} 次',{count:next.calls}));
          announce('Session',next.remember?tr('在有效期内按原授权自动续接。退出客户端会保留绑定，撤销后立即断开。'):tr('到期后自动断开。'));
        }
      }
      clock();
      disabled();
    }
    function cancel(){
      generation++;
      clearTimeout(poll);clearTimeout(timeout);
      reader?.abort();reader=null;
    }
    async function request(action='status',args={}){
      const read=action==='status';
      if(!alias||!foreground()||writing||(read&&reader))return;
      cancel();
      const token=generation,focused=document.activeElement,started=Date.now();
      const ctrl=reader=new AbortController();
      if(!read){
        writing=action;
        announce('Note',{start:tr('正在准备配对…'),daily:tr('正在核对目录…'),auto14:tr('正在确认自动接入…'),approve:tr('正在确认授权…'),stop:tr('正在结束接入…'),revoke:tr('正在撤销绑定…')}[action]);
      }
      get('Error').hidden=true;
      disabled();
      let keepChecking=!!model&&model.state!=='idle';
      try{
        const payload={action,...args};
        if(candidate)payload.assistant=alias;
        const result=await Promise.race([api('link',payload,{signal:ctrl.signal}),new Promise((_,reject)=>{
          timeout=setTimeout(()=>{ctrl.abort();reject(Error());},15000);
        })]);
        if(token!==generation||!foreground()||recheck)return;
        if(!valid(result,alias))throw Error();
        keepChecking=result.state!=='idle';
        render(result,'loading',started);
      }catch(error){
        if(token!==generation||!foreground()||recheck)return;
        const binding=action==='daily'||action==='auto14';
        if(binding&&error?.status===400){
          get('DailyConfirm').checked=false;
          announce('Error',tr('无法使用此目录。请核对文件夹是否存在，并排除链接、网络目录和特殊字符。'));
          announce('Note',tr('请重新核对目录后确认'));
          get('Error').hidden=false;
          return;
        }
        if(binding)draft=settings();
        render(null,'unknown');
        announce('Error',error?.status===403?tr('权限不足或接入已失效，请刷新后核对权限。'):
          binding&&error?.status===409?tr('请刷新核对，确认目录未被占用，所选模块已启用。'):
          error?.status===409?tr('申请或权限已变化，请刷新后重新核对。'):
          read?tr('无法核对连接状态，请刷新重试。'):tr('未能确认操作结果，请先刷新核对当前状态。'));
        get('Error').hidden=false;
      }finally{
        if(token===generation&&active()){
          clearTimeout(timeout);reader=null;writing='';
          disabled();
          if(recheck){
            recheck=false;
            if(foreground())request();
            return;
          }
          if(!foreground())return;
          if(keepChecking)poll=setTimeout(()=>request(),2000);
          if(document.activeElement===document.body||document.activeElement===panel){
            const target=focused?.isConnected&&!focused.disabled&&!focused.closest('[hidden]')?focused:get('Close');
            target.focus({preventScroll:true});
          }
        }
      }
    }
    async function copyToClipboard(id){
      const preview=id==='DailyConfig',letter=id==='LetterText';
      if(!foreground()||writing||(letter?get('Letter').hidden:!remaining()||
        (preview?!model?.daily||!get('DailyPreview').open:!configurable(model))))return;
      const text=letter?handoff:preview?model.daily.config:id==='Command'?model.command:id==='Args'?JSON.stringify(model.args):
        JSON.stringify({command:model.command,args:model.args},null,2);
      const serial=++copySerial;
      try{
        await navigator.clipboard.writeText(text);
        if(serial!==copySerial||!foreground())return;
        if(letter)announce('LetterNote',tr('说明已复制，请自行转交'));
        else announce('Note',preview?tr('已复制配置，未安装'):id==='Command'?tr('已复制启动程序'):id==='Args'?tr('已复制参数'):tr('已复制启动程序和参数'));
      }catch{
        if(serial!==copySerial||!foreground())return;
        const field=get(letter?'LetterText':preview?'DailyConfig':id==='Args'?'Args':'Command');
        if(preview)get('DailyPreview').open=true;
        field.focus();field.select();
        announce(letter?'LetterNote':'Note',id?tr('请按 Ctrl+C 手动复制'):tr('请分别手动复制启动程序和参数'));
      }
    }
    trigger.onclick=e=>{
      e.stopPropagation();
      if(panel.open)return;
      cancel();writing='';flow='auto14';
      trigger.focus({preventScroll:true});
      trigger.setAttribute('aria-expanded','true');
      paused=document.hidden||!document.hasFocus();
      if(candidate)selectAssistant('');
      else render(null,paused?'paused':'loading');
      panel.showModal();disabled();request();
    };
    get('Setup').onchange=options;
    get('Confirm').onchange=disabled;
    get('DailyPath').oninput=get('DailyWrite').onchange=get('AutoMode').onchange=get('AutoTerm').onchange=dailyOptions;
    get('DailyConfirm').onchange=disabled;
    get('DailyPreview').ontoggle=()=>{
      get('DailyConfig').value=get('DailyPreview').open&&foreground()&&model?.daily?model.daily.config:'';
    };
    // Switching to the client must neither approve a grant nor end a live binding.
    // Clear pending consent, mask the recipe/code and re-read when the desk returns.
    function pause(){
      if(!active()||paused)return;
      // A user may switch to Explorer to copy a path. Keep the unsent draft
      // while this panel is mounted, never the confirmation or the recipe.
      if(flow!=='general'&&model?.state==='idle')draft=settings();
      paused=true;
      if(writing)recheck=true;
      else cancel();
      get('Error').hidden=true;
      render(null,'paused');
    }
    function resume(){
      if(!active())return;
      if(document.hidden||!document.hasFocus())return pause();
      if(!paused)return;
      paused=false;render(null);request();
    }
    const events=new AbortController();
    for(const [target,type,fn] of [[window,'blur',pause],[window,'pagehide',pause],[window,'focus',resume],
      [window,'pageshow',resume],[document,'visibilitychange',resume]])target.addEventListener(type,fn,{signal:events.signal});
    DeskUI.dismissOutside(panel,()=>foreground()&&!writing&&!decision&&!editing());
    panel.onclick=e=>{
      e.stopPropagation();
      if(!foreground()||writing)return;
      const b=e.target.closest('button');
      if(!b||b.disabled||b.hidden)return;
      if(decision){
        const {target,channel}=decision;
        if(b.id==='linkClose'){panel.close();return;}
        if(!b.closest('#linkDecision'))return;
        dismissDecision();disabled();
        if(b.id==='linkRevokeYes'&&target==='revoke'&&bound(model)&&model.channel===channel)
          request('revoke',{channel});
        else if(b.id==='linkSwitchYes'&&Object.hasOwn(names,target))selectAssistant(target);
        else get('Close').focus({preventScroll:true});
        return;
      }
      switch(b.id){
        case 'linkPickInk':case 'linkPickYue':{
          const target=b.id==='linkPickInk'?'ink':'yue';
          if(candidate&&target!==alias){
            if(editing())confirmAction(target);
            else selectAssistant(target);
          }
          break;
        }
        case 'linkRefresh':request();break;
        case 'linkClose':panel.close();break;
        case 'linkGuide':case 'linkManual':
          get('DailyPreview').open=false;
          get('DailyConfig').value='';
          get('DailyConfirm').checked=get('Confirm').checked=false;
          disabled();
          window.BayHelp14?.open(b.id==='linkGuide'?'onboarding':'daily');
          break;
        case 'linkHandoff':{
          const opening=get('Letter').hidden;
          copySerial++;
          get('Handoff').setAttribute('aria-expanded',String(opening));
          get('Letter').hidden=!opening;
          get('LetterText').value=opening?handoff:'';
          announce('LetterNote','');
          if(opening)get('Letter').scrollIntoView({block:'nearest'});
          break;
        }
        case 'linkLetterCopy':copyToClipboard('LetterText');break;
        case 'linkAuto':case 'linkDaily':case 'linkGeneral':{
          const next=b.id==='linkAuto'?'auto14':b.id==='linkDaily'?'daily':'general';
          if(model?.state!=='idle'||flow===next)break;
          get('DailyWrite').checked=false;
          choose(next);dailyOptions();
          announce('Note',flow!=='general'?tr('只预览配置，不修改 Codex 设置'):tr('配对前不会开放访问'));
          if(flow!=='general')get('DailyPath').focus();
          break;
        }
        case 'linkDailyBind':{
          if(flow==='general'||model?.state!=='idle'||!workspace(pathValue())||!get('DailyConfirm').checked)break;
          const args={work:pathValue(),memory_write:get('DailyWrite').checked,confirm:true};
          if(flow==='auto14'){
            args.mode=get('AutoMode').value;
            if(!autoScopes()[args.mode])break;
            args.persistent=get('AutoTerm').value==='permanent';
          }
          request(flow,args);
          break;
        }
        case 'linkDailyCopy':copyToClipboard('DailyConfig');break;
        case 'linkStart':{
          const mode=panel.querySelector('[name=linkMode]:checked:enabled')?.value,memory=get('Memory').checked;
          if(model?.state==='idle'&&mode&&(memory||model.sources.length))
            request('start',{mode,memory,memory_write:memory&&get('MemoryWrite').checked,remember:get('Remember').checked});
          break;
        }
        case 'linkCopy':case 'linkCopyArgs':case 'linkCopyCommand':copyToClipboard(b.id.slice('linkCopy'.length));break;
        case 'linkApprove':
          if(model?.state==='pending'&&get('Confirm').checked&&remaining()&&get('Code').textContent===model.code&&get('Access').textContent===access(model))
            request('approve',{channel:model.channel,code:model.code});
          break;
        case 'linkStop':if(model?.channel&&!bound(model))request('stop',{channel:model.channel});break;
        case 'linkRevoke':
          if(bound(model)){
            if(candidate)confirmAction('revoke');
            else request('revoke',{channel:model.channel});
          }
          break;
      }
    };
    panel.onkeydown=e=>{
      e.stopPropagation();
      if((writing&&e.key==='Escape')||(e.repeat&&e.key==='Enter'))e.preventDefault();
    };
    panel.oncancel=e=>{
      if(writing||decision)e.preventDefault();
      if(decision){dismissDecision();disabled();get('Close').focus({preventScroll:true});}
    };
    function reset(){
      cancel();clearTimeout(tick);
      model=null;draft=null;writing='';paused=recheck=wasActive=false;clean();
      trigger.setAttribute('aria-expanded','false');
      disabled();
    }
    panel.onclose=()=>{if(!panel.open)reset();};
    return previous=function unmount(){
      if(previous===unmount)previous=null;
      events.abort();reset();
      if(panel.open)panel.close();
      panel.remove();trigger.remove();
    };
  }
  window.LinkDesk={mount};
})();
