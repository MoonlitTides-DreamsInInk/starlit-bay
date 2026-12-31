(() => {
  'use strict';
  // A modal owns its own edit, busy and cancellation policy. Only a complete
  // primary click on that modal's backdrop may invoke it.
  function dismissOutside(dialog, allowed = () => true, dismiss = () => dialog.close()) {
    let press;
    const outside = e => {
      if (e.target !== dialog || !dialog.open) return false;
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX >= r.right || e.clientY < r.top || e.clientY >= r.bottom;
    };
    const reset = () => { press = null; };
    const moved = e => Math.hypot(e.clientX - press.x, e.clientY - press.y) > 9;
    dialog.addEventListener('pointerdown', e => {
      press = e.button === 0 && e.isPrimary && outside(e) && allowed()
        ? {id:e.pointerId, x:e.clientX, y:e.clientY} : null;
    }, true);
    dialog.addEventListener('pointermove', e => {
      if (press && (e.pointerId !== press.id || moved(e))) reset();
    }, {capture:true, passive:true});
    dialog.addEventListener('pointercancel', reset, true);
    dialog.addEventListener('close', reset);
    dialog.addEventListener('click', e => {
      const click = press && e.button === 0 && !moved(e) && outside(e) &&
        (e.pointerId == null || e.pointerId === press.id);
      reset();
      if (!click || !allowed()) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      dismiss();
    }, true);
  }
  // Classify blank forms by actual edits, including select-only and IME input.
  const edited = new WeakSet();
  function rememberEdit(e) { if (e.target.form) edited.add(e.target.form); }
  for (const type of ['input','change','compositionstart']) {
    document.addEventListener(type, rememberEdit, true);
  }
  document.addEventListener('reset', e => edited.delete(e.target), true);
  // The server marks the document on delivery. Query parameters and storage
  // never select an edition or grant access to another member.
  const candidate = document.documentElement.dataset.edition === 'candidate';
  function sameEdition(data) {
    return candidate ? data.formal === true && data.synthetic === false : data.formal !== true;
  }
  window.DeskUI = Object.freeze({dismissOutside, edited:form => edited.has(form), candidate, sameEdition});

  // Capture also reaches nested lists and dialogs created after startup.
  const timers = new WeakMap();
  function reveal(node) {
    if (!node || !node.isConnected) return;
    clearTimeout(timers.get(node));
    if (node.dataset.ldcScroll !== 'on') node.dataset.ldcScroll = 'on';
    timers.set(node, setTimeout(() => {
      node.dataset.ldcScroll = 'fade';
      timers.set(node, setTimeout(() => {
        delete node.dataset.ldcScroll;
        timers.delete(node);
      }, 240));
    }, 750));
  }
  document.addEventListener('scroll', e => {
    const node = e.target === document ? document.scrollingElement : e.target;
    if (node instanceof HTMLElement) reveal(node);
  }, {capture:true, passive:true});

  // Include the document scrollport as well as horizontal and nested ones.
  let next;
  document.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse' || e.buttons) return;
    const scheduled = !!next;
    next = {target:e.target, x:e.clientX, y:e.clientY};
    if (scheduled) return;
    requestAnimationFrame(() => {
      const {target,x,y} = next;
      next = null;
      for (let node = target; node; node = node.parentElement) {
        if (!(node instanceof HTMLElement)) continue;
        const root = node === document.scrollingElement;
        const vertical = node.scrollHeight > node.clientHeight;
        const horizontal = node.scrollWidth > node.clientWidth;
        if (vertical || horizontal) {
          const r = root ? {left:0, top:0, right:innerWidth, bottom:innerHeight} : node.getBoundingClientRect();
          if (x >= r.left && x < r.right && y >= r.top && y < r.bottom) {
            const edgeY = vertical && x >= r.right - 20;
            const edgeX = horizontal && y >= r.bottom - 20;
            if (edgeY || edgeX) {
              const style = getComputedStyle(node);
              const scrollable = v => v === 'auto' || v === 'scroll' || (root && v === 'visible');
              if ((edgeY && scrollable(style.overflowY)) || (edgeX && scrollable(style.overflowX))) {
                reveal(node);
                return;
              }
            }
          }
        }
        if (node instanceof HTMLDialogElement) break;
      }
    });
  }, {passive:true, capture:true});
  document.documentElement.classList.add('ldc-scroll');
})();

(() => {
  'use strict';
  const tr = (key, values) => window.BayI18n.t('base', key, values);
  const host=window.chrome?.webview, header=document.querySelector('header');
  if(!host || !header || window!==window.top)return;
  const strip=document.createElement('div');
  strip.className='window-actions';
  const actions={min:[tr('最小化'),'M3 8h10'],max:[tr('最大化'),'M3 3h10v10H3Z'],close:[tr('关闭窗口'),'M3 3l10 10 M13 3 3 13']};
  for (const [action,[title,path]] of Object.entries(actions)){
    const b=document.createElement('button');
    b.type='button';b.title=action==='close'?tr('关闭窗口（最后一个窗口收起到托盘，保持登录）'):title;b.setAttribute('aria-label', title);
    b.dataset.frame=action;
    b.innerHTML='<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.1" aria-hidden="true"><path d="'+path+'"/></svg>';
    b.addEventListener('click',ev=>{ev.stopPropagation();host.postMessage('frame:'+action)});
    strip.append(b);
  }
  header.append(strip);
  window.ldcWindowState=max=>{
    document.documentElement.classList.add('integrated');
    const b=strip.querySelector('[data-frame=max]');
    b.title=max?tr('向下还原'):tr('最大化');b.setAttribute('aria-label',b.title);
    b.querySelector('path').setAttribute('d',max?'M3 5h8v8H3Z M5 5V3h8v8h-2':actions.max[1]);
  };
  host.postMessage('frame:ready');
})();
