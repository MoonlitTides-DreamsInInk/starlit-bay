(() => {
  'use strict';
  const tr=(key,args)=>window.BayI18n.t('shell',key,args);
  const ht=(key,args)=>tr(key,args).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const english=document.documentElement.lang==='en';
  function moduleText(item,value){
    if(!english||!value||item.status!=='enabled')return value;
    if(isBusiness(item))return window.BayI18n.t(item.id,value);
    return item.en&&Object.hasOwn(item.en,value)?item.en[value]:value;
  }
  const {candidate}=DeskUI;
  let teardown = null, leaving = false, onLeave = null, holdView = null;
  const labels = {
    enabled:tr('已启用'), disabled:tr('已停用'), uninstalled:tr('未安装'), unavailable:tr('未安装'),
    failed:tr('运行中断'), stopping:tr('停用中'), starting:tr('启动中'), recovering:tr('恢复中')
  };
  const scopes={work:tr('协作'),talk:tr('交流'),archive:tr('个人档案'),memory:tr('个人档案')};
  const operations={install:tr('安装'),update:tr('更新'),reinstall:tr('重新安装'),restore:tr('恢复并切换'),same:tr('已安装此版本')};
  const actions={disable:tr('停用'),enable:tr('启用'),uninstall:tr('卸载'),rollback:tr('回退')};

  // Both desktop shells use these owner controls. No package text is markup.
  const deskModule=id=>id==='archive-room'||id==='memory';
  const business={'archive-room':tr('档案室'),memory:tr('记忆库'),exchange:tr('交流'),collaboration:tr('协作')};
  const isBusiness=item=>item.tool.kind==='business'&&Object.hasOwn(business,item.id);
  function node(tag,text,cls){
    const el=document.createElement(tag);
    if(text!==undefined)el.textContent=text;
    if(cls)el.className=cls;
    return el;
  }
  function button(action,label,onclick,cls='dm-manage'){
    const b=node('button',label,cls);
    b.type='button';b.dataset.dmAction=action;b.onclick=onclick;
    return b;
  }
  function details(label,cls,open=false){
    const box=node('details',undefined,cls);
    box.append(node('summary',label));box.open=open;
    return box;
  }
  function locate(el){
    el.tabIndex=-1;el.focus({preventScroll:true});
    el.scrollIntoView({block:'start'});
  }
  function isInView(el){
    const rect=el.getBoundingClientRect(),dialog=el.closest('dialog').getBoundingClientRect();
    return rect.top>dialog.top+65&&rect.bottom<dialog.bottom;
  }
  function permission(item){
    const scope=item.scope;
    if(isBusiness(item)&&item.id==='memory')return tr('记忆库沿用个人档案授权。单独启用即可续接记忆，查看原始出处还需启用档案室并具备查阅权限。');
    if(isBusiness(item))return tr('仅在已授权的「{scope}」范围内运行。安装不会新增账号或扩大助手权限。',{scope:scopes[scope]});
    return tr('工具只处理你输入的内容，不读取业务数据，也不新增权限。助手须已获「{scope}」授权，才能查看助手手册。',{scope:scopes[scope]});
  }
  function digest(value){
    const line=node('small','SHA-256 · ','dm-digest');
    line.append(node('code',value));
    return line;
  }
  function previewBook(role,book){
    const box=details(role+tr('手册 · ')+book.title,'dm-book');
    book.steps.forEach((step,i)=>box.append(node('p',(i+1)+'. '+step)));
    for(const note of book.notes)box.append(node('p',tr('提示 · ')+note,'dm-hint'));
    return box;
  }
  async function readPackage(file){
    if(/\.hxwres$/i.test(file.name))throw Error(tr('这里安装 .hxwmod 模块包。资源包管理入口尚未开放。'));
    if(!/\.hxwmod$/i.test(file.name)||!file.size||file.size>1048576)
      throw Error(tr('请选择非空的 .hxwmod 文件。业务模块最大 1 MiB，工具最大 256 KiB。'));
    const bytes=new Uint8Array(await file.arrayBuffer());
    let raw='';
    for(let start=0;start<bytes.length;start+=8192)
      raw+=String.fromCharCode(...bytes.subarray(start,start+8192));
    return btoa(raw);
  }

  function clear() {
    if (teardown) teardown();
    teardown = holdView = null;
  }

  function fallback() {
    if (leaving) return;
    if (window.Transit?.holdFallback(fallback)||holdView?.()) return;
    leaving = true;
    onLeave?.();
    // The same-origin reload keeps this window's grant in sessionStorage.
    // No URL parameter, new window or exchange of credentials is needed.
    // Let WebView replace the page in one paint, without an empty document.
    document.body.inert=true;
    location.reload();
  }

  function mountBase({api,alias,refresh}){
    if(alias!=='star')return;
    const icon=key=>{
      if(key==='close')return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
      const mid={book:'archive-room',spark:'memory',chat:'exchange',link:'collaboration'}[key];
      return document.querySelector('#baseDesk [data-module="'+mid+'"] .symbol svg')?.outerHTML||'';
    };
    mount({api,alias,icon,base:true,refresh});
  }

  function mount({api, icon, alias, names, onFallback, openArchive,base=false,refresh}) {
    clear();
    onLeave = onFallback;
    if(!base&&window.Transit)window.Transit.keepFile=id=>api('memory',{action:'attach',id});
    async function download(e){
      const btn=e.target.closest('#viewer[open] button[data-attachment]');
      if(!btn||btn.disabled)return;
      e.stopPropagation();e.preventDefault();
      const original=btn.textContent;
      btn.disabled=true;
      try{
        const file=await api('memory',{action:'attachment',id:btn.dataset.attachment});
        if(!leaving&&btn.isConnected&&btn.closest('dialog[open]')){
          window.Transit.saveFile({filename:file.name,content:file.content});
          btn.textContent=original;
        }
      }catch(error){
        if(btn.isConnected){btn.title=error.message;btn.textContent=tr('附件暂不可用，重试');}
      }finally{btn.disabled=false;}
    }
    if(!base)document.addEventListener('click',download,true);
    const brand = document.querySelector('#sidebar .brand');
    if(!brand&&!base)return;
    const trigger=base?document.getElementById('desktopModules'):document.createElement('button');
    if(!base){
      trigger.id = 'desktopModules';
      trigger.type = 'button';
      trigger.className = 'bare';
      trigger.title = tr('查看模块');
      trigger.setAttribute('aria-label', tr('查看幻星湾模块'));
      trigger.setAttribute('aria-haspopup', 'dialog');
      trigger.setAttribute('aria-controls', 'desktopModulePanel');
      trigger.setAttribute('aria-expanded', 'false');
      trigger.innerHTML = `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65">
        <rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/>
        <rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>
      </svg>`;
      brand.insertBefore(trigger, brand.querySelector('.mobile'));
    }
    const panel = document.createElement('dialog');
    panel.id = 'desktopModulePanel';
    panel.setAttribute('aria-labelledby', 'desktopModuleTitle');
    panel.innerHTML = `<div class="spread dialoghead">
      <h2 id="desktopModuleTitle">${ht('幻星湾 · 模块管理')}</h2>
      <button class="bare" type="button" id="desktopModuleClose" aria-label="${ht('关闭模块面板')}" autofocus>${icon('close')}</button>
    </div>
    <div class="dm-content" aria-live="polite"></div>
    <p class="dm-foot">${candidate?tr('单机正式版 · 资料保存在本机，聊天采集已关闭。'):tr('本机合成体验，未连接正式库，聊天采集已关闭。')}</p>`;
    document.body.append(panel);
    const content = panel.querySelector('.dm-content');
    const close = panel.querySelector('#desktopModuleClose');
    const symbols = {'archive-room':'book',memory:'spark', exchange:'chat', collaboration:'link'};
    const changes = new BroadcastChannel('desktop-modules-05');
    let request=0,busy=false,deskChanged=false,nextView='';
    // The manager lives on the platform. A module restart must not dismiss it.
    // Flush a batch once, after the manager (or the guide it opened) closes.
    function flushDesk(){
      if(deskChanged && panel.isConnected && !document.querySelector('dialog[open]'))fallback();
    }
    function openFromPanel(mid){
      if(deskChanged){
        nextView=mid==='memory'?'mem':'chat';
        panel.close();
      }else{
        panel.close();openDesk(mid);
      }
    }
    // Do not persist tool text, post it to sibling windows, or reuse it across sign-ins.
    const drafts=new Map();
    window.bayModulesHasDraft=()=>drafts.size>0;
    function guardDraft(e){
      if(!leaving&&drafts.size){e.preventDefault();e.returnValue=true;}
    }
    window.addEventListener('beforeunload',guardDraft);
    let unmountDesk;
    async function badges(){
      if(base)return;
      try{window.DesktopModules.counts?.((await api('suite_badges')).counts);}catch{}
    }
    if(!base){
      unmountDesk=mountDesk();
      onLeave=()=>onFallback?.(nextView);
      window.DesktopModules.pending=()=>deskChanged;
      document.addEventListener('close',flushDesk,true);
      holdView=()=>{
        if(panel.open||document.querySelector('#bayStart130[open],#bayHelp14[open]')){
          deskChanged=true;
          return true;
        }
        const editing=document.querySelector('#editor[open],#memoryDialog[open],#memberMemoryDialog[open],#organize11[open],#profileSheet[open],#bay18[open]');
        if(!busy&&!editing&&!drafts.size)return false;
        offerReload();return true;
      };
    }
    function offerReload(){
      if(base||!brand.isConnected||document.getElementById('dmReloadDesk'))return;
      const reload=button('reload',tr('书桌模块已变更，重新打开'),()=>{
        if(busy)return;
        if(drafts.size){
          // A stopped archive cannot re-open its tools. Leave text available
          // for copying locally, even if the owner switches another window.
          if(document.querySelector('dialog[open]'))return;
          const box=node('section',undefined,'dm-ext dm-review');
          box.append(node('h3',tr('重新打开前请保留工具草稿')),
            node('p',tr('复制需要保留的内容。重新打开将清空本窗口的草稿。')));
          for(const [id,entry] of drafts){
            const label=node('label',id,'field'),field=node('textarea');
            field.readOnly=true;field.rows=4;field.value=[entry.text,entry.result].filter(Boolean).join('\n');
            label.append(field);box.append(label);
          }
          const row=node('div',undefined,'dm-actions');
          row.append(button('cancel',tr('取消'),()=>panel.close(),'quiet'),
            button('reopen',tr('清空并重新打开'),()=>{drafts.clear();panel.close();fallback();},'primary'));
          box.append(row);content.replaceChildren(box);panel.showModal();return;
        }
        fallback();
      });
      reload.id='dmReloadDesk';reload.title=tr('保留当前输入，准备好后重新加载书桌。');
      brand.after(reload);
    }
    function openDesk(mid,target){
      if(base){
        if(window.InboxDesk)window.InboxDesk.go(alias,mid,target);
        else location.replace('/');
        return;
      }
      if(openArchive){
        openArchive({...target,mid});
        return;
      }
      document.querySelector(mid==='memory'?'#views [data-view=mem]':'#views [data-view=chat]')?.click();
    }
    function mountDesk(){
      const jump=document.createElement('nav');
      jump.id='deskLinks';jump.setAttribute('aria-label',tr('交流与协作'));
      brand.after(jump);
      const links=[['exchange',tr('交流'),'chat',tr('条未读')],['collaboration',tr('协作'),'link',tr('项待办')]];
      for(const [id,name,key] of links){
        const b=document.createElement('button');
        b.type='button';b.dataset.launch=id;
        b.innerHTML=icon(key)+'<span>'+name+'</span><b hidden></b>';
        b.onclick=()=>location.replace('/'+id);b.disabled=true;
        jump.append(b);
      }
      window.DesktopModules.counts=(counts={})=>{
        for(const [id,name,key,unit] of links){
          const b=jump.querySelector('[data-launch='+id+']'),badge=b.querySelector('b');
          const count=counts[id];
          b.disabled=!Number.isInteger(count);
          badge.hidden=!count;badge.textContent=count?(count>99?'99+':String(count)):'';
          b.title=b.disabled?tr('前往模块面板启用')+name:count?name+' · '+count+unit:name;
        }
      };
      let activity='';
      window.DesktopModules.activity=state=>{
        const value=JSON.stringify(state);
        if(activity&&activity!==value)badges();
        activity=value;
      };
      badges();window.addEventListener('focus',badges);
      const unmountCrew=!candidate&&alias==='ink'?window.CrewDesk?.mount({api,icon}):null;
      const linkHost=document.createElement('div');
      let unmountLink;
      if(!candidate && window.LinkDesk && ['ink','yue','xi'].includes(alias)){
        linkHost.id='linkHost';
        (document.getElementById('crewOpen')||jump).after(linkHost);
        unmountLink=LinkDesk.mount({api,alias,host:linkHost});
      }
      const unmountResident=!candidate&&alias==='ink'?window.BayNative15?.mount({api,icon,after:linkHost}):null;
      const unmountHelp=window.BayHelp14?.mount(api);
      const unmountAccounts=window.BayAccounts?.mount({api,alias,names,after:jump});
      const unmountInbox=window.InboxDesk?.mount({api,alias,names,after:jump});
      const unmountNotices=window.NoticeDesk?.mount({api,alias,host:document.getElementById('noticeHost'),
        go:(mid,target)=>{
          if(mid==='transit')window.Transit?.open(target?.id);
          // The memo subscription keeps its pre-1.4 wire key.
          else if(deskModule(mid))openDesk('memory',target);
          else if(['exchange','collaboration'].includes(mid)){
            if(window.InboxDesk)InboxDesk.go(alias,mid,target);
            else location.replace('/'+mid);
          }
        }});
      if(sessionStorage.getItem('noticeDestination')===alias){
        sessionStorage.removeItem('noticeDestination');window.Transit?.open();
      }
      return ()=>{
        unmountAccounts?.();unmountResident?.();unmountHelp?.();unmountInbox?.();unmountLink?.();
        linkHost.remove();unmountNotices?.();unmountCrew?.();jump.remove();
        document.getElementById('dmReloadDesk')?.remove();
        delete window.DesktopModules.activity;delete window.DesktopModules.counts;
        window.removeEventListener('focus',badges);
      };
    }
    changes.onmessage=async event=>{
      if(event.data==='hxwmod'){
        window.dispatchEvent(new CustomEvent('bayModulesChanged'));
        const note=panel.querySelector('#dmExtensionUpdate');
        if(note)note.hidden=false;
        return;
      }
      const change=event.data?.kind==='business-version';
      if(change||['changed','exchange','collaboration'].includes(event.data))badges();
      if(!change&&event.data!=='changed')return;
      if(base){refresh();return;}
      if(change&&!deskModule(event.data.id))return;
      if(change&&panel.open){deskChanged=true;return;}
      offerReload();
      try {
        const data=await api('desktop_modules');
        if(panel.isConnected&&!document.querySelector('dialog[open]')&&
           (change||!data.modules.some(item=>deskModule(item.id)&&item.status==='enabled')))fallback();
      }catch{ /* The normal heartbeat still checks the window grant. */ }
    };

    function retry(message) {
      const button=document.createElement('button');
      button.type='button';
      button.className='link';
      button.textContent=tr('重新核对');
      button.onclick=()=>load();
      content.replaceChildren(message,button);
      button.focus();
    }

    function broadcast(id){
      if(!base&&deskModule(id))deskChanged=true;
      changes.postMessage('hxwmod');
      window.dispatchEvent(new CustomEvent('bayModulesChanged',{detail:{id}}));
      if(Object.hasOwn(business,id)){
        changes.postMessage({kind:'business-version',id});badges();refresh?.();
      }
    }

    function feedback(message=''){
      const note=node('p',message,'dm-feedback');
      note.setAttribute('role','status');
      return note;
    }
    async function work(note,message,task,done){
      if(busy||!panel.open||!note.isConnected)return;
      const opener=document.activeElement;
      busy=close.disabled=content.inert=true;
      panel.setAttribute('aria-busy','true');
      note.classList.remove('error');note.textContent=message;
      let value;
      try{
        value=await task();
      }catch(error){
        if(panel.open&&note.isConnected){
          note.classList.add('error');
          note.textContent=error.message||tr('操作未完成，请重新核对。');
          if(error.status===409||!error.status){
            const confirm=panel.querySelector('.dm-review [data-dm-action=confirm]');
            if(confirm)confirm.disabled=true;
            note.append(' ',button('reload',tr('重新核对'),()=>load(),'link'));
          }
          note.scrollIntoView({block:'center'});
        }
        return;
      }finally{
        busy=close.disabled=content.inert=false;
        panel.removeAttribute('aria-busy');
        if(panel.open&&opener?.isConnected)opener.focus({preventScroll:true});
      }
      if(panel.open&&note.isConnected){
        note.textContent='';
        done(value);
      }
    }

    function manual(item,version=item.version){
      const b=button('manual',tr('手册'),()=>{
        panel.close();
        window.bayManualOpen('mod-'+item.id,version);
      });
      b.disabled=typeof window.bayManualOpen!=='function';
      b.setAttribute('aria-label',tr('查看「{name}」{version} 手册',{name:moduleText(item,item.name),version}));
      return b;
    }

    function toolBox(item,active){
      const enabled=item.status==='enabled',tool=item.tool;
      const saved=drafts.get(item.id);
      const box=details(enabled?tr('工具 · ')+moduleText(item,tool.label):tr('本窗口的工具草稿'),'dm-tool',active||!!saved);
      const field=node('label',enabled?moduleText(item,tool.hint):tr('工具已停用或卸载，仍可复制本窗口的草稿。'),'field');
      const input=node('textarea'),runRow=node('div',undefined,'dm-row');
      input.rows=3;input.dataset.dmInput='';input.readOnly=!enabled;
      input.autocomplete='off';input.spellcheck=false;input.value=saved?.text||'';
      const result=node('pre'),note=feedback(),count=node('small');
      result.dataset.dmResult='';result.setAttribute('aria-label',tr('工具结果'));
      result.setAttribute('role','status');
      function output(value,version){
        result.hidden=value===undefined;
        result.textContent=value??'';
        if(version&&version!==item.version)result.prepend(tr('来自 {version} 版的结果',{version})+'\n');
      }
      output(saved?.result,saved?.version);
      const clear=button('clear',tr('清空'),()=>{
        drafts.delete(item.id);
        if(!enabled){box.remove();return;}
        input.value='';edited();input.focus();
      },'quiet');
      const run=button('run',moduleText(item,tool.button),()=>{
        const text=input.value;
        work(note,tr('正在运行…'),()=>api('manual104',{action:'run',id:item.id,text,stamp:item.stamp}),data=>{
          drafts.set(item.id,{text,result:data.result,version:item.version});
          output(data.result,item.version);result.scrollIntoView({block:'nearest'});
        });
      },'primary');
      function measure(){
        const length=Array.from(input.value).length;
        count.textContent=length+' / 4096';
        count.classList.toggle('dm-over',length>4096);
        run.disabled=length>4096||!input.value.trim();
        clear.disabled=!input.value&&result.hidden;
      }
      function edited(){
        if(input.value)drafts.set(item.id,{text:input.value});else drafts.delete(item.id);
        output();note.replaceChildren();note.classList.remove('error');measure();
      }
      input.oninput=edited;measure();
      field.append(input);runRow.append(count,clear);
      if(enabled)runRow.append(run);
      box.append(field,runRow,note,result,node('small',tr('输入和结果仅留在本窗口，离开书桌时会清除。')));
      return box;
    }

    function drawExtensions(core,host,items,target,message,selection){
      host.id='dmExtensions';
      host.setAttribute('aria-label',tr('本机扩展'));
      const top=node('div',undefined,'dm-row'),note=feedback(message);
      const legacyMemory=items.some(item=>item.id==='archive-room'&&item.status==='enabled'&&
        /^(?:0\.|1\.[0-3]\.)/.test(item.version))&&!items.some(item=>item.id==='memory');
      const bridgeNote=()=>node('p',tr('旧版档案室仍提供记忆功能。更新档案室前可先安装记忆库，避免续接中断。已保存的数据会保留。'),'dm-hint');
      const file=node('input');
      file.id='dmPackFile';file.type='file';file.accept='.hxwmod';file.hidden=true;
      file.setAttribute('aria-label',tr('选择本机模块包'));
      let expected='';
      const select=(id='')=>{expected=id;file.click();};
      top.append(node('h3',tr('本机模块')));
      if(typeof window.BayWelcome?.open==='function'){
        const start=button('quick-start',tr('快速开始'),()=>{
          if(busy||drafts.size){note.textContent=tr('请先复制并清空工具输入，再切换模块。');return;}
          panel.close();window.BayWelcome?.open();
        },'quiet');
        start.id='dmQuickStart';top.append(start);
      }
      top.append(file,button('select',tr('选择模块包'),()=>select(),'primary'));
      const update=node('p',tr('另一窗口更改了模块。 '),'dm-hint');
      update.id='dmExtensionUpdate';update.hidden=true;
      update.append(button('reload',tr('重新核对'),()=>load(target),'link'));
      const limits=details(tr('模块包与资源包'),'dm-limits');
      limits.append(node('p',tr('业务模块包上限 1 MiB，轻量工具上限 256 KiB。四个业务模块可按需安装，文件在发布包的 packages 目录。')),
        node('p',tr('本版已为 .hxwres 资源包预留接口，暂未开放资源安装。')));
      host.append(top,node('p',tr('选择本机 .hxwmod 文件，核对后安装或更新。'),'dm-hint'),limits,update,note);
      function inspect(selected,mid){
        if(!selected)return;
        work(note,tr('正在核对模块包…'),async()=>{
          const data=await readPackage(selected);
          const preview=await api('manual104',{action:'inspect',data});
          if(mid&&preview.item.id!==mid)throw Error(tr('请为「{module}」选择对应的模块包。',{module:business[mid]}));
          return {data,preview};
        },({data,preview})=>reviewPackage(selected,data,preview));
      }
      file.onchange=()=>{
        const selected=file.files[0];file.value='';
        inspect(selected,expected);expected='';
      };

      function change(status,id,payload,verb){
        if(deskModule(id)&&drafts.size){
          status.classList.add('error');
          status.textContent=tr('切换档案室或记忆库时会重新加载书桌。请先返回模块管理，复制并清空工具输入。');
          status.scrollIntoView({block:'center'});
          return;
        }
        work(status,tr('正在{verb}…',{verb}),()=>api('manual104',payload),list=>{
          broadcast(id);
          const item=list.items.find(row=>row.id===id);
          const next=tr('已{verb}「{name}」。',{verb,name:moduleText(item,item.name)});
          if(Object.hasOwn(business,id)){
            const hint=deskModule(id)&&item.status==='enabled'?tr('关闭面板后进入书桌。'):'';
            load(id,next+hint,null,list);
          }else render(core,id,list,next);
        });
      }
      function review(box,type,cancelLabel,verb,confirm,id){
        const row=node('div',undefined,'dm-actions'),status=feedback();
        const cancel=button('cancel',cancelLabel,()=>load(id),'quiet');
        cancel.id=type+'Cancel';row.append(cancel);
        if(confirm){
          const yes=button('confirm',tr('确认{verb}',{verb}),()=>confirm(status),'primary');
          yes.id=type+'Confirm';row.append(yes);
        }
        box.append(status,row);
        content.replaceChildren(box);panel.scrollTop=0;
        cancel.focus({preventScroll:true});
      }
      function reviewPackage(selected,data,{item,operation,previous,stamp}){
        const verb=operations[operation],same=operation==='same';
        const box=node('section',undefined,'dm-ext dm-review');
        box.id='dmPackPreview';box.dataset.operation=operation;
        const old=items.find(entry=>entry.id===item.id);
        const versions=previous&&previous!==item.version?previous+' → '+item.version:item.version;
        const tool=item.tool;
        const kind=tool.kind==='sum-lines'?tr('逐行求和'):tr('合计、条数与极值');
        box.append(node('h3',same?verb:tr('核对{verb}信息',{verb})),
          node('small',selected.name+' · '+selected.size+tr(' 字节')),
          node('h3',item.name+' · '+versions),node('small',tr('模块标识 · ')+item.id),
          node('h4',tr('功能说明')),node('p',moduleText(item,item.summary)),node('h4',tr('更新说明')),node('p',item.changes));
        if(old&&operation==='update'&&(old.name!==item.name||old.summary!==item.summary)){
          const prior=details(tr('对照本机版本 · ')+old.name+' '+old.version,'dm-book');
          prior.append(node('p',old.summary));box.append(prior);
        }
        if(isBusiness(item)){
          box.append(node('h4',tr('业务模块')),node('p',item.version==='1.0.0'?tr('旧版演示包。已通过本版底座的完整摘要核验。'):tr('包含独立界面和业务程序。已通过底座的模块来源与完整性核验。')));
          if(legacyMemory&&item.id==='archive-room'&&!same)box.append(bridgeNote());
          if(operation==='restore')box.append(node('p',tr('此版本目前只保留了手册。将从所选文件恢复程序，并切换到该版本。')));
          if(['update','restore'].includes(operation))box.append(node('p',tr('请先保存该模块其他窗口的草稿。已保存的数据会保留。')));
        }else{
          box.append(node('h4',tr('内置工具 · ')+kind),node('p',tool.label+' · '+tool.button),node('p',tool.hint));
        }
        box.append(node('h4',tr('权限与手册')),node('p',permission(item)));
        box.append(previewBook(tr('管理员'),item.admin),previewBook(tr('助手'),item.assistant),digest(item.digest));
        if(!same&&item.status==='disabled')box.append(node('p',tr('更新后仍会保持停用。')));
        if(!same)box.append(node('p',tr('请核对来源和摘要，只安装可信的模块包。'),'dm-hint'));
        review(box,'dmPack',same?tr('返回模块管理'):tr('取消'),verb,same?null:status=>
          change(status,item.id,{action:'install',data,stamp},verb),old?.id);
      }
      function manageItem(item,action,version){
        const verb=actions[action],payload={action,id:item.id,stamp:item.stamp};
        if(action==='enable')return change(note,item.id,payload,verb);
        const box=node('section',undefined,'dm-ext dm-review');
        box.id='dmChangePreview';
        box.append(node('h3',tr('{verb}「{name}」？',{verb,name:moduleText(item,item.name)})),
          node('small',item.id+' · '+item.version+(version?' → '+version.version:'')));
        const businessPackage=isBusiness(item);
        if(action==='rollback'){
          payload.version=version.version;
          box.append(node('p',version.changes),node('p',businessPackage?
            tr('将切换到所选版本的程序和手册，保留业务数据和当前启停状态。'):tr('将切换到所选版本的工具和手册，保留现有启停状态。')));
        }else if(businessPackage){
          box.append(node('p',action==='uninstall'?
            tr('卸载后无法打开此模块。业务数据、手册和阅读记录都会保留。恢复使用时，请重新选择对应的 .hxwmod 文件。'):
            tr('停用后可随时启用。已保存的内容和手册都会保留。')));
        }else{
          box.append(node('p',action==='uninstall'?tr('卸载后工具将不可用，历史版本和手册仍可查阅。重新安装时需要选择模块包。'):tr('停用后工具将不可用，手册和历史版本仍会保留。可随时重新启用。')));
        }
        if(businessPackage){
          if(deskModule(item.id)&&!base)box.append(node('p',tr('可继续管理其他模块，关闭面板后书桌会同步更新。')));
          box.append(node('p',tr('请先保存这个模块在其他窗口中尚未提交的内容。'),'dm-hint'));
        }
        const type=item.id==='archive-room'&&action==='disable'?'desktopDisable':'dmChange';
        review(box,type,tr('取消'),verb,status=>change(status,item.id,payload,verb),item.id);
      }
      function versionHistory(item){
        const gone=item.status==='uninstalled';
        const versions=details(tr('版本与权限'),'dm-versions');
        versions.append(node('small',tr('模块标识 · ')+item.id),node('p',permission(item),'dm-hint'),item.payloadOnly?node('span',tr('已移除程序，仅保留已验签说明')):digest(item.digest));
        for(const entry of item.versions){
          const version=node('div',undefined,'dm-version'),line=node('div',undefined,'dm-row');
          version.dataset.dmVersion=entry.version;
          const current=entry.version===item.version;
          line.append(node('b',entry.version+(current&&!gone?tr(' · 当前'):'')),manual(item,entry.version));
          if(!current&&!gone&&entry.canRollback!==false)
            line.append(button('rollback',tr('回退'),()=>manageItem(item,'rollback',entry)));
          if(!current&&!gone&&entry.canRollback===false)line.append(node('small',tr('仅保留手册')));
          version.append(line,node('p',current?moduleText(item,entry.changes):entry.changes));versions.append(version);
        }
        return versions;
      }
      function openModule(id){
        if(drafts.size){
          note.classList.add('error');note.textContent=tr('请先复制并清空工具输入，再切换模块。');
          note.scrollIntoView({block:'center'});return;
        }
        if(deskModule(id))openFromPanel(id);
        else location.replace('/'+id);
      }
      let focus;
      const cards=node('div',undefined,'dm-business');
      host.append(cards);
      for(const slot of core.modules){
        const id=slot.id,item=items.find(row=>row.id===id&&isBusiness(row));
        const article=node('article'),head=node('div',undefined,'dm-row');
        const installed=item&&item.status!=='uninstalled';
        const state=installed?slot.status:'uninstalled';
        article.dataset.module=id;article.dataset.state=state;
        const symbol=node('span',undefined,'dm-icon');
        symbol.innerHTML=icon(symbols[id]);
        head.append(symbol,node('b',tr(slot.label)),node('small',item?.version||''),
          node('span',installed?labels[state]||tr('待核对'):item?tr('已卸载'):tr('未安装'),'dm-state'));
        if(item)article.dataset.hxwmod=id;
        if(installed){
          const open=button('open',tr('打开'),()=>openModule(id));
          open.hidden=state!=='enabled';head.append(open);
        }
        if(!installed)head.append(button('select',item?tr('重装…'):tr('安装…'),()=>select(id)));
        article.append(head);
        if(id==='memory'&&legacyMemory)article.append(bridgeNote());
        if(item){
          const row=node('div',undefined,'dm-controls');
          row.append(manual(item));
          if(installed){
            const action=item.status==='enabled'?'disable':'enable';
            const toggle=button(action,actions[action],()=>manageItem(item,action));
            if(id==='archive-room'&&action==='disable')toggle.id='desktopArchiveDisable';
            toggle.setAttribute('aria-label',actions[action]+' '+tr(slot.label));
            row.append(toggle,button('update',tr('更新…'),()=>select(id)));
            const retry=button('retry',tr('重试'),()=>{
              work(note,tr('正在恢复模块…'),()=>api('module_control',{id,action:'enable'}),()=>{
                broadcast(id);load(id);
              });
            });
            retry.hidden=state!=='failed';row.append(retry);
            row.append(button('uninstall',tr('卸载'),()=>manageItem(item,'uninstall'),'quiet'));
          }
          article.append(node('p',moduleText(item,item.summary)),row,versionHistory(item));
        }
        cards.append(article);
        if(installed&&['starting','recovering','stopping'].includes(state)){
          // Only this card is settling. Do not replace an open tool or its input.
          const poll=async()=>{
            if(!article.isConnected||!panel.open)return;
            let live;
            try{live=(await api('desktop_modules')).modules.find(m=>m.id===id);}catch{}
            if(!article.isConnected||!panel.open)return;
            if(!live||live.version!==item.version){update.hidden=false;return;}
            article.dataset.state=live.status;
            head.querySelector('.dm-state').textContent=labels[live.status]||tr('待核对');
            const open=head.querySelector('[data-dm-action=open]');
            if(open)open.hidden=live.status!=='enabled';
            article.querySelector('[data-dm-action=retry]').hidden=live.status!=='failed';
            if(['starting','recovering','stopping'].includes(live.status))setTimeout(poll,800);
          };
          setTimeout(poll,600);
        }
        if(id===target)focus=article;
      }
      const tools=items.filter(item=>!isBusiness(item));
      if(tools.length)host.append(node('h3',tr('本机工具'),'dm-tools-title'));
      const removed=tools.filter(item=>item.status==='uninstalled');
      const history=details(tr('已卸载 · ')+removed.length,'dm-removed');
      history.id='dmRemoved';
      for(const item of tools){
        const gone=item.status==='uninstalled',enabled=item.status==='enabled';
        const article=node('article'),head=node('div',undefined,'dm-row');
        article.dataset.hxwmod=item.id;article.dataset.state=item.status;
        head.append(node('b',moduleText(item,item.name)),node('small',item.version),
          node('span',gone?tr('已卸载'):labels[item.status],'dm-state'));
        const row=node('div',undefined,'dm-controls');
        row.append(manual(item));
        if(!gone){
          const action=enabled?'disable':'enable';
          row.append(button(action,actions[action],()=>manageItem(item,action)),
            button('uninstall',tr('卸载'),()=>manageItem(item,'uninstall'),'quiet'));
        }
        article.append(head,node('p',moduleText(item,item.summary)),row);
        if(enabled||drafts.has(item.id))article.append(toolBox(item,item.id===target||tools.length-removed.length===1));
        article.append(versionHistory(item));
        (gone?history:host).append(article);
        if(item.id===target){focus=article;if(gone)history.open=true;}
        if(gone&&drafts.has(item.id))history.open=true;
      }
      if(removed.length)host.append(history);
      if(target&&!focus)note.textContent=tr('没有找到这个扩展，请重新核对模块列表。');
      if(target)locate(focus||host);
      if(message&&!selection&&focus&&!isInView(note)){
        const done=feedback(message);focus.append(done);note.textContent='';
      }
      if(selection)inspect(selection.file,selection.id);
    }

    function render(data,target='',extensionList=null,message='',selection=null) {
      if (data.api!==1 || !DeskUI.sameEdition(data) || (!candidate&&!data.synthetic) || !Array.isArray(data.modules)) throw Error();
      const list = document.createElement('ul');
      list.setAttribute('aria-label', tr('工作台模块'));
      for (const item of data.modules) {
        const current = item.id === data.active;
        const row = document.createElement('li');
        row.dataset.module = item.id;
        row.dataset.state = item.status;
        if (current) row.setAttribute('aria-current', 'true');
        row.innerHTML = `<span class="dm-icon">${icon(symbols[item.id] || 'all')}</span>
          <div class="dm-name"><b></b><small></small></div><span class="dm-state"></span>`;
        row.querySelector('b').textContent=tr(item.label);
        row.querySelector('small').textContent=item.version||'';
        row.querySelector('.dm-state').textContent=Object.hasOwn(labels,item.status)?labels[item.status]:tr('未知');
        if(item.status==='enabled'&&(!current||deskModule(item.id)))
          row.append(button('open',tr('打开'),()=>{
            if(deskModule(item.id))openFromPanel(item.id);
            else location.replace('/'+item.id);
          }));
        list.append(row);
      }
      content.replaceChildren();
      const counts=[];
      if(data.queueAvailable===false)counts.push(tr('部分暂存内容无法核验，请保留当前数据目录'));
      if (Number.isSafeInteger(data.pending)&&data.pending>0) counts.push(data.pending+tr(' 条待补写'));
      if (Number.isSafeInteger(data.held)&&data.held>0) counts.push(data.held+tr(' 条待核对'));
      if (counts.length) {
        const note=document.createElement('p');
        note.className='dm-queue';
        note.textContent=tr('当前身份的暂存请求中有 {counts}，尚未确认写入目标模块。',{counts:counts.join(tr('、'))});
        content.append(note);
      }
      const host=node('section',undefined,'dm-ext');
      content.append(host);
      const show=catalog=>{
        if(!host.isConnected||!panel.open)return;
        if(catalog.admin!==true||alias!=='star'){
          drafts.clear();host.replaceWith(list);return;
        }
        drawExtensions(data,host,catalog.items,target,message,selection);
      };
      if(extensionList)show(extensionList);
      else api('manual104',{action:'list'}).then(show).catch(()=>{
        if(!host.isConnected||!panel.open)return;
        host.replaceChildren(list,node('p',tr('暂时无法核对本机扩展。'),'dm-feedback error'),
          button('reload',tr('重新核对'),()=>load(target),'link'));
      });
    }

    async function load(target='',message='',selection=null,catalog=null) {
      if (busy) return;
      const observed=++request;
      close.focus({preventScroll:true});
      if(!catalog){
        panel.scrollTop=0;
        content.textContent=tr('正在核对已启用的模块…');
      }else content.inert=true;
      try {
        const data=await api('desktop_modules');
        if (observed===request && panel.open) render(data,target,catalog,message,selection);
      } catch {
        if (observed===request && panel.open) retry(tr('暂时无法核对模块。'));
      }finally{
        if(observed===request)content.inert=false;
      }
    }

    function openPanel(id='',selection=null){
      if (busy||!panel.isConnected||document.querySelector('dialog[open]'))return false;
      trigger.focus({preventScroll:true});
      trigger.setAttribute('aria-expanded','true');
      panel.showModal();
      load(id,'',selection);
      return true;
    }
    window.bayModulesOpen=(id='')=>openPanel(id);
    if(base){
      const picker=node('input');
      picker.type='file';picker.accept='.hxwmod';picker.hidden=true;picker.id='basePackFile';
      trigger.after(picker);
      window.DesktopModules.choose=id=>{
        if(alias!=='star'||!Object.hasOwn(business,id)||busy||!panel.isConnected)return;
        picker.onchange=()=>{
          const file=picker.files[0];picker.value='';
          if(file)openPanel('',{id,file});
        };
        picker.click();
      };
      window.DesktopModules.changed=broadcast;
    }
    trigger.onclick = ev => {
      ev.stopPropagation();
      window.bayModulesOpen();
    };
    panel.onclick = ev => {
      ev.stopPropagation();
      if (busy) return;
      if (ev.target.closest('#desktopModuleClose')) panel.close();
    };
    DeskUI.dismissOutside(panel,()=>!busy&&(!drafts.size||!panel.querySelector('.dm-tool[open] textarea:not([readonly])')));
    panel.oncancel=ev=>{ if (busy)ev.preventDefault(); };
    panel.onkeydown=ev=>{ if(ev.key==='Escape')ev.stopPropagation(); };
    panel.onclose=()=>{
      if (panel.open) return;
      request++;
      trigger.setAttribute('aria-expanded','false');
      content.inert=false;
      content.replaceChildren();
      refresh?.();
    };
    teardown=()=>{
      document.removeEventListener('close',flushDesk,true);
      delete window.DesktopModules.pending;
      if(!base&&window.Transit)delete window.Transit.keepFile;
      window.removeEventListener('beforeunload',guardDraft);
      drafts.clear();delete window.bayModulesHasDraft;delete window.bayModulesOpen;
      document.removeEventListener('click',download,true);
      request++;
      unmountDesk?.();changes.close();
      delete window.DesktopModules.choose;delete window.DesktopModules.changed;
      if(base)document.getElementById('basePackFile')?.remove();
      if(panel.open)panel.close();
      panel.remove();
      if(base)trigger.onclick=null;else trigger.remove();
    };
  }

  window.DesktopModules={mount,mountBase,clear,fallback};
})();
