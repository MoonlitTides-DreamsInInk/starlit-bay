// Shared by both the empty workbench and the archive. No business module imports.
(() => {
  'use strict';
  const tr = (key, values) => window.BayI18n.t('base', key, values);
  // The dialog templates use translated text in both attributes and labels.
  // Escape dictionary values here, never interpret user content as a translation key.
  const esc = key => tr(key).replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
  const opener = document.getElementById('transitOpen');
  if (!opener) return;
  const modal = document.createElement('dialog');
  modal.id = 'transitDialog';
  modal.setAttribute('aria-labelledby','trHeading');
  document.body.append(modal);
  const el = id => modal.querySelector('#transit'+id);
  const paths = {
    plus:'M12 5v14M5 12h14',
    close:'M6 6l12 12M18 6 6 18',
    back:'m13 5-7 7 7 7m-7-7h15',
    next:'m9 6 6 6-6 6',
    refresh:'M21 5v6h-6M20 11a8 8 0 1 0-2 7',
    draft:'M5 4h8m-8 0a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-7M9 11l9-9 4 4-9 9-5 1zM16 4l4 4',
    context:'M3 12a9 9 0 1 1 3 6.7M3 5v7h6M12 7v5l3 2',
    file:'M15 2H7a2 2 0 0 0-2 2v16q0 2 2 2h11a2 2 0 0 0 2-2V7zm0 0v6h5m-11 4h7m-7 4h5',
    message:'M2 6q0-2 2-2h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2zm1 0 9 7 9-7',
    archive:'M3 5q4-2 9 1 5-3 9-1v14q-4-2-9 1-5-3-9-1zM12 6v14',
    flag:'M5 21V4c5-4 9 4 15 0v10c-6 4-10-4-15 0',
    sweep:'m15 11 6-8M3 16q5-1 6-6l2-2 7 6-2 3q-3 5-8 4c-2-1-4-2-5-5zM9 10l7 7M8 20l3-3',
    arrow:'M12 3v13m-5-5 5 5 5-5M3 16v3q0 2 2 2h14q2 0 2-2v-3',
    info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.3'
  };
  const icon = name => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+paths[name]+'"/></svg>';
  const emptyArt = '<svg class="tr-art" width="112" height="78" viewBox="0 0 112 78" fill="none" aria-hidden="true">'+
    '<path fill="#e9f2fa" d="M14 41A41 35 0 1 0 96 41A41 35 0 1 0 14 41"/>'+
    '<path d="M17 53h78l-9-22H26z" fill="#accde7" stroke="#5786ad" stroke-width="1.5"/>'+
    '<g transform="rotate(-9 53 34)"><rect x="32" y="16" width="45" height="43" rx="5" stroke="#6696bc" stroke-width="1.7" fill="white"/><path d="M41 26h26M41 33h21M41 40h13" stroke="#93b8d6" stroke-width="2" stroke-linecap="round"/></g>'+
    '<path d="M17 48h25l5 7h18l5-7h25v16q0 5-5 5H22q-5 0-5-5z" stroke="#5786ad" stroke-width="1.7" fill="#d4e8f8"/>'+
    '<path d="m88 7 2 6 6 2-6 2-2 6-2-6-6-2 6-2zM17 24l1 4 4 1-4 1-1 4-1-4-4-1 4-1z" fill="#d49a46"/></svg>';
  const kinds = {draft:tr('草稿'),context:tr('工作上下文'),file:tr('临时文件'),message:tr('离线留言'),archive:tr('送往记忆库')};
  const formats = {
    txt:'text/plain',md:'text/markdown',json:'application/json',csv:'text/csv',
    png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',webp:'image/webp',pdf:'application/pdf',
    docx:'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    xlsx:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
  };
  const sources = {desk:tr('工作台'),exchange:tr('交流'),assistant:tr('本机助手'),collaboration:tr('协作')};
  const accept = Object.keys(formats).map(v=>'.'+v).join(',');
  const fileType = name => name?.split('.').pop()?.toLowerCase();
  const unit = size => {
    const bytes = Math.max(0,Number(size)||0);
    if (bytes<1024) return bytes+' B';
    if (bytes<1048576) return +(bytes/1024).toFixed(1)+' KiB';
    return +(bytes/1048576).toFixed(2)+' MiB';
  };
  const fmt = new Intl.DateTimeFormat(document.documentElement.lang || 'zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
  const date = ts => ts>0?fmt.format(new Date(ts*1000)):'';
  const option = (label,value) => new Option(label,value);
  const member = key => data.labels[key]||tr('未知成员');
  const sent = item => item.kind==='message' && item.owner===data.alias;
  const incoming = item => item.kind==='message' && item.recipient===data.alias;
  const held = item => ['held','expired'].includes(item.state);
  const pending = item => !held(item) && (incoming(item)||item.kind==='archive');
  const origin = item => item.kind==='message' ?
    (sent(item)?tr('发给{name}',{name:member(item.recipient)}):tr('来自{name}',{name:member(item.owner)})) :
    item.kind==='archive' ? (sources[item.source]||tr('本机模块'))+' → '+tr('记忆库') : kinds[item.kind];
  function badge(item) {
    if (item.state==='held') return tr('待核对');
    if (item.state==='expired') return tr('已到期');
    if (sent(item)) return tr('待对方查收');
    if (incoming(item)) return tr('待我查收');
    if (item.kind==='archive') return tr('待入库');
    return tr('已暂存');
  }

  let data=null, session='', busy=false, cancelRead, turn=0, onFallback, filter='all', kind='', view='', selected;
  let pageBack=null, lastScroll=0;
  const changed = new BroadcastChannel('ldc-transit-05');
  // Notifications carry no text, member, file or session data.
  changed.onmessage = () => {
    if (modal.open && !busy && view==='list') load();
  };
  function invalidate() {
    turn++;
    cancelRead?.abort();
    busy=false;
    data=selected=onFallback=pageBack=null;
    session='';view='';
    if(modal.open) modal.close();
    modal.replaceChildren();
  }
  function notify(count){
    const label=Number.isSafeInteger(count)&&count>0?tr('暂存区 · {count} 条待查收或核对',{count}):tr('暂存区');
    opener.title=label;
    opener.setAttribute('aria-label',label);
    opener.toggleAttribute('data-unread',Number.isSafeInteger(count)&&count>0);
  }
  window.Transit = {
    invalidate,notify,open:openTransit,saveFile,
    holdFallback(callback) {
      if (!modal.open) return false;
      onFallback=callback;
      return true;
    }
  };
  function live(id=turn) {
    if (!modal.open || id!==turn) return false;
    if (!session || session!==sessionStorage.getItem('arc.session')) {invalidate();return false;}
    return true;
  }
  function close() {
    if(busy)return;
    const callback=onFallback;
    invalidate();
    opener.focus({preventScroll:true});
    callback?.();
  }
  function back(){
    if(busy)return;
    if(pageBack)pageBack();
    else close();
  }
  // Dismiss just the confirmation above a draft, never the draft itself.
  DeskUI.dismissOutside(modal,()=>!busy&&view!=='compose',()=>view==='confirm'?back():close());
  modal.oncancel = event => {event.preventDefault();back();};
  modal.addEventListener('keydown',event=>{
    event.stopPropagation();
    if(event.key==='Escape' && !event.isComposing) {
      event.preventDefault();
      if(!event.repeat)back();
    }
  });
  modal.addEventListener('click',event=>event.stopPropagation());
  modal.addEventListener('change',event=>event.stopPropagation());
  modal.addEventListener('submit',event=>{event.stopPropagation();event.preventDefault();});
  window.addEventListener('pagehide',invalidate);
  opener.onclick = event => {event.stopPropagation();openTransit();};
  function openTransit(selectedKey) {
    if(modal.open)return;
    session=sessionStorage.getItem('arc.session')||'';
    if(!session)return;
    filter='all';kind='';lastScroll=0;
    modal.innerHTML='<div class="tr-start" role="status">'+esc('正在读取本机暂存区…')+'</div>';
    modal.showModal();
    return load('',undefined,selectedKey);
  }
  async function request(body) {
    const ctl = new AbortController();
    cancelRead=ctl;
    const timer=setTimeout(()=>ctl.abort(),35000);
    try {
      const res=await fetch('/api',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json','X-Archive':session},
        signal:ctl.signal,body:JSON.stringify({op:'transit',...body})});
      const result=await res.json();
      if(!res.ok)throw Object.assign(Error(result.error?tr(result.error):tr('无法核对本次操作。')),{status:res.status});
      return result;
    } finally {clearTimeout(timer);}
  }
  function lock(yes){
    busy=yes;
    modal.setAttribute('aria-busy',String(yes));
    if(yes) modal.querySelectorAll('button:enabled,input:enabled,select:enabled,textarea:enabled').forEach(btn=>{
      btn.disabled=true;btn.dataset.trLocked='1';
    });
    else modal.querySelectorAll('[data-tr-locked]').forEach(btn=>{btn.disabled=false;delete btn.dataset.trLocked;});
  }
  function message(text='',error=false) {
    const box=el('Status');
    if(!box)return;
    box.textContent=text;box.hidden=!text;
    box.dataset.error=String(error);
  }
  function frame(page,title,btnBack=null) {
    view=page;pageBack=btnBack;
    modal.innerHTML='<div class="tr-head">'+
      (btnBack?'<button id="transitBack" aria-label="'+esc('返回暂存区')+'" title="'+esc('返回')+'">'+icon('back')+'</button>':opener.querySelector('svg').outerHTML)+
      '<h2 id="trHeading"></h2><span id="transitAccount"></span>'+
      '<button id="transitClose" aria-label="'+esc('关闭暂存区')+'" title="'+esc('关闭')+'">'+icon('close')+'</button></div>'+
      '<p id="transitStatus" role="status" hidden></p><div id="transitBody"></div><div id="transitFoot"></div>';
    modal.querySelector('#trHeading').textContent=title;
    if(data)el('Account').textContent=member(data.alias)+' · '+(DeskUI.candidate?tr('单机正式版'):tr('本机合成体验'));
    if(btnBack)el('Back').onclick=back;
    el('Close').onclick=()=>{if(view==='compose'&&pageBack)pageBack(true);else close();};
  }
  function fail(error) {
    selected=data=null;
    frame('error',tr('暂存区'));
    message(error.message||tr('暂时无法读取，请重新核对。'),true);
    el('Body').innerHTML='<div class="tr-empty">'+emptyArt+'<h3>'+esc('无法核对当前暂存区')+'</h3><button id="transitRefresh" class="tr-go">'+esc('重新读取')+'</button></div>';
    el('Refresh').onclick=()=>load();
    el('Refresh').focus();
  }
  async function load(notice='', toFocus, selectedKey) {
    if(!live()||busy)return;
    const id=++turn;
    lock(true);
    try{
      const value=await request({action:'list'});
      if(!live(id))return;
      if(!Array.isArray(value.items)||!value.labels?.[value.alias]) throw Error(tr('未读到当前成员。'));
      if(data && data.alias!==value.alias)return invalidate();
      // With older bundles, both destinations shared the same online flag.
      data={...value,online:value.hasMemory??value.online,hasArchive:value.hasArchive??value.online};
      notify(data.items.filter(x=>held(x)||incoming(x)).length);
      data.items=data.items.filter(item=>item.state!=='received');
      lock(false);
      list(toFocus);
      if(selectedKey){
        if(data.items.some(row=>row.id===selectedKey&&(row.kind==='context'||incoming(row))))return read(selectedKey);
        return message(tr('该条目已变化或不再可用，请核对列表。'),true);
      }
      message(notice);
    }catch(error){if(live(id))fail(error);}
    finally{if(live(id))lock(false);}
  }
  function list(focus) {
    selected=null;
    frame('list',tr('暂存区'));
    el('Body').innerHTML=`
      <div class="tr-tools">
        <p id="transitUsage"></p>
        <button type="button" id="transitRefresh" title="${esc('刷新')}" aria-label="${esc('刷新暂存区')}">${icon('refresh')}</button>
        <button type="button" id="transitNew" class="tr-go">${icon('plus')}${esc('新建暂存')}</button>
      </div>
      <p id="transitWarning" hidden>${esc('部分暂存内容无法核验。请保留当前数据目录，未核对的内容不会被清理。')}</p>
      <div class="tr-filters"><div id="transitTabs"></div>
        <select aria-label="${esc('按类型筛选')}" id="transitFilter"></select>
      </div>
      <div id="transitList" aria-label="${esc('暂存内容')}"></div>`;
    el('Foot').innerHTML='<span id="transitHint"></span><button type="button" id="transitSweep">'+icon('sweep')+esc('清理到期项')+'</button>';
    el('Usage').textContent=tr('共 {count} 条 · 占用 {size}',{count:data.items.length, size:unit(data.used)});
    el('Warning').hidden=!data.damaged;
    el('Hint').textContent=data.online?tr('记忆库可用'):tr('记忆库暂不可用');
    el('Hint').dataset.online=String(!!data.online);
    el('Refresh').onclick=()=>load(tr('已刷新'),'Refresh');
    el('New').onclick=()=>compose();
    el('Sweep').onclick=()=>confirmAction('sweep');
    const select=el('Filter');
    select.add(option(tr('全部类型'),''));
    for(const [value,label] of Object.entries(kinds))select.add(option(label,value));
    select.value=kind;
    select.onchange=()=>{kind=select.value;rows();};
    const tabs=el('Tabs');
    const groups=[['all',tr('全部'),data.items.length],['pending',tr('待处理'),data.items.filter(pending).length],
      ['held',tr('待核对'),data.items.filter(held).length]];
    for(const [key,name,count] of groups){
      const btn=document.createElement('button');
      btn.type='button';btn.dataset.filter=key;btn.textContent=name;
      const size=document.createElement('span');
      size.textContent=count;
      btn.append(size);tabs.append(btn);
      btn.onclick=()=>{filter=key;rows();};
    }
    rows();
    el('List').scrollTop=lastScroll;
    const anchor=(['Refresh','New'].includes(focus)&&el(focus)) || Array.from(el('List').children).find(btn=>btn.dataset.id===focus && focus);
    (anchor||el('Close')).focus({preventScroll:true});
  }
  function rows(){
    const box=el('List');
    box.replaceChildren();
    el('Tabs').querySelectorAll('button').forEach(t=>t.setAttribute('aria-pressed',String(t.dataset.filter===filter)));
    const items=data.items.filter(x=>(!kind||x.kind===kind)&&(filter==='all'||(filter==='held'?held(x):pending(x))));
    if(!items.length){
      box.innerHTML='<div class="tr-empty">'+emptyArt+'<h3></h3><p></p></div>';
      const fresh=!data.items.length;
      box.querySelector('h3').textContent=fresh?tr('暂存区是空的'):tr('这里暂时没有内容');
      box.querySelector('p').textContent=fresh?tr('新建一条草稿，或给其他成员留一条消息。'):tr('切换筛选条件，或刷新查看最新内容。');
      return;
    }
    for(const row of items){
      const btn=document.createElement('button');
      btn.type='button';btn.dataset.id=row.id;btn.dataset.kind=row.kind;
      btn.className='tr-row';btn.dataset.state=held(row)?'held':pending(row)?'pending':'stored';
      btn.innerHTML=`<span class="tr-type">${icon(row.kind)}</span>
        <span class="tr-record"><strong></strong><small></small></span>
        <span class="tr-meta"><span></span><small></small></span>${icon('next')}`;
      const label=btn.querySelector('strong');
      label.textContent=row.title;label.title=row.title;
      if(row.important){
        const flag=document.createElement('span');
        flag.innerHTML=icon('flag');flag.title=tr('重要');flag.setAttribute('aria-label',tr('重要'));
        label.prepend(flag);
      }
      btn.querySelector('small').textContent=[origin(row),date(row.created),unit(row.size)].filter(Boolean).join(' · ');
      btn.querySelector('.tr-meta span').textContent=badge(row);
      btn.querySelector('.tr-meta small').textContent=row.expires?tr('{date} 到期',{date:date(row.expires)}):'';
      btn.onclick=()=>read(row.id);
      box.append(btn);
    }
  }
  async function read(key){
    if(!live()||busy)return;
    const id=++turn;
    lastScroll=el('List').scrollTop;
    lock(true);
    try{
      const result=await request({action:'read',id:key});
      if(!live(id))return;
      if(result.id!==key)throw Error(tr('条目已改变，请刷新后再试。'));
      lock(false);
      detail(result);
    }catch(error){
      if(live(id)){
        if([401,403].includes(error.status))fail(error);
        else message(error.status?error.message:tr('暂时无法读取，刷新后再试。'),true);
      }
    }finally{if(live(id))lock(false);}
  }
  function fileData(item){
    const type=fileType(item.filename);
    const name=item.filename||'';
    if(!Object.hasOwn(formats,type)||!name.includes('.')||/[<>:"/\\|?*\x00-\x1f]/.test(name)||!item.content)return;
    const raw=atob(item.content), bytes=new Uint8Array(raw.length);
    for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
    return {name,type,bytes};
  }
  function saveFile(item){
    const doc=fileData(item);
    if(!doc)throw Error(tr('这份附件无法核验。'));
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([doc.bytes],{type:formats[doc.type]}));
    a.download=doc.name;a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),45000);
  }
  function detail(item) {
    selected=item;
    frame('detail',kinds[item.kind]||tr('查看暂存'),()=>list(item.id));
    const owner=item.owner===data.alias;
    const expiry=item.expires ? tr(item.state==='expired' ? '已到期 {date}' : '到期 {date}', {date:date(item.expires)}) : '';
    const area=el('Body');
    area.innerHTML=`<div class="tr-content">
      <div class="tr-line"><span class="tr-type">${icon(item.kind)}</span>
      <p id="transitFacts"></p></div><h3 id="transitSubject"></h3>
      <p id="transitDates"></p><div id="transitNote" hidden></div>
      <div id="transitPreview" tabindex="0"></div>
      </div>`;
    el('Facts').textContent=[origin(item),item.note_kind && tr(item.note_kind),badge(item),item.important?tr('重要'):''].filter(Boolean).join(' · ');
    el('Subject').textContent=item.title;
    el('Dates').textContent=[tr('暂存于 {date}',{date:date(item.created)}),expiry,unit(item.size)].filter(Boolean).join('　');
    let tip='';
    if(item.kind==='archive')tip=!data.online?tr('记忆库暂不可用。恢复后请核对投递状态。'):
      item.state==='held'?tr('尚未确认入库。请核对权限与内容，再按原请求重试。'):tr('尚未确认入库。按原请求重试不会重复写入。');
    else if(incoming(item))tip=tr('查收后会清除双方的中转副本。请先保留需要的内容。');
    else if(sent(item))tip=tr('对方查收前，留言会一直保留在中转区。');
    else if(item.important||item.state==='expired')tip=tr('重要内容到期后仅提醒。可续期或手动删除。');
    if(tip){el('Note').hidden=false;el('Note').textContent=tip;}
    const preview=el('Preview');
    preview.textContent=(item.resumable?tr('本人可续接本条暂记。')+'\n\n':'')+(item.text||'');
    function action(id,label,klass,handler){
      const b=document.createElement('button');
      b.type='button';b.className=klass;b.textContent=label;b.id='transit'+id;
      b.onclick=handler||(()=>confirmAction(id.toLowerCase()));
      el('Foot').append(b);
      return b;
    }
    if(owner)action('Remove',tr('删除暂存'),'tr-remove');
    if(owner && item.expires && item.kind!=='archive')action('Extend',tr('续期'),'tr-soft');
    if(owner && ['context','draft'].includes(item.kind)) {
      action('Edit',tr('继续编辑'),'tr-soft',()=>compose('edit'));
      action('Archive',tr('送往记忆库'),'tr-go',()=>compose('archive'));
    }
    if(incoming(item))action('Reply',tr('回复'),'tr-soft',()=>compose('reply'));
    if(incoming(item))action('Ack',tr('查收留言'),'tr-go');
    if(owner&&item.kind==='archive'){
      const b=action('Retry',tr('重新投递'),'tr-go');
      if(!data.online){b.disabled=true;b.title=tr('记忆库恢复后，刷新再试');}
    }
    if(item.kind==='file'){
      let payload;
      try{payload=fileData(item);}catch{/* Invalid copies never get a download button. */}
      preview.textContent=item.filename||tr('临时文件');
      if(!payload)message(tr('当前文件无法取回，请保留暂存副本。'),true);
      else{
        const {name,type,bytes}=payload;
        if(['txt','md','csv','json'].includes(type)){
          const part=bytes.subarray(0,16384);
          try{
            const text=new TextDecoder('utf-8',{fatal:true}).decode(part,{stream:part.length<bytes.length});
            preview.textContent+='\n\n'+text+(part.length<bytes.length?'\n\n'+tr('仅显示开头部分，另存后可查看完整文件。'):'');
          }catch{preview.textContent+='\n\n'+tr('无法显示 UTF-8 文本预览，可另存后查看。');}
        }else preview.textContent+='\n\n'+tr('本机暂存仅保存文件副本，不会自动打开。');
        const download=action('Download',tr('另存文件'),'tr-go',()=>{
          if(!live())return;
          saveFile(item);
        });
        download.insertAdjacentHTML('afterbegin',icon('arrow'));
        if(owner && item.state==='stored' && data.hasArchive && window.Transit.keepFile){
          const button=action('Keep',tr('留到资料库'),'tr-go',async()=>{
            if(!live()||busy)return;
            const id=++turn;
            lock(true);
            try{
              const result=await window.Transit.keepFile(item.id);
              if(!live(id))return;
              lock(false);button.disabled=true;
              button.textContent=tr('已留存');
              message(result.duplicate?tr('原文件已在资料库。'):tr('已存入本人的资料库。可以单独删除暂存副本。'));
              window.dispatchEvent(new Event('transit-delivered'));
            }catch(error){
              if(live(id))message(error.message||tr('留存尚未确认，请保留暂存副本。'),true);
            }finally{if(live(id))lock(false);}
          });
        }
      }
    }
    el('Back').focus({preventScroll:true});
  }
  function compose(modeName='new') {
    const previous=selected;
    const old=modeName==='edit'?selected:null;
    if(!previous)lastScroll=el('List').scrollTop;
    let initial, requestId=crypto.randomUUID();
    const leave=toClose=>{
      const done=()=>{if(toClose)close();else if(previous)detail(previous);else list('New');};
      if(isDirty())confirmAction('discard',done);else done();
    };
    frame('compose',old?tr('继续编辑'):tr('新建暂存'),leave);
    el('Body').innerHTML=`
      <form id="transitForm" class="tr-content" autocomplete="off">
        <div class="tr-columns">
          <label>${esc('类型')}<select id="transitKind"></select></label>
          <label id="transitTo" hidden>${esc('收件人')}<select id="transitRecipient"></select></label>
          <label id="transitAs" hidden>${esc('存为')}<select id="transitNoteKind"><option value="待办">${esc('待办')}</option><option value="笔记">${esc('笔记')}</option></select></label>
        </div>
        <label id="transitUpload" hidden>${esc('临时文件')}<input id="transitFile" type="file" accept="${accept}"></label>
        <label>${esc('标题')}<input type="text" maxlength="90" id="transitTitle" placeholder="${esc('给这条暂存起个名字')}" required></label>
        <label id="transitWriting">${esc('正文')}<textarea id="transitText" placeholder="${DeskUI.candidate?esc('写下需要暂存的内容'):esc('请只填写合成内容')}" maxlength="4000" required></textarea></label>
        <label id="transitFlag"><input id="transitImportant" type="checkbox">${esc('标为重要，到期后仅提醒')}</label>
        <p id="transitPolicy"></p>
      </form>`;
    el('Foot').innerHTML='<button id="transitAbandon" type="button">'+esc('取消')+'</button><button class="tr-go" id="transitSave" form="transitForm" type="submit">'+esc('保存暂存')+'</button>';
    const fields=el('Form'), type=el('Kind'), title=el('Title'), text=el('Text'), file=el('File');
    const recipient=el('Recipient'), flag=el('Important'), note=el('NoteKind');
    for(const [key,value] of Object.entries(kinds)){
      if(key==='message'&&!Object.keys(data.labels).some(a=>a!==data.alias))continue;
      type.add(option(value,key));
    }
    for(const [key,value] of Object.entries(data.labels))if(key!==data.alias)recipient.add(option(value,key));
    if(previous){
      type.disabled=true;
      if(modeName==='reply'){
        type.value='message';
        recipient.value=previous.owner;
        title.value=tr('回复 {title}',{title:previous.title}).slice(0,90);
      }else {
        type.value=old?previous.kind:'archive';
        title.value=previous.title;text.value=previous.text;flag.checked=!!previous.important;
        if(!old)note.value='笔记';
      }
    }
    const snapshot=()=>[type.value,title.value,text.value,file.value,recipient.value,flag.checked,note.value];
    const isDirty=()=>snapshot().some((v,i)=>v!==initial[i]);
    function mode(){
      const v=type.value;
      el('To').hidden=v!=='message';
      el('As').hidden=v!=='archive';
      el('Upload').hidden=v!=='file';
      file.required=v==='file';
      el('Writing').hidden=v==='file';
      text.required=v!=='file';
      el('Flag').hidden=v==='message'||v==='archive';
      el('Save').textContent=old?tr('保存修改'):v==='archive'?tr('提交到记忆库'):v==='message'?tr('发送留言'):tr('保存暂存');
      el('Policy').textContent={
        draft:tr('保留 30 天，可随时回来继续编辑。'),context:old?.resumable?tr('保存修改后只留在暂存区，助手不再自动续接。'):tr('保留 7 天，适合记录任务进度和下一步。'),
        file:(DeskUI.candidate?tr('副本保留 7 天。请选择 4 MiB 以内的文件。'):tr('副本保留 7 天。请选择 4 MiB 以内的合成文件。'))+
          ' '+tr('支持 TXT、MD、JSON、CSV、PNG、JPG、JPEG、WEBP、PDF、DOCX、XLSX。'),
        message:tr('只发给选定的成员。30 天未查收会提醒，查收后清除中转副本。'),
        archive:data.online?tr('提交后会按当前身份写入个人记忆库。'):tr('记忆库暂不可用。提交后先暂存，恢复后请核对投递状态。')
      }[v];
      if(modeName==='archive')el('Policy').textContent+=' '+tr('原暂存将保留。');
      message();
    }
    fields.oninput=()=>{requestId=crypto.randomUUID();message();};
    type.onchange=mode;
    file.onchange=()=>{if(file.files[0]&&!title.value)title.value=file.files[0].name.slice(0,90);};
    el('Abandon').onclick=()=>leave(false);
    fields.onsubmit=event=>{
      event.preventDefault();
      if(busy)return;
      const args={request_id:requestId,title:title.value.trim()};
      if(!args.title)return message(tr('请输入标题。'),true);
      if(!old)args.kind=type.value;
      if(type.value!=='file'){
        if(!text.value.trim())return message(tr('请输入正文。'),true);
        args.text=text.value;
      }
      if(type.value==='message')args.recipient=recipient.value;
      else if(type.value==='archive')args.note_kind=note.value;
      else args.important=flag.checked;
      const chosen=type.value==='file'?file.files[0]:null;
      if(chosen){
        if(!chosen.size||chosen.size>4*1024*1024)return message(tr('请选择非空且不超过 4 MiB 的文件。'),true);
        if(!chosen.name.includes('.')||!Object.hasOwn(formats,fileType(chosen.name)))return message(tr('暂不支持这个文件类型。'),true);
        args.filename=chosen.name;
      }
      submit(old?{action:'revise',id:old.id,rev:old.rev,args}:{action:'put',args},chosen);
    };
    mode();initial=snapshot();
    (previous?text:title).focus({preventScroll:true});
  }

  function confirmAction(action,discard) {
    const row=selected;
    const names={
      sweep:[tr('清理已到期的普通暂存？'),tr('只清理当前身份已到期的普通副本。重要内容、未查收的留言和待入库请求会保留。'),tr('确认清理')],
      discard:[tr('放弃本次编辑？'),tr('尚未保存的改动会丢失。'),tr('放弃修改')],
      remove:[tr('删除这条暂存？'),row?.kind==='archive'?tr('只移除中转请求。已写入记忆库的内容不会撤回。'):row?.kind==='message'?tr('删除后对方将无法再查收。'):tr('暂存副本删除后不能恢复。'),tr('确认删除')],
      retry:[tr('重新投递到记忆库？'),tr('按原请求核对当前权限和入库回执，避免重复写入。'),tr('确认投递')],
      extend:[tr('延长保留时间？'),row?.kind==='file'||row?.kind==='context'?tr('本条暂存将续期 7 天。'):tr('本条暂存将续期 30 天。'),tr('确认续期')],
      ack:[tr('确认查收这条留言？'),tr('查收后双方都无法再查看中转副本，请先保留需要的内容。'),tr('确认查收')]
    };
    const [title,hint,call]=names[action];
    const earlier=document.activeElement;
    const prompt=document.createElement('div');
    prompt.id='transitQuestion';
    prompt.innerHTML='<h3 id="trConfirmHeading"></h3><strong></strong><p></p><div><button id="transitCancel">'+esc('取消')+'</button><button id="transitConfirm" class="tr-go"></button></div>';
    prompt.querySelector('h3').textContent=title;
    prompt.querySelector('p').textContent=hint;
    prompt.querySelector('strong').textContent=row?.title||'';
    const original=pageBack, prev=view;
    const prior=Array.from(modal.children);
    prior.forEach(node=>node.inert=true);
    const hide=()=>{
      prompt.remove();
      prior.forEach(node=>node.inert=false);
      modal.setAttribute('aria-labelledby','trHeading');
      if(earlier?.isConnected)earlier.focus({preventScroll:true});
      view=prev;pageBack=original;
    };
    view='confirm';pageBack=hide;
    modal.setAttribute('aria-labelledby','trConfirmHeading');
    modal.append(prompt);
    const confirm=el('Confirm');
    confirm.textContent=call;
    if(['remove','discard'].includes(action))confirm.classList.add('tr-warn');
    confirm.onclick=()=>{
      hide();
      if(discard)discard();
      else submit(action==='sweep'?{action}:{action,id:row.id,confirm:true});
    };
    el('Cancel').onclick=hide;
    el('Cancel').focus();
  }
  async function submit(body,file) {
    if(!live()||busy)return;
    const id=++turn;
    lock(true);
    message(tr('正在核对操作，请稍候…'));
    try{
      if(file){
        const bytes=new Uint8Array(await file.arrayBuffer());
        if(!live(id))return;
        let binary='';
        for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
        body.args.content=btoa(binary);
      }
      const result=await request(body);
      if(!live(id))return;
      if(result.state==='delivered')window.dispatchEvent(new Event('transit-delivered'));
      const statuses={sweep:tr('已清理 {count} 条到期暂存。',{count:result.removed}),ack:tr('已查收，中转副本已清除。'),remove:tr('已移除暂存副本。'),extend:tr('保留期已更新。'),revise:tr('暂存内容已更新。')};
      const notice=statuses[body.action]||({
        delivered:tr('已写入记忆库。'),pending:tr('已暂存，等待处理。'),held:tr('已保留，请在待核对中查看。'),received:tr('这条留言已查收。'),stored:tr('已保存到本机暂存区。')
      }[result.state]||tr('操作已返回，请核对列表。'));
      if(body.action==='put'){kind='';filter='all';lastScroll=0;}
      changed.postMessage('refresh');
      lock(false);
      await load(notice);
    }catch(error){
      if(!live(id))return;
      if(error.status===401||error.status===403)fail(error);
      else message(error.status?error.message:tr('操作结果未确认，请先核对。重试时请保持原内容。'),true);
    }finally{if(live(id))lock(false);}
  }
})();
