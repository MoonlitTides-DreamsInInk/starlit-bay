'use strict';

window.LdcExchange = (() => {
  const tr = (key, values) => window.BayI18n.t('exchange', key, values);
  const tx = (key, values) => esc(tr(key, values));
  const separator = document.documentElement.lang.startsWith('en') ? ', ' : '、';
  const paths = {
    search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
    close: 'M6 6l12 12M6 18 18 6',
    reply: 'm10 5-7 7 7 7v-5c5 0 8 1 11 5-1-7-4-10-11-10z',
    archive: 'M12 6C8 3 5 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-3-1-6-1-10 2v15',
    task: 'M20 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11M8 11l4 4 9-10',
    send: 'M3 10 21 3l-6 18-4-7z M11 14 21 3',
    back: 'M20 12H4m7-7-7 7 7 7',
    down: 'M12 4v16m-7-7 7 7 7-7',
    more: 'M5 12h.01M12 12h.01M19 12h.01',
    chat: 'M21 11a9 8 0 0 1-9 8 11 11 0 0 1-3.2-.5L3 21l1.7-5.5A8 8 0 0 1 3 11a9 8 0 0 1 18 0M8 9h8m-8 4h5',
    people:'M13 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M2 21v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2M17 5a3 3 0 0 1 0 6m1 4q4 1 4 6',
    plus:'M12 5v14M5 12h14', download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
    eye:'M2 12q10-16 20 0-10 16-20 0M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    sail: 'M3 16h18l-3 4H6zM12 3v10H4zM15 5v8h5z'
  };
  const icon = k => `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="${k==='more'?3.4:1.7}"><path d="${paths[k]}"/></svg>`;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const legacyAvatar = who => `<span class="ex-avatar ex-${esc(who)}" aria-hidden="true">${who==='all'?icon('sail'):''}</span>`;
  const pad = n => String(n).padStart(2,'0');
  const time = d => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  function date(d) {
    const now = new Date();
    if (d.toDateString()===now.toDateString()) return tr('今天');
    return d.toLocaleDateString(document.documentElement.lang, {
      year:d.getFullYear()===now.getFullYear()?undefined:'numeric', month:'short', day:'numeric'
    });
  }
  function highlight(text,query) {
    if (!query) return esc(text);
    const pattern = new RegExp('('+query.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+')','iu');
    return text.split(pattern).map((s,i)=>i%2 ? '<mark>'+esc(s)+'</mark>' : esc(s)).join('');
  }

  async function mount(ctx) {
    const el = document.createElement('div');
    el.className = 'ex-root';
    el.innerHTML = `
      <aside class="ex-aside" aria-labelledby="exHeading">
        <div class="ex-head"><h1 id="exHeading">${tx('我的会话')}</h1><span id="exTotal" role="status"></span></div>
        <div class="bay-actions"><button id="bayPeople">${icon('people')}${tx('联系人')}</button><button id="bayNew">${icon('plus')}${tx('建群')}</button></div>
        <div id="exProblem" role="alert" hidden><span></span><button type="button">${tx('重新加载')}</button></div>
        <div id="exRooms" aria-label="${tx('会话列表')}"></div>
        <small id="exDraftNote" hidden>${tx('草稿仅保留在当前页面')}</small>
        <div class="bay-links"><button id="bayClients">${icon('download')}${tx('客户端下载')}</button><button id="bayObserve" hidden>${icon('eye')}${tx('旁观')}</button></div>
      </aside>
      <section class="ex-start">
        <div class="ex-view">
          <h2>${tx('想和谁聊聊？')}</h2>
          <p id="bayIntro">${tx('选一位联系人，或和伙伴们建个群。')}</p><button id="bayStart">${tx('查看联系人')}</button>
        </div>
      </section>
      <section class="ex-thread" hidden aria-labelledby="exName">
        <div class="ex-head">
          <button id="exBack" class="ex-icon" aria-label="${tx('返回会话列表')}">${icon('back')}</button>
          <div class="ex-person"><h2 id="exName" tabindex="-1"></h2><span id="exMembers"></span></div>
          <button id="exTail" hidden>${icon('down')}<span></span></button>
          <button id="exFind" aria-keyshortcuts="Alt+K Control+F" class="ex-icon" title="${tx('查找消息 (Ctrl+F / Alt+K)')}" aria-label="${tx('查找消息')}" aria-expanded="false" aria-controls="exSearch">${icon('search')}</button>
          <button id="baySettings" class="ex-icon" title="${tx('会话设置')}" aria-label="${tx('会话设置')}">${icon('more')}</button>
          <div id="exSearch" role="search" hidden>
            ${icon('search')}<input id="exQuery" autocomplete="off" spellcheck="false" aria-label="${tx('在当前会话中查找')}" placeholder="${tx('在当前会话中查找')}">
            <span id="exCount" role="status"></span>
            <button id="exClose" class="ex-icon" title="${tx('退出查找 (Esc)')}" aria-label="${tx('退出查找')}">${icon('close')}</button>
          </div>
        </div>
        <div class="ex-body">
          <div id="exLog" data-loading="${tx('正在读取消息…')}" role="region" aria-label="${tx('会话消息')}" tabindex="0"></div>
        </div>
        <div id="exComposer">
          <div class="ex-compose">
            <div id="exQuote" hidden>${icon('reply')}<span></span>
              <button id="exClear" class="ex-icon" aria-label="${tx('取消引用')}" title="${tx('取消引用')}">${icon('close')}</button>
            </div>
            <textarea id="exInput" rows="2" aria-label="${tx('消息内容')}" spellcheck="false" autocomplete="off"></textarea>
            <div class="ex-sendbar">
              <span id="exHelp">${tx('Enter 发送，Shift + Enter 换行')}</span>
              <span id="exFeedback" role="status"></span>
              <label class="ex-request" hidden title="${tx('把这条消息放入对方的待回复列表，收到引用回复后自动移除')}">
                <input type="checkbox" id="exRequestReply">${tx('请回复')}
              </label>
              <span id="exLength"></span>
              <button id="exSend" disabled>${icon('send')}${tx('发送')}</button>
            </div>
          </div>
        </div>
      </section>
      <div id="exMenu" role="menu" aria-label="${tx('消息操作')}" hidden>
        <button role="menuitem" data-ex-action="reply">${icon('reply')}${tx('引用回复')}</button>
        <button role="menuitem" data-ex-action="archive">${icon('archive')}${tx('提炼到记忆库')}</button>
        <button role="menuitem" data-ex-action="task">${icon('task')}${tx('转为协作任务')}</button>
      </div>`;
    ctx.root.replaceChildren(el);
    const $ = s => el.querySelector(s);
    const signal = new AbortController();
    const on = (node,type,fn) => node.addEventListener(type,fn,{signal:signal.signal});
    const field = $('#exInput'), log = $('#exLog'), list = $('#exRooms');
    const requestReply = $('#exRequestReply');
    const menu = $('#exMenu'), query = $('#exQuery'), search = $('#exSearch');
    const drafts = new Map(), marking = new Set(), seenThrough = new Map();
    let active = '', rooms = [], thread, trigger, unreadAt = '';
    let revision = 0, listRevision = 0, timer, origin = 0, failedSeen = '';
    const alive = () => el.isConnected && !signal.signal.aborted;
    const social=BaySocial17.mount(ctx,el,{on,esc,icon,openRoom,refresh,active:()=>active,rooms:()=>rooms,legacyAvatar});
    const label = alias => social.label(alias);
    const avatar = who=>social.avatar(who);
    const group = room=>room==='all'||room?.startsWith('g-');
    const name = alias => alias===ctx.alias?tr('我'):label(alias);
    const current = () => drafts.get(active);
    const hasDraft = d => !!(d?.text || d?.reply || d?.sending);
    const dirty = () => [...drafts.values()].some(hasDraft);
    const bottom = () => log.scrollTop+log.clientHeight >= log.scrollHeight-3;
    const roomButton = id => list.querySelector(`[data-ex-room="${CSS.escape(id)}"]`);
    const messageNode = id => log.querySelector(`[data-ex-msg="${CSS.escape(id)}"]`);
    const keyword = () => search.hidden ? '' : query.value.trim();

    function drawRooms() {
      const total = rooms.reduce((sum,r)=>sum+r.unread,0);
      $('#exTotal').textContent = total?tr('{n} 条未读',{n:total}):'';
      $('#exDraftNote').hidden = !dirty();
      const focused = document.activeElement;
      rooms.forEach((r,i)=>{
        const b = roomButton(r.id) || document.createElement('button');
        b.dataset.exRoom = r.id;
        if (r.id===active) b.setAttribute('aria-current','true');
        else b.removeAttribute('aria-current');
        const d = drafts.get(r.id), m = r.last;
        const at = m && new Date(m.at);
        const day = at && date(at);
        const stamp = !at?'':day===tr('今天')?time(at):day;
        const sender = m && (m.sender===ctx.alias || group(r.id)) ? esc(name(m.sender))+' · ' : '';
        const preview = hasDraft(d) ? `<b>${tx('草稿')}</b> `+esc(d.text || tr('引用回复')) :
          m ? sender+esc(m.text) : tr('还没有消息');
        b.innerHTML = `${avatar(r.id)}
          <span class="ex-lines">
            <span><strong>${r.pinned?`<small class="bay-pin">${tx('已置顶')}</small>`:''}${esc(group(r.id)?r.title:label(r.id))}</strong><time>${esc(stamp)}</time></span>
            <span><span class="ex-preview">${r.muted?tx('已静音')+' · ':''}${preview}</span>
              ${r.unread?`<span class="ex-badge" aria-label="${tx('{n} 条未读',{n:r.unread})}">${r.unread}</span>`:''}</span>
          </span>`;
        if (list.children[i]!==b) list.insertBefore(b,list.children[i]||null);
      });
      while (list.children.length>rooms.length) list.lastChild.remove();
      if (focused?.isConnected && list.contains(focused)) focused.focus({preventScroll:true});
    }

    async function loadList() {
      const token = ++listRevision;
      const problem = $('#exProblem');
      try {
        const data = await ctx.api('list');
        if (!alive() || token!==listRevision) return;
        rooms = data.rooms;
        social.sync(data);
        if(active&&!rooms.some(r=>r.id===active)){
          drafts.delete(active); seenThrough.delete(active); await openRoom('');
          ctx.toast(tr('你已离开该群，当前窗口已收起。'));
        } else if(active) social.header(rooms.find(r=>r.id===active));
        // A delayed list response can predate a receipt for the exact same tail.
        for (const r of rooms) {
          if (r.last && seenThrough.get(r.id)===r.last.id) r.unread = 0;
        }
        problem.hidden = true;
        drawRooms();
      } catch (err) {
        if (!alive() || token!==listRevision) return;
        problem.firstElementChild.textContent = (err.message && tr(err.message)) || tr('未能读取会话');
        problem.hidden = false;
      }
    }

    function bubble(m,q) {
      const mine = m.sender===ctx.alias, who = esc(name(m.sender));
      const at = new Date(m.at);
      const readers = m.read_by.filter(id=>id!==m.sender);
      const read = readers.length ? group(active)?tr('{n} 人已读',{n:readers.length}):tr('已读') :
        m.acknowledged ? tr('已自动签收') : tr('已送达');
      if (m.automatic && !q) {
        return `<article data-ex-msg="${esc(m.id)}" class="ex-row ex-receipt">
          <details><summary>${who} · ${tx('收件详情')}</summary>
          <span>${time(at)} ${esc(m.text)} ${tx('仅代表本机签收。')}</span></details></article>`;
      }
      const receipt = m.automatic ? `<span class="ex-auto" title="${tx('仅确认本机已收件，不代表成员已阅读')}">${tx('自动回执')}</span>` : '';
      const pending = !m.reply_pending ? '' : mine ? `<span class="ex-pending">${tx('等对方回复')}</span>` :
        `<button class="ex-pending" data-ex-answer="${esc(m.id)}" title="${tx('引用这条消息回复')}">${icon('reply')}${tx('待我回复')}</button>`;
      const quote = m.quote ? `<button class="ex-cite" data-ex-jump="${esc(m.quote.id)}" title="${tx('查看引用的原消息')}">
          <b>${esc(name(m.quote.sender))}</b><span>${esc(m.quote.text)}</span></button>`:'';
      return `<article data-ex-msg="${esc(m.id)}" class="ex-row${mine?' ex-mine':''}">
        ${avatar(m.sender)}
        <div class="ex-content">
          <div class="ex-meta"><b>${who}</b><time>${time(at)}</time>
            ${receipt}${mine?`<span title="${esc(readers.length?readers.map(label).join(separator):m.acknowledged?tr('已由收件端自动确认，成员尚未标为已读'):tr('已保存到对方的会话，等待阅读'))}">${esc(read)}</span>`:''}${pending}</div>
          <div class="ex-line">
            <div class="ex-bubble">${quote}<div dir="auto">${highlight(m.text,q)}</div></div>
            <button class="ex-icon" data-ex-more="${esc(m.id)}" aria-label="${tx('{name}的消息操作，{time}',{name:name(m.sender),time:time(at)})}" aria-haspopup="menu" aria-controls="exMenu" aria-expanded="false" title="${tx('消息操作')}">${icon('more')}</button>
          </div>
          ${q?`<button class="ex-context" data-ex-jump="${esc(m.id)}">${tx('查看上下文')}</button>`:''}
        </div>
      </article>`;
    }

    function drawMessages(q) {
      const chunks = [];
      if(thread.before) chunks.push(`<button class="ex-page" data-page="before">${tx('查看更早记录')}</button>`);
      let prev = '';
      for (const m of thread.messages) {
        const day = date(new Date(m.at));
        if (day!==prev) chunks.push(`<div class="ex-date">${esc(day)}</div>`);
        prev = day;
        if (!q && m.id===unreadAt) chunks.push(`<div class="ex-divider">${tx('以下为新消息')}</div>`);
        chunks.push(bubble(m,q));
      }
      if(thread.after) chunks.push(`<button class="ex-page" data-page="after">${tx('查看较新记录')}</button>`);
      const empty = q?tr('没有找到匹配的消息'):tr('还没有消息，打个招呼吧');
      log.innerHTML = chunks.join('') || `<div class="ex-empty">${icon(q?'search':'chat')}${esc(empty)}</div>`;
      $('#exCount').textContent = q?tr('共 {n} 条',{n:thread.total??thread.messages.length}):'';
    }

    function showTail() {
      const retry = thread?.unread && failedSeen && thread.messages.at(-1)?.id===failedSeen;
      $('#exTail').hidden = !(active && thread && search.hidden && (!bottom() || thread.after || retry));
      $('#exTail span').textContent = retry && bottom()?tr('重试标为已读'):thread?.unread?tr('{n} 条未读',{n:thread.unread}):tr('回到最新');
    }

    // A receipt only covers the last displayed message. A newer delivery may already exist.
    async function markSeen() {
      if (!alive() || !active || !search.hidden || !thread?.unread || thread.after || !bottom() ||
          document.hidden || !document.hasFocus() || document.querySelector('dialog[open]')) return;
      const room = active, id = thread.messages.at(-1)?.id;
      if (!id || marking.has(id) || failedSeen===id || seenThrough.get(room)===id) return;
      marking.add(id);
      try {
        const result = await ctx.api('seen',{room,id});
        if (!alive()) return;
        seenThrough.set(room,id);
        const row = rooms.find(r=>r.id===room);
        if (row?.last?.id===id) row.unread = 0;
        if (active===room && thread?.messages.at(-1)?.id===id) thread.unread = 0;
        drawRooms();
        if (result.unread) await refresh();
      } catch (err) {
        if (alive() && active===room) {
          failedSeen = id;
          ctx.toast((err.message && tr(err.message)) || tr('未能标为已读'));
        }
      } finally {
        marking.delete(id);
        if (alive()) showTail();
      }
    }

    function jump(id,emphasize=true) {
      const row = messageNode(id);
      if (!row) return;
      row.scrollIntoView({block:emphasize?'center':'start'});
      if (emphasize) {
        log.querySelector('.ex-target')?.classList.remove('ex-target');
        row.classList.add('ex-target');
        row.querySelector('[data-ex-more]').focus({preventScroll:true});
      }
    }

    async function loadThread(position='keep',id='',snapshot=null) {
      const token = ++revision, room = active, q = keyword();
      if (!room || [...q].length>100) return;
      log.setAttribute('aria-busy','true');
      try {
        const cursor = id ? {around:id} :
          (position==='before'||position==='after') ? {[position]:thread[position]} :
          position==='keep' && thread?.after ? thread.cursor : {};
        let data = snapshot ?? await ctx.api('room',{room,query:q,...cursor});
        if (!alive() || token!==revision) return;
        if(position==='enter' && !id && !q && data.first_unread && !data.messages.some(m=>m.id===data.first_unread)){
          cursor.around=data.first_unread;
          data=await ctx.api('room',{room,query:q,...cursor});
        }
        if (!alive() || token!==revision) return;
        data.cursor=cursor;
        const y = log.scrollTop, pinned = bottom();
        const oldFocus = log.contains(document.activeElement) && document.activeElement;
        const focusId = oldFocus && oldFocus.closest('[data-ex-msg]')?.dataset.exMsg;
        const focusSelector = oldFocus?.classList?.contains('ex-cite')?'.ex-cite':
          oldFocus?.classList?.contains('ex-pending')?'[data-ex-answer]':
          oldFocus?.classList?.contains('ex-context')?'.ex-context':'[data-ex-more]';
        if (data.messages.at(-1)?.id===seenThrough.get(room) && !q) data.unread = 0;
        const first = !q && data.unread && data.messages.find(m=>!m.read_by.includes(ctx.alias));
        if (!q && (position==='enter' || !unreadAt)) unreadAt = first?.id || '';
        // A reply outside the search results can still resolve a visible request.
        const shouldRender = position!=='keep' || thread?.messages.length!==data.messages.length ||
          thread.total!==data.total || thread.before!==data.before || thread.after!==data.after ||
          data.messages.some((m,i)=>thread.messages[i].id!==m.id || thread.messages[i].read_by.length!==m.read_by.length ||
              thread.messages[i].acknowledged!==m.acknowledged || thread.messages[i].reply_pending!==m.reply_pending);
        thread = data;
        if (shouldRender) {
          closeMenu();
          drawMessages(q);
          if (id) jump(id);
          else if (first && (position==='enter' || (position==='keep' && pinned))) jump(first.id,false);
          else if (position==='restore') log.scrollTop = origin;
          else if (position==='results' || position==='after') log.scrollTop = 0;
          else if (position==='before') log.scrollTop = log.scrollHeight;
          else if (position==='tail' || position==='enter' || (pinned && !q)) log.scrollTop = log.scrollHeight;
          else log.scrollTop = y;
          if (focusId && !id) messageNode(focusId)?.querySelector(focusSelector)?.focus({preventScroll:true});
        }
        showTail();
        void markSeen();
      } catch (err) {
        if (!alive() || token!==revision) return;
        closeMenu();
        thread = null;
        $('#exCount').textContent = '';
        log.innerHTML = `<div class="ex-empty">${esc((err.message && tr(err.message)) || tr('未能读取消息'))}<button id="exRetry">${tx('重新加载')}</button></div>`;
        showTail();
      } finally {
        if (token===revision) log.removeAttribute('aria-busy');
      }
    }

    async function refresh(sent='') {
      await Promise.all([loadList(),loadThread(sent && sent===active && search.hidden?'tail':'keep')]);
    }

    function resetSearch() {
      clearTimeout(timer);
      $('#exFind').setAttribute('aria-expanded','false');
      $('#exFind').hidden = false;
      search.hidden = true;
      $('#exComposer').hidden = false;
      query.value = '';
      query.removeAttribute('aria-invalid');
      $('#exCount').textContent = '';
    }

    async function openRoom(id,target=null) {
      if (active===id) {
        (search.hidden?field:query).focus();
        return;
      }
      closeMenu();
      resetSearch();
      ++revision;
      active = id;
      thread = null;
      failedSeen = unreadAt = '';
      log.replaceChildren();
      $('#exTail').hidden = true;
      $('.ex-start').hidden = !!id;
      $('.ex-thread').hidden = !id;
      el.classList.toggle('ex-open',!!id);
      const r = rooms.find(row=>row.id===id);
      if (!r) {
        field.value = '';
        drawRooms();
        return;
      }
      if (!drafts.has(id)) drafts.set(id,{text:''});
      if (target?.reply) current().reply = target.reply;
      social.header(r);
      field.placeholder = tr('发消息给{name}…',{name:r.title});
      field.value = current().text;
      drawComposer();
      drawRooms();
      $('#exName').focus({preventScroll:true});
      await loadThread('enter',target?.id,target?.snapshot);
      if (target?.reply && alive() && active===id) field.focus({preventScroll:true});
    }

    async function openTarget(id,wantReply) {
      const token = revision;
      const valid = () => alive() && token===revision;
      const unavailable = () => ctx.toast(wantReply?tr('这条消息已无需回复或当前不可见。'):tr('这条消息已失效或当前不可见。'));
      if (typeof id!=='string' || !/^[0-9a-f]{32}$/.test(id)) return unavailable();
      try {
        // Resolve the room under the current identity. Never select a fallback room or
        // acknowledge messages until the exact target is still in the displayed snapshot.
        const row = await ctx.api('read',{id});
        if (!valid()) return;
        const room = row.room;
        if (row.id!==id || !rooms.some(r=>r.id===room)) return unavailable();
        const snapshot = await ctx.api('room',{room,query:'',around:id});
        if (!valid()) return;
        const m = snapshot.messages.find(item=>item.id===id);
        if (snapshot.id!==room || !m || m.room!==room || m.sender!==row.sender ||
            (wantReply && (group(room) || m.sender!==room || !m.request_reply || !m.reply_pending))) {
          return unavailable();
        }
        const reply = wantReply ? {id,sender:m.sender,text:m.text} : null;
        await openRoom(room,{id,snapshot,reply});
      } catch {
        if (valid()) unavailable();
      }
    }

    function startSearch() {
      if (search.hidden) {
        closeMenu();
        origin = log.scrollTop;
        $('#exFind').setAttribute('aria-expanded','true');
        $('#exFind').hidden = true;
        search.hidden = false;
        $('#exComposer').hidden = true;
        showTail();
      }
      query.focus();
      query.select();
    }

    function find() {
      clearTimeout(timer);
      closeMenu();
      ++revision;
      thread = null;
      log.replaceChildren();
      const invalid = [...keyword()].length>100;
      query.setAttribute('aria-invalid',String(invalid));
      $('#exCount').textContent = invalid?tr('最多 100 字'):'';
      if (invalid) {
        log.removeAttribute('aria-busy');
        return;
      }
      timer = setTimeout(()=>void loadThread(keyword()?'results':'restore'),150);
    }

    function exitSearch(id='') {
      if (search.hidden) {
        if (id) {
          if(messageNode(id)) jump(id);
          else void loadThread('restore',id);
        }
        return;
      }
      closeMenu();
      thread = null;
      resetSearch();
      log.replaceChildren();
      drawComposer();
      $('#exFind').focus();
      void loadThread('restore',id);
    }

    function drawComposer(keepLatest=bottom()) {
      const d = current();
      const length = [...d.text].length;
      const over = length>2000;
      $('#exQuote').hidden = !d.reply;
      requestReply.parentElement.hidden = group(active);
      requestReply.disabled = group(active) || !!d.sending;
      requestReply.checked = !group(active) && !!d.requestReply;
      $('#exClear').disabled = !!d.sending;
      $('#exQuote span').textContent = d.reply ? name(d.reply.sender)+' · '+d.reply.text : '';
      field.readOnly = !!d.sending;
      field.setAttribute('aria-invalid',String(over));
      field.style.height = 'auto';
      field.style.height = field.scrollHeight+'px';
      $('#exLength').textContent = length>=1600?length+' / 2000':'';
      $('#exFeedback').textContent = over?tr('消息最多 2000 字'):d.error || (d.sending?tr('发送中…'):'');
      $('#exFeedback').classList.toggle('ex-warning',!d.sending);
      $('#exHelp').hidden = !!$('#exFeedback').textContent;
      $('#exSend').disabled = !!d.sending || !d.text.trim() || over;
      if (keepLatest && search.hidden) log.scrollTop = log.scrollHeight;
      showTail();
    }

    function edit(text,reply) {
      const d = current();
      if (!d || d.sending) return;
      Object.assign(d, {text,reply,error:''});
      drawComposer();
      drawRooms();
    }

    async function send() {
      const room = active, d = current();
      if (!room || !search.hidden || d.sending || !d.text.trim() || [...d.text].length>2000) return;
      const reply_to = d.reply?.id || '';
      const request_reply = !group(room) && !!d.requestReply;
      // Reuse the request key while retrying an unchanged draft after an uncertain result.
      if (d.attempt?.text!==d.text || d.attempt.reply_to!==reply_to || !!d.attempt.request_reply!==request_reply) {
        d.attempt = {room,key:ctx.key(),text:d.text,reply_to};
        if (request_reply) d.attempt.request_reply = true;
      }
      d.sending = true;
      d.error = '';
      drawComposer();
      try {
        await ctx.api('send',d.attempt);
        if (!alive()) return;
        drafts.set(room,{text:''});
        if (active===room) {
          field.value = '';
          drawComposer();
          if (search.hidden) field.focus();
        }
        drawRooms();
        await refresh(room);
      } catch (err) {
        if (!alive()) return;
        d.sending = false;
        d.error = (err.message && tr(err.message)) || tr('发送结果未确认，请重试');
        if (active===room) drawComposer();
      }
    }

    function closeMenu(refocus=false) {
      if (!trigger) return;
      trigger.setAttribute('aria-expanded','false');
      menu.hidden = true;
      if (refocus) trigger.focus({preventScroll:true});
      trigger = null;
    }

    function openMenu(btn) {
      const repeat = trigger===btn;
      closeMenu();
      if (repeat) return;
      trigger = btn;
      trigger.setAttribute('aria-expanded','true');
      menu.hidden = false;
      for (const [action,disabled] of [
        ['reply',current().sending],['archive',!ctx.available('memory')],['task',!ctx.available('collaboration')]
      ]) {
        const item = menu.querySelector(`[data-ex-action="${action}"]`);
        item.disabled = !!disabled;
        item.title = disabled?(action==='reply'?tr('正在发送消息'):tr('模块未启用')):'';
      }
      const r = btn.getBoundingClientRect(), w = menu.offsetWidth, h = menu.offsetHeight;
      const x = r.left+w>innerWidth-8 ? r.right-w : r.left;
      const y = r.bottom+6+h>innerHeight-8 ? r.top-h-6 : r.bottom+6;
      menu.style.left = Math.max(8,x)+'px';
      menu.style.top = Math.max(8,y)+'px';
      menu.querySelector('button:enabled')?.focus({preventScroll:true});
    }

    function replyTo(m) {
      if (!m || current().sending) return;
      exitSearch();
      edit(current().text,{id:m.id,sender:m.sender,text:m.text});
      field.focus();
    }

    async function choose(action) {
      const m = thread?.messages.find(x=>x.id===trigger?.dataset.exMore);
      closeMenu(true);
      if (!m) return;
      if (action==='reply') return replyTo(m);
      // The host receives just the one selected identifier. No surrounding text or quotes.
      try {
        if (action==='archive') await ctx.archive(m.id);
        if (action==='task' && ctx.available('collaboration')) await ctx.toTask(m.id);
      } catch (err) {
        if (alive()) ctx.toast((err.message && tr(err.message)) || tr('未能打开目标模块'));
      }
    }

    on(list,'click',e=>{
      const b = e.target.closest('[data-ex-room]');
      if (b) openRoom(b.dataset.exRoom);
    });
    on($('#exBack'),'click',()=>{
      const previous = active;
      openRoom('');
      roomButton(previous)?.focus();
    });
    on($('#exProblem button'),'click',()=>void loadList());
    on($('#exFind'),'click',startSearch);
    on($('#exClose'),'click',()=>exitSearch());
    on(query,'input',find);
    on(log,'click',e=>{
      const btn = e.target.closest('button');
      if (btn?.dataset.page) void loadThread(btn.dataset.page);
      if (btn?.dataset.exMore) openMenu(btn);
      if (btn?.dataset.exJump) exitSearch(btn.dataset.exJump);
      if (btn?.dataset.exAnswer) replyTo(thread?.messages.find(m=>m.id===btn.dataset.exAnswer));
      if (btn?.id==='exRetry') void loadThread(search.hidden?'enter':'results');
    });
    on(log,'contextmenu',e=>{
      const b = e.target.closest('[data-ex-msg]')?.querySelector('[data-ex-more]');
      if (!b || !window.getSelection().isCollapsed) return;
      e.preventDefault();
      openMenu(b);
    });
    on(menu,'click',e=>{
      const b = e.target.closest('[data-ex-action]');
      if (b && !b.disabled) void choose(b.dataset.exAction);
    });
    on(document,'pointerdown',e=>{
      if (!menu.contains(e.target) && !trigger?.contains(e.target)) closeMenu();
    });
    on($('.ex-thread'),'click',e=>{
      if (!search.hidden && e.target.matches('.ex-head,#exLog,.ex-empty')) exitSearch();
    });
    on(document,'keydown',e=>{
      if (e.isComposing || e.keyCode===229 || e.defaultPrevented || document.querySelector('dialog[open]')) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase()==='f' && active) {
        e.preventDefault();
        startSearch();
      } else if (trigger) {
        if (e.key==='Escape' || e.key==='Tab') {
          if (e.key==='Escape') e.preventDefault();
          closeMenu(true);
        } else if (['ArrowDown','ArrowUp','Home','End'].includes(e.key)) {
          e.preventDefault();
          const options = [...menu.querySelectorAll('button:enabled')];
          const i = options.indexOf(document.activeElement);
          const next = e.key==='Home'?0:e.key==='End'?options.length-1:i+(e.key==='ArrowUp'?-1:1);
          options.at((next+options.length)%options.length)?.focus();
        }
      } else if (e.key==='Escape' && active && el.contains(document.activeElement)) {
        if (!search.hidden) exitSearch();
        else if (current().reply) $('#exClear').click();
        else if ($('#exBack').offsetWidth) $('#exBack').click();
      }
    });
    on(field,'keydown',e=>{
      if (e.key!=='Enter' || e.shiftKey || e.isComposing || e.keyCode===229) return;
      e.preventDefault();
      if (!e.repeat) void send();
    });
    on(field,'input',()=>edit(field.value,current()?.reply));
    on(requestReply,'change',()=>{
      const d = current();
      if (!d || d.sending || group(active)) return;
      d.requestReply = requestReply.checked;
      d.error = '';
      drawComposer();
    });
    on($('#exClear'),'click',()=>{
      edit(current().text,null);
      field.focus();
    });
    on($('#exSend'),'click',()=>void send());
    on(log,'scroll',()=>{
      closeMenu();
      showTail();
      void markSeen();
    });
    on($('#exTail'),'click',()=>{
      failedSeen = '';
      if(thread?.after){void loadThread('tail');return}
      log.scrollTop = log.scrollHeight;
      showTail();
      void markSeen();
    });
    on(window,'focus',()=>void markSeen());
    on(document,'visibilitychange',()=>void markSeen());
    on(window,'resize',()=>{
      closeMenu();
      if (active && search.hidden) {
        drawComposer($('#exTail').hidden);
        void markSeen();
      }
    });
    await loadList();
    if (alive() && (ctx.focusId || ctx.wantReply)) await openTarget(ctx.focusId,ctx.wantReply===true);
    return {
      refresh:()=>refresh(),
      dirty,
      dispose() {
        social.dispose();
        signal.abort();
        clearTimeout(timer);
        drafts.clear();
        seenThrough.clear();
        rooms = [];
        thread = null;
        el.remove();
      }
    };
  }
  return {mount};
})();

;(() => {
  'use strict';
  document.addEventListener('keydown', event => {
    if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
        event.key.toLowerCase() !== 'k' || event.repeat || event.defaultPrevented ||
        event.isComposing || event.keyCode === 229 || document.querySelector('dialog[open]')) return;
    const input = document.getElementById('exQuery');
    if (!input || input.disabled || input.readOnly) return;
    const button = document.getElementById('exFind');
    if (!input.getClientRects().length && button?.getClientRects().length && !button.disabled) button.click();
    if (!input.getClientRects().length) return;
    event.preventDefault();
    input.focus();
    input.select();
  });
})();
