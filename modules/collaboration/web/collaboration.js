(function () {
  'use strict';
  const tr = (key, values) => window.BayI18n.t('collaboration', key, values);
  const tx = (key, values) => esc(tr(key, values));
  const separator = document.documentElement.lang.startsWith('en') ? ', ' : '、';
  const paths = {
    todo: 'M20 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11M8 11l4 4 9-10',
    list: 'M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5',
    folder: 'M2 6a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2zM2 10h20',
    chat: 'M20 15a3 3 0 0 1-3 3H9l-5 3V6a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3zM8 8h8m-8 5h5',
    plus: 'M12 4v16M4 12h16',
    search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
    down: 'm6 9 6 6 6-6', back: 'm14 5-7 7 7 7', close: 'm6 6 12 12M18 6 6 18',
    check: 'm4 12 5 5L20 6', send: 'm3 4 18 8-18 8 3-8-3-8zM6 12h15',
    archive: 'M3 8h18v13H3z M2 3h20v5H2z M9 12h6',
    clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l4 2',
    history: 'M3 4v6h6M3 10a9 9 0 1 1 1 7M12 7v6l4 2',
    active: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M10 8l6 4-6 4z',
    pause: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M10 8v8m4-8v8',
    help: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M9 9a3 3 0 1 1 5 2c-1 1-2 1-2 3m0 3h.01',
    reassign: 'M3 7h17m-4-4 4 4-4 4m5 6H4m4-4-4 4 4 4',
    review: 'M4 4h15v16H4zM8 12l3 3 5-6',
    returned: 'm9 6-5 5 5 5M4 11h10a6.5 6.5 0 0 1 6.5 6.5',
    done: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M8 12l3 3 5-6'
  };
  const phases = {
    assigned: [tr('待接单'), 'clock'], active: [tr('执行中'), 'active'], review: [tr('待复验'), 'review'],
    returned: [tr('已退回'), 'returned'], declined: [tr('已拒单'), 'close'],
    reassign_requested: [tr('待改派'), 'reassign'], paused: [tr('已暂停'), 'pause'],
    help_requested: [tr('待答复'), 'help'], done: [tr('已完成'), 'done']
  };
  const events = {
    create: tr('创建任务'), accept: tr('接单'), discuss: tr('参与讨论'), submit: tr('交付任务'), return: tr('退回修改'), approve: tr('复验通过'),
    decline: tr('拒绝接单'), request_reassign: tr('申请改派'), reassign: tr('改派任务'), keep: tr('保留原分派'),
    pause: tr('暂停任务'), resume: tr('恢复任务'), ask_help: tr('请求帮助'), answer_help: tr('答复求助')
  };
  const pendingOps = {declined: 'decline', reassign_requested: 'request_reassign', paused: 'pause', help_requested: 'ask_help'};
  const outcomes = {
    project: tr('项目已创建'), create: tr('任务已分派'), accept: tr('已接单'), discuss: tr('讨论已发送'), submit: tr('已提交复验'),
    return: tr('已退回修改'), approve: tr('复验通过，任务已完成'), decline: tr('已拒绝接单，等待项目负责人处理'),
    request_reassign: tr('已申请改派，等待项目负责人处理'), reassign: tr('已改派，等待新执行人接单'), keep: tr('已保留原分派'),
    pause: tr('任务已暂停'), resume: tr('任务已恢复'), ask_help: tr('已发出求助'), answer_help: tr('已答复，任务已恢复')
  };
  const esc = raw => String(raw ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
  const option = (id, label, selected) => `<option value="${esc(id)}"${id === selected ? ' selected' : ''}>${esc(label)}</option>`;
  const dateFormat = new Intl.DateTimeFormat(document.documentElement.lang, {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'});
  function time(at) {
    const date = new Date(at);
    return `<time datetime="${date.toISOString()}" title="${date.toLocaleString(document.documentElement.lang)}">${dateFormat.format(date)}</time>`;
  }
  const button = (action, label, glyph, kind = 'plain') =>
    `<button type="button" data-team="${action}" class="tm-${kind}">${glyph ? icon(glyph) : ''}${esc(label)}</button>`;
  const empty = (msg, action = '', glyph = 'list') =>
    `<div class="tm-empty">${icon(glyph)}<p>${esc(msg)}</p>${action}</div>`;

  async function mount(ctx) {
    const host = document.createElement('div');
    host.id = 'team';
    host.innerHTML = `
      <aside class="tm-side" aria-label="${tx('协作范围')}"></aside>
      <section class="tm-list" aria-label="${tx('任务清单')}">
        <div class="tm-list-top"></div>
        <div class="tm-filters">
          <label>${icon('search')}<input id="teamFind" aria-keyshortcuts="Alt+K" title="${tx('搜索任务或成员 (Alt+K)')}" type="search" placeholder="${tx('搜任务或成员')}" aria-label="${tx('搜任务标题、说明或成员')}" maxlength="100" autocomplete="off"></label>
          <select id="teamFilter" aria-label="${tx('按状态筛选')}"><option value="">${tx('全部状态')}</option>
          ${Object.entries(phases).map(([id, phase]) => option(id, phase[0])).join('')}</select>
        </div>
        <div class="tm-rows"></div>
      </section>
      <section class="tm-pane" aria-label="${tx('项目会话与任务详情')}"><p class="tm-empty" role="status">${tx('正在读取任务…')}</p></section>
      <dialog id="teamDialog" aria-labelledby="teamDialogTitle"></dialog>`;
    ctx.root.replaceChildren(host);
    const find = q => host.querySelector(q);
    const side = find('.tm-side'), rows = find('.tm-rows'), pane = find('.tm-pane');
    const search = find('#teamFind'), filter = find('#teamFilter'), dialog = find('#teamDialog');
    const label = id => ctx.labels[id] || id;
    const names = ids => ids.map(label).join(separator);
    const project = id => board.projects.find(p => p.id === id);
    const task = id => board.tasks.find(t => t.id === id);
    const drafts = new Map();
    const postRetries = new Map();
    let room = null;
    let board = {projects: [], tasks: [], todo: []}, scope = 'all', selected = '';
    const focus = ctx.focusId != null && ctx.focusId !== '';
    let source = focus ? null : ctx.source, newTaskPending = !!source, afterProject = false;
    let generation = 0, writing = false, deferred = false, disposed = false;
    let retry = null, currentAction = null;
    const alive = () => !disposed && host.isConnected;
    const scopes = {all: tr('全部任务'), todo: tr('我的待办'), involved: tr('我参与的')};
    const involved = t => t.history.some(h => h.actor === ctx.alias);
    const scopeName = () => scopes[scope] || project(scope)?.title;
    const narrow = () => matchMedia('(max-width: 720px)').matches;

    function navigation() {
      const entry = (op, id, title, count, glyph) => `
        <button type="button" data-team="${op}" data-id="${esc(id)}" class="tm-navline" ${scope === id ? 'aria-current="true"' : ''} title="${esc(title)}">
          ${icon(glyph)}<span class="tm-clip">${esc(title)}</span><span class="tm-count">${count}</span>
        </button>`;
      const counts = new Map();
      board.tasks.forEach(t => counts.set(t.project, (counts.get(t.project) || 0) + 1));
      return `<nav aria-label="${tx('任务范围')}">
          ${entry('todo', 'todo', scopes.todo, board.todo.length, 'todo')}
          ${entry('involved', 'involved', scopes.involved, board.tasks.filter(involved).length, 'history')}
          ${entry('all', 'all', scopes.all, board.tasks.length, 'list')}
        </nav>
        <div class="tm-section"><h3>${tx('我的项目')}</h3>${button('project-new', tr('新建项目'), 'plus', 'link')}</div>
        <nav aria-label="${tx('选择项目')}">${board.projects.map(p => entry('project', p.id, p.title, counts.get(p.id) || 0, 'folder')).join('') || `<small>${tx('暂时没有参与的项目')}</small>`}</nav>`;
    }

    function drawScope() {
      side.innerHTML = `<h2>${tx('我的工作')}</h2>${navigation()}`;
      const title = esc(scopeName()), p = project(scope);
      find('.tm-list-top').innerHTML = `
        <div class="tm-list-title">
          <h1 tabindex="-1" title="${title}" class="tm-clip">${p ? tx('项目任务') : title}</h1>
          <button class="tm-fold" type="button" data-team="spaces" aria-haspopup="dialog" title="${tx('切换范围或新建项目')}"><span class="tm-clip">${title}</span>${icon('down')}</button>
          ${button('task-new', tr('新建任务'), 'plus', 'primary')}
        </div>
        ${p ? `<small class="tm-members">${tx('项目成员')}　${esc(names(p.members))}</small>
          <button type="button" data-team="thread" data-id="${esc(p.id)}" class="tm-thread-open"${room ? ' aria-current="true"' : ''}>
            ${icon('chat')}${tx('项目会话')}<span>${drafts.has('post:' + p.id) ? tx('有草稿') : tx('进度与讨论')}</span>
          </button>` : ''}
        ${scope === 'involved' ? `<small class="tm-members">${tx('我发起、处理或讨论过的任务')}</small>` : ''}`;
    }

    function filtered() {
      const keyword = search.value.trim().toLowerCase();
      const todo = new Set(board.todo);
      const inScope = t => scope === 'all' || scope === t.project || (scope === 'todo' && todo.has(t.id)) || (scope === 'involved' && involved(t));
      return board.tasks.filter(t => inScope(t)
        && (!filter.value || t.status === filter.value)
        && (!keyword || [t.title, t.text, ...[t.creator, t.assignee, t.reviewer, t.helper, project(t.project).owner]
          .filter(Boolean).map(label)].some(s => s.toLowerCase().includes(keyword))));
    }

    function status(t) {
      const [text, glyph] = phases[t.status];
      return `<span class="tm-status" data-status="${t.status}">${icon(glyph)}${esc(text)}</span>`;
    }

    function ownership(t) {
      if (t.status === 'help_requested') return tr('等待{name}答复',{name:label(t.helper)});
      if (t.status === 'declined' || t.status === 'reassign_requested') return tr('等待项目负责人{name}处理',{name:label(project(t.project).owner)});
      if (t.status === 'paused') return tr('等待{name}恢复任务',{name:label(t.assignee)});
      return tr('{assignee}执行 · {reviewer}复验',{assignee:label(t.assignee),reviewer:label(t.reviewer)});
    }

    function drawRows() {
      const items = filtered();
      if (!room && !items.some(t => t.id === selected)) {
        selected = items[0]?.id || '';
        host.classList.remove('tm-open');
      }
      if (!items.length) {
        if (filter.value || search.value.trim()) rows.innerHTML = empty(tr('没有符合条件的任务'), button('reset', tr('清除筛选'), '', 'link'), 'search');
        else if (!board.projects.length) rows.innerHTML = empty(tr('先建一个项目，邀请伙伴一起工作。'), button('project-new', tr('新建项目'), 'plus', 'primary'), 'folder');
        else if (scope === 'todo') rows.innerHTML = empty(tr('眼下没有需要你处理的任务'), button('all', tr('查看全部任务'), '', 'link'), 'done');
        else if (scope === 'involved') rows.innerHTML = empty(tr('还没有参与记录'), button('all', tr('查看全部任务'), '', 'link'), 'history');
        else if (room) rows.innerHTML = empty(tr('还没有任务。可以先在会话里商量分工。'));
        else rows.innerHTML = empty(tr('这里还没有任务'), button('task-new', tr('新建任务'), 'plus', 'link'));
        return;
      }
      const scroll = rows.scrollTop;
      rows.innerHTML = items.map(t => `
        <button type="button" data-team="task" data-id="${esc(t.id)}" class="tm-row"${t.id === selected ? ' aria-current="true"' : ''}>
          <span>${status(t)}${time(t.updated)}</span>
          <b title="${esc(t.title)}">${esc(t.title)}</b>
          <span class="tm-clip">${scope === t.project ? '' : esc(project(t.project).title) + ' · '}${esc(ownership(t))}</span>
        </button>`).join('');
      rows.scrollTop = scroll;
    }

    function candidates(t, op) {
      return project(t.project).members.filter(id => id !== t.assignee && (op !== 'reassign' || id !== t.reviewer));
    }

    function recordLabel(h) {
      if (h.op === 'reassign') return tr('将任务从{old}改派给{next}',{old:label(h.from_assignee),next:label(h.assignee)});
      if (h.op === 'ask_help') return tr('向{name}请求帮助',{name:label(h.helper)});
      return events[h.op];
    }

    function pendingRecord(t) {
      const op = pendingOps[t.status];
      return op && t.history.findLast(h => h.op === op);
    }

    function pendingNote(t) {
      const h = pendingRecord(t);
      if (!h) return '';
      const noCandidate = ['declined', 'reassign_requested'].includes(t.status) && !candidates(t, 'reassign').length;
      return `<div class="tm-pending">
        <b>${esc(label(h.actor))}${esc(recordLabel(h))}</b>
        <p class="tm-note" tabindex="0">${esc(h.text)}</p>
        ${noCandidate ? `<small>${tx('项目内没有其他可接手的成员。项目负责人可以说明原因，保留原分派。')}</small>` : ''}
      </div>`;
    }

    function actionBar(t) {
      const me = ctx.alias, owner = project(t.project).owner;
      let hint = '', actions = '';
      if (t.status === 'done') {
        if (ctx.available('memory')) actions = button('archive', tr('存入记忆库'), 'archive', 'outline');
        else hint = tr('记忆库未启用');
      } else if (t.status === 'review') {
        if (me === t.reviewer) actions = button('return', tr('退回修改'), '', 'outline') + button('approve', tr('复验通过'), 'check', 'primary');
        else hint = tr('等待{name}复验',{name:label(t.reviewer)});
      } else if (t.status === 'declined' || t.status === 'reassign_requested') {
        if (me !== owner) hint = ownership(t);
        else if (candidates(t, 'reassign').length) {
          actions = button('keep', events.keep, '', 'outline') + button('reassign', events.reassign, 'reassign', 'primary');
        } else actions = button('keep', events.keep, 'check', 'primary');
      } else if (t.status === 'help_requested') {
        if (me === t.helper) actions = button('answer_help', events.answer_help, 'send', 'primary');
        else hint = ownership(t);
      } else if (t.status === 'paused') {
        if (me === t.assignee) actions = button('resume', events.resume, 'active', 'primary');
        else hint = ownership(t);
      } else if (me === t.assignee) {
        if (t.status === 'assigned') actions = button('decline', events.decline, '', 'outline') + button('accept', tr('接单'), 'check', 'primary');
        else actions = `<button type="button" data-team="more" class="tm-outline" aria-haspopup="dialog">${tx('更多操作')}${icon('down')}</button>`
          + button('submit', t.status === 'returned' ? tr('重新交付') : tr('交付任务'), 'send', 'primary');
      } else {
        const name = label(t.assignee);
        hint = t.status === 'assigned' ? tr('等待{name}接单',{name})
          : t.status === 'returned' ? tr('等待{name}重新交付',{name}) : tr('等待{name}交付',{name});
      }
      return `<div class="tm-actionbar">
        <button type="button" class="tm-back" data-team="back" aria-label="${tx('返回任务清单')}">${icon('back')}</button>
        ${status(t)}<span class="tm-hint">${esc(hint)}</span>${actions}</div>`;
    }

    // The checklist belongs to the task. Each decision keeps its own snapshot.
    function criteriaRows(criteria, checks) {
      return `<ol class="tm-criteria-list">${criteria.map((line, i) =>
        `<li data-criterion="${i + 1}"${checks ? ` data-check="${checks[i]}"` : ''}>
          <span>${esc(line)}</span>
          ${checks ? `<small>${checks[i] ? icon('check') + tx('已通过') : tx('未勾选')}</small>` : ''}
        </li>`).join('')}</ol>`;
    }

    function criteriaPanel(t) {
      if (!t.criteria?.length) return '';
      // On resubmission a previous verdict is only shown in its history entry.
      const last = t.history.findLast(h => ['submit', 'return', 'approve'].includes(h.op));
      const checks = last?.checks;
      const summary = checks
        ? tr('已通过 {n}/{total} 项', {n: checks.filter(Boolean).length, total: checks.length})
        : tr('共 {n} 项', {n: t.criteria.length});
      return `<section id="teamCriteria" aria-labelledby="teamCriteriaTitle">
        <div class="tm-description"><h3 id="teamCriteriaTitle">${tx('验收标准')}</h3><small>${esc(summary)}</small></div>
        ${criteriaRows(t.criteria, checks)}
      </section>`;
    }

    function history(t) {
      let delivery = 0;
      const entries = t.history.map(h => {
        const verb = h.op === 'submit' && ++delivery > 1 ? tr('重新交付') : recordLabel(h);
        return `<li data-op="${esc(h.op)}">
            <div><b>${esc(label(h.actor))}</b><span>${esc(verb)}</span>${time(h.at)}</div>
            ${h.text ? `<p class="tm-note">${esc(h.text)}</p>` : ''}
            ${t.criteria?.length && h.checks ? criteriaRows(t.criteria, h.checks) : ''}
          </li>`;
      });
      return `<div class="tm-records"><h3>${icon('history')}${tx('协作记录')}</h3><small>${tx('最新在前')}</small></div>
        <ol class="tm-timeline">${entries.reverse().join('')}</ol>`;
    }

    function threadItem(h) {
      const mine = h.actor === ctx.alias;
      const who = esc(label(h.actor));
      // Legacy project replies are stored with a protocol label. Keep the
      // original for lookup, without mixing a transport marker into speech.
      const routed = h.op === 'post' && h.text?.startsWith('〔合成回执〕');
      const body = routed ? h.text.slice('〔合成回执〕'.length) : h.text;
      if (routed && body === '已收到这条合成消息。') {
        return `<li class="tm-log-event" data-op="post"><details class="tm-ack">
          <summary>${who} · ${tx('收件详情')}</summary><span>${time(h.at)} ${esc(body)}</span>
        </details></li>`;
      }
      const taskLink = h.task ? `<button type="button" data-team="thread-task" data-id="${esc(h.task)}"
          class="tm-task-link" title="${tx('查看任务 · {name}',{name:h.title})}">${icon('todo')}<span class="tm-clip">${esc(h.title)}</span></button>` : '';
      const event = h.task ? `<span>${esc(recordLabel(h))}</span>${taskLink}` : '';
      if (!h.text) return `<li class="tm-log-event" data-op="${esc(h.op)}">
        <b>${who}</b>${event}${time(h.at)}</li>`;
      return `<li class="tm-message${mine ? ' tm-mine' : ''}" data-op="${esc(h.op)}">
        <i class="tm-avatar" data-person="${esc(h.actor)}" aria-hidden="true"></i>
        <div><div class="tm-author"><b>${who}</b>${time(h.at)}</div>
          <div class="tm-bubble">${event ? `<div class="tm-related">${event}</div>` : ''}
          <p class="tm-note">${esc(body)}</p></div>
        </div>
      </li>`;
    }

    function progress({total, done, review, active}) {
      return total ? `<div>${tx('已完成')} <b>${done} / ${total}</b></div>
        <progress value="${done}" max="${total}" aria-label="${tx('已完成任务')}"></progress>
        <span>${tx('待复验 {review}　其余未完成 {active}',{review,active})}</span>` : `<span>${tx('尚未分派任务')}</span>`;
    }

    function openThread(id) {
      const p = project(id);
      if (!p?.members.includes(ctx.alias)) return unavailable();
      room = {id, ticket: 0, before: null, items: []};
      selected = '';
      host.classList.add('tm-open');
      const draft = drafts.get('post:' + id) || '';
      pane.innerHTML = `
        <div class="tm-thread-heading">
          <button type="button" class="tm-back" data-team="back" aria-label="${tx('返回任务清单')}">${icon('back')}</button>
          <h2 tabindex="-1" class="tm-clip" id="teamThreadTitle" title="${esc(p.title)}">${esc(p.title)}</h2>
          <span>${icon('chat')}${tx('项目会话')}</span>
        </div>
        <div class="tm-progress" aria-label="${tx('项目进度')}"></div>
        <div class="tm-thread-wrap">
          <div class="tm-thread" tabindex="0" aria-label="${tx('按时间排列的项目会话')}">
            <p class="tm-empty" role="status">${tx('正在读取项目会话…')}</p>
          </div>
          <button type="button" data-team="latest" class="tm-outline" hidden>${icon('down')}${tx('有新消息')}</button>
        </div>
        <form class="tm-compose tm-post">
          <textarea id="teamPost" name="text" rows="2" maxlength="4000" aria-label="${tx('项目发言')}" placeholder="${tx('和项目成员商量下一步…')}"></textarea>
          <div><small>${tx('项目成员可见　Ctrl + Enter 发送')}</small>
            <button data-team="post" type="submit" class="tm-primary" ${draft.trim() ? '' : 'disabled'}>${icon('send')}${tx('发送')}</button>
          </div>
        </form>`;
      find('#teamPost').value = draft;
      const feed = find('.tm-thread');
      feed.addEventListener('scroll', () => {
        if (feed.isConnected && feed.scrollHeight - feed.scrollTop - feed.clientHeight < 35) find('[data-team=latest]').hidden = true;
      });
    }

    async function readThread(earlier = false, sent = false) {
      const view = room;
      if (!view || (earlier && !view.before)) return;
      const ticket = ++view.ticket, feed = find('.tm-thread');
      const valid = () => alive() && view === room && ticket === view.ticket;
      const args = {project: view.id};
      if (earlier) args.before = view.before;
      feed.setAttribute('aria-busy', 'true');
      try {
        const page = await ctx.api('thread', args);
        if (!valid()) return;
        if (page.project !== view.id) return unavailable();
        find('.tm-progress').innerHTML = progress(page.progress);
        find('.tm-thread-error')?.remove();
        const previous = view.items;
        const height = feed.scrollHeight, scroll = feed.scrollTop;
        const follow = !previous.length || sent || height - scroll - feed.clientHeight < 45;
        // Project entries are append-only. Older and newer pages share the same strictly increasing clock.
        const sameTail = previous.length && previous.at(-1).at === page.items.at(-1)?.at;
        if (earlier) {
          view.items = page.items.concat(previous);
          view.before = page.next_before;
        } else if (!sameTail) {
          const start = previous.findIndex(item => item.at === page.items[0]?.at);
          if (start >= 0 && page.more) view.items = previous.slice(0, start).concat(page.items);
          else {
            // No overlap after a long absence. Do not join disjoint pages across a gap.
            view.items = page.items;
            view.before = page.next_before;
          }
        } else if (!sent) return;
        feed.innerHTML = view.items.length
          ? (view.before ? button('earlier', tr('查看更早的消息'), 'history', 'link') : '')
            + `<ol>${view.items.map(threadItem).join('')}</ol>`
          : empty(tr('还没有消息。发个开场白，和伙伴一起商量吧。'), '', 'chat');
        const latest = find('[data-team=latest]');
        if (earlier) feed.scrollTop = scroll + feed.scrollHeight - height;
        else if (follow) {
          feed.scrollTop = feed.scrollHeight;
          latest.hidden = true;
        } else {
          feed.scrollTop = scroll;
          latest.hidden = false;
        }
      } catch (e) {
        if (!valid()) return;
        if (e.status === 403 || e.status === 404) return unavailable();
        feed.querySelector('[role=status]')?.remove();
        find('.tm-thread-error')?.remove();
        feed.insertAdjacentHTML('afterend', `<div class="tm-thread-error" role="alert">
          ${tx('会话读取失败')}${button('thread-retry', tr('重新读取'), '', 'link')}</div>`);
      } finally {
        if (valid()) feed.removeAttribute('aria-busy');
      }
    }

    function drawDetail() {
      room = null;
      find('.tm-thread-open')?.removeAttribute('aria-current');
      const t = task(selected);
      if (!t) {
        pane.innerHTML = board.projects.length
          ? empty(tr('选择项目查看会话，或选择任务查看详情。'), '', 'todo')
          : empty(tr('每个项目都有独立会话。新建项目后，就可以和成员商量分工。'), '', 'chat');
        return;
      }
      const draft = drafts.get(t.id) || '';
      const person = (role, id) => `<div><i class="tm-avatar" data-person="${esc(id)}" aria-hidden="true"></i>
        <div><small>${esc(role)}</small><b>${esc(label(id))}</b></div></div>`;
      pane.innerHTML = `${actionBar(t)}
        <div class="tm-reading" tabindex="0" aria-label="${tx('任务说明与协作记录')}">
          <div class="tm-lake">
            <div>${icon('folder')}<span>${esc(project(t.project).title)} · ${tx('项目负责人{name}',{name:label(project(t.project).owner)})}</span></div>
            <h2 id="teamTitle" tabindex="-1"${t.title.length > 15 ? ' data-long' : ''}>${esc(t.title)}</h2>
            <button type="button" data-team="thread" data-id="${esc(t.project)}">${icon('chat')}${tx('查看项目会话')}</button>
          </div>
          <div class="tm-people">${person(tr('发起人'), t.creator)}${person(tr('执行人'), t.assignee)}${person(tr('复验人'), t.reviewer)}</div>
          ${pendingNote(t)}
          <div class="tm-description"><h3>${tx('任务说明')}</h3>${t.source === 'exchange' ? `<small>${tx('来自日常交流')}</small>` : ''}</div>
          <p class="tm-note">${esc(t.text)}</p>
          ${criteriaPanel(t)}
          ${history(t)}
        </div>
        ${t.status === 'done' ? (draft ? `
          <div class="tm-compose">
            <textarea aria-label="${tx('未发送的讨论')}" rows="2" readonly></textarea>
            <div><small>${tx('任务已完成，讨论未发送。')}</small>${button('dismiss', tr('清除草稿'), '', 'link')}</div>
          </div>` : '') : `
          <form class="tm-compose">
            <textarea id="teamDiscuss" name="text" rows="2" maxlength="4000" aria-label="${tx('任务讨论')}" placeholder="${tx('和项目成员讨论这项任务…')}"></textarea>
            <div><small>${tx('Ctrl + Enter 发送')}</small>
              <button data-team="discuss" type="submit" class="tm-primary" ${draft.trim() ? '' : 'disabled'}>${icon('send')}${tx('发送')}</button>
            </div>
          </form>`}`;
      if (draft) pane.querySelector('.tm-compose textarea').value = draft;
    }

    function clearFilters() {
      search.value = filter.value = '';
      rows.scrollTop = 0;
    }

    function chooseScope(id) {
      scope = id;
      selected = '';
      room = null;
      host.classList.remove('tm-open');
      if (project(id)) openThread(id);
      clearFilters();
      drawScope();
      drawRows();
      if (room) {
        find('#teamThreadTitle').focus({preventScroll: true});
        return readThread();
      }
      drawDetail();
      (find('.tm-navline[aria-current]')?.offsetWidth ? find('.tm-navline[aria-current]') : find('.tm-fold'))?.focus();
    }

    function chooseTask(id) {
      selected = id;
      rows.querySelector('[aria-current]')?.removeAttribute('aria-current');
      rows.querySelectorAll('[data-id]').forEach(b => { if (b.dataset.id === id) b.setAttribute('aria-current', 'true'); });
      host.classList.add('tm-open');
      drawDetail();
      if (narrow()) find('#teamTitle')?.focus({preventScroll: true});
    }

    function back() {
      host.classList.remove('tm-open');
      (rows.querySelector('[aria-current]') || find('.tm-thread-open'))?.focus();
    }

    function openDialog(action, heading, body, submitLabel, focus) {
      currentAction = action;
      dialog.innerHTML = `
        <div class="tm-dialog-head">
          <h2 id="teamDialogTitle">${esc(heading)}</h2>
          <button type="button" class="tm-close" data-team="cancel" aria-label="${tx('关闭')}">${icon('close')}</button>
        </div>
        ${submitLabel ? `
          <form autocomplete="off">
            <div class="tm-form-fields">${body}</div>
            <div class="tm-dialog-foot">
              <div role="alert" class="tm-error"></div>
              ${button('cancel', tr('取消'))}<button type="submit" class="tm-primary">${esc(submitLabel)}</button>
            </div>
          </form>` : `<div class="tm-spaces">${body}</div>`}`;
      if (!dialog.open) dialog.showModal();
      dialog.scrollTop = 0;
      dialog.querySelector(focus)?.focus({preventScroll: true});
    }

    function closeDialog(cancelled = true) {
      if (cancelled) {
        if (currentAction?.op === 'create' || afterProject) source = null;
        retry = null;
      }
      currentAction = null;
      afterProject = false;
      dialog.close();
      dialog.replaceChildren();
      if (cancelled && deferred) refresh();
    }

    function openProject(thenTask = false) {
      afterProject = thenTask;
      const members = Object.keys(ctx.labels).filter(id => id !== ctx.alias).map(id =>
        `<label><input type="checkbox" name="members" value="${esc(id)}"><i class="tm-avatar" data-person="${esc(id)}" aria-hidden="true"></i>${esc(label(id))}</label>`);
      if(!members.length){
        afterProject=false;
        return openDialog({op:'partners'},tr('暂时没有可选成员'),
          `<p class="tm-info">${tx('新项目需要至少两位成员。请先在书桌的「账号与设备」批准一位有协作权限的伙伴，再创建项目。')}</p>`+button('cancel',tr('知道了')),'', '[data-team=cancel]');
      }
      openDialog({op: 'project'}, tr('新建项目'), `
        ${thenTask ? `<p class="tm-info">${tx('先建一个项目，接下来再填写任务。')}</p>` : ''}
        <label class="tm-field">${tx('项目名称')}<input name="title" required maxlength="40" placeholder="${tx('用一个短名字标明工作范围')}"></label>
        <fieldset class="tm-partners">
          <legend>${tx('项目成员')}</legend>
          <small>${tx('你（{name}）已加入，请至少再选一位。新项目会单独开一条会话，只有项目成员能查看任务和讨论。',{name:label(ctx.alias)})}</small>
          <div>${members.join('')}</div>
        </fieldset>`, tr('创建项目'), '[name=title]');
    }

    function setPeople(reset) {
      const {project: projectField, assignee, reviewer} = dialog.querySelector('form').elements;
      const people = project(projectField.value)?.members || [];
      dialog.querySelector('.tm-members').textContent = people.length ? tr('项目成员')+'　' + names(people) : tr('选择项目后，成员都能看到你填写的任务。');
      if (reset) assignee.innerHTML = people.map(id => option(id, label(id), ctx.alias)).join('');
      reviewer.innerHTML = people.filter(id => id !== assignee.value).map(id => option(id, label(id), reviewer.value)).join('');
      assignee.disabled = reviewer.disabled = !people.length;
    }

    function openTask() {
      newTaskPending = false;
      if (!board.projects.length) return openProject(true);
      const target = project(scope)?.id || (source ? '' : board.projects[0].id);
      const choices = board.projects.map(p => option(p.id, p.title, target)).join('');
      openDialog({op: 'create'}, source ? tr('从交流新建任务') : tr('新建任务'), `
        ${source ? `<div class="tm-info">
            <p>${tx('原消息仅你可见。项目成员只会看到你填写的内容和“来自日常交流”的标记。')}</p>
            <details><summary>${tx('查看原消息')}</summary>
              <div><b>${esc(label(source.sender))}</b>　${time(source.at)}</div>
              <p class="tm-note">${esc(source.text)}</p>
            </details></div>` : ''}
        <label class="tm-field">${tx('所属项目')}<select name="project" required>
          <option value="" disabled${target ? '' : ' selected'}>${tx('请选择项目')}</option>${choices}
        </select><small class="tm-members"></small></label>
        <label class="tm-field">${tx('任务标题')}<input name="title" maxlength="90" required placeholder="${tx('要完成哪件事')}"></label>
        <label class="tm-field">${tx('任务说明')}<textarea name="text" maxlength="4000" rows="3" required placeholder="${tx('说明要完成的工作和交付物')}"></textarea></label>
        <label class="tm-field" for="teamCriteriaInput">${tx('验收标准（选填）')}
          <textarea id="teamCriteriaInput" name="criteria" rows="3" aria-describedby="teamCriteriaHint"
            placeholder="${tx('每行一项，写明如何判断交付合格')}"></textarea>
          <small id="teamCriteriaHint">${tx('最多 12 项，每项 160 字。分派后不可修改。')}</small>
        </label>
        <div class="tm-roles">
          <label class="tm-field">${tx('执行人')}<select name="assignee" required></select></label>
          <label class="tm-field">${tx('复验人')}<select name="reviewer" required></select></label>
          <small>${tx('由另一位项目成员独立复验。')}</small>
        </div>`, tr('创建并分派'), target ? '[name=title]' : '[name=project]');
      setPeople(true);
    }

    function openMore() {
      const item = (op, glyph, hint) => `<button type="button" data-team="${op}">
          ${icon(glyph)}<span><b>${esc(events[op])}</b><small>${esc(hint)}</small></span>
        </button>`;
      openDialog({op: 'more'}, tr('更多操作'), `<div class="tm-more">
        ${item('ask_help', 'help', tr('指定一名项目成员答复问题'))}
        ${item('pause', 'pause', tr('暂停执行，稍后由你恢复'))}
        ${item('request_reassign', 'reassign', tr('请项目负责人安排其他成员接手'))}
      </div>`, '', '[data-team=ask_help]');
    }

    function reviewFields(criteria, op, priorChecks) {
      return `<fieldset class="tm-review-checks" aria-describedby="teamReviewHint">
        <legend>${tx('验收标准')}<span id="teamReviewProgress" role="status" aria-atomic="true"></span></legend>
        <small id="teamReviewHint">${op === 'approve' ? tx('逐项勾选本次交付中已通过的标准。全部通过后才能确认。')
          : tx('勾选已通过的标准，在退回原因中说明需要修改的地方。')}</small>
        ${criteria.map((line, i) => `<label>
          <input type="checkbox" name="checks" value="${i}"${priorChecks?.[i] ? ' checked' : ''}>
          <span>${esc(line)}</span>
        </label>`).join('')}
      </fieldset>`;
    }

    function updateChecks() {
      const total = currentAction.checkCount;
      if (!total) return;
      const n = dialog.querySelectorAll('[name=checks]:checked').length;
      dialog.querySelector('#teamReviewProgress').textContent = tr('已勾选 {n}/{total} 项', {n, total});
      if (currentAction.op === 'approve' && !currentAction.stale) dialog.querySelector('[type=submit]').disabled = n !== total;
    }

    function openAction(op, t, priorChecks) {
      const review = op === 'return' || op === 'approve';
      const resubmit = op === 'submit' && t.status === 'returned';
      const previous = review || resubmit ? t.history.findLast(h => h.op === (review ? 'submit' : 'return')) : pendingRecord(t);
      const owner = label(project(t.project).owner), assignee = label(t.assignee);
      const original = phases[t.previous_status]?.[0];
      const [caption, placeholder, send, hint] = {
        submit: [tr('交付说明'), tr('写下完成的内容和验证结果'), tr('提交复验'), tr('提交后，等待{name}独立复验。',{name:label(t.reviewer)})],
        return: [tr('退回原因'), tr('写下需要修改的地方和复验要求'), tr('确认退回'), tr('退回后，由{name}修改并重新交付。',{name:assignee})],
        approve: [tr('复验意见（选填）'), tr('写下你核对过的内容'), tr('确认通过'), tr('通过后任务即完成，讨论将关闭。')],
        decline: [tr('拒绝原因'), tr('说明为什么无法接下任务'), tr('确认拒绝'), tr('由项目负责人{name}处理，任务会保留在项目中。',{name:owner})],
        request_reassign: [tr('改派原因'), tr('说明已有进展以及需要交接的工作'), tr('提交申请'), tr('项目负责人{name}会决定是否改派。在此之前可以继续讨论。',{name:owner})],
        reassign: [tr('交接说明'), tr('写下改派原因和需要接手的工作'), tr('确认改派'), tr('原执行人是{assignee}。新执行人需要接单，复验人仍为{reviewer}。',{assignee,reviewer:label(t.reviewer)})],
        keep: [tr('保留原因'), tr('说明继续由原执行人负责的原因'), tr('确认保留'), t.status === 'declined' ? tr('任务将回到「{status}」，由{name}重新接单。',{status:original,name:assignee})
          : tr('任务将回到「{status}」，由{name}继续执行。',{status:original,name:assignee})],
        pause: [tr('暂停原因'), tr('说明暂停原因和恢复条件'), tr('确认暂停'), tr('任务保留在你的待办里，恢复后可以继续交付。')],
        resume: [tr('恢复说明'), tr('写下目前的进展或已解决的问题'), tr('确认恢复'), tr('任务将回到「{status}」，由你继续执行。',{status:original})],
        ask_help: [tr('求助内容'), tr('写下遇到的问题和希望得到的帮助'), tr('发出求助'), tr('项目成员都能查看，指定的协助人答复后即可继续执行。')],
        answer_help: [tr('答复内容'), tr('写下建议、解决办法或下一步安排'), tr('发送答复'), tr('任务将回到「{status}」，由{name}继续执行。',{status:original,name:assignee})]
      }[op];
      const person = op === 'reassign' ? 'assignee' : op === 'ask_help' ? 'helper' : '';
      const checkCount = review ? t.criteria?.length || 0 : 0;
      openDialog({op, id: t.id, rev: t.rev, checkCount}, resubmit ? tr('重新交付') : events[op], `
        <div class="tm-info">
          <b>${esc(t.title)}</b>
          ${previous ? `<small>${esc(label(previous.actor))} · ${esc(recordLabel(previous))}</small><p class="tm-note">${esc(previous.text)}</p>` : ''}
        </div>
        ${checkCount ? reviewFields(t.criteria, op, priorChecks) : ''}
        ${op === 'submit' && t.criteria?.length ? `<div class="tm-submit-criteria">
          <strong>${resubmit ? tx('上次复验结果') : tx('验收标准')}</strong>
          ${criteriaRows(t.criteria, resubmit ? previous?.checks : null)}
        </div>` : ''}
        ${person ? `<label class="tm-field">${op === 'reassign' ? tx('新执行人') : tx('协助人')}
          <select name="${person}" required>
            <option value="" disabled selected>${tx('请选择项目成员')}</option>
            ${candidates(t, op).map(id => option(id, label(id))).join('')}
          </select></label>` : ''}
        <label class="tm-field">${esc(caption)}<textarea name="text" rows="5" maxlength="4000" placeholder="${esc(placeholder)}" ${op === 'approve' ? '' : 'required'}></textarea></label>
        <small>${esc(hint)}</small>`, send, person ? 'select' : checkCount ? '[name=checks]' : '[name=text]');
      updateChecks();
    }

    function showError(message, field) {
      if (!dialog.open) return ctx.toast(message);
      dialog.querySelector('.tm-error').textContent = message;
      field?.focus();
    }

    function submitDialog(form) {
      const {op, id, rev} = currentAction;
      const values = new FormData(form);
      const title = values.get('title')?.trim(), body = values.get('text');
      const text = body?.trim() ? body : '';
      if (title === '') return showError(tr('请填写名称或标题。'), form.elements.title);
      if (body != null && !text && op !== 'approve') return showError(tr('请填写说明。'), form.elements.text);
      if (op === 'project') {
        const members = values.getAll('members');
        if (!members.length) return showError(tr('请至少再选一位成员。'), form.querySelector('[name=members]'));
        return write(op, {title, members});
      }
      if (op === 'create') {
        const projectId = values.get('project'), assignee = values.get('assignee'), reviewer = values.get('reviewer');
        if (!projectId || !assignee || !reviewer || assignee === reviewer) return showError(tr('请选择项目和两位不同的成员。'));
        const field = form.elements.criteria;
        const criteria = field.value.split(/[\r\n\u2028\u2029]/).map(line => line.trim()).filter(Boolean);
        if (criteria.length > 12) return showError(tr('验收标准最多 12 项。'), field);
        const invalid = criteria.findIndex(line => [...line].length > 160 || /[\u0000-\u001f\u007f-\u009f]/.test(line));
        if (invalid !== -1) return showError(tr('请检查第 {n} 项，限 160 字，不能包含制表符或控制字符。', {n: invalid + 1}), field);
        const duplicate = criteria.findIndex((line, i) => criteria.indexOf(line) !== i);
        if (duplicate !== -1) return showError(tr('第 {n} 项与前面的验收标准重复。', {n: duplicate + 1}), field);
        return write(op, {project: projectId, title, text, assignee, reviewer,
          ...(criteria.length ? {criteria} : {}), ...(source ? {source_id: source.id} : {})});
      }
      if (currentAction.checkCount) {
        if (currentAction.stale) return showError(tr('任务状态已改变。请先复制需要保留的文字，再关闭窗口查看最新记录。'));
        const checks = Array.from(form.querySelectorAll('[name=checks]'), input => input.checked);
        if (checks.length !== currentAction.checkCount) return showError(tr('请关闭后重新核对验收标准。'));
        if (op === 'approve' && !checks.every(Boolean)) {
          return showError(tr('请先逐项核对，全部通过后才能确认。'), form.querySelector('[name=checks]:not(:checked)'));
        }
        return write(op, {id, rev, text, checks});
      }
      if (op === 'reassign' || op === 'ask_help') {
        const field = op === 'reassign' ? 'assignee' : 'helper';
        const member = values.get(field);
        if (!candidates(task(id), op).includes(member)) return showError(tr('请选择项目成员。'), form.elements[field]);
        return write(op, {id, rev, text, [field]: member});
      }
      return write(op, {id, rev, text});
    }

    function rememberFocus() {
      const el = document.activeElement;
      const reading = find('.tm-reading');
      const scroll = reading?.scrollTop || 0;
      const start = el.selectionStart, end = el.selectionEnd;
      const inHost = host.contains(el);
      return reset => {
        if (!reset && find('.tm-reading')) find('.tm-reading').scrollTop = scroll;
        if (!inHost || el.isConnected) return;
        const op = el.dataset.team;
        let next = op && Array.from(host.querySelectorAll('[data-team]')).find(b =>
          b.dataset.team === op && b.dataset.id === el.dataset.id && b.offsetWidth);
        if (el.id === 'teamDiscuss') next = find('#teamDiscuss');
        if (el === reading) next = find('.tm-reading');
        if (!next) next = find('.tm-actionbar button:not(.tm-back)') || find('#teamTitle') || find('[data-team=task-new]');
        next?.focus({preventScroll: true});
        if (next && start != null && next.setSelectionRange) next.setSelectionRange(start, end);
      };
    }

    // A successful write must not be repeated when only the subsequent read failed.
    let reveal = focus ? {op: 'focus', id: ctx.focusId} : null, loadError = false, composing = false;
    function unavailable() {
      // Keep an expired or out-of-scope link separate from the list's automatic first selection.
      reveal = null;
      room = null;
      selected = '';
      board = {projects: [], tasks: [], todo: []};
      host.classList.add('tm-unavailable', 'tm-open');
      [side, rows, find('.tm-list-top')].forEach(el => el.replaceChildren());
      pane.innerHTML = empty(tr('无法查看该项目或任务。请核对当前身份和项目范围。'), button('browse', tr('返回任务清单'), 'list', 'outline'), 'folder');
      pane.querySelector('p').id = 'teamUnavailable';
      const browse = find('[data-team=browse]');
      browse.setAttribute('aria-describedby', 'teamUnavailable');
      browse.focus();
    }

    async function load(sent = false) {
      const ticket = ++generation;
      deferred = false;
      let data;
      try {
        data = await ctx.api('board');
      } catch (e) {
        if (!alive() || ticket !== generation) return;
        if (dialog.open || composing) { deferred = true; return; }
        loadError = true;
        pane.querySelector('[role=status]')?.remove();
        find('.tm-load-error')?.remove();
        const alert = document.createElement('div');
        alert.className = 'tm-load-error';
        alert.setAttribute('role', 'alert');
        alert.innerHTML = `<span>${esc((e.message && tr(e.message)) || tr('读取任务失败。'))}</span>${button('retry', tr('重新读取'), '', 'outline')}`;
        host.append(alert);
        return;
      }
      if (!alive() || ticket !== generation) return;
      if (dialog.open || composing) { deferred = true; return; }
      loadError = false;
      find('.tm-load-error')?.remove();
      const restore = rememberFocus(), prior = task(selected);
      const open = reveal || (!board.projects.length && data.projects.length && !data.tasks.length
        ? {op: 'project', id: data.projects[0].id} : null);
      // Only disambiguate visible names. Keep the stored project title and the project ID unchanged.
      const titles = new Map();
      for (const p of data.projects) titles.set(p.title, (titles.get(p.title) || 0) + 1);
      board = {...data, projects: data.projects.map(p => titles.get(p.title) === 1 ? p
        : {...p, title: `${p.id.slice(0, 6)} · ${p.title}`})};
      const isProject = open && (open.op === 'project' || (open.op === 'focus' && project(open.id)));
      const expected = open || prior;
      if (isProject || (!open && room)) {
        if (!project(open?.id || room.id)?.members.includes(ctx.alias)) return unavailable();
      } else if (expected) {
        const id = expected.id;
        const target = typeof id === 'string' && /^[0-9a-f]{32}$/.test(id) && task(id);
        if (!target || !project(target.project)?.members.includes(ctx.alias)) return unavailable();
      }
      if (!scopes[scope] && !project(scope)) scope = 'all';
      if (open) {
        if (isProject) {
          scope = open.id;
          clearFilters();
          openThread(open.id);
        } else {
          room = null;
          selected = open.id;
          if (open.op === 'create' || !filtered().some(t => t.id === selected)) {
            scope = task(selected)?.project || 'all';
            clearFilters();
          }
          host.classList.add('tm-open');
        }
        reveal = null;
      }
      drawScope();
      drawRows();
      if (room) {
        const heading = find('#teamThreadTitle');
        heading.textContent = heading.title = project(room.id).title;
      }
      const now = task(selected);
      if (!room && (open || !prior || prior.id !== selected || prior.rev !== now?.rev || now?.status === 'done')) drawDetail();
      restore(!!open || prior?.id !== selected);
      if (open) {
        if (isProject) find('#teamPost')?.focus();
        else {
          rows.querySelector('[aria-current]')?.scrollIntoView({block: 'nearest'});
          if (open.op === 'discuss') find('#teamDiscuss')?.focus();
          else find('#teamTitle')?.focus({preventScroll: true});
        }
      }
      if (newTaskPending) openTask();
      if (room) await readThread(false, sent);
    }

    async function refresh() {
      if (!alive() || host.classList.contains('tm-unavailable')) return;
      if (writing || dialog.open || composing) { deferred = true; return; }
      return load();
    }

    function setBusy(on) {
      writing = on;
      host.setAttribute('aria-busy', String(on));
      if (on) {
        for (const field of host.querySelectorAll('input:not(:disabled),select:not(:disabled),textarea:not(:disabled),button[type=submit]:not(:disabled)')) {
          field.setAttribute('data-tm-busy', '');
          if (field.matches('input:not([type=checkbox]),textarea')) field.readOnly = true;
          else field.disabled = true;
        }
      } else {
        for (const field of host.querySelectorAll('[data-tm-busy]')) {
          field.removeAttribute('data-tm-busy');
          field.readOnly = field.disabled = false;
        }
      }
    }

    async function sendPost() {
      const view = room;
      if (!view || writing || !alive()) return;
      if (loadError) return ctx.toast(tr('请先重新读取任务。'));
      const id = view.id;
      const text = drafts.get('post:' + id);
      if (!text?.trim()) return;
      // An unconfirmed post keeps its operation number even across a visit to another project.
      if (postRetries.get(id)?.text !== text) postRetries.set(id, {project: id, text, key: ctx.key()});
      ++generation;
      setBusy(true);
      try {
        await ctx.api('post', postRetries.get(id));
        postRetries.delete(id);
        drafts.delete('post:' + id);
        if (!alive() || view !== room) return;
        find('#teamPost').value = '';
        find('[data-team=post]').removeAttribute('data-tm-busy');
        find('#teamPost').focus();
        await load(true);
      } catch (e) {
        if (!alive() || view !== room) return;
        if (e.status === 403 || e.status === 404) return unavailable();
        ctx.toast((e.message && tr(e.message)) || tr('消息未确认，请保留原文重试。'));
      } finally {
        if (alive()) {
          setBusy(false);
          if (deferred && !dialog.open && !composing) await refresh();
        }
      }
    }

    async function write(op, args) {
      if (writing || !alive()) return;
      if (loadError) return showError(tr('请先重新读取任务。'));
      const body = JSON.stringify([op, args]);
      if (retry?.body !== body) retry = {body, key: ctx.key()};
      ++generation;
      setBusy(true);
      const error = dialog.querySelector('.tm-error');
      if (error) error.textContent = '';
      try {
        let saved;
        try {
          saved = await ctx.api(op, {...args, key: retry.key});
        } catch (e) {
          if (!alive()) return;
          if (e.status === 409) {
            deferred = true;
            if (dialog.open && args.id) {
              // Keep the editor intact until the user has reviewed the intervening changes.
              const field = dialog.querySelector('[name=text]');
              try {
                const next = await ctx.api('read', {id: args.id});
                if (!alive()) return;
                const updates = next.history.filter(h => h.rev > args.rev);
                // A second assignment or help request can have the same status, but different people.
                if (next.id === args.id && next.status === task(args.id)?.status && updates.length && updates.every(h => h.op === 'discuss')) {
                  // Only discussion changed. Keep this submission's unsent checks.
                  openAction(op, next, args.checks);
                  dialog.querySelector('[name=text]').value = field.value;
                  const person = dialog.querySelector('select');
                  if (person) person.value = args[person.name];
                  return showError(tr('任务有新记录，请核对后再提交。') + '\n' + updates.map(h =>
                    `${label(h.actor)} · ${recordLabel(h)} ${h.text}`).join('\n'));
                }
              } catch { /* The existing form still contains the unsent text. */ }
              currentAction.stale = true;
              dialog.querySelector('button[type=submit]').removeAttribute('data-tm-busy');
              return showError(tr('任务状态已改变。请先复制需要保留的文字，再关闭窗口查看最新记录。'));
            }
          }
          return showError((e.message && tr(e.message)) || tr('操作未确认，请稍后重试。'));
        }
        if (!alive()) return;
        retry = null;
        reveal = {op, id: saved.id};
        if (op === 'project') newTaskPending = afterProject;
        if (op === 'create') source = null;
        if (op === 'discuss') drafts.delete(args.id);
        if (dialog.open) closeDialog(false);
        ctx.toast(outcomes[op]);
        await load();
      } finally {
        if (alive()) {
          setBusy(false);
          if (deferred && !dialog.open && !composing) await refresh();
        }
      }
    }

    host.addEventListener('click', event => {
      const b = event.target.closest('button[data-team]');
      if (!b || !host.contains(b) || writing) return;
      const {team: op, id} = b.dataset;
      const t = task(selected);
      if (loadError && (Object.hasOwn(events, op) || ['project-new', 'task-new', 'more', 'archive'].includes(op))) return ctx.toast(tr('请先重新读取任务。'));
      switch (op) {
        case 'browse':
          host.classList.remove('tm-unavailable', 'tm-open');
          scope = 'all';
          clearFilters();
          pane.innerHTML = `<p class="tm-empty" role="status">${tx('正在读取任务…')}</p>`;
          return refresh();
        case 'project': case 'all': case 'todo': case 'involved':
          if (dialog.open) closeDialog();
          return chooseScope(id || op);
        case 'spaces': return openDialog({op}, tr('切换范围'), navigation(), '', '[aria-current]');
        case 'project-new': return openProject();
        case 'task-new': return openTask();
        case 'task': return chooseTask(id);
        case 'thread': return chooseScope(id);
        case 'thread-task':
          if (!room) return;
          if (task(id)?.project !== room.id) return refresh();
          if (!filtered().some(t => t.id === id)) {
            clearFilters();
            drawRows();
          }
          chooseTask(id);
          rows.querySelector('[aria-current]')?.scrollIntoView({block: 'nearest'});
          return find('#teamTitle')?.focus({preventScroll: true});
        case 'earlier': return readThread(true);
        case 'thread-retry': return readThread();
        case 'latest':
          find('.tm-thread').scrollTop = find('.tm-thread').scrollHeight;
          b.hidden = true;
          return find('.tm-thread').focus({preventScroll: true});
        case 'reset':
          clearFilters();
          drawRows();
          if (!room) drawDetail();
          return search.focus();
        case 'back': return back();
        case 'accept': return write(op, {id: t.id, rev: t.rev});
        case 'more': return openMore();
        case 'submit': case 'approve': case 'return': case 'decline': case 'request_reassign':
        case 'reassign': case 'keep': case 'pause': case 'resume': case 'ask_help': case 'answer_help':
          return openAction(op, t);
        case 'archive': return ctx.archive(t.id);
        case 'cancel': return closeDialog();
        case 'retry': return refresh();
        case 'dismiss':
          drafts.delete(t.id);
          drawDetail();
          return find('#teamTitle').focus({preventScroll: true});
      }
    });
    host.addEventListener('input', event => {
      const el = event.target;
      if (el === search || el === filter) {
        const was = selected;
        rows.scrollTop = 0;
        drawRows();
        if (was !== selected) drawDetail();
      } else if (el.id === 'teamPost' && room) {
        const id = 'post:' + room.id;
        if (el.value) drafts.set(id, el.value);
        else drafts.delete(id);
        find('[data-team=post]').disabled = !el.value.trim();
        find('.tm-thread-open span').textContent = el.value ? tr('有草稿') : tr('进度与讨论');
      } else if (el.id === 'teamDiscuss') {
        if (el.value) drafts.set(selected, el.value);
        else drafts.delete(selected);
        find('[data-team=discuss]').disabled = !el.value.trim();
      }
    });
    dialog.addEventListener('change', ({target}) => {
      if (currentAction?.op === 'create' && (target.name === 'project' || target.name === 'assignee')) setPeople(target.name === 'project');
      if (target.name === 'checks' && currentAction?.checkCount && !writing) updateChecks();
    });
    host.addEventListener('submit', event => {
      event.preventDefault();
      if (writing || composing) return;
      if (dialog.open) return submitDialog(event.target);
      if (event.target.classList.contains('tm-post')) return sendPost();
      const t = task(selected);
      const text = drafts.get(selected);
      if (t && text?.trim()) write('discuss', {id: t.id, rev: t.rev, text});
    });
    host.addEventListener('compositionstart', () => { composing = true; });
    host.addEventListener('compositionend', () => {
      composing = false;
      if (deferred) refresh();
    });
    host.addEventListener('keydown', event => {
      if (writing || event.isComposing || composing) return;
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && ['teamDiscuss','teamPost'].includes(event.target.id)) {
        event.preventDefault();
        if (!event.repeat) event.target.form.requestSubmit();
      }
      if (event.key === 'Escape' && !dialog.open && narrow() && host.classList.contains('tm-open') && !host.classList.contains('tm-unavailable')) {
        event.preventDefault();
        back();
      }
    });
    dialog.addEventListener('cancel', event => {
      event.preventDefault();
      if (!writing) closeDialog();
    });
    DeskUI.dismissOutside(dialog, () => {
      if (writing || composing) return false;
      const form = dialog.querySelector('form');
      if (!form) return true;
      const blank = currentAction?.op === 'create' || currentAction?.op === 'project';
      return blank && !source && !retry && !DeskUI.edited(form) &&
        !form.elements.title.value && !form.elements.text?.value && !form.elements.criteria?.value;
    }, () => closeDialog());

    function dirty() {
      // Once acknowledged, the remaining refresh blocks edits but has no pending write.
      if ((writing && retry) || drafts.size) return true;
      const form = dialog.querySelector('form');
      return !!form && !!(form.elements.title?.value || form.elements.text?.value || form.elements.criteria?.value || form.querySelector('input:checked')
        || (currentAction?.op === 'reassign' && form.elements.assignee.value) || form.elements.helper?.value);
    }

    function dispose() {
      disposed = true;
      ++generation;
      source = retry = null;
      room = null;
      postRetries.clear();
      drafts.clear();
      if (dialog.open) dialog.close();
      host.remove();
    }
    await refresh();
    return {refresh, dirty, dispose};
  }
  window.LdcCollaboration = {mount};
})();

;(() => {
  'use strict';
  document.addEventListener('keydown', event => {
    if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
        event.key.toLowerCase() !== 'k' || event.repeat || event.defaultPrevented ||
        event.isComposing || event.keyCode === 229 || document.querySelector('dialog[open]')) return;
    const input = document.getElementById('teamFind');
    if (!input || input.disabled || input.readOnly) return;

    if (!input.getClientRects().length) return;
    event.preventDefault();
    input.focus();
    input.select();
  });
})();
