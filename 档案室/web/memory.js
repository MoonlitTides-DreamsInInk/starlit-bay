(() => {
  'use strict';
  // This module keeps only the current window's authorized snapshot, never private text on disk.
  const dialog = document.getElementById('memoryDialog');
  const layers = {all:'全部记忆',instant:'即时暂存',recent:'近期',long:'长期',core:'核心',original:'原始档案'};
  const scopes = {mine:'私人记忆',shared:'共同摘要',project:'项目摘要'};
  const week = 7 * 24 * 60 * 60 * 1000;
  let data = null, page = null, scope = 'mine', layer = 'all', tag = '', owner = 'all', project = '';
  let channelTransit = null;
  const writable = () => canWrite && data?.writable === true;
  const name = alias => Library.labels()[alias] || '当前成员';
  const mine = x => x.owner === Library.alias();
  const originals = () => layer === 'original';
  const inSummaries = () => view === 'mem' && scope !== 'mine';
  const searchHint = () => scope === 'members' ? members.searchHint() :
    scope === 'project' ? '搜索项目名、摘要标题或正文…' : '搜索共同摘要的标题或正文…';
  const privateSearch = () => scope === 'mine' && !['original','instant'].includes(layer);
  const standalone = () => !Library.isSearch() && (
    view === 'mem' && (scope !== 'mine' || layer === 'instant') ||
    !data && ['favorite','tags'].includes(view)
  );
  const recent = x => x.status === 'live' && x.at >= Date.now() - week;
  const label = (x,m) => m.layer === 'recent' && !recent(x) ? '普通记忆' :
    m.layer === 'original' ? layers.original : layers[m.layer]+'记忆';
  const openShare = id => data?.shared.find(x => x.id === id);

  function reset(k,t) {
    members.reset();
    scope = k === 'mem' && (Object.hasOwn(scopes,t) || t==='members' && members.admin()) ? t : 'mine';
    layer = k === 'mem' && Object.hasOwn(layers,t) ? t : 'all';
    tag = k === 'tags' ? t : '';
    owner = 'all';
    project = '';
  }
  function clear() {
    data = null;
    members.accept(null);
    reset();
    dismiss();
    channelTransit?.close();
    channelTransit = null;
  }
  async function load() {
    try {
      const [state,access] = await Promise.all([api('memory',{action:'list'}),members.status()]);
      if (state?.marks && Array.isArray(state.shared) && Array.isArray(state.instant)) return {...state,access};
    } catch { /* The private library and authorized source records are independently usable. */ }
    return null;
  }
  function mark(x) {
    const m = data?.marks[x.id];
    return x.status !== 'paused' && m?.version === x.version ? m : null;
  }
  function accept(state) {
    const previous = data;
    data = state;
    members.accept(state?.access);
    if (!channelTransit) {
      channelTransit = new BroadcastChannel('ldc-transit-05');
      channelTransit.onmessage = e => { if (e.data === 'refresh') reconcile(); };
    }
    // Any open detail may have lost access or changed version in a different window.
    if (page && page.mode !== 'settings') {
      const share = page.share, record = page.record;
      const stale = !state || page.editing && !writable()
        || share && openShare(share.id)?.rev !== share.rev
        || record && (mark(record)?.rev !== page.rev ||
          !all.some(x => x.id === record.id && x.version === record.version && x.status === record.status));
      if (stale) {
        dismiss();
        toast('内容或授权已变动，请重新打开核对。');
      } else if (page.mode === 'read' && previous?.writable !== state.writable) {
        readShare(openShare(share.id));
      }
    }
    if (viewer.open && focusDoc) {
      const old = viewer.querySelector('.memory-strip');
      if (old) {
        const focused = old.contains(document.activeElement) ? document.activeElement.dataset.memory : '';
        old.outerHTML = detail(focusDoc);
        if (focused) viewer.querySelector(`[data-memory="${CSS.escape(focused)}"]`)?.focus({preventScroll:true});
      }
    }
    const preview = $('#agentPanel');
    if (preview.open) {
      const stale = [...preview.querySelectorAll('[data-key]')].some(b => {
        const id = b.dataset.key;
        if (b.dataset.memory === 'open-instant') return !state?.instant.some(x => x.id === id && x.resumable);
        const record = all.find(x => x.id === id);
        if (!record || record.status !== 'live' || b.dataset.version && record.version !== b.dataset.version) return true;
        return b.dataset.lib === 'pilotOpen' && previous?.marks[id]?.layer !== state?.marks[id]?.layer;
      });
      if (stale) {
        preview.close();
        preview.replaceChildren();
        toast('续接内容已变动，请重新读取。');
      }
    }
    if (project && !state?.shared.some(x => x.scope === 'project' && x.project === project)) project = '';
  }
  function keepFocus() {
    const control = document.activeElement;
    if (!control?.closest('#memoryBar,#views,#shortcuts,#board,#searchbar')) return;
    const attr = ['scope','layer','owner','tag','view','memory','filter'].find(k => control.dataset[k] !== undefined);
    if (!attr) return;
    const selector = ['key',attr].filter(k => control.dataset[k] !== undefined)
      .map(k => `[data-${k}="${CSS.escape(control.dataset[k])}"]`).join('');
    queueMicrotask(() => {
      if (control.isConnected || document.activeElement !== document.body) return;
      $('#shell button'+selector)?.focus({preventScroll:true});
    });
  }
  function visible() {
    if (view === 'mem') {
      return all.filter(x => {
        if (x.status === 'paused') return false;
        if (originals()) return !canMem(x.kind);
        if (!canMem(x.kind)) return false;
        if (layer === 'all') return true;
        return mark(x)?.layer === layer && (layer === 'recent' ? recent(x) : x.status === 'live');
      });
    }
    return all.filter(x => match(x,view) && (view !== 'tags' || !tag || mark(x)?.tags.includes(tag)));
  }
  function empty() {
    if (filter !== '全部') return '当前类型下暂无记录。';
    if (DeskUI.candidate && view === 'chat') return '聊天采集已关闭，当前库未启用历史导入。';
    if (view === 'favorite') return '打开档案，点星标即可收藏当前版本。';
    if (view === 'tags') return '在档案详情里添加标签，之后可按标签查找。';
    if (view === 'mem') {
      if (['long','core'].includes(layer)) return '打开有效的记忆，在「层级与标签」里设为'+layers[layer]+'记忆。';
      if (layer === 'recent') return '近 7 天没有符合条件的近期记忆。';
      if (originals()) return '这里收录对话原文和资料，可在原文中提炼记忆。';
    }
    return '这里暂时没有记录。';
  }
  function kindFilter() {
    const choices = originals() ? ['全部','原话','资料'] : ['全部','约定','偏好','待办','笔记'];
    if (layer === 'all') choices.push('待核对','已完成');
    return `<select id="memoryKind" aria-label="记忆类型">${choices.map(k =>
      `<option value="${k}" ${k === filter ? 'selected' : ''}>${k === '全部' ? '全部类型' : k}</option>`
    ).join('')}</select>`;
  }
  function timeline(items) {
    const format = new Intl.DateTimeFormat('zh-CN',{year:'numeric',month:'long',day:'numeric',weekday:'short'});
    const days = new Map();
    for (const item of items) {
      const day = format.format(item.at);
      if (!days.has(day)) days.set(day,[]);
      days.get(day).push(item);
    }
    return Array.from(days,([day,set]) => `<section class="memory-day"><h3>${esc(day)}</h3>${Library.editableRows(set)}</section>`).join('');
  }
  function labels(x,full) {
    const m = mark(x);
    if (!m) return '';
    const star = m.favorite ? `<span class="memory-star" role="img" aria-label="已收藏">${icon('star')}</span>` : '';
    const tier = full && ['long','core'].includes(m.layer) && x.status === 'live' ?
      `<span class="memory-level memory-${m.layer}">${layers[m.layer]}</span>` : '';
    return star + tier;
  }
  function detail(x) {
    const m = mark(x);
    if (!m) return '<div class="memory-strip" hidden></div>';
    const tags = m.tags.map(t => `<button class="memory-tag" data-memory="tag" data-tag="${esc(t)}">#${esc(t)}</button>`).join('');
    const fav = m.favorite ? '取消收藏' : '收藏';
    const edit = writable() ? `<button class="link" data-memory="favorite" aria-pressed="${m.favorite}" title="${fav}当前版本">${icon('star')}${fav}</button>
      <button class="link" data-memory="organize" aria-haspopup="dialog">${icon('tag')}${canMem(x.kind) && x.status === 'live' ? '层级与标签' : '编辑标签'}</button>` :
      m.favorite ? '<small>已收藏</small>' : '';
    return `<div class="memory-strip"><span class="memory-level memory-${esc(m.layer)}">${esc(label(x,m))}</span>
      <span class="spacer"></span>${edit}${tags ? `<div class="memory-tags">${tags}</div>` : ''}</div>`;
  }
  function jotButton(cls='trans') {
    return writable() ? `<button class="${cls}" data-memory="jot" aria-haspopup="dialog">${icon('edit')}暂记</button>` : '';
  }
  function desk() {
    const jots = data?.instant.filter(x => x.resumable) || [];
    return members.inbox(true)+(jots.length ? `<button class="desk-jot" data-layer="instant">${icon('clock')}<b>暂记</b><span class="clip">${esc(jots[0].title)}</span>${icon('right')}</button>` : '');
  }
  function toggles(values,attr,current,cls='chip') {
    return Object.entries(values).map(([id,title]) =>
      `<button data-${attr}="${esc(id)}" class="${cls}${id === current ? ' on' : ''}" aria-pressed="${id === current}">${esc(title)}</button>`
    ).join('');
  }
  function bar() {
    if (!data) return `<div class="memory-alert" role="status">暂时无法核对记忆层级、收藏、标签和分享。<button class="link" data-memory="refresh">重新读取</button></div>`;
    if (Library.isSearch()) return '';
    if (view === 'tags') {
      const tags = [...new Set(all.flatMap(x => mark(x)?.tags || []))].sort((a,b) => a.localeCompare(b,'zh-CN'));
      if (!tags.length) return '';
      return `<div class="memory-tags tag-index" role="group" aria-label="按标签查看">${toggles(Object.fromEntries([['','全部标签'],...tags.map(t => [t,'#'+t])]),'tag',tag)}</div>`;
    }
    if (view === 'timeline') return '<p class="memory-note">按档案最近一次更新的日期排列。</p>';
    if (view !== 'mem') return '';
    const share = writable() ? `<button class="border" data-memory="share" aria-haspopup="dialog" aria-label="分享摘要">${icon('share')}<span>分享<span>摘要</span></span></button>` : '';
    const choices = members.admin() ? {...scopes,members:'成员记忆'} : scopes;
    const head = `<div class="memory-scopes"><div role="group" aria-label="记忆范围">${toggles(choices,'scope',scope,'memory-tab')}</div>${scope==='members' ? members.manage() : share}</div>`;
    if (scope !== 'mine') return head;
    const hint = {
      all:'从原话或资料提炼的记忆，需要你核对后才会用于续接。',
      instant:'这里显示暂存的工作上下文。只有从书桌「暂记」写入的内容可供当前身份续接。',
      recent:'近 7 天更新的有效普通记忆。超过 7 天仍保留在「全部记忆」。',
      long:'长期保留的有效记忆。修订正文后，请重新选择记忆层级。',
      core:'经你确认的核心记忆。修订正文后，请重新确认。',
      original:'保留对话原文和资料。打开后可按原句或原文所在行提炼记忆。'
    };
    return head + `<div class="memory-layers" role="group" aria-label="记忆层级">${toggles(layers,'layer',layer)}</div>
      <p class="memory-note">${hint[layer]}</p>` + members.inbox(false);
  }
  function panel() {
    if (!data) return '';
    if (scope === 'members') return members.panel();
    if (scope === 'mine') {
      const entries = data.instant.map(x => `<button class="entry" data-memory="open-instant" data-key="${esc(x.id)}">
        <span class="tile">${icon('clock')}</span><span class="body"><b>${esc(x.title)}</b>
        <small>${x.resumable ? '本人可续接' : '仅暂存'}${x.expires ? ' · '+stamp(x.expires)+' 到期' : ''}</small></span>${icon('right')}</button>`);
      return `<div class="tools">${jotButton('border')}<button class="link" data-memory="transit">打开暂存区${icon('right')}</button><span class="spacer"></span>
        <small>共 ${entries.length} 条</small></div><section class="results">${entries.join('') || blank('暂无工作上下文。点「暂记」留下想接着做的事。')}</section>`;
    }
    const list = data.shared.filter(x => x.scope === scope);
    const projects = [...new Set(list.map(x => x.project))];
    const picker = scope === 'project' && projects.length ? `<select id="memoryProjectFilter" aria-label="按项目筛选">
      <option value="">全部项目</option>${projects.map(t => `<option value="${esc(t)}" ${project === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>` : '';
    // The search term never goes to private full-text search while viewing summaries.
    const term = query.toLowerCase();
    const entries = list.filter(x => (!project || x.project === project) && (owner === 'all' || mine(x) === (owner === 'sent')) &&
      (!term || [x.title,x.text,x.project].some(t => t.toLowerCase().includes(term))));
    function excerpt(text) {
      const start = Math.max(0,text.toLowerCase().indexOf(term) - 10);
      return (start ? '…' : '') + hilite(text.slice(start,start+140)) + (text.length > start+140 ? '…' : '');
    }
    const rows = entries.map(x => `<button class="entry" data-memory="read-share" data-key="${esc(x.id)}" aria-haspopup="dialog">
      <span class="tile">${icon('share')}</span><span class="body"><b>${hilite(x.title)}</b>
      <small>${mine(x) ? '我分享的' : '来自'+esc(name(x.owner))}${x.project ? ' · '+hilite(x.project) : ''}${term ? '' : '　'+excerpt(x.text)}</small>
      ${term ? `<small class="summary-excerpt">${excerpt(x.text)}</small>` : ''}</span>
      <span class="tail">${stamp(x.at)}</span>${icon('right')}</button>`).join('');
    return `<p class="memory-note">只展示你分享或获准查看的独立摘要。原始档案、出处和私人记忆保留在各自空间。</p>
      <div class="tools">${toggles({all:'全部',received:'我收到的',sent:'我分享的'},'owner',owner)}${picker}
      <span class="spacer"></span><small>共 ${entries.length} 条</small></div>
      <section class="results">${rows || blank(term ? '当前可见的摘要中没有相符内容。' : '当前范围没有可查看的摘要。')}</section>`;
  }

  function dismiss() {
    page = null;
    if (dialog.open) dialog.close();
    dialog.replaceChildren();
  }
  const close = '<button type="button" class="quiet" data-memory="close">取消</button>';
  const save = text => `<button type="submit" class="primary" id="memorySave">${text}</button>`;
  function show(state,title,content,footer='',focus='') {
    page = state;
    const body = `<div class="spread dialoghead"><h2 id="memoryHeading">${esc(title)}</h2>
      <button type="button" class="bare" data-memory="close" aria-label="关闭">${icon('close')}</button></div>
      <div class="inside">${content}<div class="error" id="memoryError" role="alert" hidden></div></div>
      ${footer ? `<div class="bottom">${footer}</div>` : ''}`;
    dialog.innerHTML = state.editing ? `<form id="memoryForm" autocomplete="off">${body}</form>` : body;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    dialog.querySelector(focus || '[data-memory="close"]')?.focus({preventScroll:true});
  }
  function warning(message) {
    const field = dialog.querySelector('#memoryError');
    if (!field) return toast(message);
    field.textContent = message;
    field.hidden = false;
    field.scrollIntoView({block:'nearest'});
  }
  function settings() {
    show({mode:'settings'},'档案室设置',`<div class="memory-settings">
      <button class="quiet" data-memory="profile">${icon('book')}身份信息表${icon('right')}</button>
      ${DeskUI.candidate?'':`<button class="quiet" data-memory="switch">${icon('history')}切换私人空间${icon('right')}</button>`}
      <button class="quiet" data-memory="modules">${icon('all')}模块管理${icon('right')}</button>
      <small>${DeskUI.candidate?'单机正式版，当前身份为管理员。':'当前为本机合成体验。'}聊天采集已关闭。${canWrite ? '' : '当前档案只读。'}</small></div>`);
  }
  const approval = text => `<label class="memory-check"><input type="checkbox" id="memoryConfirm" required>${text}</label>`;
  function organize(x,m,favorite=m.favorite) {
    if (!writable()) return;
    const selectable = canMem(x.kind) && x.status === 'live';
    const options = [['recent','普通记忆（近 7 天归入近期）'],['long','长期记忆'],['core','核心记忆']];
    const choice = selectable ? `<label class="field">记忆层级<select name="layer" id="memoryLayer">
      ${options.map(([v,title]) => `<option value="${v}" ${m.layer === v ? 'selected' : ''}>${title}</option>`).join('')}
      </select></label>${approval('我确认将这条记忆保留为核心记忆。')}` :
      `<p class="memory-note">${canMem(x.kind) ? '当前状态下可管理收藏和标签，记忆生效后可选择层级。' : '原始档案保留原文。需要长期或核心记忆时，请先提炼并确认。'}</p>`;
    show({mode:'mark',editing:true,record:x,rev:m.rev},selectable ? '层级与标签' : '收藏与标签',
      `<h3>${esc(x.title)}</h3>${choice}
      <label class="memory-check"><input type="checkbox" id="memoryFavorite" ${favorite ? 'checked' : ''}>收藏当前版本</label>
      <label class="field">标签<input id="memoryTags" name="tags" placeholder="例如 航行，地图，待核对" value="${esc(m.tags.join('，'))}">
      <small>用逗号分隔，最多 8 个标签，每个不超过 20 字。</small></label>
      <p class="memory-note">仅对当前版本生效。修订正文或更改档案状态后，层级、收藏和标签会重置。</p>`,
      close + save('保存'),selectable ? '#memoryLayer' : '#memoryTags');
    confirmCore();
  }
  function confirmCore() {
    const box = $('#memoryConfirm');
    if (!box) return;
    box.checked = false;
    box.disabled = box.closest('label').hidden = $('#memoryLayer').value !== 'core';
  }
  function titleText(x,hint) {
    return `<label class="field">标题<input required name="title" maxlength="90" value="${esc(x?.title)}" placeholder="写个容易找到的标题"></label>
      <label class="field">${hint}<textarea required name="text" rows="5" maxlength="4000" placeholder="${DeskUI.candidate?'记录要点，最多 4000 字。':'仅填写合成示例，最多 4000 字。'}">${esc(x?.text)}</textarea></label>`;
  }
  function jot() {
    if (!writable()) return;
    show({mode:'jot',editing:true,key:key()},'暂记',
      `<p class="memory-note">仅供本人续接，暂存 7 天，可在暂存区移除。另行编辑后只作普通暂存。</p>${titleText(null,'下次从这里继续')}`,
      close + save('暂记 7 天'),'[name="title"]');
  }
  function editShare(x) {
    if (!writable() || x && !mine(x)) return;
    const type = x?.scope || (scope === 'project' ? 'project' : 'shared');
    const recipients = Object.entries(Library.labels()).filter(([alias]) => alias !== Library.alias());
    if(!recipients.length){
      toast('还没有可分享的成员，请先在「账号与设备」批准伙伴入驻。');
      return;
    }
    const choices = recipients.map(([k,label]) =>
      `<label class="memory-check"><input type="checkbox" name="recipient" value="${esc(k)}" ${x?.recipients?.includes(k) ? 'checked' : ''}>${esc(label)}</label>`
    ).join('');
    const content = `<p class="memory-note">只填写希望对方看到的${DeskUI.candidate?'':'合成'}摘要。指定成员可以查看标题、摘要、项目名和分享人。${x ? '移除勾选的成员将失去查看权限。' : ''}</p>
      <div class="memory-fields">
      <label class="field">分享范围<select name="scope" id="memoryScope">
        <option value="shared" ${type === 'shared' ? 'selected' : ''}>共同摘要</option>
        <option value="project" ${type === 'project' ? 'selected' : ''}>项目摘要</option></select></label>
      <label class="field" id="memoryProject">项目名称<input name="project" maxlength="40" value="${esc(x?.project || project)}"></label>
      </div>${titleText(x,'摘要')}
      <fieldset class="memory-recipients"><legend>授权给</legend>${choices}</fieldset>
      ${approval('我确认只将以上摘要分享给选定成员。')}`;
    show({mode:'share',editing:true,share:x,key:key()},x ? '修订分享' : '分享摘要',content,
      close + save(x ? '确认修订' : '确认分享'),'[name="title"]');
    projectField();
  }
  function projectField() {
    const input = $('#memoryProject input');
    input.required = $('#memoryScope').value === 'project';
    $('#memoryProject').hidden = input.disabled = !input.required;
  }
  function readShare(x) {
    const people = mine(x) ? '授权给 '+(x.recipients || []).map(name).join('、') : '来自 '+name(x.owner);
    const controls = mine(x) && writable() ? `<button type="button" class="quiet memory-destructive" data-memory="revoke">撤回分享</button>
      <button type="button" class="primary" data-memory="revise">${icon('edit')}修订分享</button>` : '';
    const history = mine(x) && x.rev > 1 ? `<button type="button" class="link memory-history" data-memory="history" aria-expanded="false" aria-controls="shareHistory">${icon('history')}查看修订历史</button>
      <section id="shareHistory" aria-live="polite" hidden></section>` : '';
    show({mode:'read',share:x},scopes[x.scope],`<h2>${hilite(x.title)}</h2>
      <div class="meta">${esc(people)}${x.project ? ' · '+hilite(x.project) : ''} · 第 ${Number(x.rev)} 版 · ${stamp(x.at)}</div>
      <div class="reading">${hilite(x.text)}</div>${history}`,controls);
  }
  async function history(b) {
    const here = page, x = here?.share, target = $('#shareHistory');
    if (!target || !x || !mine(x)) return;
    const expand = target.hidden;
    target.hidden = !expand;
    b.setAttribute('aria-expanded',String(expand));
    b.innerHTML = icon('history')+(expand ? '收起修订历史' : '查看修订历史');
    if (!expand) return;
    b.disabled = true;
    target.textContent = '正在核对历史版本…';
    try {
      const {items} = await api('memory',{action:'history',id:x.id});
      if (!active || here !== page) return;
      const current = items.at(-1);
      if (current?.rev !== x.rev || current.revoked) {
        dismiss();
        return refresh();
      }
      const old = items.slice(0,-1).reverse();
      target.innerHTML = '<p class="memory-note">只有作者能查阅保留的历史版本。当前授权以最新一版为准。</p>' +
        old.map(v => `<details><summary>第 ${Number(v.rev)} 版 · ${stamp(v.at)}　${esc(v.title)}</summary>
        <p class="meta">${esc(scopes[v.scope])}${v.project ? ' · '+esc(v.project) : ''} · 授权给 ${esc(v.recipients.map(name).join('、'))}</p>
        <p class="reading">${esc(v.text)}</p></details>`).join('');
    } catch {
      if (active && here === page) target.textContent = '暂时无法读取历史版本，请稍后重试。';
    } finally {
      b.disabled = false;
    }
  }
  function confirmRevoke(x) {
    if (!mine(x) || !writable()) return;
    show({mode:'revoke',editing:true,share:x},'撤回分享？',
      `<h3>${esc(x.title)}</h3><p class="memory-note">撤回后，授权成员将无法再打开此摘要。已经阅读或另行保存的内容无法收回。原始档案不受影响。</p>`,
      `<button class="quiet" type="button" data-memory="cancel-revoke">取消</button>${save('确认撤回')}`,'[data-memory="cancel-revoke"]');
  }
  function markArgs(x,m,updates) {
    return {action:'mark',id:x.id,version:x.version,rev:m.rev,layer:m.layer,
      favorite:m.favorite,tags:m.tags,confirm:false,...updates};
  }
  function submit() {
    if (!page?.editing || busy || !writable()) return;
    const form = $('#memoryForm'), fields = form.elements;
    if (!form.reportValidity()) return;
    const {mode,share:x,record} = page;
    const ref = x ? {id:x.id,rev:x.rev} : {};
    if (mode === 'revoke') return write({action:'revoke',...ref},'已撤回分享。');
    if (mode === 'mark') {
      const m = mark(record);
      if (!m || page.rev !== m.rev) return warning('这条记录已更新，请重新打开核对。');
      const tags = [...new Set($('#memoryTags').value.split(/[,，、]/).map(t => t.trim()).filter(Boolean))];
      if (tags.length > 8 || tags.some(t => [...t].length > 20)) return warning('最多 8 个标签，每个不超过 20 字。');
      const selected = $('#memoryLayer')?.value || m.layer;
      return write(markArgs(record,m,{layer:selected,favorite:$('#memoryFavorite').checked,tags,
        confirm:selected === 'core' && $('#memoryConfirm').checked}),'已更新当前版本。');
    }
    const title = fields.namedItem('title').value.trim(), text = fields.namedItem('text').value.trim();
    if (!title || !text) return warning('请填写标题和内容。');
    const args = {action:mode,key:page.key,title,text,...ref};
    if (mode === 'jot') return write(args,'已暂记，可在暂存区查看或移除。');
    const recipients = [...form.querySelectorAll('[name="recipient"]:checked')].map(b => b.value);
    if (!recipients.length) return warning('请至少选择一位授权成员。');
    const type = $('#memoryScope').value;
    const project = type === 'project' ? fields.namedItem('project').value.trim() : '';
    if (type === 'project' && !project) return warning('请填写项目名称。');
    return write({...args,scope:type,project,recipients},x ? '已修订分享和授权。' : '已向选定成员分享摘要。');
  }

  async function write(args,success) {
    if (busy || !writable()) return;
    busy = true;
    serial++;
    const here = page;
    const controls = [...(here ? dialog : viewer).querySelectorAll('button:enabled,input:enabled,select:enabled,textarea:enabled')];
    controls.forEach(b => b.disabled = true);
    const saveButton = $('#memorySave'), caption = saveButton?.textContent;
    if (saveButton) saveButton.textContent = '正在保存…';
    let committed = false;
    try {
      await api('memory',args);
      if (!active || here !== page) return;
      committed = true;
      dismiss();
      if (args.action === 'share') {
        if (!args.id || scope !== args.scope) {
          clearTimeout(debounce);
          query = find.value = '';
        }
        scope = args.scope;
        layer = 'all';
        owner = 'all';
        project = '';
        Library.reset();
        filter = '全部';
      }
      channel?.postMessage('update');
      if (args.action === 'jot') channelTransit?.postMessage('refresh');
      await refresh();
      if (active) toast(success);
    } catch (e) {
      if (!active) return;
      if (committed) return toast(success+'请重新读取列表核对。');
      if (e.status === 404 || e.status === 409) await refresh().catch(() => {});
      if (active && here === page) warning(e.message || '保存结果未确认，请重新读取核对。');
    } finally {
      busy = false;
      controls.forEach(b => b.disabled = false);
      if (saveButton) saveButton.textContent = caption;
    }
  }

  async function route(b) {
    if (busy || !active) return;
    const d = b.dataset;
    if (d.scope) return go('mem',d.scope);
    if (d.layer) return go('mem',d.layer);
    if (d.owner) { owner = d.owner; paint(); return; }
    if (d.tag !== undefined) {
      if (viewer.open) viewer.close();
      return go('tags',d.tag);
    }
    switch (d.memory) {
      case 'close': return dismiss();
      case 'settings': return settings();
      case 'profile': case 'switch': case 'modules': {
        dismiss();
        return $({profile:'[data-profile-action="view"]',switch:'[data-profile-action="switch"]',modules:'#desktopModules'}[d.memory])?.click();
      }
      case 'refresh': return refresh();
      case 'jot': return jot();
      case 'transit': return $('#transitOpen').click();
      case 'open-instant':
        if ($('#agentPanel').open) $('#agentPanel').close();
        if (window.Transit?.open) return window.Transit.open(d.key);
        return $('#transitOpen').click();
      case 'share': return editShare();
      case 'read-share': {
        const x = openShare(d.key);
        if (x) readShare(x);
        return;
      }
      case 'revise': return editShare(page.share);
      case 'history': return history(b);
      case 'revoke': return confirmRevoke(page.share);
      case 'cancel-revoke': return readShare(page.share);
      case 'favorite': case 'organize': {
        const m = focusDoc && mark(focusDoc);
        if (!m || !writable()) return;
        if (d.memory === 'organize') return organize(focusDoc,m);
        if (m.layer === 'core') return organize(focusDoc,m,!m.favorite);
        return write(markArgs(focusDoc,m,{favorite:!m.favorite}),m.favorite ? '已取消收藏。' : '已收藏当前版本。');
      }
    }
  }
  document.addEventListener('click',e => {
    const b = e.target.closest('button[data-memory],button[data-layer],button[data-scope],button[data-tag],button[data-owner]');
    if (!b) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!b.disabled) route(b).catch(tell);
  });
  document.addEventListener('change',e => {
    if (e.target.id === 'memoryKind') {
      filter = e.target.value;
      Library.resetSearch();
      paint();
      $('#memoryKind')?.focus({preventScroll:true});
    }
    if (e.target.id === 'memoryLayer') confirmCore();
    if (e.target.id === 'memoryScope') projectField();
    if (e.target.id === 'memoryProjectFilter') {
      project = e.target.value;
      board.innerHTML = panel();
      $('#memoryProjectFilter')?.focus({preventScroll:true});
    }
  });
  dialog.addEventListener('click',e => {
    if (e.target.closest('[data-memory]')) return;
    e.stopPropagation();
  });
  dialog.addEventListener('input',e => {
    if (page?.mode === 'share' && e.target.id !== 'memoryConfirm') $('#memoryConfirm').checked = false;
  });
  dialog.addEventListener('submit',e => {
    e.preventDefault();
    e.stopPropagation();
    submit();
  });
  DeskUI.dismissOutside(dialog,()=>!busy&&(!page?.editing||page.mode==='revoke'),
    ()=>page?.mode==='revoke'?readShare(page.share):dismiss());
  dialog.addEventListener('cancel',e => {
    e.preventDefault();
    if (busy) return;
    if (page?.mode === 'revoke') readShare(page.share);
    else dismiss();
  });

  // The observer uses a separate read path and drawer. Never merge another
  // account's list, text, sources or proposals into private rows or search hits.
  const members = (() => {
    const drawer=document.getElementById('memberMemoryDialog');
    const levels={all:'全部层级',instant:'即时暂存',recent:'近期',long:'长期',core:'核心'};
    const statuses={live:'有效',done:'已完成',stored:'已暂存',pending:'待确认',review:'待复核',paused:'已停用'};
    const decisions={pending:'待核对',applying:'修订待核验',accepted:'已接受',revised:'已补充修订',rejected:'已拒绝'};
    const sections={records:'记忆档案',dialogs:'原始对话',evolution:'记忆演变'};
    const verbs={dialogs:'检索原始对话',dialog:'查看原始对话',dialog_grant:'授权查看原话',dialog_revoke:'撤回原话授权',grant:'授予查看权限',revoke:'撤回查看权限',list:'检索记忆',read:'查看记忆',source:'查看出处',
      audit:'查阅查看记录',proposals:'查看纠正建议',suggest:'提出纠正建议',accept:'接受修订',revise:'补充说明后修订',reject:'拒绝建议'};
    const clock=new Intl.DateTimeFormat('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
    const when=at=>Number.isFinite(at)&&at>0?clock.format(at):'未记录';
    const exactClock=new Intl.DateTimeFormat('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false});
    const exact=at=>Number.isFinite(at)&&at>0?exactClock.format(at):'时间未记录';
    const short=value=>esc(String(value||'').slice(0,8));
    const call=(action,args={})=>api('member_memory120',{action,args});
    const status=()=>call('status').catch(()=>null);
    let part='records',access=null,account='',tier='all',kind='',offset=0,previous=[],listing=null;
    let epoch=0,screen=null,sending=false,lastQuery='';
    const own=()=>Library.alias();
    const admin=()=>access?.alias===own()&&access.admin===true;
    const personal=()=>access?.alias===own()&&access.personal===true;
    const allowed=id=>id===own()?personal():admin()&&access.members.some(m=>m.account===id);
    const current=()=>active&&view==='mem'&&scope==='members'&&admin();
    const display=id=>[...(access?.members||[]),...(access?.admins||[]),...(access?.viewers||[])]
      .find(m=>m.account===id)?.name||Library.labels()[id]||id||'未记录';
    const searchHint=()=>account?'搜索「'+display(account)+'」的'+(part==='dialogs'?'对话、说话人和原话…':'记忆标题和正文…'):'先选择成员，再搜索记忆…';
    const btn=(action,label,glyph='',cls='link',attrs='')=>
      `<button type="button" class="${cls}" data-mm="${action}" ${attrs}>${glyph?icon(glyph):''}${esc(label)}</button>`;
    const option=(value,text,selected)=>`<option value="${esc(value)}" ${selected?'selected':''}>${esc(text)}</option>`;
    const person=(value,selected)=>option(value.account,value.name,value.account===selected);
    const err=message=>`<p class="error" role="alert">${esc(message||'暂时无法读取，请重试。')}</p>`;

    function clearSearch(){
      clearTimeout(debounce);query=find.value='';
      Library.resetSearch();
    }
    function reset(){
      ++epoch;part='records';account=kind=lastQuery='';tier='all';offset=0;previous=[];listing=null;
      document.getElementById('memberMemoryPanel')?.remove();
      closeDrawer();
    }
    function accept(state){
      const old=access;
      access=state?.alias===own()?state:null;
      if(!old&&!access)return;
      if(scope==='members'&&(!admin()||account&&!allowed(account))){
        reset();clearSearch();
        if(!admin())scope='mine';
        if(active)toast('查看权限已变化，已清除原来的成员记忆。');
      }
      if(screen&&(screen.account?!allowed(screen.account):!access?.owner)){
        closeDrawer();
      }
      if(old&&access&&JSON.stringify(old.members)!==JSON.stringify(access.members))listing=null;
      if(old&&access&&old.dialogStamp!==access.dialogStamp){
        ++epoch;listing=null;
        if(part==='dialogs')document.getElementById('memberMemoryRows')?.replaceChildren();
        const source=drawer.querySelector('#memberMemorySource');
        if(source){source.hidden=true;source.replaceChildren();}
        if(screen?.type==='dialog'||screen?.parent?.type==='dialog'&&!edited())closeDrawer();
      }
      if(screen?.type==='revoke'&&!access.grants.some(g=>g.viewer===screen.grant.viewer&&g.account===screen.grant.account&&g.at===screen.grant.at)){
        closeDrawer();toast('授权记录已变化，请重新核对。');
      }
      if(screen?.type==='audit'&&screen.account===own()&&JSON.stringify(old?.viewers)!==JSON.stringify(access?.viewers)){
        const block=drawer.querySelector('#memberMemoryViewers');
        if(block)block.innerHTML=viewers();
      }
    }
    function inbox(onDesk){
      if(!personal())return '';
      const pending=Number(access.pendingCount)||0;
      if(onDesk)return pending?btn('mine',pending+' 条纠正建议待核对','flag','desk-jot'):'';
      return `<div class="mm-personal">${btn('mine',pending?pending+' 条纠正建议待核对':'收到的纠正建议','flag')}
        ${btn('rights','原话授权','chat')}${btn('audit','谁能查看我的记忆','history','link','data-self="1"')}</div>`;
    }
    function manage(){
      return access?.owner?btn('access','管理查看权限','settings','border','aria-haspopup="dialog"'):'';
    }
    function filters(){
      return `<div class="mm-filters"><div class="memory-layers" role="group" aria-label="成员记忆层级">
        ${Object.entries(levels).map(([k,label])=>btn('layer',label,'','chip'+(tier===k?' on':''),`data-mm-layer="${k}" aria-pressed="${tier===k}"`)).join('')}
        </div><select id="memberMemoryKind" aria-label="按记忆类型筛选">
        ${['','工作经历','偏好','约定','待办','笔记'].map(k=>option(k,k||'全部类型',kind===k)).join('')}</select>
        ${btn('reload','刷新','history','quiet')}</div>`;
    }
    function sectionBar(){
      const tips={
        records:'每次查阅都会留下记录。你可以提出建议，由成员本人决定是否修订。',
        dialogs:access.owner?'你可以直接只读查看已归档的对话。可搜索说话人和原话，查阅会留痕。':'仅显示成员单独授权的归档对话。可搜索说话人和原话，查阅会留痕。',
        evolution:'按最近更新时间排列。选择一条记忆，逐版查看原文、状态、标记变化和修订说明。'
      };
      const choices=Object.entries(sections).map(([k,name])=>btn('part',name,'','mm-tab',
        `data-part="${k}" aria-pressed="${part===k}"`)).join('');
      return `<div class="mm-switch"><div class="mm-parts" role="group" aria-label="成员记忆内容">${choices}</div>
        ${part==='dialogs'?btn('reload','刷新','history','quiet'):''}</div><p class="mm-policy">${tips[part]}</p>`;
    }
    function panel(){
      if(!admin())return '';
      const content=account?
        `${sectionBar()}${part==='dialogs'?'':filters()}<div id="memberMemoryRows" aria-live="polite" aria-busy="true"></div>`:
        `<div class="mm-empty">${icon('book')}<h3>${access.members.length?'先选择一位成员':'暂无可查看的成员'}</h3>
          <p>${access.members.length?'选定成员后，可用上方搜索框查找记忆标题和正文。':'有可查阅的成员后，名单会显示在这里。'}</p></div>`;
      if(account)queueMicrotask(loadRows);
      return `<section id="memberMemoryPanel" aria-label="成员记忆">
        <div class="mm-band"><label for="memberMemoryAccount">成员</label>
          <select id="memberMemoryAccount">${option('','请选择成员',!account)}${access.members.map(m=>person(m,account)).join('')}</select>
          ${account?`<span class="mm-readonly">只读</span><span class="spacer"></span>
            ${btn('proposals','纠正建议','flag')}${btn('audit','查看记录','history')}`:''}
        </div>
        ${account?'':'<p class="mm-policy">仅列出你有权查看的成员，原始出处另行核对授权。</p>'}
        ${content}</section>`;
    }
    function pages(data,at){
      return at||Number.isInteger(data.next)?`<div class="pagebar">
        ${btn('prev','上一页','','border',at?'':'disabled')}<small>${data.items.length?'第 '+(at+1)+'–'+(at+data.items.length)+' 条，':''}共 ${Number(data.total)} 条</small>
        ${btn('next','下一页','','border',Number.isInteger(data.next)?'':'disabled')}</div>`:'';
    }
    function recordRow(item){
      const [glyph,cls]=meta[item.kind]||[item.layer==='instant'?'clock':'note','memo'];
      const tierLabel=levels[item.layer]||item.layer;
      const metaLine=item.layer==='instant'&&item.expires?'到期 '+when(item.expires):
        [...new Set([item.work?'工作经历':'',item.kind,item.topic].filter(Boolean))].join(' · ');
      return `<button type="button" class="entry mm-record" data-mm="read" data-id="${esc(item.id)}" aria-haspopup="dialog">
        <span class="tile ${cls}">${icon(glyph)}</span><span class="body">
          <b><span class="memory-level memory-${esc(item.layer)}">${esc(tierLabel)}</span>${hilite(item.title)}</b>
          <small>${esc(metaLine)}</small></span>
        <span class="pill">${esc(statuses[item.status]||item.status)}</span>
        <span class="mm-dates"><span>形成 ${exact(item.created)}</span><span>更新 ${exact(item.at)}</span></span>${icon('right')}</button>`;
    }
    function dialogRow(item){
      return `<button type="button" class="entry mm-record" data-mm="dialog" data-id="${esc(item.id)}" data-version="${esc(item.version)}" data-focus="${query?Number(item.index):-1}" aria-haspopup="dialog">
        <span class="tile quote">${icon('chat')}</span><span class="body"><b>${hilite(item.title)}</b>
          <small>${hilite(item.speakers.join('、'))}　${hilite(item.preview)}</small></span>
        <span class="mm-dates">归档 ${when(item.at)}</span>${icon('right')}</button>`;
    }
    function evolutionRow(item){
      const count=Number(item.versionCount);
      return `<button type="button" class="entry mm-record" data-mm="trace" data-id="${esc(item.id)}" aria-haspopup="dialog">
        <span class="tile memo">${icon('history')}</span><span class="body"><b>${hilite(item.title)}</b>
        <small>${esc([...new Set([levels[item.layer],item.kind,item.topic].filter(Boolean))].join(' · '))}</small></span>
        <span class="pill ${count>1?'fine':''}">${item.historyComplete?'':'保留 '}${count} 个版本</span>
        <span class="mm-dates"><span>形成 ${exact(item.created)}</span><span>更新 ${exact(item.at)}</span></span>${icon('right')}</button>`;
    }
    function results(data){
      const row=part==='dialogs'?dialogRow:part==='evolution'?evolutionRow:recordRow;
      const empty=part==='dialogs'?(query?'可查看的原始对话中没有匹配项。':access.owner?'该成员暂无已归档的原始对话。':'暂无可查看的原始对话。请核对该成员授予你的对话权限。'):
        query?'这个成员的记忆中没有匹配项。':'所选条件下还没有记忆。';
      return `<div class="mm-count"><b>${esc(display(account))}</b>
        <small>共 ${Number(data.total)} ${part==='dialogs'?'段':'条'}</small></div><div class="results">${data.items.map(row).join('')||blank(empty)}</div>${pages(data,offset)}`;
    }
    async function loadRows(){
      const target=document.getElementById('memberMemoryRows');
      if(!target||!current()||!account||!allowed(account))return;
      if(query!==lastQuery){offset=0;previous=[];lastQuery=query;}
      const seq=++epoch;
      const valid=()=>seq===epoch&&current()&&target.isConnected&&allowed(account);
      const args={account,offset,...(tier==='all'?{}:{layer:tier}),...(query?{query}:{}),...(kind?{kind}:{})};
      const signature=JSON.stringify([part,args]);
      try{
        if(listing?.signature!==signature){
          listing=null;
          target.innerHTML='<p class="mm-wait">正在读取成员记忆…</p>';
          const response=await call(part==='dialogs'?'dialogs':'list',args);
          if(!valid())return;
          listing={signature,data:response};
        }
        target.innerHTML=results(listing.data);
      }catch(e){
        if(!valid())return;
        target.innerHTML=err(e.message)+btn('reload','重新读取');
        if(e.status===403)await recheck();
      }finally{
        if(valid())target.removeAttribute('aria-busy');
      }
    }
    function redraw(focus){
      listing=null;
      paint();
      if(focus)document.querySelector(focus)?.focus({preventScroll:true});
    }
    function choose(filter,value,focus){
      if(!current())return;
      if(filter==='account'){
        if(value&&!access.members.some(m=>m.account===value))return;
        reset();clearSearch();account=value;
      }
      if(filter==='part'&&Object.hasOwn(sections,value)){
        if(part===value)return;
        clearSearch();part=value;lastQuery=kind='';tier='all';
      }
      if(filter==='layer')tier=value;
      if(filter==='kind')kind=value;
      offset=0;previous=[];
      redraw(focus);
    }
    async function recheck(){
      const before=access;
      const fresh=await status();
      if(!active||before!==access)return;
      accept(fresh);
      if(!screen&&!document.getElementById('memberMemoryPanel'))paint();
    }

    function closeDrawer(){
      screen=null;
      if(drawer.open)drawer.close();
      drawer.replaceChildren();
    }
    const valid=s=>active&&screen===s&&drawer.open;
    const edited=()=>drawer.open&&DeskUI.edited(drawer.querySelector('form'));
    function leavePane(back){
      if(!screen||sending)return;
      if(edited()){
        const warn=drawer.querySelector('.mm-discard');
        warn.hidden=false;
        warn.dataset.back=back?'1':'';
        warn.querySelector('[data-mm=stay]').focus();
        return;
      }
      return back&&screen.parent?open(screen.parent):closeDrawer();
    }
    function frame(s,title,body,actions='',submitLabel=''){
      const self=s.account===own();
      const person=s.account?`<span class="mm-subtitle">${esc(display(s.account))}
        ${self?' · 本人':'<span class="mm-readonly">只读</span>'}</span>`:'';
      const back=s.parent?btn('back','返回','back','quiet'):'';
      const footer=submitLabel?`${btn(s.parent?'back':'close','取消','','quiet')}
        <button type="submit" id="memberMemorySubmit" class="primary">${esc(submitLabel)}</button>`:actions;
      const inner=`<div class="dialoghead">${back}<div><h2 id="memberMemoryHeading">${esc(title)}</h2>${person}</div>
          ${btn('close','','close','bare','id="memberMemoryClose" aria-label="关闭"')}</div>
        <div class="inside mm-scroll">${body}<p role="alert" class="error" hidden></p></div>
        ${submitLabel?`<div class="mm-discard" role="alert" hidden>
          <span>放弃还没提交的内容？</span>${btn('stay','继续编辑','','quiet')}${btn('discard','放弃编辑','','border')}</div>`:''}
        ${footer?`<div class="bottom">${footer}</div>`:''}`;
      drawer.innerHTML=submitLabel?`<form id="memberMemoryForm" autocomplete="off">${inner}</form>`:inner;
      if(!drawer.open)drawer.showModal();
      drawer.querySelector('#memberMemoryClose').focus({preventScroll:true});
    }
    function warn(message){
      const note=drawer.querySelector('.mm-scroll>.error[hidden]')||drawer.querySelector('.mm-scroll>.error:last-child');
      if(note){note.textContent=message;note.hidden=false;note.scrollIntoView({block:'nearest'});}
    }
    function history(item){
      const versions=item.history||[];
      const rows=versions.map(v=>btn('version',exact(v.at)+' · '+(v.status==='paused'?'已停用':v.version===item.current?'当前版':'历史版')+
        ' · '+String(v.version).slice(0,8),'','mm-version',
        `data-version="${esc(v.version)}" ${item.version===v.version?'aria-current="true" disabled':v.status==='paused'?'disabled':''}`)).join('');
      return `<section id="memberMemoryHistory" hidden>
        ${!item.historyComplete||!rows?'<p class="mm-policy">只能核对当前保留的版本，更早的修改无法追溯。</p>':''}
        ${rows}</section>`;
    }
    function record(s){
      const item=s.data,old=item.version!==item.current;
      const suggest=item.canSuggest===true&&s.account!==own()&&!old;
      const tools=btn('history','查看历史','history','border','aria-controls="memberMemoryHistory" aria-expanded="false"')+
        btn('trace','记忆演变','clock','border')+btn('source','查看出处','link','border','aria-controls="memberMemorySource" aria-expanded="false"');
      const body=`<div class="mm-meta"><span class="memory-level memory-${esc(item.layer)}">${esc(levels[item.layer]||item.layer)}</span>
        <span>${esc(item.kind)}</span><span>${esc(statuses[item.status]||item.status)}</span><span>${esc(item.topic)}</span></div>
        <h2>${hilite(item.title)}</h2>
        <div class="mm-times"><span>形成 ${exact(item.created)}</span><span>更新 ${exact(item.at)}</span>
          ${item.expires?`<span>到期 ${when(item.expires)}</span>`:''}<span>${old?'历史版':'当前版'} · ${short(item.version)}</span></div>
        <div class="reading" id="memberMemoryText">${hilite(item.text)}</div>
        <div class="mm-links">${tools}</div>${history(item)}
        <section id="memberMemorySource" aria-live="polite" hidden></section>`;
      frame(s,old?'历史版本':'记忆详情',body,suggest?btn('suggest','提出纠正建议','edit','primary'):'');
    }
    async function source(s,b){
      const box=drawer.querySelector('#memberMemorySource');
      box.hidden=!box.hidden;
      b.setAttribute('aria-expanded',String(!box.hidden));
      if(box.hidden){box.replaceChildren();return;}
      if(!s.data.hasSource){
        box.textContent='这条记忆没有可定位的原始出处。';
        box.scrollIntoView({block:'nearest'});return;
      }
      b.disabled=true;box.textContent='正在核对来源授权…';
      try{
        const item=await call('source',{account:s.account,id:s.id,version:s.data.version});
        if(!valid(s)||!box.isConnected)return;
        const position=Number.isInteger(item.index)?'第 '+(item.index+1)+(item.kind==='原话'?' 句':' 行'):'';
        const time=/^\d{10,13}$/.test(String(item.when))?when(Number(item.when)*(String(item.when).length===10?1000:1)):item.when;
        box.innerHTML=`<h3>${esc(item.title)}</h3><p class="mm-policy">${esc([item.kind,item.who,time,position].filter(Boolean).join(' · '))}
          · 版本 ${short(item.version)}</p><div class="reading">${esc(item.text)}</div>
          ${item.dialog?btn('dialog','查看原始对话','chat','link',`data-id="${esc(item.id)}" data-version="${esc(item.version)}" data-focus="${Number(item.index)}"`):''}`;
      }catch(e){
        if(!valid(s))return;
        box.textContent=({403:'没有查看这份出处的权限，或授权已撤回。',404:'原始出处已失效或不存在。',409:'原始出处已变化，请重新核对。'})[e.status]||'暂时无法核对出处，请稍后重试。';
        if(e.status===403)await recheck();
      }finally{
        b.disabled=false;
        if(valid(s))box.scrollIntoView({block:'nearest'});
      }
    }
    const textBox=(name,label,limit,placeholder='',initial='')=>
      `<label class="field">${esc(label)}<textarea name="${name}" rows="${limit>1000?5:3}" required maxlength="${limit}"
        placeholder="${esc(placeholder)}">${esc(initial)}</textarea></label>`;
    const section=(label,text)=>`<section class="mm-section"><h3>${esc(label)}</h3><div class="reading">${esc(text)}</div></section>`;
    function suggest(s){
      const item=s.parent.data;
      frame(s,'提出纠正建议',
        `<h2>${esc(item.title)}</h2><small>针对版本 ${short(item.version)} · ${when(item.at)}</small>
          ${section('原文',item.text)}
          ${textBox('text','建议改为',4000,'填写你认为正确的完整内容')}
          ${textBox('reason','相关依据',1000,'说明疑点及依据，方便对方独立核对')}
          <p class="memory-note">建议将发给「${esc(display(s.account))}」，获准管理员可以查阅处理记录。对方确认修订前，原文和记忆层级保持不变。</p>`,
          '','发送建议');
    }
    function viewers(){
      const list=(access?.viewers||[]).map(p=>`<span>${esc(p.name)}</span>`).join('');
      return `<h3>目前谁能查看我的记忆</h3><div class="mm-viewers">${list||'暂无其他获准查看的成员。'}</div><p class="mm-policy">平台所有者可直接只读查看归档对话。其他管理员的原话权限由你单独管理。</p>`;
    }
    function audit(s){
      const self=s.account===own();
      const rows=s.data.items.map(item=>{
        const note=[item.viewer?display(item.viewer):'',item.id?'记录 '+String(item.id).slice(0,8):'',
          item.version?'版本 '+String(item.version).slice(0,8):''].filter(Boolean).join(' · ');
        return `<div class="mm-log"><div><b>${esc(item.actorName||display(item.actor))}</b>　${esc(verbs[item.action]||item.action)}
          ${note?`<small>${esc(note)}</small>`:''}</div><time>${when(item.at)}</time></div>`;
      }).join('');
      frame(s,'查看记录',`${self?`<section id="memberMemoryViewers">${viewers()}</section>`:''}
        <div class="mm-count"><h3>权限与查阅记录</h3><small>共 ${Number(s.data.total)} 条</small></div>
        ${rows||blank('还没有查看记录。')}${pages(s.data,s.offset)}`);
    }
    function proposals(s){
      const rows=s.data.items.map((item,i)=>`<button type="button" class="entry" data-mm="review" data-index="${i}">
        <span class="body"><b>${esc(item.title||item.text)}</b><small>${esc(item.actorName||display(item.actor))} · ${when(item.at)}</small></span>
        <span class="pill ${['pending','applying'].includes(item.status)?'warn':'fine'}">${esc(decisions[item.status]||item.status)}</span>${icon('right')}</button>`).join('');
      frame(s,s.account===own()?'我收到的纠正建议':'纠正建议',
        `<p class="mm-policy">${s.account===own()?'对照原文和依据，由你决定如何处理。':'在这里核对提交的建议和成员的处理结果。'}</p>
          ${rows||blank('还没有纠正建议。')}${pages(s.data,s.offset)}`);
    }
    function canDecide(s){
      return personal()&&s.account===own()&&s.item.status==='pending'&&s.item.canDecide===true;
    }
    function canApply(s){
      return canDecide(s)&&s.item.canApply===true&&s.item.currentVersion===s.item.version;
    }
    function review(s){
      const p=s.item;
      const stale=p.status==='pending'&&p.version!==p.currentVersion;
      const done=p.status!=='pending'?`<section class="mm-decision"><h3>${esc(decisions[p.status])}</h3>
        <small>${esc(p.handledByName||display(p.handledBy||p.account))} · ${when(p.handledAt)}</small>
        <p class="reading">${esc(p.explanation)}</p>
        ${p.revision?section('最终修订内容',p.revision):''}
        ${p.status==='applying'?'<p class="mm-policy">修订结果尚未确认，请返回列表重新核对。</p>':''}
        ${p.resultVersion?btn('result','核对修订版 · '+String(p.resultVersion).slice(0,8),'book'):''}</section>`:'';
      const body=`<div class="mm-meta"><span class="pill">${esc(decisions[p.status])}</span>
        ${esc(p.actorName||display(p.actor))} · ${when(p.at)}</div>
        <h2>${esc(p.title||'纠正建议')}</h2>
        <p class="mm-policy">针对记忆 ${short(p.record)} · 版本 ${short(p.version)}</p>
        ${p.originalText?section('提出时的原文',p.originalText):'<p class="mm-policy">原版本暂不可查。</p>'}
        ${btn('compare','核对原版和出处','book')}
        ${stale?`<p class="memory-alert">原记录已更新或失效，不能直接应用这份建议。请核对版本差异。</p>
          ${p.currentText?section('当前版本',p.currentText):''}`:''}
        ${section('建议内容',p.text)}${section('相关依据',p.reason)}${done}`;
      const actions=canDecide(s)?btn('reject','拒绝','','quiet')+(canApply(s)?
        btn('revise','补充说明后修订','','border')+btn('accept','接受修订','','primary'):''):'';
      frame(s,'建议详情',body,actions);
    }
    function decision(s){
      const {item:p,choice}=s;
      const body=section('建议内容',p.text)+section('相关依据',p.reason)+
        (choice==='revise'?textBox('text','修订后的完整内容',4000,'确认最终内容',p.text):'')+
        textBox('explanation',choice==='reject'?'拒绝原因':'处理说明',1000,'写下你的核对结果')+
        `<p class="mm-policy">${choice==='reject'?'拒绝后原文保持不变。':'确认后将以你的身份保存新版本，原版本仍可追溯。'}</p>`;
      frame(s,verbs[choice],body,'',choice==='reject'?'确认拒绝':'确认修订');
    }

    function viewerOptions(){
      const target=drawer.querySelector('#memberMemoryGrantAccount').value;
      const eligible=access.admins.filter(p=>p.account!==target&&!access.grants.some(g=>g.account===target&&g.viewer===p.account));
      const select=drawer.querySelector('#memberMemoryViewer');
      select.innerHTML=option('',eligible.length?'请选择管理员':'暂无可授权的管理员',true)+eligible.map(p=>person(p)).join('');
      select.disabled=!target||!eligible.length;
      drawer.querySelector('#memberMemorySubmit').disabled=select.disabled;
    }
    function permissions(s){
      const rows=access.grants.map(g=>`<div class="mm-log">
        <div><b>${esc(display(g.viewer))}</b> 可查看 ${esc(display(g.account))} 的记忆<small>授权于 ${when(g.at)}</small></div>
        ${btn('revoke','撤回','','quiet',`data-viewer="${esc(g.viewer)}" data-account="${esc(g.account)}" data-at="${g.at}"`)}</div>`).join('');
      frame(s,'管理查看权限',`<p class="memory-note">指定一位成员和一位管理员。管理员可查阅这位成员的记忆并提出纠正建议，不能代为修改。成员可以看到授权与查阅记录。</p>
        <div class="memory-fields"><label class="field">记忆所属成员<select id="memberMemoryGrantAccount" name="account" required>
          ${option('','请选择成员',!account)}${access.members.map(m=>person(m,account)).join('')}</select></label>
        <label class="field">获准查看的管理员<select id="memberMemoryViewer" name="viewer" required></select></label></div>
        <h3>已授予的查看权限</h3>${rows||'<p class="mm-policy">还没有额外授权。</p>'}`,'','授权查看');
      viewerOptions();
    }
    function revoke(s){
      const g=s.grant;
      frame(s,'撤回查看权限',`<h3>撤回「${esc(display(g.viewer))}」的查看权限？</h3>
        <p class="memory-note">撤回后，这位管理员将无法继续查看「${esc(display(g.account))}」的私人记忆。之前的查阅记录仍会保留。</p>`,
        '','确认撤回');
    }
    function transcript(s){
      const doc=s.data, index=Number(s.focus);
      const links=i=>doc.related.filter(v=>v.index===i).map(v=>btn('linked',v.title,'book','link',`data-id="${esc(v.id)}"`)).join('');
      const lines=doc.items.map(r=>{
        const selected=index===r.index, linked=links(r.index);
        return `<li class="mm-speech${selected?' mm-match':''}" value="${Number(r.index)+1}" ${selected?'aria-current="true"':''}>
          <div><b>${hilite(r.who)}</b><time>${esc(r.when)}</time><small>第 ${Number(r.index)+1} 句</small></div>
          <p class="reading">${hilite(r.text)}</p>
          ${linked?`<div class="mm-linked"><span>关联记忆</span>${linked}</div>`:''}</li>`;
      }).join('');
      const body=`<h2>${hilite(doc.title)}</h2>
        <div class="mm-times"><span>归档 ${when(doc.at)}</span><span>共 ${Number(doc.total)} 句</span>
        <span>${access.owner?'所有者只读':'成员已授权'}</span></div><ol class="mm-thread">${lines}</ol>${pages(doc,s.offset)}`;
      frame(s,'原始对话',body);
      drawer.querySelector('.mm-match')?.scrollIntoView({block:'nearest'});
    }
    function markHistory(v){
      if(!v.marks?.length)return '';
      return `<div class="mm-mark-history"><b>标记变动</b>${v.marks.map(m=>`<div>
        <div><strong>${esc(m.changes.join('、')||'保存标记')}</strong><time>${exact(m.at)}</time></div>
        <small>${esc(levels[m.layer]||m.layer)} · ${m.favorite?'已收藏':'未收藏'} · ${esc(m.tags.length?'标签 '+m.tags.join('、'):'无标签')}</small>
      </div>`).join('')}</div>`;
    }
    function evolution(s){
      const item=s.data;
      const list=item.history.map((v,i,all)=>{
        const num=all.length-i, selected=v.version===item.version;
        const changes=(v.changes||[]).join('、');
        const label=v.decision?[decisions[v.decision],changes].filter(Boolean).join(' · '):num===1?(item.historyComplete?'初次记录':'最早保留'):changes||'记录更新';
        return `<li class="mm-step"><button type="button" data-mm="version" data-version="${esc(v.version)}"
          aria-current="${selected}" ${selected||v.status==='paused'?'disabled':''}>
          <strong>${item.historyComplete?'第 '+num+' 版 · ':''}${esc(label)}</strong>
          ${v.version===item.current?'<span class="mm-readonly">当前</span>':''}<time>${exact(v.at)}</time></button>
          ${selected?`<section class="mm-snapshot"><h3>${esc(item.title)}</h3>
          <small>${esc([...new Set([item.kind,item.topic,statuses[item.status]||item.status])].join(' · '))}</small>
          <div class="reading" id="memberMemoryText">${hilite(item.text)}</div>
          ${markHistory(v)}
          ${v.decision?`<div class="mm-rationale"><b>建议依据</b><p>${esc(v.reason)}</p><b>成员说明</b><p>${esc(v.explanation)}</p></div>`:''}
          ${item.hasSource?btn('source','查看出处','link','link','aria-controls="memberMemorySource" aria-expanded="false"')+
            '<section id="memberMemorySource" aria-live="polite" hidden></section>':''}</section>`:''}
          </li>`;
      }).join('');
      frame(s,'记忆演变',`<h2>${esc(item.title)}</h2>
        <p class="mm-policy">${item.historyComplete?'共 '+item.history.length+' 个版本，按更新时间从新到旧排列。':'仅显示当前保留的版本，更早的变动无法追溯。'}</p>
        ${item.markHistoryComplete===false?'<p class="mm-policy">早期标记记录不完整，仅展示保留下来的变更。</p>':''}
        <ol class="mm-trace">${list}</ol>`);
      drawer.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
    }
    function rights(s){
      const rows=s.data.items.map((r,i)=>`<section class="mm-right">
        <h3>${esc(r.title)}</h3><small>归档 ${when(r.at)} · 版本 ${short(r.version)}</small>
        ${access.viewers.filter(v=>v.account!==access.dialogOwner).map(v=>{
          const granted=r.viewers.includes(v.account);
          return `<div class="mm-log"><div>${esc(v.name)} · ${granted?'已授权':'未授权'}</div>${btn('share',
            granted?'撤回':'授权查看','','border',`data-index="${i}" data-viewer="${esc(v.account)}"`)}</div>`;
        }).join('')}</section>`).join('');
      frame(s,'原话授权',`<p class="memory-note">平台所有者「${esc(display(access.dialogOwner))}」可直接只读查看已归档对话，查阅会留痕。其他管理员需由你逐份授权，换版或撤权后失效。</p>
        ${rows||blank('还没有可授权的归档对话。')}${pages(s.data,s.offset)}`);
    }
    function confirmShare(s){
      const grant=s.mode==='grant';
      frame(s,grant?'授权查看原话':'撤回原话授权',`<h3>${esc(s.item.title)}</h3>
        <p class="mm-policy">${esc(display(s.viewer))} · 版本 ${short(s.item.version)}</p>
        <p class="memory-note">${grant?'对方可阅读这份对话的全部原文及关联记忆，不会获得其他对话的权限。':'对方将无法继续查阅此对话。之前的查阅记录仍会保留。'}</p>`,
        '',grant?'确认授权':'确认撤回');
    }
    async function open(viewState){
      const s={offset:0,previous:[],...viewState};
      if(!active||sending||!access||(s.account?!allowed(s.account):!access.owner))return;
      screen=s;
      if(s.type==='suggest')return suggest(s);
      if(s.type==='review')return review(s);
      if(s.type==='decision')return decision(s);
      if(s.type==='revoke')return revoke(s);
      if(s.type==='share')return confirmShare(s);
      frame(s,({dialog:'原始对话',rights:'原话授权',read:s.trace?'记忆演变':'记忆详情',proposals:'纠正建议',audit:'查看记录',access:'管理查看权限'})[s.type],
        '<p class="mm-wait" role="status">正在核对权限和内容…</p>');
      try{
        if(s.type==='access'){
          const fresh=await call('status');
          if(!valid(s))return;
          accept(fresh);
          if(valid(s)&&access?.owner)permissions(s);
          return;
        }
        const args=s.type==='rights'?{offset:s.offset}:
          s.type==='dialog'?{account:s.account,id:s.id,version:s.version,offset:s.offset}:
          s.type==='read'?{account:s.account,id:s.id,...(s.version?{version:s.version}:{})}:
          {account:s.account,offset:s.offset};
        const response=await call(s.type,args);
        if(!valid(s))return;
        s.data=response;
        if(s.type==='read')s.trace?evolution(s):record(s);
        if(s.type==='dialog')transcript(s);
        if(s.type==='rights')rights(s);
        if(s.type==='proposals')proposals(s);
        if(s.type==='audit')audit(s);
      }catch(e){
        if(!valid(s))return;
        frame(s,'暂时无法打开',err(e.message),btn('retry','重新核对','','border'));
        if(e.status===403)await recheck();
      }
    }
    async function submit(e){
      e.preventDefault();e.stopPropagation();
      const s=screen,form=e.target;
      if(!s||!valid(s)||sending||busy||!form.reportValidity())return;
      const field=name=>form.elements.namedItem(name)?.value.trim();
      let action,args,message;
      if(s.type==='access'&&access.owner){
        const viewer=field('viewer'),account=field('account');
        if(!viewer||!account||viewer===account)return warn('请选择不同的管理员和成员。');
        action='grant';args={viewer,account};message='已授予查看权限。';
      }else if(s.type==='revoke'&&access.owner){
        const {viewer,account}=s.grant;
        action='revoke';args={viewer,account};message='已撤回查看权限。';
      }else if(s.type==='share'&&personal()&&s.account===own()){
        action='share';args={viewer:s.viewer,id:s.item.id,version:s.item.version,mode:s.mode};
        message=s.mode==='grant'?'已授权查看这份对话。':'已撤回这份对话的授权。';
      }else if(s.type==='suggest'&&allowed(s.account)&&s.parent.data.canSuggest&&s.account!==own()){
        const text=field('text'),reason=field('reason');
        if(!text||!reason)return warn('请填写建议内容和相关依据。');
        action='suggest';message='建议已发送，等待成员核对。';
        args={account:s.account,id:s.parent.id,version:s.parent.data.version,text,reason,key:s.key};
      }else if(s.type==='decision'&&canDecide(s)&&(s.choice==='reject'||canApply(s))){
        const explanation=field('explanation'),text=field('text');
        if(!explanation||s.choice==='revise'&&!text)return warn('请完整填写修订内容及处理说明。');
        action='decide';message=s.choice==='reject'?'已拒绝建议，原文未变。':'已保存修订和原版本。';
        args={id:s.item.id,decision:s.choice,explanation,...(s.choice==='revise'?{text}:{})};
      }else return;
      busy=sending=true;
      const button=drawer.querySelector('#memberMemorySubmit'),label=button.textContent;
      button.textContent='正在提交…';form.inert=true;
      drawer.setAttribute('aria-busy','true');
      try{
        await call(action,args);
        if(!valid(s))return;
        closeDrawer();listing=null;
        channel?.postMessage('update');
        await refresh().catch(()=>{message+='请重新读取列表核对。';});
        if(active)toast(message);
      }catch(error){
        if(!valid(s))return;
        warn(error.message||'未确认提交结果，请核对最新状态。');
        if(error.status===403)await recheck();
        if(error.status===409||!error.status){
          button.disabled=true;
          button.title='请先核对最新版本及处理记录。';
        }
        return;
      }finally{
        busy=sending=false;form.inert=false;button.textContent=label;
        drawer.removeAttribute('aria-busy');
      }
      if(active&&action==='share'&&s.account===own()&&!screen)return open(s.parent);
      if(active&&['grant','revoke'].includes(action)&&current()&&!screen)return open({type:'access'});
    }

    function pageTurn(forward,inside){
      const from=inside?screen:{offset,previous,data:listing?.data};
      if(!from?.data)return;
      const stack=from.previous.slice();
      const next=forward?from.data.next:stack.pop()??(inside&&screen.type==='dialog'?Math.max(0,from.offset-12):null);
      if(!Number.isInteger(next)||next<0)return;
      if(forward)stack.push(from.offset);
      if(inside)return open({...screen,offset:next,previous:stack});
      offset=next;previous=stack;
      redraw();
      document.getElementById('memberMemoryPanel')?.scrollIntoView({block:'start'});
    }
    function click(e){
      const b=e.target.closest('button[data-mm]');
      const inside=drawer.contains(b);
      if(!b||!inside&&!b.closest('#board,#memoryBar'))return;
      e.stopImmediatePropagation();e.preventDefault();
      if(!active||sending||b.disabled||!access)return;
      const d=b.dataset,s=screen;
      if(d.mm==='prev'||d.mm==='next')return pageTurn(d.mm==='next',inside);
      if(d.mm==='dialog'){
        const focus=Number(d.focus);
        const parent=inside&&s?.parent?.type==='dialog'&&s.parent.id===d.id?s.parent.parent:inside?s:null;
        if(inside&&!s||!inside&&(!current()||part!=='dialogs'))return;
        return open({type:'dialog',account:inside?s.account:account,id:d.id,version:d.version,
          focus,parent,offset:Math.max(0,Math.floor(focus/12)*12)});
      }
      if(!inside){
        if(d.mm==='rights'&&personal())return open({type:'rights',account:own()});
        if(d.mm==='mine'&&personal())return open({type:'proposals',account:own()});
        if(d.mm==='audit'&&d.self&&personal())return open({type:'audit',account:own()});
        if(!current())return;
        if(d.mm==='access'&&access.owner)return open({type:'access'});
        if(!allowed(account))return;
        if(d.mm==='part')return choose('part',d.part,'[data-part="'+d.part+'"]');
        if(d.mm==='trace')return open({type:'read',trace:true,account,id:d.id});
        if(d.mm==='layer')return choose('layer',d.mmLayer,'[data-mm-layer="'+d.mmLayer+'"]');
        if(d.mm==='reload')return redraw('[data-mm="reload"]');
        if(d.mm==='read')return open({type:'read',account,id:d.id});
        if(d.mm==='audit'||d.mm==='proposals')return open({type:d.mm,account});
        return;
      }
      if(!s)return;
      switch(d.mm){
        case 'back':case 'close':return leavePane(d.mm==='back');
        case 'stay':
          drawer.querySelector('.mm-discard').hidden=true;
          drawer.querySelector('textarea,select')?.focus();return;
        case 'discard':
          return drawer.querySelector('.mm-discard').dataset.back&&s.parent?open(s.parent):closeDrawer();
        case 'retry':return open(s);
        case 'linked':return open({type:'read',account:s.account,id:d.id,parent:s});
        case 'share':{
          if(s.type!=='rights'||!personal()||d.viewer===access.dialogOwner||!access.viewers.some(v=>v.account===d.viewer))return;
          const item=s.data.items[Number(d.index)];
          return open({type:'share',account:own(),parent:s,item,viewer:d.viewer,mode:item.viewers.includes(d.viewer)?'revoke':'grant'});
        }
        case 'history':{
          const box=drawer.querySelector('#memberMemoryHistory');
          box.hidden=!box.hidden;b.setAttribute('aria-expanded',String(!box.hidden));
          if(!box.hidden)box.scrollIntoView({block:'nearest'});return;
        }
        case 'trace':return open({type:'read',account:s.account,id:s.id,version:s.data.version,trace:true,parent:s});
        case 'version':return open({...s,version:d.version});
        case 'source':return source(s,b);
        case 'suggest':return open({type:'suggest',account:s.account,parent:s,key:key()});
        case 'review':return open({type:'review',account:s.account,parent:s,item:s.data.items[Number(d.index)]});
        case 'compare':case 'result':return open({type:'read',account:s.account,parent:s,id:s.item.record,
          version:d.mm==='result'?s.item.resultVersion:s.item.version});
        case 'accept':case 'revise':case 'reject':
          if(canDecide(s)&&(d.mm==='reject'||canApply(s)))
            return open({type:'decision',account:s.account,parent:s,item:s.item,choice:d.mm});
          return;
        case 'revoke':{
          const grant=access.grants.find(g=>g.viewer===d.viewer&&g.account===d.account&&g.at===Number(d.at));
          if(grant)return open({type:'revoke',parent:s,grant});
          return open({type:'access'});
        }
      }
    }
    document.addEventListener('click',click);
    drawer.addEventListener('click',e=>{e.stopPropagation();click(e);});
    document.addEventListener('change',e=>{
      const el=e.target;
      if(el.id==='memberMemoryAccount')choose('account',el.value,'#memberMemoryAccount');
      if(el.id==='memberMemoryKind')choose('kind',el.value,'#memberMemoryKind');
      if(el.id==='memberMemoryGrantAccount')viewerOptions();
    });
    drawer.addEventListener('submit',submit);
    drawer.addEventListener('keydown',e=>{if(e.key==='Escape')e.stopPropagation();});
    drawer.addEventListener('cancel',e=>{e.preventDefault();leavePane(false);});
    drawer.addEventListener('close',()=>{if(!drawer.open)closeDrawer();});
    DeskUI.dismissOutside(drawer,()=>!sending&&!edited(),closeDrawer);
    return {reset,admin,status,accept,searchHint,manage,inbox,panel};
  })();

  window.MemoryRoom = Object.freeze({clear,load,accept,reset,mark,visible,kindFilter,privateSearch,standalone,inSummaries,searchHint,keepFocus,
    bar,panel,empty,timeline,labels,detail,jotButton,desk});
})();
