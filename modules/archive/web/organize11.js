(() => {
  'use strict';
const arcT = (source, values) => window.BayI18n.t('archive-room', source, values);
const arcHT = (source, values) => String(arcT(source, values) ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));

  // Only the current private window holds this preview. No disk, clipboard or file picker.
  const dialog = document.createElement('dialog');
  dialog.id = 'organize11';
  dialog.setAttribute('aria-labelledby', 'org11Heading');
  document.body.append(dialog);
  const findIn = selector => dialog.querySelector(selector);
  const historyState = {new:arcT("可导入"), imported:arcT("已导入"), paused:arcT("已停用"), conflict:arcT("版本有变化")};
  const concerns = {conflict:arcT("可能冲突"), duplicate:arcT("已有记录"), review:arcT("需要复核")};
  let page = null;

  function entry(place, record) {
    if (!deskFeatures.memory && place !== 'chat') return '';
    const scan = (label, cls, extra='') =>
      '<button type="button" class="'+cls+'" data-org11="scan" aria-haspopup="dialog" '+extra+'>'+icon('spark')+label+'</button>';
    if (place === 'desk') return scan(arcT("整理记忆"),'link org11-desk');
    if (place === 'chat') return DeskUI.candidate ? '' : '<button type="button" class="border" data-org11="history" aria-haspopup="dialog">'+icon('history')+`${arcHT("导入示例")}</button>`;
    if (place === 'mem' && view === 'mem' && !Library.isSearch() && !MemoryRoom.inSummaries())
      return scan(arcT("整理记忆"),'link org11-memory');
    if (place === 'source' && !dialog.open && ['原话','资料'].includes(record?.kind) &&
        record.status === 'live' && record.version === record.selected)
      return scan(arcT("整理这份"),'border','data-origin="'+esc(record.id)+'"');
    return '';
  }

  function clear() {
    page = null;
    if (dialog.open) dialog.close();
    dialog.replaceChildren();
  }
  const current = s => page === s && active && dialog.open && s.owner === Library.alias();
  const inventory = () => all.map(x=>[x.id,x.version,x.status].join('/')).join('|');
  function recheck() {
    if (!page || page.sending) return;
    if (!current(page) || page.canWrite !== canWrite || page.inventory !== inventory()) {
      clear();
      if (active) toast(arcT("档案或权限已变化，请重新打开核对。"));
    }
  }

  function panel(s, body, footer='') {
    const title = s.history ? arcT("导入示例对话") : arcT("整理记忆");
    const owner = Library.labels()[s.owner] || arcT("当前成员");
    dialog.innerHTML = '<div class="spread dialoghead"><div><h2 id="org11Heading">'+title+
      '</h2><small>'+esc(owner)+` ${arcHT("· 私人空间")}</small></div>`+
      `<button type="button" class="bare" data-org11="close" aria-label="${arcHT("关闭")}">`+icon('close')+'</button></div>'+
      '<div class="org11-body">'+body+'</div>'+(footer?'<div class="bottom">'+footer+'</div>':'');
    dialog.scrollTop = 0;
    if (!dialog.open) dialog.showModal();
    else findIn('[data-org11="close"]').focus({preventScroll:true});
  }

  function linkTo(id, label, index=-1, version='') {
    return '<button type="button" class="link org11-open" data-org11="read" data-record="'+esc(id)+
      '" data-part="'+esc(index)+'" data-rev="'+esc(version)+'">'+esc(label)+icon('right')+'</button>';
  }
  function choice(s,i,label) {
    const x = s.data.items[i];
    const allowed = s.writable && (s.history ? x.status==='new' : x.selectable && x.warning!=='duplicate');
    return allowed ? '<input type="checkbox" value="'+i+`" aria-label="${arcHT("选择")}`+esc(label)+'">' : '';
  }

  function historyRow(s,x,i) {
    const badge = historyState[x.status] || arcT("请重新核对");
    const open = x.status==='imported' && x.archive_id ? linkTo(x.archive_id,arcT("查看档案")) : '';
    return '<article data-pos="'+i+'"><label>'+choice(s,i,x.title)+'<b>'+esc(x.title)+'</b>'+
      '<span class="pill '+(x.status==='new'?'fine':x.status==='conflict'?'warn':'')+'">'+badge+'</span></label>'+
      '<div class="org11-meta"><small>'+esc(x.topic)+' · '+esc(x.date)+'</small>'+open+'</div>'+
      (x.lines.length?`<details><summary>${arcHT("预览")} `+esc(x.count)+` ${arcHT("句原话")}</summary>`+
      x.lines.map(t=>'<div class="org11-quote"><small>'+esc(t.who)+' · '+esc(t.when)+'</small><p>'+esc(t.text)+'</p></div>').join('')+
      '</details>':'')+'</article>';
  }

  function candidateRow(s,x,i) {
    const src = x.source;
    const where = (src.who ? src.who+' · '+arcT("第 {n} 句",{n:src.index+1}) : arcT("第 {n} 行",{n:src.index+1}));
    const evidence = `<details><summary>${arcHT("出处 ·")} `+esc(src.title)+' · '+esc(where)+'</summary>'+
      '<div class="org11-quote"><p>'+esc(src.text)+'</p>'+linkTo(src.id,arcT("定位原文"),src.index,src.version)+'</div></details>';
    const related = x.related.map(r=>{
      const label = r.status==='candidate'?arcT("另一条候选"):(states[r.status]||arcT("已有记忆"));
      return '<div class="org11-compare">'+linkTo(r.id,label+' · '+r.title,r.index,r.version)+
        '<p>'+esc(r.text)+'</p></div>';
    }).join('');
    return '<article data-pos="'+i+'"><label>'+choice(s,i,x.title)+'<span class="pill">'+arcHT(x.kind)+'</span>'+
      '<b>'+esc(x.title)+'</b>'+(x.warning?'<span class="pill '+(x.warning==='duplicate'?'':'warn')+'">'+esc(concerns[x.warning])+'</span>':'')+'</label>'+
      (x.title.endsWith(x.text)?'':'<p>'+esc(x.text)+'</p>')+'<small>'+esc(x.topic)+' · '+(x.reason?.match(/^原文标为「(.+)」$/) ? arcHT("原文标为「{label}」",{label:x.reason.slice(5,-1)}) : arcHT(x.reason))+
      (x.copies>1?arcT(" · 已合并 ")+esc(x.copies)+arcT(" 处相同内容"):'')+'</small>'+related+evidence+'</article>';
  }

  function checkboxes() { return [...dialog.querySelectorAll('input[type=checkbox]')]; }
  function chosen() { return checkboxes().filter(box=>box.checked).map(box=>Number(box.value)); }
  function update(s) {
    const n = chosen().length;
    findIn('.org11-count').textContent = arcT("已选 ")+n+(s.history?arcT(" 份"):arcT(" 条"));
    const commit = findIn('[data-org11="commit"]');
    if (commit) commit.disabled = !n || s.sending || !s.writable;
    const boxes = checkboxes();
    for (const box of boxes) box.disabled = !s.history && !box.checked && n>=20;
    const bulk = findIn('[data-org11="bulk"]');
    if (bulk) {
      bulk.textContent = n?arcT("清空选择"):s.history?arcT("全选可导入项"):arcT("选无提醒项");
      bulk.disabled = !n && !boxes.some(b=>!b.closest('article').hidden && (s.history || !s.data.items[b.value].warning));
    }
  }

  function policy(s) {
    if (s.history) return '';
    const p = s.data.policy;
    return `<div class="org11-policy"><div><b>${arcHT("自动整理")}</b><p id="org11AutoDesc">${arcHT("保存资料")}`+(DeskUI.candidate?'':arcT("或导入示例"))+`${arcHT("后，自动把无冲突要点送去核对。只处理本人档案，采集保持关闭，确认后才生效。")}</p></div>`+
      (p?`<button type="button" role="switch" aria-label="${arcHT("自动整理")}" aria-describedby="org11AutoDesc" aria-checked="`+(p.enabled===true)+
        '" data-org11="auto" '+(s.writable?'':'disabled')+'><i></i></button>':'')+
      '<small id="org11PolicyStatus" role="status">'+(p?'':arcT("当前无法核对自动整理设置。"))+'</small></div>';
  }

  async function toggle(s,b) {
    if (!deskFeatures.memory) return;
    const p = s.data.policy;
    if (!p || !canWrite || !s.writable || s.history || busy) return;
    const output = findIn('#org11PolicyStatus');
    busy = s.sending = b.disabled = true;
    output.textContent = arcT("正在保存…");
    try {
      const next = await api('organizer11',{enabled:!p.enabled,revision:p.revision});
      if (!current(s)) return;
      s.data.policy = next;
      b.setAttribute('aria-checked',String(next.enabled));
      output.textContent = next.enabled?arcT("已开启，下一次保存资料")+(DeskUI.candidate?'':arcT("或导入"))+arcT("时生效。"):arcT("已关闭，原有待核对条目保留。");
      channel?.postMessage('update');
      b.disabled = false;
    } catch {
      if (current(s)) {
        b.setAttribute('hidden','');
        output.textContent = arcT("设置尚未核实，请重新打开本页查看。");
      }
    } finally {
      busy = s.sending = false;
      if (current(s)) {
        // Checkboxes may have changed while the preference was being saved.
        update(s);
        recheck();
      }
    }
  }

  function preview(s) {
    const d = s.data;
    let hint;
    if (s.history) {
      const f = d.filtered;
      hint = `<p>${arcHT("只预览内置合成样本。勾选并确认后，原话才会保存到「对话记录」。")}</p>`+
        `<small>${arcHT("已跳过子代理")} `+f.agent+arcT(" 条、工具 ")+f.tool+arcT(" 条、上下文 ")+f.context+arcT(" 条、重复项 ")+f.duplicate+arcT(" 条")+
        (f.other?arcT("、其他 ")+f.other+arcT(" 条"):'')+arcHT("。")+'</small>';
    } else {
      hint = `<p>${arcHT("已从")} `+esc(d.scanned)+arcT(" 份原话和资料中找到 ")+d.items.length+` ${arcHT("条候选。核对并确认后，记忆才会用于续接。")}</p>`+
        `<small>${arcHT("本机按明确措辞整理，每次最多选 20 条。冲突项需单独选择，已有记录保持原样。")}</small>`;
    }
    const rows = d.items.map((x,i)=>s.history?historyRow(s,x,i):candidateRow(s,x,i)).join('');
    const writable = s.writable && d.items.some(x=>s.history?x.status==='new':x.selectable && x.warning!=='duplicate');
    const filter = s.history ? `<input type="search" id="org11Filter" aria-label="${arcHT("筛选示例")}" placeholder="${arcHT("搜主题、日期或标题")}" autocomplete="off" maxlength="90">` : '';
    const empty = d.items.length ? '' : s.history?arcT("没有可预览的示例。"):arcT("没有发现明确的待办、偏好或约定。可试试带有「待办」或「我喜欢」的合成资料。");
    const jump = deskFeatures.memory && !DeskUI.candidate && !s.original && !writable ? s.history ?
      `<button class="link" data-org11="scan">${arcHT("整理记忆")}`+icon('right')+'</button>' :
      `<button class="link" data-org11="history">${arcHT("导入示例")}`+icon('right')+'</button>' : '';
    panel(s,policy(s)+'<div class="org11-guide">'+hint+'</div>'+
      (!s.writable?`<p class="org11-readonly">${arcHT("当前为只读，仅可查看。")}</p>`:'')+
      '<div class="org11-toolbar">'+filter+(writable?'<button class="link" data-org11="bulk"></button>':'')+jump+'</div>'+
      rows+(empty?'<p class="org11-empty">'+empty+'</p>':'')+`<p id="org11NoMatch" hidden>${arcHT("没有匹配的示例。")}</p>`+
      (d.more?`<p class="org11-empty">${arcHT("此处仅显示部分候选，整理后可再次查看，或从原文详情中单独整理。")}</p>`:''),
      `<small class="org11-count" aria-live="polite"></small><button class="quiet" data-org11="close">${arcHT("关闭")}</button>`+
      (writable?'<button class="primary" data-org11="commit" disabled>'+(s.history?arcT("确认导入"):arcT("送去核对"))+'</button>':''));
    update(s);
  }

  async function start(history, original='') {
    if (history ? DeskUI.candidate : !deskFeatures.memory) return;
    if (busy || !active || page?.sending) return;
    const s = page = {history, original, owner:Library.alias(), canWrite, inventory:inventory(),
      op:history?'history11':'curate11', args:original?{source:original}:{}};
    panel(s,'<p class="org11-empty" role="status">'+(history?arcT("正在核对合成样本…"):arcT("正在整理个人档案…"))+'</p>');
    try {
      const data = await api(s.op,{action:history?'preview':'scan',args:s.args});
      if (!current(s)) return;
      s.data = data;
      s.writable = s.canWrite && data.writable === true;
      preview(s);
    } catch (e) {
      if (current(s)) failure(s,e);
    }
  }

  function failure(s,e,submitted=false) {
    panel(s,'<p role="alert">'+esc(e.message||arcT("没有收到结果。"))+'</p>'+
      (submitted?`<p class="muted">${arcHT("请先重新核对已保存的内容，再决定是否继续。")}</p>`:''),
      `<button class="quiet" data-org11="close">${arcHT("关闭")}</button><button class="border" data-org11="reload">${arcHT("重新核对")}</button>`);
  }

  function done(s,d,items) {
    const imported = s.history;
    const count = imported ? arcT("已导入 ")+d.imported+arcT(" 份对话") : arcT("已送去核对 ")+d.created+arcT(" 条记忆");
    const rows = imported ? d.receipts.map(r=>linkTo(r.archive_id,r.title)).join('') :
      d.items.map((r,i)=>r.id ? linkTo(r.id,items[i].title) : '').join('');
    const auto = deskFeatures.memory && d.organized;
    const report = !auto ? '' : auto.unavailable ?
      `<p class="org11-readonly">${arcHT("自动整理未能完成。原话已保存，可点「整理记忆」手动核对。")}</p>` :
      `<p class="org11-guide">${arcHT("自动整理送去核对")} `+esc(auto.created)+arcT(" 条。")+
      (auto.review?arcT("有需要自行核对的候选。"):'')+(auto.more?arcT("仍有内容待整理。"):'')+'</p>';
    panel(s,'<div class="org11-success" role="status">'+icon('check')+'<b>'+esc(count)+'</b></div>'+
      '<p>'+(d.duplicates?arcT("已跳过 ")+esc(d.duplicates)+arcT(" 个重复项。"):'')+
      (imported?arcT("可以在对话记录中查看原话，或继续整理个人档案。"):arcT("请逐条查看原句并确认。未确认的记忆不会用于续接。"))+'</p>'+
      report+'<div class="org11-saved">'+rows+'</div>',
      `<button class="quiet" data-org11="close">${arcHT("完成")}</button>`+
      (imported && auto?.created?`<button class="border" data-org11="review">${arcHT("查看待核对")}</button>`:'')+
      (!deskFeatures.memory?'':imported?`<button class="primary" data-org11="scan">${arcHT("整理记忆")}</button>`:
      `<button class="primary" data-org11="review">${arcHT("查看待核对")}</button>`));
  }

  async function commit(s) {
    const indices = chosen();
    if (!s.writable || !canWrite || busy || s.sending || !indices.length || (!s.history && indices.length>20)) return;
    const items = indices.map(i=>s.data.items[i]);
    const args = s.history ? {digest:s.data.digest,ids:items.map(x=>x.id),confirm:true} :
      {...s.args,keys:items.map(x=>x.key)};
    busy = s.sending = true;
    for (const control of dialog.querySelectorAll('button,input')) control.disabled = true;
    findIn('[data-org11="commit"]').textContent = arcT("正在保存…");
    try {
      const data = await api(s.op,{action:s.history?'import':'stage',args});
      if (!current(s)) return;
      channel?.postMessage('update');
      await refresh();
      if (!current(s)) return;
      if (viewer.open) viewer.close();
      s.inventory = inventory();
      done(s,data,items);
    } catch (e) {
      if (current(s)) failure(s,e,true);
    } finally { busy = s.sending = false; }
  }

  async function inspect(s,b) {
    const {record,part,rev} = b.dataset;
    const row = all.find(x=>x.id===record);
    if (!row || row.status==='paused' || (rev && row.version!==rev)) {
      clear();
      toast(arcT("这份档案已经变化，请重新核对。"));
      await refresh();
      return;
    }
    if (viewer.open) viewer.close();
    if (current(s)) await openRecord(record,Number(part),rev);
  }

  async function action(s,b) {
    switch (b.dataset.org11) {
      case 'close': return clear();
      case 'reload': {
        await refresh();
        if (current(s)) return start(s.history,s.original);
        return;
      }
      case 'bulk': {
        const select = chosen().length===0;
        let count = 0;
        for (const box of checkboxes()) {
          box.checked = select && !box.closest('article').hidden &&
            (s.history || (!s.data.items[box.value].warning && count<20));
          if (box.checked) count++;
        }
        return update(s);
      }
      case 'commit': return commit(s);
      case 'auto': return toggle(s,b);
      case 'read': return inspect(s,b);
      case 'review':
        clear();
        return go('mem','','待核对');
    }
  }

  document.addEventListener('click', e=>{
    const b = e.target.closest('[data-org11]');
    if (!b || !b.isConnected) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (b.disabled || busy || !active || page?.sending) return;
    if (b.dataset.org11==='history') start(true);
    else if (b.dataset.org11==='scan') start(false,b.dataset.origin);
    else if (page && current(page) && dialog.contains(b)) action(page,b).catch(tell);
  });
  dialog.addEventListener('input', e=>{
    if (e.target.id!=='org11Filter' || !page?.history || page.sending) return;
    const term = e.target.value.trim().toLowerCase();
    let count = 0;
    for (const card of dialog.querySelectorAll('article[data-pos]')) {
      const x = page.data.items[card.dataset.pos];
      card.hidden = ![x.title,x.topic,x.date].some(v=>v.toLowerCase().includes(term));
      if (card.hidden) {
        const input = card.querySelector('input');
        if (input) input.checked = false;
      } else count++;
    }
    findIn('#org11NoMatch').hidden = count>0;
    update(page);
  });
  dialog.addEventListener('change', e=>{
    if (page && !page.sending && e.target.type==='checkbox') update(page);
  });
  dialog.addEventListener('cancel', e=>{
    if (page?.sending) e.preventDefault();
  });
  dialog.addEventListener('close', ()=>{ if (!dialog.open) clear(); });
  DeskUI.dismissOutside(dialog,()=>!page?.sending && !chosen().length,clear);
  window.Organize11 = Object.freeze({entry,clear,recheck});
})();
