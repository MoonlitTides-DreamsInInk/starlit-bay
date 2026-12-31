// Shared by the desk and the four independently installed modules.
(() => {
  'use strict';
  const tr=(key,args)=>window.BayI18n.t('shell',key,args);
  const ht=(key,args)=>tr(key,args).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const english=document.documentElement.lang==='en';
  function docText(entry,value){
    if(!english||!value)return value;
    const key=entry.section||entry.id||'';
    if(!key.startsWith('mod-'))return tr(value);
    if(entry.historical||entry.status&&entry.status!=='enabled')return value;
    if(entry.en&&Object.hasOwn(entry.en,value))return entry.en[value];
    // Use the exact version returned by the role-filtered catalog, including
    // modules installed after this tab was opened.
    return value;
  }
  function localized(entry){
    const text=line=>docText(entry,line);
    return {...entry,title:text(entry.title),summary:text(entry.summary),
      steps:entry.steps?.map(text),notes:entry.notes?.map(text),
      changes:Array.isArray(entry.changes)?entry.changes.map(text):text(entry.changes)};
  }
  let current;
  const svg = path => '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'+path+'"/></svg>';
  const book=svg('M12 6C8 3 5 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-3-1-6-1-10 2v15');
  const question=svg('M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0ZM9 9a3 3 0 1 1 5 2.3c-1.5 1.2-2 1.3-2 2.7m0 3h.01');
  const pinIcon=svg('M15 3l6 6-3 1-4 5v4l-9-9h4l5-4 1-3ZM9.5 14.5 3 21');
  const search=svg('M16.5 16.5 21 21M18.5 10.5a8 8 0 1 1-16 0 8 8 0 1 1 16 0Z');
  const stateLabel={enabled:tr('已启用'),disabled:tr('已停用'),uninstalled:tr('已卸载')};
  const accountPath='M4 5h16a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM7 10a2 2 0 1 0 4 0 2 2 0 0 0-4 0ZM5 17c0-4.5 8-4.5 8 0m2-7h4m-4 4h3';
  const symbols={
    onboarding:'M12 3 3 21l9-5 9 5L12 3Zm0 13V9',
    account:accountPath,
    wake:'M18 9a6 6 0 0 0-12 0c0 5-2 5-2 8h16c0-3-2-3-2-8ZM10 20a2 2 0 0 0 4 0',
    daily:'M3 12a9 9 0 1 0 3-6.7M3 3v6h6m3-2v5l3 2',
    identity:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-1a8 6 0 0 1 16 0v1',
    transit:'M4 7h16v13H4Zm-1 0V4h18v3M9 12h6m-2-2 2 2-2 2',
    modules:'M4 4h6v6H4Zm10 0h6v6h-6ZM4 14h6v6H4Zm10 3h6m-3-3v6',
    archive:'M3 8h18v13H3z M2 3h20v5H2z M9 12h6',
    memory:'M12 3c0 5-4 9-9 9 5 0 9 4 9 9 0-5 4-9 9-9-5 0-9-4-9-9Z',
    talk:'M20 12c0 4-4 7-9 7l-6 2 1-4c-2-1-3-3-3-6a9 8 0 0 1 18 0z M7 10h9 M7 14h5',
    work:'M10 13a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-2 2 M14 11a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l2-2',
    inbox:'M3 14 6 4h12l3 10v6H3zm0 0h6l1 2h4l1-2h6',
    recovery:'M21 12a9 9 0 1 1-3-6.7L21 8m0-5v5h-5m-7 4 2 2 4-4',
    updates:'M12 2v5m0 10v5M2 12h5m10 0h5M12 6l2 4 4 2-4 2-2 4-2-4-4-2 4-2Z'
  };
  const element=(tag,text,cls)=>{
    const el=document.createElement(tag);
    if(cls)el.className=cls;
    if(text!==undefined)el.textContent=text;
    return el;
  };
  function button(text,cls){
    const b=element('button',text,cls); b.type='button'; return b;
  }
  const q=selector=>document.querySelector(selector);
  const overlay=()=>q('dialog[open]:not(#bayHelp14)');
  // Native modal dialogs make the toolbar inert. Mirror the same help button
  // in known dialog headers, including ones rendered after their initial load.
  const contexts={
    bay18:['account','[data-a18=close]'],desktopModulePanel:['modules','#desktopModuleClose'],
    transitDialog:['transit','#transitClose'],noticeDialog:['inbox','#noticeClose'],
    inboxPanel:['inbox','#ibClose'],profileSheet:['identity','[data-profile-action=close]'],
    viewer:['archive','[data-close=viewer]'],editor:['archive','[data-close=editor]'],
    filters:['archive','[data-close=filters]'],memoryDialog:['memory','[data-memory=close]'],
    memberMemoryDialog:['memory','#memberMemoryClose'],
    agentPanel:['daily','[data-close=agentPanel]'],linkDialog:['onboarding','#linkClose'],
    organize11:['archive','[data-org11=close]'],teamDialog:['work','.tm-dialog-head [data-team=cancel]'],
    bay17:['talk','header [data-do=close]']
  };
  const contextKey=d=>d.matches('.bay17')?'bay17':d.id;
  function context(d=overlay()){
    if(d?.id==='bay18'&&d.querySelector('.w19-top'))return 'wake';
    const view=q('#views [aria-current=page]')?.dataset.view;
    if(d&&['viewer','editor','filters','organize11'].includes(d.id)&&
       (view==='mem'||!q('#views [data-view=chat]')))return 'memory';
    if(d&&Object.hasOwn(contexts,contextKey(d)))return contexts[contextKey(d)][0];
    if(q('#baseDesk'))return 'modules';
    if(q('#shell')){
      if(view==='mem')return 'memory';
      if(view==='chat'||view==='docs')return 'archive';
      return 'daily';
    }
    return ({'/exchange':'talk','/collaboration':'work'})[location.pathname]||'onboarding';
  }
  function contextualButtons(open){
    const watching=new Map();
    function watch(d){
      const key=contextKey(d);
      if(!Object.hasOwn(contexts,key))return;
      watching.get(d)?.disconnect();
      watching.delete(d);
      if(!d.open)return;
      function attach(){
        const close=d.querySelector(contexts[key][1]);
        if(!close||d.querySelector('.bh-context'))return;
        const b=button(undefined,'bh-context');
        b.innerHTML=question;b.title=tr('查看本页手册');
        b.setAttribute('aria-label',b.title);
        b.setAttribute('aria-haspopup','dialog');
        b.onclick=e=>{e.stopPropagation();open(context(d));};
        close.before(b);
      }
      const observer=new MutationObserver(attach);
      observer.observe(d,{childList:true});watching.set(d,observer);attach();
    }
    const observer=new MutationObserver(changes=>{
      for(const {target} of changes)if(target instanceof HTMLDialogElement)watch(target);
    });
    observer.observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']});
    document.querySelectorAll('dialog[open]').forEach(watch);
    return ()=>{
      observer.disconnect();
      for(const each of watching.values())each.disconnect();
      document.querySelectorAll('button.bh-context').forEach(b=>b.remove());
    };
  }
  function mount(api){
    current?.destroy();
    const host=document.getElementById('noticeHost');
    if(!host)return;
    const trigger=button(), manual=q('#bayManualOpen');
    trigger.id='bayHelp14Open';
    trigger.setAttribute('aria-haspopup','dialog');
    trigger.setAttribute('aria-controls','bayHelp14');
    trigger.setAttribute('aria-expanded','false');
    trigger.innerHTML=question;
    host.before(trigger);
    // Docked reading is a regular complementary region. Leaving a non-modal
    // dialog[open] would suppress desk shortcuts and the exchange's own events.
    const dialog=element('dialog'), dock=element('aside'), body=element('div',undefined,'bh-layout');
    for(const panel of [dialog,dock]){
      panel.id='bayHelp14';
      panel.setAttribute('aria-labelledby','bayHelp14Heading');
    }
    dock.className='bh-pinned';dock.setAttribute('open','');
    // Only fixed controls use markup. All API strings are rendered as text.
    body.innerHTML=
      '<div class="bh-top"><button type="button" class="bh-icon" id="bayHelp14Menu" aria-label="'+ht('切换帮助目录')+'" aria-expanded="false" aria-controls="bayHelp14Side">'+svg('M4 6h16M4 12h16M4 18h16')+ht('目录')+'</button>'+
      '<span class="bh-book">'+book+'</span><h2 id="bayHelp14Heading">'+ht('使用手册')+'</h2><span id="bayHelp14Version"></span>'+
      '<button type="button" class="bh-icon" id="bayHelp14Pin" aria-pressed="false" title="'+ht('固定到右侧，边看边操作')+'">'+pinIcon+'<span>'+ht('固定')+'</span></button>'+
      '<button type="button" class="bh-icon" id="bayHelp14Close" aria-label="'+ht('关闭帮助中心')+'" title="'+ht('关闭手册')+'">'+svg('M6 6l12 12M18 6 6 18')+'</button></div>'+
      '<div id="bayHelp14Updates" aria-label="'+ht('模块手册更新')+'"></div>'+
      '<div class="bh-body"><aside id="bayHelp14Side"><label class="bh-search">'+search+'<input id="bayHelp14Search" aria-label="'+ht('搜索整本手册')+'" type="search" maxlength="64" autocomplete="off" placeholder="'+ht('搜全文、模块或工具')+'"></label>'+
      '<div class="bh-hint" id="bayHelp14Count" role="status"></div><nav id="bayHelp14Nav" aria-label="'+ht('帮助目录')+'"></nav></aside>'+
      '<article id="bayHelp14Page" aria-live="polite" tabindex="-1"></article></div>';
    dialog.append(body);document.body.append(dialog);
    const $=id=>body.querySelector('#bayHelp14'+id);
    const menu=$('Menu'), pin=$('Pin'), nav=$('Nav'), find=$('Search'), page=$('Page');
    const compact=matchMedia('(max-width:680px)'), wide=matchMedia('(min-width:1040px)');
    const opened=()=>dialog.open||dock.isConnected;
    let catalog=[], updates=[], role='', section='', topic='', version='', copyText='';
    let turn=0, searchTurn=0, badgeTurn=0, timer, alive=true, focusBack;
    const valid=n=>alive&&opened()&&n===turn;
    function toggle(show){
      body.classList.toggle('bh-browse',show);
      body.parentElement.classList.toggle('bh-browse',show);
      menu.setAttribute('aria-expanded',String(show));
      if(show)find.focus({preventScroll:true});
    }
    function arrange(){
      if(dock.isConnected&&!wide.matches){
        if(overlay())close();
        else setPinned(false);
        return;
      }
      body.classList.toggle('bh-compact',compact.matches||dock.isConnected);
      pin.hidden=!wide.matches||!!overlay();
      if(!compact.matches&&!dock.isConnected)toggle(false);
    }
    function setPinned(on){
      const scroll=page.scrollTop;
      if(on){
        if(!wide.matches||overlay())return;
        dialog.close();
        dialog.replaceWith(dock);dock.append(body);
      }else{
        dock.replaceWith(dialog);dialog.append(body);dialog.showModal();
      }
      pin.setAttribute('aria-pressed',String(on));
      pin.querySelector('span').textContent=on?tr('取消固定'):tr('固定');
      pin.title=on?tr('取消固定，展开手册'):tr('固定到右侧，边看边操作');
      arrange();toggle(false);
      page.scrollTop=scroll;
      (pin.hidden?page:pin).focus({preventScroll:true});
    }
    function showUpdates(items=[],warning=''){
      updates=items;
      const label=items.length?' · '+tr('模块手册更新 · {count}',{count:items.length}):'';
      trigger.title=tr('查看本页手册')+label;
      trigger.setAttribute('aria-label',tr('帮助中心')+label);
      if(manual)manual.title=tr('幻星湾使用手册')+label;
      for(const b of [trigger,manual])b?.toggleAttribute('data-update',!!label);
      const tip=q('#ibManualUpdate');
      if(tip){tip.hidden=!label;tip.textContent=label?tr('更新 · {count}',{count:items.length}):'';}
      const row=$('Updates');
      row.replaceChildren();
      if(!opened())return;
      if(warning)row.append(element('p',tr(warning),'bh-warning'));
      for(const info of items){
        const b=button(undefined,'bh-update');
        b.dataset.section=info.section;b.dataset.version=info.version;
        b.innerHTML=svg(symbols.updates);
        b.append(element('span',tr('{title} · {version} 有更新',{title:docText(info,info.title),version:info.version})),element('strong',tr('查看')));
        row.append(b);
      }
    }
    async function badges(){
      const n=++badgeTurn;
      try{
        const data=await api('bay_help',{});
        if(alive&&n===badgeTurn)showUpdates(data.updates,data.warning);
      }catch{/* Opening the manual retries the directory without blocking the desk. */}
    }
    function directory(results){
      const value=find.value.trim();
      nav.replaceChildren();
      nav.removeAttribute('aria-busy');
      if(value&&(!results||english)){
        // Retain the old local lookup if a host has no full-text search yet.
        results=results?[...results]:[];
        const term=value.toLowerCase();
        for(const item of catalog){
          if(!results.some(r=>r.section===item.id&&!r.name)&&[item.title,item.id,item.summary].join(' ').toLowerCase().includes(term))
            results.push({section:item.id,title:item.title,excerpt:item.summary});
          for(const name of item.tools||[])if(!results.some(r=>r.section===item.id&&r.name===name)&&name.toLowerCase().includes(term))
            results.push({section:item.id,title:item.title,name});
        }
      }
      $('Count').textContent=value?tr('找到 {count} 项',{count:results.length}):tr('手册目录');
      let modules=false;
      for(const entry of results||catalog){
        const id=value?entry.section:entry.id;
        const mod=id.startsWith('mod-');
        if(!value&&mod&&!modules){
          modules=true;
          nav.append(element('div',tr('模块说明'),'bh-hint'));
        }
        const b=button(undefined,value?'bh-match':'bh-section');
        b.dataset.section=id;
        if(!value)b.innerHTML=svg(symbols[id]||symbols.modules);
        if(entry.name)b.dataset.tool=entry.name;
        const title=element('span',entry.name||(value?catalog.find(item=>item.id===id)?.title:null)||entry.title);
        if(entry.name)title.className='bh-code';
        b.append(title);
        if(value&&entry.excerpt){
          const excerpt=element('small',entry.excerpt);
          const i=entry.excerpt.toLowerCase().indexOf(value.toLowerCase());
          if(i>=0)excerpt.replaceChildren(entry.excerpt.slice(0,i),element('mark',entry.excerpt.slice(i,i+value.length)),entry.excerpt.slice(i+value.length));
          b.append(excerpt);
        }
        if(!value&&mod&&entry.status!=='enabled')b.append(element('small',stateLabel[entry.status]||tr('不可用')));
        if(id===section&&(!entry.name||entry.name===topic))b.setAttribute('aria-current',entry.name?'location':'page');
        nav.append(b);
      }
      if(!nav.childElementCount)nav.append(element('p',tr('没有找到相关内容，请换个关键词。'),'bh-empty'));
    }
    async function lookup(enter=false){
      const value=find.value.trim(), n=++searchTurn;
      clearTimeout(timer);
      nav.scrollTop=0;
      if(!value){directory();return;}
      nav.setAttribute('aria-busy','true');
      $('Count').textContent=tr('正在搜索整本手册…');nav.replaceChildren();
      let data;
      try{data=await api('bay_help',{query:value});}catch{}
      if(!alive||!opened()||n!==searchTurn||value!==find.value.trim())return;
      const results=Array.isArray(data?.results)?data.results:null;
      directory(results);
      if(!results)$('Count').textContent=tr('全文搜索暂不可用，仅匹配目录和工具');
      if(enter){
        const exact=Array.from(nav.querySelectorAll('[data-tool]')).find(b=>b.dataset.tool.toLowerCase()===value.toLowerCase());
        (exact||nav.querySelector('button'))?.click();
      }
    }
    function queueSearch(){
      clearTimeout(timer);searchTurn++;
      if(!find.value.trim())directory();
      else timer=setTimeout(lookup,150);
    }
    function heading(title,summary){
      const h=element('h3',title); h.id='bayHelp14Title';
      page.append(h);
      if(summary)page.append(element('p',summary,'bh-summary'));
    }
    function list(items,type,title){
      if(!items?.length)return;
      if(title)page.append(element('h4',title));
      const el=element(type);
      for(const text of items){
        const li=element('li');
        for(const [i,part] of text.split(/(--[a-z]+|\b[a-z]+_[a-z_]+\b)/g).entries()){
          li.append(i%2?element('code',part):part);
        }
        el.append(li);
      }
      page.append(el);
    }
    // Destinations are local navigation controls only. No module- or
    // handbook-supplied selector, action, URL or tool is ever executed here.
    function destination(data){
      if(overlay()||data.historical)return;
      if(section.startsWith('mod-')){
        if(data.status!=='enabled'||role!=='admin')return;
        if(window.bayModulesOpen)return {label:tr('模块管理'),module:section.slice(4)};
      }
      if(section==='talk'||section==='work'){
        const mid=section==='talk'?'exchange':'collaboration';
        const node=q('#deskLinks [data-launch='+mid+'],#hubBar [data-go="/'+mid+'"]');
        const url='/'+mid;
        if(location.pathname===url){
          const node=section==='talk'?q('#bayPeople'):q('#team [data-team=spaces]');
          if(node&&!node.disabled)return {label:section==='talk'?tr('联系人'):tr('项目与任务范围'),node};
          return;
        }
        if(node&&!node.disabled)return {label:data.title,node,leave:true};
        // A disabled base module has a write button in the same slot as
        // “打开”. Navigate only to the enabled module, never click this slot.
        if(q('#baseDesk [data-module='+mid+'][data-state=enabled]'))return {label:data.title,url,leave:true};
        return;
      }
      const account=['#bay18Open',q('#bay18Open span')?.textContent||tr('账号与设备')];
      const local={
        onboarding:account,account,wake:account,
        daily:['#views [data-view=home]',tr('我的书桌')],identity:['.profile .pf-open',tr('身份信息表')],
        archive:['#views [data-view=chat]',tr('档案室')],
        memory:['#views [data-view=mem]',tr('记忆库')],inbox:['#inboxOpen',tr('我的收件箱')],
        transit:['#transitOpen',tr('暂存区')],modules:['#desktopModules',tr('模块管理')],
        recovery:['#desktopModules',tr('模块管理')]
      }[section];
      if(local){
        const node=q(local[0]);
        if(node&&!node.disabled&&!node.hidden)return {label:local[1],node};
      }
      if(q('#baseDesk')&&['modules','recovery'].includes(section))return {label:tr('模块管理'),anchor:q('#modulesHeading')};
      if((local||section.startsWith('mod-'))&&q('#hubBar [data-go="/"]:enabled'))
        return {label:tr('书桌'),node:q('#hubBar [data-go="/"]'),leave:true};
    }
    async function go(data,b){
      const req=turn, hint=$('Hint'), target=destination(data);
      if(!target){hint.textContent=tr('当前入口不可用，请先核对模块状态。');return;}
      if(target.leave&&window.hubHasDraft?.()){
        hint.textContent=tr('本页有未提交的草稿或正在处理的操作，请先回到原页面核对。');return;
      }
      if(target.leave&&window.bayModulesHasDraft?.()){
        hint.textContent=tr('模块里还有输入或结果。请先到「模块管理」保留需要的内容，点「清空」后再离开书桌。');return;
      }
      if(target.module){
        b.disabled=true;
        try{
          const fresh=await api('bay_help',{section:data.id});
          if(!valid(req))return;
          if(fresh.role!=='admin'||fresh.article?.id!==data.id||fresh.article.status!=='enabled'||
             fresh.article.version!==data.version||fresh.article.historical)return load(data.id);
          if(overlay())return;
          if(dialog.open)close();
          if(!window.bayModulesOpen(target.module))await open(data.id);
        }catch{
          if(valid(req))hint.textContent=tr('暂时无法核对模块，请稍后重试。');
        }finally{b.disabled=false;}
        return;
      }
      if(dialog.open||target.leave)close();
      document.body.classList.remove('menu');
      if(target.url)location.replace(target.url);
      else if(target.anchor)target.anchor.scrollIntoView({block:'center'});
      else target.node.click();
    }
    function moduleInfo(data){
      const entry=catalog.find(x=>x.id===section)||data;
      const row=element('div',undefined,'bh-meta');
      const select=element('select');select.id='bayHelp14History';
      select.setAttribute('aria-label',tr('查看手册版本'));
      const versions=new Set([entry.version,...(entry.versions||[]).map(v=>v.version),data.version]);
      for(const v of versions)if(v)select.add(new Option(v+(v===entry.version?tr(' · 当前版'):tr(' · 历史版')),v));
      select.value=data.version;select.disabled=select.options.length<2;
      select.onchange=()=>load(data.id,'',select.value);
      row.append(element('span',stateLabel[data.status]||tr('状态待核对'),'bh-state'),element('span',tr('手册版本')),select);
      page.append(row);
      if(data.historical)page.append(element('p',tr('正在查看历史版本，仅供查阅。'),'bh-note'));
      else if(data.status!=='enabled')page.append(element('p',tr('保留此版本的说明，当前无法打开模块。'),'bh-note'));
      const update=updates.find(x=>x.section===section&&x.version===data.version);
      const changes=data.changes||update?.changes;
      if(changes||update){
        const box=element('div',undefined,'bh-changes');
        box.append(element('strong',update?tr('手册更新'):tr('版本说明')));
        if(changes)box.append(element('p',Array.isArray(changes)?changes.join('\n'):changes));
        if(update&&!data.historical){
          const seen=button(tr('我已读过'),'bh-action');
          seen.id='bayHelp14Seen';box.append(seen);
          seen.onclick=()=>markRead(update,seen);
        }
        page.append(box);
      }
    }
    async function markRead(update,b){
      if(b.disabled||!opened()||!page.contains(b))return;
      const {section:id,version:v}=update;
      if(page.dataset.section!==id||page.dataset.version!==v)return;
      b.disabled=true;b.textContent=tr('正在记录…');
      try{
        const saved=await api('manual104',{action:'seen',section:id,version:v});
        if(!alive)return;
        if(!saved?.ok)throw Error();
        badgeTurn++;
        showUpdates(updates.filter(x=>x.section!==id||x.version!==v));
        b.textContent=tr('已读');
        sync.postMessage('manual-seen');
      }catch{
        if(!alive)return;
        b.disabled=false;b.textContent=tr('未能记录，重试');
      }
    }
    function article(data){
      const {title,summary,steps=[],notes=[],tools=[]}=data;
      if(data.version)page.dataset.version=data.version;
      if(data.status)page.dataset.state=data.status;
      page.toggleAttribute('data-historical',!!data.historical);
      heading(title,summary);
      if(section.startsWith('mod-'))moduleInfo(data);
      const target=destination(data);
      if(section==='onboarding'||target){
        const row=element('div',undefined,'bh-actions');
        page.append(row);
        if(target){
          const b=button(tr('带我去 · ')+target.label,'bh-go');
          b.id='bayHelp14Go';b.insertAdjacentHTML('beforeend',svg('M5 12h14m-6-6 6 6-6 6'));
          b.onclick=()=>go(data,b);row.append(b);
        }
        if(section==='onboarding'){
          const copy=button(tr('复制入驻指南'),'bh-action');copy.id='bayHelp14Copy';
          const status=element('span');status.id='bayHelp14Status';status.setAttribute('role','status');
          row.append(copy,status);
          // Only the public prose, never the connection recipe or member data.
          copyText=typeof data.share==='string'&&data.share.trim()?data.share.split('\n').map(line=>{
            const header=line.match(/^幻星湾 (\d+\.\d+\.\d+) 助手入驻指南$/);
            return header?tr('幻星湾 {version} 助手入驻指南',{version:header[1]}):tr(line);
          }).join('\n'):
            [title,summary,...steps.map((s,i)=>(i+1)+'. '+s),...notes].filter(Boolean).join('\n');
        }
        const hint=element('p');hint.id='bayHelp14Hint';hint.setAttribute('role','status');page.append(hint);
      }
      list(steps,'ol',tr('操作步骤'));
      list(notes,'ul',tr('请留意'));
      if(tools.length){
        page.append(element('h4',tr('相关工具')));
        const group=element('div',undefined,'bh-tools');
        for(const name of tools){
          const b=button(name,'bh-tool'); b.dataset.tool=name; group.append(b);
        }
        page.append(group);
      }
    }
    function reference(data){
      const label=catalog.find(s=>s.id===section)?.title||tr('章节');
      const back=button(tr('‹  返回')+label,'bh-back');
      back.dataset.section=section;page.append(back);
      heading(data.name,tr(data.description));
      const schema=data.inputSchema||{};
      const fields=Object.entries(schema.properties||{});
      if(fields.length){
        page.append(element('h4',tr('输入参数')));
        const dl=element('dl');
        for(const [k,field] of fields){
          const required=schema.required?.includes(k);
          const kind=({boolean:tr('开关'),string:tr('文本'),integer:tr('整数'),number:tr('数值'),array:tr('列表'),object:tr('对象')})[field.type]||field.type;
          dl.append(element('dt',k),element('dd',[required?tr('必填'):tr('选填'),kind,tr(field.description),
            field.enum?.join(' / ')].filter(Boolean).join(' · ')));
        }
        page.append(dl);
      }else page.append(element('p',tr('无需填写参数。')));
      if(data.example!==undefined){
        page.append(element('h4',tr('参数示例')),element('pre',JSON.stringify(data.example,null,2)));
      }
      list(data.checks?.map(line=>tr(line)),'ul',tr('如何核对'));
      if(fields.length){
        const extra=element('details');
        extra.append(element('summary',tr('查看完整参数定义')),element('pre',JSON.stringify(schema,null,2)));
        page.append(extra);
      }
    }
    async function load(id,name='',requested='',mode='browse'){
      const background=mode==='refresh';
      const req=++turn, badge=++badgeTurn;
      copyText='';
      section=id;topic=name;version=requested;
      for(const key of ['section','version','state','historical'])delete page.dataset[key];
      if(!background)toggle(false);
      page.replaceChildren(element('p',tr('正在读取手册…'),'bh-empty'));
      page.setAttribute('aria-busy','true');
      page.scrollTop=0;
      if(!background)page.focus({preventScroll:true});
      try{
        const args=name?{name}:{section:id};
        if(!name&&requested)args.version=requested;
        const data=await api('bay_help',args);
        if(!valid(req))return;
        if(!Array.isArray(data.sections))throw Error();
        catalog=data.sections.map(localized);role=data.role;
        if(badge===badgeTurn)showUpdates(data.updates,data.warning);
        $('Version').textContent=data.version||'';
        if(!find.value.trim()){
          directory();
          nav.querySelector('[aria-current]')?.scrollIntoView({block:'nearest'});
        }else{
          for(const b of nav.querySelectorAll('[data-section]')){
            if(b.dataset.section===id&&(b.dataset.tool||'')===name)b.setAttribute('aria-current','location');
            else b.removeAttribute('aria-current');
          }
        }
        page.replaceChildren();
        if(name&&data.tool?.name===name)reference(data.tool);
        else if(!name&&data.article?.id===id)article(localized(data.article));
        else throw Error();
        page.dataset.section=id;
        // Only a successfully rendered, explicitly opened update consumes its notice.
        if(mode==='update'&&requested&&page.dataset.version===requested&&
           page.dataset.state==='enabled'&&!page.hasAttribute('data-historical')){
          const update=updates.find(x=>x.section===id&&x.version===requested);
          const seen=$('Seen');
          if(update&&seen)void markRead(update,seen);
        }
      }catch{
        if(!valid(req))return;
        const retry=button(tr('重新读取'),'bh-action');retry.dataset.retry=mode==='update'?'update':'browse';
        const home=button(tr('返回入驻指南'),'bh-action');home.dataset.section='onboarding';
        page.replaceChildren(element('p',tr('这部分手册暂时无法打开，请核对模块状态和本机授权后重试。'),'bh-empty'),retry);
        if(id!=='onboarding'||name)page.append(home);
      }finally{
        if(valid(req))page.removeAttribute('aria-busy');
      }
    }
    async function copy(){
      const req=turn, status=$('Status');
      if(!copyText||!status||!valid(req))return;
      try{
        await navigator.clipboard.writeText(copyText);
        if(valid(req))status.textContent=tr('已复制指南，不含连接凭据');
      }catch{
        if(!valid(req))return;
        status.textContent=tr('复制未完成，请手动复制下方文字');
        let text=$('Manual');
        if(!text){
          text=element('textarea');text.id='bayHelp14Manual';text.readOnly=true;
          text.setAttribute('aria-label',tr('可手动复制的入驻指南'));text.value=copyText;
          status.parentElement.after(text);
        }
        text.focus();text.select();
      }
    }
    function open(id='onboarding',requested=''){
      if(!alive)return;
      if(dock.isConnected&&overlay())setPinned(false);
      if(!opened()){
        focusBack=document.activeElement;
        dialog.showModal();
        for(const b of [trigger,manual])b?.setAttribute('aria-expanded','true');
      }
      searchTurn++;clearTimeout(timer);
      find.value='';nav.replaceChildren();
      arrange();
      return load(id,'',requested);
    }
    function close(){
      if(dock.isConnected){
        dock.replaceWith(dialog);dialog.append(body);
        pin.setAttribute('aria-pressed','false');
        pin.title=tr('固定到右侧，边看边操作');
        pin.querySelector('span').textContent=tr('固定');
        focusBack?.focus({preventScroll:true});
      }
      if(dialog.open)dialog.close();
      reset();
    }
    trigger.onclick=e=>{e.stopPropagation();open(context());};
    if(manual)manual.onclick=e=>{e.stopPropagation();open();};
    find.addEventListener('input',e=>{if(!e.isComposing)queueSearch();});
    find.addEventListener('compositionend',queueSearch);
    body.addEventListener('click',e=>{
      e.stopPropagation();
      const b=e.target.closest('button');
      if(!b)return;
      if(b===$('Close'))close();
      else if(b===pin)setPinned(!dock.isConnected);
      else if(b===menu){
        const show=!body.classList.contains('bh-browse');
        toggle(show);
        if(!show)page.focus({preventScroll:true});
      }
      else if(b===$('Copy'))copy();
      else if(b.dataset.retry)load(section,topic,version,b.dataset.retry);
      else if(b.classList.contains('bh-update'))load(b.dataset.section,'',b.dataset.version,'update');
      else if(b.dataset.section||b.dataset.tool)load(b.dataset.section||section,b.dataset.tool,b.dataset.version);
    });
    body.addEventListener('keydown',e=>{
      if(e.isComposing)return;
      if(e.key==='Escape'){
        e.stopPropagation();e.preventDefault();
        if(body.classList.contains('bh-browse')){toggle(false);menu.focus();}
        else close();
      }else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){
        e.preventDefault();e.stopPropagation();
        toggle(body.classList.contains('bh-compact'));find.focus();find.select();
      }else if(e.key==='Enter'&&e.target===find){
        e.preventDefault();
        if(find.value.trim())lookup(true);
        else nav.querySelector('button')?.click();
      }
    });
    function reset(){
      if(opened())return;
      turn++;searchTurn++;clearTimeout(timer);
      copyText='';catalog=[];find.value='';focusBack=null;
      page.replaceChildren();nav.replaceChildren();$('Updates').replaceChildren();$('Version').textContent='';
      for(const b of [trigger,manual])b?.setAttribute('aria-expanded','false');
      toggle(false);
    }
    function changed(){
      if(!opened())return badges();
      load(section,topic,page.hasAttribute('data-historical')?version:'','refresh');
      if(find.value.trim())queueSearch();
    }
    const sync=new BroadcastChannel('desktop-modules-05');
    sync.onmessage=e=>{
      if(e.data==='manual-seen'||(e.data==='hxwmod'&&!manual))changed();
    };
    const removeContext=contextualButtons(open);
    window.addEventListener('bayModulesChanged',changed);
    for(const query of [compact,wide])query.addEventListener('change',arrange);
    DeskUI.dismissOutside(dialog);
    dialog.addEventListener('close',reset);
    showUpdates();badges();
    const destroy=()=>{
      alive=false;
      if(current?.destroy===destroy)current=null;
      window.removeEventListener('bayModulesChanged',changed);
      for(const query of [compact,wide])query.removeEventListener('change',arrange);
      sync.close();removeContext();
      if(manual)manual.onclick=null;
      close();showUpdates();dialog.remove();trigger.remove();
    };
    current={open,destroy};
    return destroy;
  }
  window.bayManualOpen=(section,version)=>current?.open(section,version);
  window.BayHelp14=Object.freeze({mount,open:window.bayManualOpen});
})();
