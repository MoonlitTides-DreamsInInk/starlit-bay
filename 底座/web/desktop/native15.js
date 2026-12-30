(() => {
  'use strict';
  const title={ink:'助手甲',xi:'助手丙'};
  const status={done:'已完成',hold:'待复核',deferred:'已暂缓',cancelled:'已停止'};
  const stages={hello:'发起问候',choose:'回应问候',settle:'确认约定',propose:'提出分工',consider:'评估工作量',decide:'商量分工',accept:'接单',submit:'提交',review:'复核',check:'独立验算'};
  function mount({api,icon,after}){
    const button=document.createElement('button');
    button.id='nativeOpen';
    button.type='button';
    button.setAttribute('aria-haspopup','dialog');
    button.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="5" cy="13" r="3"/><circle cx="19" cy="13" r="3"/><path d="M8 13h8M4 7c3-6 13-6 16 0M4 19q8 6 16 0"/></svg>双端协作'+icon('right');
    after.after(button);
    const el=document.createElement('dialog');
    el.id='nativePanel';el.setAttribute('aria-labelledby','nativeTitle');
    el.innerHTML='<header><div><h2 id="nativeTitle">双端协作</h2><p>助手甲 · Codex　与　助手丙 · DSH</p></div><button data-do="close" aria-label="关闭双端协作">×</button></header>'+
      '<div class="n-body"><div class="n-state"><strong id="nSource"></strong><span id="nCount"></span><button data-do="pause" class="quiet">暂停</button></div>'+
      '<p role="status" id="nNote"></p><div class="n-tools"><button class="border" data-start="daily">日常问候</button><button class="primary" data-start="ink">＋ 助手甲发起项目</button><button class="border" data-start="xi">＋ 助手丙发起项目</button></div>'+
      '<div class="n-split"><nav aria-label="最近会话" id="nThreads"></nav><section><div class="n-row"><h3 id="nSubject"></h3><button data-do="jump" hidden></button></div><p id="nSub"></p><ol id="nChat" aria-label="已同步的合成消息" tabindex="0"></ol></section></div></div>'+
      '<footer><span id="nFooter"></span><button class="quiet" hidden data-do="cancel">停止本轮</button><button class="primary" data-start="more" hidden>继续这个项目</button></footer>'+
      '<div hidden class="n-confirm"><p>停止本轮自动处理？已保存的消息和任务都会保留，未完成的任务可在协作页查看。</p><button class="border" data-do="back">返回</button><button class="primary" data-do="confirm">确认停止</button></div>';
    document.body.append(el);
    const q=s=>el.querySelector(s),btn=k=>q('[data-do="'+k+'"]');
    const starts=Array.from(el.querySelectorAll('[data-start]'));
    const list=q('#nThreads'),chat=q('#nChat'),ask=q('.n-confirm');
    const node=(tag,t)=>{const n=document.createElement(tag);n.textContent=t;return n;};
    let data,chosen,busy=false,polling=false,timer,generation=0,selected='',painted='',stopping='',unclear=null;
    function render(s){
      data=s;
      const live=s.transport==='desktop16'?s.relay:null;
      const demo=s.transport==='preview',running=s.current;
      const rows=[s.current,...s.history].filter(Boolean);
      const group=r=>r.room||r.id;
      const rooms=[...new Set(rows.map(group))];
      if(!rooms.includes(selected))selected=rooms[0]||'';
      const rounds=rows.filter(r=>group(r)===selected);
      chosen=rounds[0];
      q('#nSource').textContent=live?'Codex '+(live.ink?'在线':'等待打开')+' · DSH '+(live.xi?'在线':'等待连接'):demo?'本机演练 · 规则应答':'隔离验证 · 本机固定回包';
      q('#nCount').textContent='已同步 '+s.count+' 条';
      const note=q('#nNote');
      note.dataset.error=String(!!s.error);
      note.textContent=s.error||(live?.revoked?'本次联调已关闭。':'')||(s.paused?'已暂停。继续后保留原有进度。':
          running?(s.phase||stages[running.step]||'正在准备会话')+' · '+running.title:
          live?'合成联调 · 本机规则自动应答。可在 Codex 专属会话和 DSH 输入框下方查看，点暂停可停止续送。':
          demo?'只使用合成资料，不会向日常 Codex 或 DSH 发送消息。':'两端使用独立临时会话，正常退出后清理。全程不调用外部模型。');
      btn('pause').textContent=s.paused||s.error?'继续':'暂停';
      btn('pause').disabled=busy||!ask.hidden;
      btn('cancel').hidden=!running;btn('cancel').disabled=busy||!ask.hidden;
      btn('confirm').disabled=busy;
      if(!running||running.id!==stopping)ask.hidden=true;
      q('[data-start=more]').hidden=!chosen?.canContinue;
      starts.forEach(b=>b.disabled=busy||!!running||!!s.error||s.paused||!ask.hidden||!!live?.revoked||(!!live&&!live.remaining&&['ink','xi'].includes(b.dataset.start)));
      if(unclear&&!busy&&!running){
        starts.forEach(b=>b.disabled=b.dataset.start!==unclear.kind);
        note.textContent='上次发起未确认，请点原按钮按原号核对。';
      }
      btn('jump').hidden=!chosen||!(chosen.daily?chosen.last:chosen.room)||!window.InboxDesk;
      btn('jump').textContent=chosen?.daily?'打开交流 ↗':'查看项目 ↗';
      q('#nFooter').textContent=chosen?(chosen.daily?'固定日常会话':'同一项目沿用原会话')+'　·　'+rounds.length+' 轮': '按需发起，不会每天自动创建任务';
      const stamp=JSON.stringify([selected,rows]);
      if(stamp===painted)return;
      painted=stamp;
      list.replaceChildren();
      for(const key of rooms){
        const r=rows.find(v=>group(v)===key);
        const b=document.createElement('button');
        b.setAttribute('aria-pressed',String(key===selected));
        b.append(node('b',r.title),node('small',(r.daily?'日常':title[r.lead]+'发起')+' · '+(status[r.step]||'进行中')));
        b.onclick=()=>{selected=key;render(data);};
        list.append(b);
      }
      if(!rooms.length)list.append(node('small','还没有会话'));
      q('#nSubject').textContent=chosen?.title||'从一条问候开始';
      q('#nSub').textContent=chosen?(chosen.outcome||stages[chosen.step]||'等待确认')+(chosen.counter?' · 已调整分工':''):'可以试试日常交流，也可以直接发起一个巡灯项目。';
      if(live&&chosen?.room)q('#nSub').textContent=(chosen.daily?'幻星湾 · 日常联调':'幻星湾 · 项目 '+chosen.room.slice(0,5).toUpperCase())+'　'+q('#nSub').textContent;
      const distance=chat.scrollHeight-chat.scrollTop-chat.clientHeight;
      const follow=chat.dataset.room!==selected||distance<40;
      const scroll=chat.scrollTop;
      chat.dataset.room=selected;
      chat.replaceChildren();
      if(!chosen)chat.append(node('li','下一轮继续聊同一件事时，选中原项目，再点「继续这个项目」。'));
      for(const [i,r] of rounds.reverse().entries()){
        if(rounds.length>1){const marker=node('li','第 '+(i+1)+' 轮');marker.className='n-round';chat.append(marker);}
        for(const e of r.events){
          const line=document.createElement('li');
          line.dataset.actor=e.actor;
          const chip=node('small',e.native&&e.verified?(live?'两端已收':'原生已核对'):e.source);
          line.append(node('b',title[e.actor]),node('span',e.say),chip);chat.append(line);
        }
      }
      if(chosen&&!chosen.events.length)chat.append(node('li','等待第一条回复…'));
      chat.scrollTop=follow?chat.scrollHeight:scroll;
    }
    async function sync(action='status',args={}){
      const change=action!=='status';
      if(busy||(!change&&polling))return;
      if(change){busy=true;generation++;if(data)render(data);}
      else polling=true;
      const seq=generation;
      try{
        const state=await api('harness15',{action,...args});
        if(seq!==generation||!el.open)return;
        if(action==='start'){selected='';unclear=null;}
        if(change)busy=false;
        render(state);
      }catch(ex){
        if(seq!==generation||!el.open)return;
        if(action==='start'&&!ex.status)unclear=args;
        if(change)busy=false;
        if(data)render(data);
        q('#nNote').textContent=ex.message||'暂时无法核对服务';
      }finally{if(change)busy=false;else polling=false;}
    }
    button.onclick=()=>{
      if(el.open)return;
      generation++;selected=painted='';ask.hidden=true;
      starts.forEach(b=>b.disabled=true);
      btn('pause').disabled=true;
      el.showModal();sync();
      timer=setInterval(()=>{if(!busy&&ask.hidden)sync();},750);
    };
    for(const b of starts)b.onclick=()=>{
      const kind=b.dataset.start;
      sync('start',unclear||{kind,key:crypto.randomUUID().replaceAll('-',''),room:kind==='more'?chosen.room:''});
    };
    btn('jump').onclick=()=>{
      if(!chosen||busy||!ask.hidden)return;
      InboxDesk.go('ink',chosen.daily?'exchange':'collaboration',{id:chosen.daily?chosen.last:chosen.room});
    };
    btn('pause').onclick=()=>sync(data.paused||data.error?'resume':'pause');
    btn('cancel').onclick=()=>{stopping=data.current.id;ask.hidden=false;render(data);btn('back').focus();};
    btn('back').onclick=()=>{ask.hidden=true;render(data);};
    btn('confirm').onclick=()=>{ask.hidden=true;sync('cancel',{id:stopping});};
    btn('close').onclick=()=>{if(!busy)el.close();};
    DeskUI.dismissOutside(el,()=>!busy);
    el.oncancel=e=>{if(busy)e.preventDefault();};
    el.onclose=()=>{generation++;clearInterval(timer);};
    return ()=>{generation++;clearInterval(timer);el.remove();button.remove();};
  }
  window.BayNative15={mount};
})();
