// SPDX-License-Identifier: MPL-2.0
// Loaded before the shell or a module. Only explicit UI keys are translated.
(() => {
  'use strict';
  const dictionaries = JSON.parse(/*TABLES*/"{}");
  const root = document.documentElement;
  const lang = root.lang = root.dataset.uiLang === 'en' ? 'en' : 'zh-CN';
  const english = lang === 'en';
  function t(scope, key, values) {
    if (typeof key !== 'string') return key;
    const table = english && Object.hasOwn(dictionaries,scope) && dictionaries[scope];
    const result = table && Object.hasOwn(table,key) && typeof table[key]==='string' ? table[key] : key;
    return values == null ? result : result.replace(/\{([A-Za-z0-9_]+)\}/g,
      (whole,k)=>Object.hasOwn(values,k) ? String(values[k]) : whole);
  }
  const tr = (text, values) => t('quick',text,values);
  // HTML keys belong to the closest explicit scope. Do not walk arbitrary text,
  // translate user records or change option values used by the service protocol.
  function localize(el) {
    const scope=el.closest('[data-i18n-scope]')?.dataset.i18nScope || 'base';
    if (el.hasAttribute('data-i18n')) {
      if (el.tagName==='OPTION' && !el.hasAttribute('value')) el.value=el.textContent;
      el.textContent=t(scope,el.dataset.i18n || el.textContent);
    }
    for(const k of ['aria-label','title','placeholder','alt']) {
      const key=el.getAttribute('data-i18n-'+k);
      if(key!==null) el.setAttribute(k,t(scope,key || el.getAttribute(k)));
    }
  }
  const attrs='[data-i18n],[data-i18n-title],[data-i18n-placeholder],[data-i18n-aria-label],[data-i18n-alt]';
  if (english) document.querySelectorAll(attrs).forEach(localize);

  async function api(op,fields) {
    const ticket=sessionStorage.getItem('arc.session');
    if(!/^[a-f0-9]{64}$/.test(ticket || ''))throw Error('inactive');
    const ctrl=new AbortController();
    const alarm=setTimeout(()=>ctrl.abort(),fields.action==='status'?20000:120000);
    try{
      const res=await fetch('/api',{method:'POST',cache:'no-store',signal:ctrl.signal,
        headers:{'Content-Type':'application/json','X-Archive':ticket},
        body:JSON.stringify({...fields,op})});
      const reply=await res.json();
      if(!res.ok) throw Object.assign(Error(reply.error || ''),{status:res.status});
      return reply;
    } finally {clearTimeout(alarm);}
  }
  function saveLanguage(next) {
    const bridge=window.chrome?.webview;
    if(!bridge) return api('first130',{action:'language',lang:next});
    return new Promise((resolve,reject)=>{
      function finish(ok) {
        clearTimeout(limit);
        bridge.removeEventListener('message',handle);
        if(ok)resolve();else reject(Error('language'));
      }
      function handle(event) {
        if(event.data==='language:saved:'+next)finish(true);
        else if(event.data==='language:error')finish(false);
      }
      const limit=setTimeout(()=>finish(false),6000);
      bridge.addEventListener('message',handle);
      try{bridge.postMessage('language:'+next);}catch{finish(false);}
    });
  }
  // Pre-populated fields (including hidden module and search filters) are not
  // drafts. Track actual edits and the module-specific off-screen composers.
  const touched=new WeakSet();
  document.addEventListener('input',event=>{
    const input=event.target;
    if(input.matches?.('textarea,input:not([type=hidden]):not([type=checkbox]):not([type=radio])'))
      touched.add(input);
  },true);
  let switching=false;
  async function change(next) {
    if(switching || next===lang || !['zh-CN','en'].includes(next))return;
    const quick=document.getElementById('bayStart130');
    const open=!!quick?.open;
    const dirty=window.bayModulesHasDraft?.() || window.hubHasDraft?.() ||
      Array.from(document.querySelectorAll('textarea:not([readonly]),input:not([readonly])'))
        .some(input=>touched.has(input) && input.value && input.value!==input.defaultValue && input.getClientRects().length);
    if(dirty || document.querySelector('dialog[open]:not(#bayStart130):not(#desktopModulePanel)')) {
      const warn=document.createElement('dialog');
      warn.className='bayLanguageWarning';
      const message=document.createElement('p');
      message.textContent=tr('请先保存草稿并关闭编辑窗口，再切换语言。');
      const ok=document.createElement('button');
      ok.type='button';ok.textContent=tr('知道了');ok.onclick=()=>warn.close();
      warn.append(message,ok);document.body.append(warn);
      warn.onclose=()=>warn.remove();warn.showModal();return;
    }
    switching=true;
    document.querySelectorAll('[data-bay-language]').forEach(b=>b.disabled=true);
    try {
      await saveLanguage(next);
      if(open) sessionStorage.setItem('bay.quick.reopen','1');
      location.reload();
    } catch {
      switching=false;
      document.querySelectorAll('[data-bay-language]').forEach(b=>b.disabled=false);
      const tip=document.createElement('div');
      tip.setAttribute('role','alert');tip.className='bayLanguageNotice';
      tip.textContent=tr('语言设置未保存，请检查本机缓存目录。');
      (open?quick:document.body).append(tip);setTimeout(()=>tip.remove(),5000);
    }
  }
  const apiObj=Object.freeze({t,lang,english,change,api,
    has:scope=>Object.hasOwn(dictionaries,scope)});
  Object.defineProperty(window,'BayI18n',{value:apiObj,configurable:false});
  const bar=document.querySelector('#baseDesk>header,#hubBar,#shell main>header');
  if (!bar)return;
  const b=document.createElement('button');
  b.type='button';b.id='bayLanguage';b.dataset.bayLanguage='';
  b.lang=english?'zh-CN':'en';
  b.title=english?'Switch to Simplified Chinese':'切换至英文';
  b.setAttribute('aria-label',b.title);
  b.textContent=english?'中文':'English';
  b.addEventListener('click',()=>change(english?'zh-CN':'en'));
  bar.insertBefore(b,bar.querySelector('#noticeHost')||null);
})();
