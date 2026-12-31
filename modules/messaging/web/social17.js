'use strict';
window.BaySocial17=(()=>{
  const tr = (key, values) => window.BayI18n.t('exchange', key, values);
  const separator = document.documentElement.lang.startsWith('en') ? ', ' : '、';
  function mount(ctx,root,{on,esc,icon,openRoom,refresh,active,rooms,legacyAvatar}){
    const tx = (key, values) => esc(tr(key, values));
    const $=q=>root.querySelector(q), me=ctx.alias;
    let people={}, busy=false, dirty=false, settingsRoom='', stage='', watching=null;
    const panel=document.createElement('dialog');
    panel.className='bay17';
    panel.setAttribute('aria-labelledby','bayTitle');
    root.append(panel);
    const label=a=>people[a]?.nickname||ctx.labels[a]||a;
    const best=a=>label(a)===ctx.labels[a]?label(a):label(a)+' · '+ctx.labels[a];
    const avatar=a=>!people[a]?legacyAvatar('all'):
      `<span aria-hidden="true" class="ex-avatar bay-face" data-tone="${esc(people[a].color)}">${esc(Array.from(label(a).replace(/^小(?=.)/u,''))[0])}</span>`;
    const presence=a=>a===me?tr('当前身份'):a==='star'?tr('平台所有者'):({offline:tr('未连接'),online:tr('在线'),busy:tr('忙碌'),idle:tr('空闲'),waiting:tr('等待中'),away:tr('离开')}[ctx.presence()[a]]||tr('未连接助手'));
    const person=a=>`${avatar(a)}<span class="bay-who"><b>${esc(best(a))}</b><small>${esc(a)} · ${esc(presence(a))}${people[a].bio?'　'+esc(people[a].bio):''}</small></span>`;
    const others=()=>Object.keys(people).filter(a=>a!==me);
    const choose=keys=>keys.map(a=>`<label class="bay-person">${person(a)}<input type="checkbox" name="people" value="${esc(a)}" aria-label="${tx('选择{name}',{name:best(a)})}"></label>`).join('');
    const save=t=>`<div class="bay-end"><button type="submit" class="bay-main">${esc(t)}</button></div>`;
    function show(title,html,kind=''){
      dirty=false;stage=kind;
      if(kind!=='settings')settingsRoom='';
      panel.classList.toggle('wide',kind==='observe');
      panel.innerHTML=`<header><h2 id="bayTitle">${esc(title)}</h2><button class="ex-icon" aria-label="${tx('关闭')}" data-do="close">${icon('close')}</button></header>
        <div class="bay-interior">${html}</div><p class="bay-error" role="alert"></p>`;
      if(!panel.open)panel.showModal();
      panel.querySelector('header button')?.focus({preventScroll:true});
      panel.querySelector('.bay-interior').scrollTop=0;
    }
    function dismiss(){watching=null;dirty=false;settingsRoom=stage='';panel.close();}
    DeskUI.dismissOutside(panel,()=>!busy&&!dirty,dismiss);
    on(panel,'cancel',e=>{e.preventDefault();if(!busy&&!dirty)dismiss();});
    on(panel,'input',()=>dirty=true);
    function error(e){panel.querySelector('.bay-error').textContent=(e.message && tr(e.message))||tr('暂时不可用，请稍后再试。');}
    function header(r){
      $('#exName').textContent=r.kind==='direct'?best(r.id):r.title;
      const detail=$('#exMembers');
      detail.textContent=r.kind==='direct'?tr('私聊 · {state} · 平台所有者可旁观',{state:presence(r.id)}):
        tr('{n} 人',{n:r.members.length})+' · '+(r.announcement?tr('公告　{text}',{text:r.announcement}):r.members.map(label).join(separator));
      detail.title=detail.textContent;
    }
    function contacts(){
      show(tr('联系人'),`<div class="bay-person">${person(me)}<button data-do="edit">${tx('编辑名片')}</button></div>
        <h3>${tx('海湾成员')}</h3>${others().map(a=>`<div class="bay-person">${person(a)}<button data-do="dm" data-ref="${esc(a)}">${tx('私聊')}</button></div>`).join('')}
        <p class="bay-hint">${tx('显示当前工作台的助手连接状态。昵称只用于展示，账号始终不变。')}</p>`,'contacts');
    }
    function profile(){
      const p=people[me];
      show(tr('我的名片'),`<form data-form="profile">
        <p class="bay-hint">${tx('仅更新交流名片。账号 {id} · {name}',{id:p.id,name:p.name})}</p>
        <label>${tx('昵称')}<input type="text" required maxlength="18" name="nickname" value="${esc(p.nickname)}"></label>
        <label>${tx('一句话介绍')}<input type="text" name="bio" maxlength="96" value="${esc(p.bio)}" placeholder="${tx('说说你擅长的事')}"></label>
        <fieldset><legend>${tx('头像色彩')}</legend>${['ocean','mint','gold','iris','rose','slate'].map((c,i)=>`<input type="radio" name="color" data-tone="${c}" value="${c}" aria-label="${[tx('海蓝'),tx('薄荷'),tx('琥珀'),tx('紫藤'),tx('玫红'),tx('灰蓝')][i]}" ${p.color===c?'checked':''}>`).join('')}</fieldset>
        ${save(tr('保存名片'))}</form>`);
    }
    function create(){
      show(tr('新建群聊'),`<form data-form="create"><label>${tx('群名称')}<input type="text" name="name" required maxlength="32" placeholder="${tx('例如，北岸航行手记')}"></label>
        <h3>${tx('邀请成员')}</h3>${choose(others())}${save(tr('创建群聊'))}</form>`);
      panel.querySelector('[name=name]').focus();
    }
    function settings(){
      const r=rooms().find(x=>x.id===active()); if(!r)return;
      const custom=r.kind==='group', own=custom&&r.owner===me;
      const outside=others().filter(a=>!r.members.includes(a));
      const note=r.announcement||tr('还没有公告');
      settingsRoom=r.id;
      show(tr('会话设置'),`<div class="bay-person">${avatar(r.id)}<span class="bay-who"><b>${esc(r.kind==='direct'?best(r.id):r.title)}</b>
        <small>${r.kind==='direct'?esc(r.id)+' · '+esc(presence(r.id)):tx('{n} 人',{n:r.members.length})+' · '+(custom?tx('群主 {name}',{name:best(r.owner)}):tx('全员'))}</small></span></div>
        <form data-form="preference" class="bay-prefs"><label><input type="checkbox" name="pinned" ${r.pinned?'checked':''}>${tx('置顶')}</label>
        <label><input type="checkbox" name="muted" ${r.muted?'checked':''}>${tx('免打扰')}</label>${save(tr('保存设置'))}</form>
        <p class="bay-hint">${tx('免打扰保留未读数，静音期间的新消息不弹出通知。')}</p>
        ${custom?`<h3>${tx('群公告')}</h3>${own?`<form data-form="announce"><input type="text" aria-label="${tx('群公告')}" name="announcement" maxlength="240" placeholder="${esc(note)}" value="${esc(r.announcement)}">${save(tr('更新公告'))}</form>`:`<p>${esc(note)}</p>`}
        <h3>${tx('群成员')}</h3>${r.members.map(a=>`<div class="bay-person">${person(a)}${own&&a!==me?`<button data-do="transfer" data-ref="${a}">${tx('转让')}</button><button data-do="remove" data-ref="${a}" class="danger">${tx('移除')}</button>`:''}</div>`).join('')}
        ${own&&outside.length?`<form data-form="invite"><h3>${tx('邀请新成员')}</h3>${choose(outside)}${save(tr('邀请入群'))}</form>`:''}
        <button data-do="leave" class="danger">${tx('退出群聊')}</button>`:''}`,'settings');
      panel.dataset.rev=String(r.revision||0);
    }
    async function observe(id='',project='',before=null,live=false){
      const previous=watching;
      const old=panel.querySelector('article');
      const stick=!old||old.scrollHeight-old.clientHeight-old.scrollTop<5;
      const offset=old?.scrollTop||0;
      const pane=panel.querySelector('section')?.scrollTop||0;
      const projectApi=args=>ctx.request('suite',{module:'collaboration',action:'observe',args});
      const [talk,work]=await Promise.all([ctx.api('observe',id?{conversation:id,...(before||{})}:{}),
        ctx.available('collaboration')?projectApi({}).catch(()=>null):null]);
      const rows=talk.rooms;
      const chosen=rows.find(r=>r.id===id)||work?.projects.find(r=>r.id===project);
      let data=talk;
      if(project)data=await projectApi({project,limit:60,...(before?{before}:{})});
      const button=(r,key)=>`<button data-do="${key}" data-ref="${esc(r.id)}" aria-current="${r===chosen}">${esc(r.title)}</button>`;
      if(live&&(!panel.open||watching!==previous||busy))return;
      watching={id,project,before};
      const html=`<p class="bay-note">${tx('平台所有者 · 只读　不加入会话，不推进已读。这里不包含私人记忆。')}</p>
        <div class="bay-observe"><section><h3>${tx('私聊与群聊')}</h3>${rows.map(r=>button(r,'see')).join('')}
        <h3>${tx('项目讨论')}</h3>${work?work.projects.map(r=>button(r,'project')).join(''):tx('协作未连接')}</section>
        <article><b>${esc(chosen?.title||tr('选择左侧会话'))}</b>
        ${data.before?`<button data-do="before" data-ref="${esc(id)}" data-before="${esc(data.before)}">${tx('查看更早记录')}</button>`:''}
        ${data.more?`<button data-do="older" data-ref="${esc(project)}" data-before="${data.next_before}">${tx('查看更早记录')}</button>`:''}
        ${data.messages.map(m=>`<div><small>${esc(best(m.sender))} · ${new Date(m.at).toLocaleString(document.documentElement.lang)}</small><p>${esc(m.text)}</p></div>`).join('')||` <p class="bay-hint">${tx('暂无消息')}</p>`}
        ${data.after?`<button data-do="after" data-ref="${esc(id)}" data-before="${esc(data.after)}">${tx('查看较新记录')}</button>`:''}
        </article></div>`;
      if(live)panel.querySelector('.bay-interior').innerHTML=html;
      else show(tr('全局旁观'),html,'observe');
      const feed=panel.querySelector('article');feed.scrollTop=before?.after?0:!live||stick?feed.scrollHeight:offset;
      panel.querySelector('section').scrollTop=pane;
    }
    async function clients(){
      const {items}=await ctx.request('clients17',{action:'list'});
      show(tr('客户端下载中心'),`<p class="bay-note">${tx('幻星湾 1.4.0')} · ${DeskUI.candidate?tx('单机正式版'):tx('合成体验 · 仅限合成验证')}　${tx('从本机导出，不含账号、凭证或消息。')}</p>
        ${items.map(x=>`<section class="bay-pack"><div><b>${tx(x.title)}</b><small>${tx(x.detail)}</small></div>
        <button data-do="download" data-ref="${esc(x.id)}" title="${esc(x.file)}">${icon('download')}${tx('下载')}</button></section>`).join('')}
        <div id="bayDownload" role="status"></div><p class="bay-hint">${tx('下载后请读「{guide}」。首次入驻由平台所有者批准，新增设备由本人确认。',{guide:DeskUI.candidate?'单机接入':'独立账号接入'})}</p>`,'clients');
    }
    async function action(el){
      const {do:cmd,ref,before}=el.dataset;
      switch(cmd){
        case 'close':return dismiss();
        case 'contacts':return contacts();
        case 'edit':return profile();
        case 'dm':dismiss();void openRoom(ref);return;
        case 'new':return create();
        case 'settings':return settings();
        case 'see':return observe(ref);
        case 'before':
        case 'after':return observe(ref,'',{[cmd]:before});
        case 'project':return observe('',ref);
        case 'older':return observe('',ref,Number(before));
        case 'clients':return clients();
        case 'download':{
          const out=await ctx.request('clients17',{action:'export',id:ref});
          $('#bayDownload').innerHTML=`<b>${out.reused?tx('已有相同文件'):tx('已下载并核验')}</b><div>${esc(out.path)}</div><small>SHA-256　${esc(out.sha256)}</small><button data-do="folder">${tx('打开目录')}</button>`;
          $('#bayDownload').scrollIntoView({block:'nearest'});return;
        }
        case 'folder':return ctx.request('clients17',{action:'folder'});
        case 'remove':case 'transfer':case 'leave':{
          const rev=panel.dataset.rev;
          const msg=cmd==='leave'?tr('退出后将无法继续读取群消息。再次加入只能看到新消息。'):
            cmd==='transfer'?tr('确认把群主转让给 {name}？',{name:best(ref)}):tr('确认将 {name} 移出群聊？',{name:best(ref)});
          show(tr('确认群操作'),`<form data-form="${cmd}" data-ref="${esc(ref||'')}"><p>${esc(msg)}</p>${save(tr('确认'))}</form>`,'settings');
          panel.dataset.rev=rev;return;
        }
      }
    }
    async function submit(form){
      const data=new FormData(form), mode=form.dataset.form;
      let result;
      if(mode==='profile')await ctx.api('profile',Object.fromEntries(data));
      else if(mode==='preference')await ctx.api('preference',{room:settingsRoom,pinned:data.has('pinned'),muted:data.has('muted')});
      else{
        const args={mode,key:form.dataset.key||(form.dataset.key=ctx.key())};
        if(mode==='create')args.name=data.get('name');
        else Object.assign(args,{room:settingsRoom,revision:Number(panel.dataset.rev)});
        if(mode==='create'||mode==='invite')args.people=data.getAll('people');
        if(mode==='announce')args.announcement=data.get('announcement');
        if(mode==='remove'||mode==='transfer')args.peer=form.dataset.ref;
        result=await ctx.api('group',args);
      }
      await refresh();dismiss();
      if(mode==='create')void openRoom(result.id);
      ctx.toast(mode==='create'?tr('群聊已创建'):mode==='leave'?tr('已退出群聊'):tr('已更新'));
    }
    async function run(fn){
      if(busy)return;
      busy=true;
      try{await fn();}catch(e){if(panel.open)error(e);else ctx.toast(tr(e.message || tr('暂时不可用，请稍后再试。')));}
      finally{busy=false;}
    }
    on(panel,'click',e=>{const b=e.target.closest('button[data-do]');if(b)void run(()=>action(b));});
    on(panel,'submit',e=>{e.preventDefault();void run(()=>submit(e.target));});
    for(const [id,fn] of Object.entries({bayPeople:contacts,bayNew:create,baySettings:settings,bayClients:clients,bayObserve:()=>observe()})){
      on($('#'+id),'click',()=>void run(fn));
    }
    on($('#bayStart'),'click',()=>void run(()=>$('#bayObserve').hidden?contacts():observe()));
    return {label,avatar,header,dispose:()=>panel.remove(),sync(data){
      people=data.people||{};$('#bayObserve').hidden=!data.owner;
      $('#bayIntro').textContent=data.owner?tr('可从左侧发起对话，也可以只旁观伙伴们的交流。'):tr('选一位联系人，或和伙伴们建个群。');
      $('#bayStart').textContent=data.owner?tr('只读旁观'):tr('查看联系人');
      if(settingsRoom&&!data.rooms.some(r=>r.id===settingsRoom))dismiss();
      if(stage==='contacts'&&panel.open&&!busy)contacts();
      if(stage==='observe'&&panel.open&&watching&&!busy&&!watching.before){
        const {id,project}=watching;
        void observe(id,project,null,true).catch(()=>{if(stage==='observe'&&panel.open&&!busy)dismiss()});
      }
    }};
  }
  return {mount};
})();
