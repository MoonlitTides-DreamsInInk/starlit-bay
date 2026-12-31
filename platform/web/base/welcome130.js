// SPDX-License-Identifier: MPL-2.0
(() => {
  'use strict';
  const {lang,api,t,change,english}=window.BayI18n;
  const tr=(k,p)=>t('quick',k,p);
  const ids=['archive-room','exchange','collaboration','memory'];
  const names=['档案室','交流','协作','记忆库'];
  const descriptions=['整理对话和资料，查找原话与出处','私聊、群聊与项目讨论','分派任务，提交和复核成果','记录偏好和约定，续接待办'];
  const marks=[
    'M3 4l9 3 9-3v15l-9 3-9-3z M12 7v15',
    'M21 11a9 8 0 0 1-12 7.6L3 21l1.6-5A9 8 0 1 1 21 11M8 9h8M8 13h5',
    'M8 5H5a2 2 0 0 0-2 2v13h18V7a2 2 0 0 0-2-2h-3M8 3h8v4H8zM8 13l3 3 5-5',
    'm12 3 10 5-10 5L2 8z M2 12l10 5 10-5 M2 16l10 5 10-5'
  ];
  const icon=i=>'<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="'+marks[i]+'"/></svg>';
  function node(tag,cls='',text=''){
    const e=document.createElement(tag);if(cls)e.className=cls;if(text)e.textContent=text;return e;
  }
  function button(id,cls,label,callback){
    const b=node('button',cls,label);b.type='button';b.id=id;b.onclick=callback;return b;
  }
  let popup,busy=false,checking=false,turn=0,poll=null,info=null,added=false;
  let status,rows,install,example,exampleHint,finish,skip,more,language,aside,launch;
  const starting=state=>['starting','stopping','recovering'].includes(state);
  const freshDemo=row=>!window.DeskUI.candidate && row?.synthetic===true && row.demoAvailable===true &&
    !row.missing.length && ids.every(mid=>row.states[mid]==='enabled');
  const stateText={disabled:'已停用',failed:'启动失败',enabled:'已启用',uninstalled:'待安装',
    unavailable:'待安装',starting:'启动中',stopping:'停用中',recovering:'恢复中'};
  function message(text,warning=false){
    status.textContent=text;status.classList.toggle('qs-alert',warning);
  }
  function controls(lock){
    busy=lock;
    for(const el of popup.querySelectorAll('button'))el.disabled=lock;
    popup.setAttribute('aria-busy',String(lock));
  }
  function clear(){
    clearTimeout(poll);turn++;info=null;checking=false;busy=false;
  }
  async function close(dest){
    if(busy||!popup.open)return;
    controls(true);
    try{await api('first130',{action:'dismiss'});}
    catch{
      message(tr('下次启动可能再次显示向导。'),true);
    }
    if(added || dest==='desk'){
      // Keep the modal up until WebView swaps the document. Closing it first
      // lets module refresh handlers navigate a second time during the swap.
      clearTimeout(poll);turn++;
      location.replace('/');
      return;
    }
    clear();popup.close();
  }
  function build(){
    popup=node('dialog');popup.id='bayStart130';
    popup.setAttribute('aria-labelledby','qsTitle');
    const top=node('section','qs-hero');
    const head=node('div','qs-top');
    const brand=node('span','qs-brand',tr('幻星湾')+'   /   1.2.1');
    language=node('div','qs-language');
    for(const [code,label] of [['zh-CN','简体中文'],['en','English']]){
      const b=button('qsLang-'+code,'',label,()=>change(code));
      b.dataset.bayLanguage='';b.lang=code;b.setAttribute('aria-pressed',String(lang===code));
      language.append(b);
    }
    head.append(brand,language);
    const h=node('h1','',tr('欢迎来到幻星湾'));h.id='qsTitle';
    const sub=node('p','',tr('从一张书桌开始，让记忆、对话和任务彼此相连。'));
    top.append(head,h,sub);
    const main=node('section','qs-content');
    if(!window.DeskUI.candidate){
      launch=node('section','qs-example qs-launch');launch.hidden=true;
      const copy=node('div');
      const hint=node('p','',tr('四个模块已安装。可添加虚构对话、记忆和任务，也可直接进入空白书桌。'));
      hint.id='qsDemoHint';
      copy.append(node('strong','',tr('北岸地图 · 合成示例')),hint);
      const run=button('qsTryDemo','qs-main',tr('一键体验'),tryDemo);
      run.disabled=true;
      run.setAttribute('aria-describedby',hint.id);
      launch.append(copy,run);
      main.append(launch);
    }
    const line=node('div','qs-line');
    const h2=node('h2','',tr('初始模块'));
    install=button('qsInstall','qs-main',tr('一键安装'),doInstall);
    install.hidden=true;
    line.append(h2,install);
    const list=node('ul','qs-list');
    rows=ids.map((id,i)=>{
      const li=node('li');li.dataset.id=id;
      const badge=node('span','qs-symbol');badge.innerHTML=icon(i);
      const texts=node('div');texts.append(node('strong','',tr(names[i])),node('p','',tr(descriptions[i])));
      const label=node('small','qs-tag');li.append(badge,texts,label);list.append(li);return label;
    });
    const policy=node('p','qs-policy',tr('四个模块默认安装，可在模块管理中分别停用或卸载。'));
    aside=node('section','qs-example');
    const body=node('div');
    exampleHint=node('p');
    body.append(node('strong','',tr('试一份合成示例')),exampleHint);
    example=button('qsExample','qs-outline',tr('北岸地图'),showConfirmation);
    aside.append(body,example);
    status=node('div','qs-status');status.setAttribute('role','status');
    const bottom=node('div','qs-bottom');
    skip=button('qsSkip','',tr('暂时跳过'),()=>close('skip'));
    more=button('qsRefresh','',tr('刷新'),()=>refresh());
    finish=button('qsDesk','qs-main',tr('进入书桌'),()=>close('desk'));
    bottom.append(skip,more,finish);
    main.append(line,list,policy,aside,status,bottom);
    popup.append(top,main);document.body.append(popup);
    popup.oncancel=e=>{e.preventDefault();close('skip');};
    popup.onkeydown=e=>{if(e.key==='Escape')e.stopPropagation();};
    window.DeskUI.dismissOutside(popup,()=>!busy,()=>close('skip'));
    popup.onclose=()=>{if(!popup.open)clear();};
  }
  function showConfirmation(){
    if(!info||busy||example.disabled)return;
    const dialog=node('dialog','bayLanguageWarning qs-confirm');
    dialog.id='qsConsent';
    dialog.append(node('h2','',tr('添加北岸地图示例？')),
      node('p','',tr('将向这份空白合成体验添加虚构对话、记忆和项目任务。示例会随本目录保留，切换语言不会改写内容。')));
    const bar=node('div','qs-confirm-buttons');
    bar.append(button('qsCancel','',tr('取消'),()=>dialog.close()),button('qsConfirm','qs-main',tr('确认添加'),async()=>{
      dialog.close();
      controls(true);message(tr('正在准备北岸地图…'));
      try{
        const result=await api('example130',{action:'create',lang:info.sampleLang || lang,confirm:true});
        if(result.state==='complete')added=true;
        await refresh();
      }catch{await recover(tr('示例未确认完成，请刷新核对。'));}
    }));
    dialog.append(bar);document.body.append(dialog);dialog.onclose=()=>dialog.remove();
    dialog.showModal();window.DeskUI.dismissOutside(dialog);
  }
  function badges(row){
    for (const [i,label] of rows.entries()){
      const state=row.states[ids[i]];
      label.textContent=tr(stateText[state]||'待核对');label.dataset.mode=state;
    }
  }
  function showState(row){
    info=row;
    badges(row);
    const fresh=freshDemo(row);
    if(launch){launch.hidden=!fresh;launch.querySelector('button').disabled=true;}
    install.className=fresh?'qs-outline':'qs-main';
    install.hidden=!row.missing.length;install.disabled=busy||!row.missing.length;
    const all=ids.every(mid=>row.states[mid]==='enabled');
    aside.hidden=fresh||!row.synthetic;
    exampleHint.textContent=all?tr('从灯塔旁的一段对话，追到地图上的标注和两项任务。'):tr('启用四个模块后，可用虚构对话、记忆和任务体验完整流程。');
    finish.hidden=!ids.some(mid=>row.states[mid]==='enabled');
    skip.textContent=tr(finish.hidden?'暂时跳过':'关闭');
    example.disabled=true;
    example.textContent=tr('北岸地图');
    if(ids.some(mid=>starting(row.states[mid]))){
      message(tr('模块正在启动…'));poll=setTimeout(refresh,1100);
    }else if(all){
      message(tr('四个模块已就绪，可以进入书桌。'));
    }else if(row.missing.length){
      message(tr('也可以跳过，稍后在模块管理中单独安装。'));
    }else{
      message(tr('请在模块管理中检查尚未启用的模块。'));
    }
    return all;
  }
  async function refresh(automatic=false){
    if(checking===true)return;
    const ticket=++turn;
    clearTimeout(poll);checking=true;
    try{
      const row=await api('first130',{action:'status'});
      if(ticket!==turn)return;
      if(automatic && (!row.first || document.querySelector('dialog[open]')))return;
      if(!popup)build();
      if(!popup.open)popup.showModal();
      controls(false);
      if(!showState(row)||!row.synthetic)return;
      const s=await api('example130',{action:'status'});
      if(ticket!==turn||!popup.open)return;
      info.sampleLang=s.lang;
      if(s.state!=='ready' && launch){launch.hidden=true;aside.hidden=false;}
      if(s.state==='ready'){
        if(launch)launch.querySelector('button').disabled=false;
        example.disabled=false;message(tr('示例仅写入空白合成体验，随时可跳过。'));
      }else if(s.state==='complete'){
        example.textContent=tr('已添加');
        message(tr('打开交流或协作，查看「{title}」。',{title:s.title}));
      }else if(s.state==='partial'){
        example.disabled=false;example.textContent=tr('继续添加');
        message(tr('上次添加尚未完成，继续时将沿用原有语言。'));
      }else if(s.state==='occupied'){
        message(tr('已有资料。请用另一份全新解压的体验包试用示例。'));
      }else message(tr('请核对四个模块的版本和运行状态。'));
    }catch{
      if(popup?.open && ticket===turn)showError(tr('无法核对当前状态，请刷新重试。'));
    }finally{if(ticket===turn)checking=false;}
  }
  function showError(text){
    info=null;
    if(launch)launch.hidden=true;
    controls(false);install.disabled=example.disabled=true;message(text,true);
  }
  async function recover(text){
    await refresh();
    if(popup.open)message(text,true);
  }
  function installed(row){
    added=added||!!row.installed.length;
    for(const mid of row.installed)window.DesktopModules?.changed?.(mid);
  }
  async function tryDemo(){
    if(busy||checking||!popup.open||!freshDemo(info))return;
    const ticket=++turn;
    clearTimeout(poll);
    controls(true);
    message(tr('正在核对模块…'));
    let adding=false;
    try{
      let row=await api('first130',{action:'status'});
      if(ticket!==turn||!popup.open)return;
      installed(row);
      const deadline=performance.now()+90000;
      // Installation commits before the shared record service is ready.
      // Poll only status. Never repeat a write after an uncertain response.
      while(true){
        if(!row.synthetic||row.missing.length)throw Error();
        badges(row);
        if(ids.every(mid=>row.states[mid]==='enabled'))break;
        if(ids.some(mid=>row.states[mid]!=='enabled'&&!starting(row.states[mid])) ||
           performance.now()>=deadline)throw Error();
        message(tr('模块正在启动…'));
        await new Promise(resolve=>setTimeout(resolve,500));
        if(ticket!==turn||!popup.open)return;
        row=await api('first130',{action:'status'});
        if(ticket!==turn||!popup.open)return;
      }
      adding=true;
      message(tr('正在准备北岸地图…'));
      // The existing owner-only sample API checks for an empty demo under
      // its own locks and keeps the original language and receipts on resume.
      const sample=await api('example130',{action:'create',lang,confirm:true});
      if(ticket!==turn||!popup.open)return;
      if(sample.state!=='complete'){
        await refresh();
        return;
      }
      added=true;
      busy=false;
      await close('desk');
    }catch{
      if(ticket===turn&&popup.open)await recover(adding?tr('示例未确认完成，请刷新核对。'):
        tr('安装未确认完成。请核对模块包与已安装状态，再补装缺失项。'));
    }
  }
  async function doInstall(){
    if(busy || checking || !info?.missing?.length)return;
    controls(true);
    message(tr('正在核验并安装随附模块…'));
    try{
      const row=await api('first130',{action:'install',missing:info.missing,confirm:true});
      installed(row);
      await refresh();
    }catch{
      await recover(tr('安装未确认完成。请核对模块包与已安装状态，再补装缺失项。'));
    }
  }
  function open(){
    if(!popup)build();
    if(popup.open)return;
    added=false;checking=false;turn++;
    if(launch)launch.hidden=true;
    controls(false);install.disabled=example.disabled=true;install.hidden=aside.hidden=finish.hidden=true;
    if(launch)launch.querySelector('button').disabled=true;
    message(tr('正在核对模块…'));
    popup.showModal();refresh();
  }
  window.BayWelcome=Object.freeze({
    open,
    auto:data=>{
      if(data.alias==='star' && ids.every(id=>['uninstalled','unavailable'].includes(
          data.modules.find(m=>m.id===id)?.status))) refresh(true);
    }
  });
  document.addEventListener('DOMContentLoaded',()=>{
    if(sessionStorage.getItem('bay.quick.reopen')==='1'){
      sessionStorage.removeItem('bay.quick.reopen');open();
    }else if(document.documentElement.dataset.beginDemo==='1')refresh(true);
  },{once:true});
})();
