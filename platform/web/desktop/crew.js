(() => {
  'use strict';
  const tr=(source,params)=>window.BayI18n.t('aux',source,params);
  // Escape translated UI labels before inserting them into static markup.
  const escapeLabel=text=>text.replaceAll('&','&amp;').replaceAll('<','&lt;')
    .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
  const ht=source=>escapeLabel(tr(source));
  const ports = ['A01','B02','B03'];
  const names = {ink:'助手甲', yue:'助手乙', host:tr('工作台')};
  const states = {idle:tr('待开始'), running:tr('演练中'), pausing:tr('暂停中'), paused:tr('已暂停'), failed:tr('已中断'), done:tr('已完成')};
  const work = {start:tr('正在启动演练…'), pause:tr('正在请求暂停…'), resume:tr('正在继续演练…'),
    check:tr('正在独立验证两位成员…'), disconnect:tr('正在断开临时连接…')};
  const team = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true">
    <circle cx="9" cy="8" r="3.5"/><path d="M2.5 20v-1a6.5 5.5 0 0 1 13 0v1M16 5a3.4 3.4 0 0 1 0 6.5M18 14a5 5 0 0 1 3.5 5v1"/></svg>`;
  const refresh = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M20 5v5h-5M4 19v-5h5M20 10A8.2 8.2 0 0 0 5 7M4 14a8.2 8.2 0 0 0 15 3"/></svg>`;
  let unmount;

  function valid(data) {
    if (typeof data?.available!=='boolean' || !Array.isArray(data.actors) || data.actors.length!==2) return false;
    if (!['ink','yue'].every(alias=>data.actors.some(a=>a?.alias===alias &&
      ['checked','connected','memory'].every(k=>typeof a[k]==='boolean')))) return false;
    const r=data.run;
    return r===null || Boolean(r && /^[a-f0-9]{32}$/.test(r.id) && Object.hasOwn(states,r.state) && r.state!=='idle' &&
      Array.isArray(r.numbers) && r.numbers.length===3 && r.numbers.every(n=>Number.isInteger(n)&&n>=1&&n<=999) &&
      typeof r.label==='string' && (r.state!=='done'||typeof r.result==='string') &&
      Array.isArray(r.events) && r.events.every(e=>e && Object.hasOwn(names,e.alias) && typeof e.label==='string'));
  }

  function mount({api,icon}) {
    unmount?.();
    const links=document.querySelector('#deskLinks');
    if (!links) return ()=>{};
    const trigger=document.createElement('button');
    trigger.id='crewOpen';
    trigger.type='button';
    trigger.setAttribute('aria-haspopup','dialog');
    trigger.setAttribute('aria-controls','crewDialog');
    trigger.setAttribute('aria-expanded','false');
    trigger.innerHTML=team+ht('助手协作')+icon('right');
    links.after(trigger);

    // Only static markup and desk icons are used here. Response text goes to text nodes.
    const panel=document.createElement('dialog');
    panel.id='crewDialog';
    panel.setAttribute('aria-labelledby','crewTitle');
    panel.setAttribute('aria-describedby','crewScope');
    panel.innerHTML=`
      <div class="crew-top">
        <div class="crew-line">
          <h2 id="crewTitle">${ht('助手协作')}</h2>
          <small id="crewScope">${ht('本机规则演练 · 未接入模型')}</small>
          <button type="button" class="quiet" id="crewRefresh">${refresh}<span>${ht('刷新')}</span></button>
          <button type="button" class="bare" id="crewClose" aria-label="${ht('关闭助手协作')}" autofocus>${icon('close')}</button>
        </div>
        <p id="crewError" role="alert" hidden></p>
      </div>
      <div class="crew-body">
        <div class="crew-grid">
          <form id="crewForm" novalidate autocomplete="off" aria-labelledby="crewTask">
            <h3 id="crewTask">${ht('海湾泊位报价')}</h3>
            <p>${ht('算出合计与最高价，并列时取第一项。')}</p>
            <div class="crew-values">
              ${ports.map((port,i)=>`<label>${port}<input id="crew${port}" name="${port}" type="text" inputmode="numeric"
                pattern="[1-9][0-9]{0,2}" value="${[17,25,58][i]}" aria-describedby="crewRange" required disabled></label>`).join('')}
            </div>
            <small id="crewRange">${ht('每项填 1–999 的整数')}</small>
            <button id="crewStart" class="primary" type="submit" disabled><span>${ht('开始演练')}</span>${icon('arrow')}</button>
            <button id="crewPause" class="border" type="button" hidden>${icon('pause')}<span>${ht('暂停演练')}</span></button>
            <button id="crewResume" class="primary" type="button" hidden>${ht('继续演练')}${icon('arrow')}</button>
            <p id="crewHint"></p>
          </form>
          <section class="crew-progress" aria-labelledby="crewLog">
            <div class="crew-line">
              <h3 id="crewLog">${ht('协作进度')}</h3><small id="crewCount"></small>
            </div>
            <div id="crewNow" role="status" aria-atomic="true"><b id="crewState"></b><span id="crewPhase"></span></div>
            <small id="crewQuotes" hidden></small>
            <p id="crewResult" role="status" hidden></p>
            <ol id="crewPlan" aria-label="${ht('预定流程')}" hidden>
              <li><b>${ht('讨论规则')}</b>${ht('两人确认报价和取值顺序。')}</li>
              <li><b>${ht('互相派单')}</b>${ht('助手甲算合计，助手乙找最高价和泊位。')}</li>
              <li><b>${ht('交叉复验')}</b>${ht('各自提交结果，有误就退回重算。')}</li>
              <li><b>${ht('确认结论')}</b>${ht('助手甲汇总，助手乙确认，两人各记一份笔记。')}</li>
            </ol>
            <ol id="crewEvents" aria-label="${ht('演练记录')}" tabindex="0" hidden></ol>
          </section>
          <section class="crew-people" aria-labelledby="crewMembers">
            <div class="crew-line">
              <h3 id="crewMembers">${ht('合成成员')}</h3>
              <button type="button" class="quiet" id="crewCheck" aria-describedby="crewIdentity">${ht('验证续接')}</button>
              <button type="button" class="quiet" id="crewDisconnect" title="${ht('断开两位成员并暂停演练，保留已完成的步骤')}">${ht('断开')}</button>
            </div>
            <ul id="crewActors">${['ink','yue'].map(alias=>`<li data-alias="${alias}">
              <i aria-hidden="true">${alias==='ink'?icon('edit'):`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M20.7 15A9 9 0 0 1 9 3.3 9 9 0 1 0 20.7 15Z"/></svg>`}</i>
              <b>${names[alias]}</b><span></span><small></small></li>`).join('')}</ul>
            <small id="crewIdentity" role="status"></small>
          </section>
        </div>
        <div class="crew-foot">
          <button type="button" class="quiet" id="crewExchange">${icon('chat')}${ht('查看交流')}</button>
          <button type="button" class="quiet" id="crewCollaboration">${icon('link')}${ht('查看协作')}</button>
          <button type="button" class="quiet" id="crewDesk">${ht('回书桌')}${icon('arrow')}</button>
        </div>
      </div>`;
    document.body.append(panel);

    const get=id=>panel.querySelector('#crew'+id);
    const fields=ports.map(get), events=get('Events'), form=get('Form');
    let model=null, writing='', unknown=false, lastRun='', attempt=null;
    let sequence=0, poll, reader;
    const active=()=>['running','pausing'].includes(model?.run?.state);
    function announce(id,text) {
      const node=get(id);
      if (node.textContent!==text) node.textContent=text;
    }
    function error(message='') {
      announce('Error',message);
      get('Error').hidden=!message;
    }
    function controls() {
      const state=model?.run?.state || 'idle';
      const blocked=!model || unknown || !!writing, ready=!blocked && model.available;
      const canStart=state==='idle'||state==='done';
      panel.setAttribute('aria-busy',String(!!reader || !!writing));
      form.toggleAttribute('data-writing',!!writing);
      fields.forEach(f=>{ f.disabled=blocked||!canStart; });
      get('Start').hidden=!canStart;
      get('Start').disabled=!canStart||!ready;
      get('Start').querySelector('span').textContent=state==='done'?tr('再演练一次'):tr('开始演练');
      get('Pause').hidden=!active();
      get('Pause').disabled=blocked||state!=='running';
      get('Pause').querySelector('span').textContent=state==='pausing'?tr('正在暂停…'):tr('暂停演练');
      get('Resume').hidden=canStart||active();
      get('Resume').disabled=!ready||canStart||active();
      get('Check').disabled=!ready||active();
      get('Disconnect').disabled=!!writing || !(active() || model?.actors.some(a=>a.connected));
      get('Close').disabled=get('Desk').disabled=!!writing;
      get('Refresh').disabled=!!writing || !!reader;
      get('Refresh').querySelector('span').textContent=unknown?tr('重新核对'):tr('刷新');
      for (const id of ['Exchange','Collaboration']) {
        get(id).disabled=!!writing || !!links.querySelector('[data-launch='+id.toLowerCase()+']')?.disabled;
      }
    }
    function updateLog(run,follow) {
      const list=run?.events || [];
      get('Plan').hidden=!model||!!run;
      get('Count').textContent=!model?'':run?tr('{count} 条记录',{count:list.length}):tr('预定流程');
      const reset=(run?.id||'')!==lastRun;
      if (reset || list.length<events.children.length) events.replaceChildren();
      events.hidden=!list.length;
      list.forEach(({alias,label},i)=>{
        let li=events.children[i];
        if (!li) {
          li=document.createElement('li');
          li.append(document.createElement('b'),document.createElement('span'));
          events.append(li);
        }
        if (li.dataset.alias!==alias) {
          li.dataset.alias=alias;
          li.firstChild.textContent=names[alias];
        }
        if (li.lastChild.textContent!==label) li.lastChild.textContent=label;
      });
      if (reset||follow) events.scrollTop=events.scrollHeight;
    }
    function render() {
      const r=model?.run, state=r?.state||'idle';
      // Measure before the summary changes the height of the log.
      const follow=events.scrollHeight-events.scrollTop-events.clientHeight<18;
      panel.dataset.state=model?state:'loading';
      announce('State',model?states[state]:tr('核对中'));
      announce('Phase',r?r.label:model?tr('点一次开始，后续步骤自动进行。'):tr('正在读取演练状态…'));
      get('Log').textContent=state==='done'?tr('最近一次演练'):tr('协作进度');
      get('Quotes').hidden=get('Result').hidden=state!=='done';
      get('Quotes').textContent=state==='done'?ports.map((p,i)=>p+'  '+r.numbers[i]).join('  ·  '):'';
      announce('Result',state==='done'?r.result:'');
      const hint=get('Hint');
      if (active()) hint.textContent=tr('收起面板后演练继续。退出工作台会暂停，当前一步仍可能完成。');
      else if (state==='paused') hint.textContent=tr('进度已保留，可从上次停下的地方继续。');
      else if (state==='failed') hint.textContent=model.available?tr('请核对现有任务和笔记，再继续演练。'):tr('请保留原体验目录，核对模块状态。');
      else hint.textContent=tr('开始时临时连接两位成员，结束后自动断开。');
      for (const row of get('Actors').children) {
        const a=model?.actors.find(x=>x.alias===row.dataset.alias);
        row.dataset.connected=String(!!a?.connected);
        row.querySelector('span').textContent=!a?tr('核对中'):a.connected?tr('已连接'):tr('未连接');
        row.querySelector('small').textContent=!a?'…':(a.checked?tr('身份已验证'):tr('身份待验证'))+' · '+(a.memory?tr('本人笔记已读回'):tr('本人笔记待核实'));
      }
      get('Check').textContent=state==='done'?tr('验证续接'):tr('验证身份');
      announce('Identity',state==='done'?tr('验证续接会用新进程分别读回本人的笔记。'):tr('用两个独立进程分别验证身份，随后断开。'));
      updateLog(r,follow);
      // A refresh of the same run must leave the next draft and its selection intact.
      if (r && r.id!==lastRun) {
        fields.forEach((f,i)=>{ f.value=r.numbers[i]; f.removeAttribute('aria-invalid'); });
        form.removeAttribute('data-dirty');
        attempt=null;
      }
      if (model) lastRun=r?.id||'';
    }

    function stopReading() {
      sequence++;
      clearTimeout(poll);
      reader?.abort();
      reader=null;
    }
    async function request(action,args={}) {
      const read=action==='status';
      if (!panel.open || writing || (read && reader)) return;
      stopReading();
      const ticket=sequence, focused=document.activeElement;
      if (read) reader=new AbortController();
      else {
        writing=action;
        error();
        get('Phase').textContent=work[action];
        if (action==='check') get('Identity').textContent=work.check;
      }
      controls();
      try {
        const data=await api('crew',{action,...args},read?{signal:reader.signal}:undefined);
        if (ticket!==sequence || !panel.open) return;
        if (!valid(data)) throw Error();
        model=data;
        unknown=false;
        render();
        if (action==='check') {
          const completed=data.run?.state==='done';
          const verified=data.actors.every(a=>a.checked && (!completed||a.memory));
          announce('Identity',!verified?tr('验证尚未完成，请稍后重试。'):
            completed?tr('两个新进程已分别读回本人的笔记。'):tr('两个独立进程已分别验证身份。'));
        }
        error(data.available?'':tr('演练暂不可用，请在模块面板核对交流与协作。'));
      } catch {
        if (ticket!==sequence || !panel.open) return;
        unknown=true;
        panel.dataset.state='unknown';
        get('State').textContent=tr('待核对');
        get('Phase').textContent=tr('暂时无法确认最新进度。');
        if (action==='check') get('Identity').textContent=tr('验证结果待核对。');
        error(read?tr('未能读取状态，请重新核对。'):tr('操作结果未确认，请先重新核对进度。'));
      } finally {
        if (ticket===sequence && panel.open) {
          reader=null;
          writing='';
          controls();
          if (panel.contains(focused) && [document.body,panel].includes(document.activeElement)) {
            const next=[focused,get('Pause'),get('Resume'),get('Close')].find(b=>!b.disabled&&b.offsetWidth);
            next?.focus({preventScroll:true});
          }
          if (!unknown && active()) poll=setTimeout(()=>request('status'),1000);
        }
      }
    }

    form.oninput=e=>{
      if (!fields.includes(e.target)) return;
      form.toggleAttribute('data-dirty',fields.some((f,i)=>f.value!==String(model?.run?.numbers[i]??f.defaultValue)));
      e.target.removeAttribute('aria-invalid');
      if (model?.available&&!unknown) error();
    };
    form.onsubmit=e=>{
      e.preventDefault();
      e.stopPropagation();
      if (get('Start').disabled||get('Start').hidden) return;
      const invalid=fields.find(f=>!/^[1-9][0-9]{0,2}$/.test(f.value));
      if (invalid) {
        invalid.setAttribute('aria-invalid','true');
        error(tr('请为 {port} 填写 1–999 的整数。',{port:invalid.name}));
        invalid.focus();
        return;
      }
      const numbers=fields.map(f=>Number(f.value));
      // Keep the same key if the response was lost and no new run has been observed.
      if (!attempt || String(numbers)!==String(attempt.numbers)) {
        const key=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
        attempt={numbers,key};
      }
      request('start',attempt);
    };
    trigger.onclick=e=>{
      e.stopPropagation();
      if (panel.open) return;
      stopReading();
      trigger.focus({preventScroll:true});
      trigger.setAttribute('aria-expanded','true');
      model=null;
      unknown=false;
      error();
      render();
      panel.showModal();
      panel.querySelector('.crew-body').scrollTop=0;
      request('status');
    };
    DeskUI.dismissOutside(panel,()=>!writing&&!form.hasAttribute('data-dirty'));
    panel.onclick=e=>{
      e.stopPropagation();
      if (!panel.open || writing) return;
      const b=e.target.closest('button');
      if (!b || b.disabled) return;
      switch (b.id) {
        case 'crewClose': panel.close(); break;
        case 'crewDesk':
          panel.close();
          if (document.body.classList.contains('menu')) {
            document.body.classList.remove('menu');
            document.querySelector('header [data-act=menu]')?.focus();
          }
          break;
        case 'crewRefresh': request('status'); break;
        case 'crewPause': request('pause'); break;
        case 'crewResume': request('resume'); break;
        case 'crewCheck': request('check'); break;
        case 'crewDisconnect': request('disconnect'); break;
        case 'crewExchange': location.replace('/exchange'); break;
        case 'crewCollaboration': location.replace('/collaboration'); break;
      }
    };
    panel.onkeydown=e=>{
      if (e.key==='Escape') e.stopPropagation();
      if (e.key==='Enter'&&e.repeat) e.preventDefault();
    };
    panel.oncancel=e=>{if (writing) e.preventDefault();};
    panel.onclose=()=>{
      if (panel.open) return;
      stopReading();
      model=null;
      trigger.setAttribute('aria-expanded','false');
    };
    const clear=()=>{
      if (unmount===clear) unmount=null;
      stopReading();
      model=attempt=null;
      if (panel.open) panel.close();
      panel.remove();
      trigger.remove();
    };
    unmount=clear;
    return clear;
  }
  window.CrewDesk={mount};
})();
