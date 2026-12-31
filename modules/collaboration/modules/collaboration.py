"""One durable conversation per project, including its existing task history.

The host binds the actor, checks message access for conversions and serializes
commits. Only the supplied task description and origin label cross from exchange.
"""
from copy import deepcopy
import hashlib
from heapq import nlargest
import json
import re
import time

from desktop.errors import require
from desktop.work_schema110 import _OWNER_PENDING, _FLOW, _text, _new_task, _advance


READS = frozenset(('board', 'summary', 'read', 'receipt', 'thread', 'observe', 'lookup', 'observe_lookup'))
from desktop.bay_roster import MEMBERS as _MEMBERS
_FIELDS = {
    'project': {'key', 'title', 'members'},
    'post': {'key', 'project', 'text'},
    'create': {'key', 'project', 'title', 'text', 'assignee', 'reviewer'},
    **{op: {'key', 'id', 'rev', 'text'} for op in _FLOW},
    'accept': {'key', 'id', 'rev'},
    'discuss': {'key', 'id', 'rev', 'text'},
    'reassign': {'key', 'id', 'rev', 'text', 'assignee'},
    'ask_help': {'key', 'id', 'rev', 'text', 'helper'},
}
WRITES = frozenset(_FIELDS)
_OPTIONAL = {'create': {'source', 'criteria'}, 'approve': {'checks'}, 'return': {'checks'}}


def _id(value):
    require(type(value) is str and re.fullmatch('[0-9a-f]{32}', value),
            400, '请核对项目号、任务号或操作号。')
    return value


def _digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return hashlib.sha256(raw.encode('ascii')).hexdigest()


def _project(pid, actor, title, members, at):
    require(type(members) is list and len(members) <= len(_MEMBERS) and
            all(type(m) is str and m in _MEMBERS for m in members) and
            len(set(members)) == len(members), 400, '请核对项目成员。')
    people = [actor] + [m for m in members if m != actor]
    require(len(people) >= 2, 400, '请至少再选一位项目成员。')
    return dict(id=pid, title=_text(title, 40, title=True), owner=actor, members=people, at=at)


def initial(*, formal=False):
    return dict(projects={}, tasks={}, requests={}, clock=0)


def _visible_project(state, actor, pid):
    project = state['projects'].get(_id(pid))
    require(project and project['id'] == pid and actor in project['members'],
            404, '未找到当前成员可见的项目。')
    return project


def _visible_task(state, actor, tid):
    task = state['tasks'].get(_id(tid))
    require(task and actor in state['projects'][task['project']]['members'],
            404, '未找到当前成员可见的任务。')
    return task


def _thread(state, actor, args, *, observing=False):
    """Page live task events and standalone posts without copying either into the other.

    Every insertion, including actions on different tasks, uses the same persistent
    monotone clock. An exclusive timestamp keeps older pages stable after new arrivals.
    Legacy projects need no rewrite and keep all of their existing discussions.
    """
    require({'project'} <= args.keys() <= {'project', 'before', 'limit'})
    if observing:
        require(actor=='star',403)
        pid=_id(args['project'])
        require(pid in state['projects'],404)
    else:
        pid = _visible_project(state, actor, args['project'])['id']
    limit = args.get('limit', 30)
    before = args.get('before', state['clock'] + 1)
    require(type(limit) is int and 1 <= limit <= 80 and
            type(before) is int and 1 <= before <= 9007199254740991)
    tasks = [t for t in state['tasks'].values() if t['project'] == pid]
    done = sum(t['status'] == 'done' for t in tasks)
    review = sum(t['status'] == 'review' for t in tasks)

    def events():
        for row in state.get('posts', {}).get(pid, ()):
            if row['at'] < before:
                yield row, None
        for task in tasks:
            for change in task['history']:
                if change['at'] < before:
                    yield change, task

    tail = nlargest(limit + 1, events(), key=lambda pair: pair[0]['at'])
    items = []
    for row, task in reversed(tail[:limit]):
        if task:
            item = dict(deepcopy(row), task=task['id'], title=task['title'])
        else:
            item = dict(op='post', actor=row['actor'], text=row['text'], at=row['at'],
                        task='', title='', rev=row['rev'])
        items.append(item)
    more = len(tail) > limit
    return dict(project=pid, items=items, more=more,
                next_before=items[0]['at'] if more else None,
                progress=dict(total=len(tasks), done=done, review=review,
                              active=len(tasks) - done - review))


def _todo(task, actor, projects):
    if task['status'] in _OWNER_PENDING:
        return projects[task['project']]['owner'] == actor
    if task['status'] == 'help_requested':
        return task['helper'] == actor
    if task['status'] == 'review':
        return task['reviewer'] == actor
    return task['status'] in ('assigned', 'active', 'returned', 'paused') and task['assignee'] == actor


_NOTICES = {
    'create': ('assigned', 'assignee'),
    'reassign': ('assigned', 'assignee'),
    'decline': ('discussion', 'owner'),
    'request_reassign': ('discussion', 'owner'),
    'keep': ('discussion', 'assignee'),
    'ask_help': ('discussion', 'helper'),
    'answer_help': ('discussion', 'assignee'),
    'discuss': ('discussion', None),
    'submit': ('submitted', 'reviewer'),
    'return': ('returned', 'assignee'),
    'approve': ('approved', 'assignee'),
}
_NOTICE_TYPES = frozenset(category for category, role in _NOTICES.values())


def _notice_rows(state, alias, categories):
    """Only visible projects. Route task actions to their recipient, comments to peers."""
    require(type(alias) is str and alias in _MEMBERS, 403)
    projects = {}
    for pid, project in state['projects'].items():
        members = project['members']
        require(type(members) is list and all(m in _MEMBERS for m in members), 409)
        if alias in members:
            require(project['id'] == pid and re.fullmatch('[0-9a-f]{32}', pid), 409)
            projects[pid] = []
            # A project post belongs to its original project, even if this
            # project does not have a task yet. No message text leaves here.
            if 'discussion' in categories:
                for rev, post in enumerate(state.get('posts', {}).get(pid, ()), 1):
                    require(post['actor'] in _MEMBERS and type(post['at']) is int and
                            type(post['rev']) is int and post['rev'] == rev, 409)
                    if post['actor'] != alias:
                        projects[pid].append((post['at'], pid, rev, 'discussion'))
    for tid, task in state['tasks'].items():
        pid = task['project']
        if pid not in projects:
            continue
        require(task['id'] == tid and re.fullmatch('[0-9a-f]{32}', tid) and
                type(task['history']) is list and len(task['history']) == task['rev'], 409)
        # Walk back through each reassignment, even when filtering by actor
        # or category. Earlier events must keep their original recipients.
        roles = dict(owner=state['projects'][pid]['owner'], assignee=task['assignee'],
                     reviewer=task['reviewer'])
        for rev in range(task['rev'], 0, -1):
            change = task['history'][rev - 1]
            op, actor, at = change['op'], change['actor'], change['at']
            require(type(at) is int and type(change['rev']) is int and change['rev'] == rev and
                    actor in _MEMBERS and op in WRITES and op not in ('project', 'post'), 409)
            if op not in _NOTICES:
                continue
            category, role = _NOTICES[op]
            recipient = change['helper'] if role == 'helper' else roles.get(role)
            require(role is None or recipient in _MEMBERS, 409)
            if op == 'reassign':
                old = change['from_assignee']
                require(change['assignee'] == recipient and old in _MEMBERS and
                        old != recipient and task['reviewer'] not in (old, recipient), 409)
                roles['assignee'] = old
            if actor != alias and category in categories and (role is None or recipient == alias):
                projects[pid].append((at, tid, rev, category))
    # The business clock is monotone across tasks. Break ties independently of
    # dictionary serialization, and distinguish repeated submissions by revision.
    return {pid: [(category, (tid, rev)) for at, tid, rev, category in sorted(rows)]
            for pid, rows in projects.items()}


def _receipt(state, actor, key):
    """Check the actor's original commit against the still-visible business record."""
    request = _digest([actor, _id(key)])
    entry = state['requests'].get(request)
    missing = dict(confirmed=False)
    if not entry:
        return missing
    rid, rev = entry['id'], entry['rev']
    if (type(rid) is not str or not re.fullmatch('[0-9a-f]{32}', rid) or
            type(rev) is not int or rev < 1):
        return missing
    task = state['tasks'].get(rid)
    pid = task['project'] if task else rid
    project = state['projects'].get(pid)
    if (not project or project['id'] != pid or type(project['members']) is not list or
            actor not in project['members']):
        return missing
    if entry.get('action') == 'post':
        posts = state.get('posts', {}).get(pid, ())
        if task or rev > len(posts):
            return missing
        post = posts[rev - 1]
        original = dict(key=key, project=pid, text=post['text'])
        if (post['actor'] != actor or post['rev'] != rev or post['request'] != request or
                entry['digest'] != _digest(['post', original])):
            return missing
        action = 'post'
    elif not task:
        if rev != 1 or rid != request[:32] or project['owner'] != actor:
            return missing
        action = 'project'
    else:
        if task['id'] != rid or rev > len(task['history']) or rev > task['rev']:
            return missing
        # A reply lost on submission must still identify that version after
        # another member returns it and a later submission supersedes it.
        change = task['history'][rev - 1]
        action = change['op']
        if (change['actor'] != actor or change['rev'] != rev or action not in WRITES or
                action in ('project', 'post') or (action == 'create') != (rev == 1)):
            return missing
        if action == 'create':
            if rid != request[:32] or task['creator'] != actor:
                return missing
        else:
            # Unlike a title or project roster, these fields are retained
            # verbatim. Do not accept a link to another turn by the same actor.
            original = dict(key=key, id=rid, rev=rev - 1)
            fields = _FIELDS[action] | (_OPTIONAL.get(action, set()) & change.keys())
            for field in fields - original.keys():
                if field not in change:
                    return missing
                original[field] = change[field]
            if entry['digest'] != _digest([action, original]):
                return missing
    result = dict(confirmed=True, id=rid, action=action, rev=rev)
    # A reply key could also belong to an ordinary project operation. Only
    # identify an automatic post after checking its original committed text.
    if action == 'post' and post['text'].startswith('〔合成回执〕'):
        result['automatic'] = True
    return result


def _lookup(state, actor, args, observing):
    """Build a read-only projection. Never expose hidden projects or commit keys."""
    from desktop.lookup120 import checked, page
    require(not observing or actor=='star',403)
    args = checked('work_lookup',args)
    projects = {p['id']:p for p in state['projects'].values()
                if (observing or actor in p['members']) and args.get('project',p['id'])==p['id']}
    tasks = {t['id']:t for t in state['tasks'].values() if t['project'] in projects}
    require('project' not in args or args['project'] in projects,404,'未找到可见项目。')
    require('task' not in args or args['task'] in tasks,404,'未找到当前范围内的任务。')

    def events():
        if 'task' not in args:
            for pid,p in projects.items():
                yield dict(project=pid, project_title=p['title'], task='', op='project', actor=p['owner'],
                           at=p['at'], rev=1, text=p['title'])
                for row in state.get('posts',{}).get(pid,()):
                    yield dict(project=pid,project_title=p['title'],task='',op='post',actor=row['actor'],
                               at=row['at'],rev=row['rev'],text=row['text'])
        for tid,t in tasks.items():
            if 'task' in args and args['task']!=tid:
                continue
            p = projects[t['project']]
            for row in t['history']:
                event = dict(project=p['id'],project_title=p['title'],task=tid,title=t['title'],
                             op=row['op'],actor=row['actor'],at=row['at'],rev=row['rev'],
                             text=t['text'] if row['op']=='create' else row['text'])
                if 'checks' in row:
                    event['checks'] = row['checks'].copy()
                if 'criteria' in row:
                    event['criteria'] = row['criteria'].copy()
                for field in ('helper','from_assignee','assignee'):
                    if field in row:
                        event[field]=row[field]
                yield event

    result = page('collaboration',args,sorted(events(),key=lambda x:x['at']),observing=observing)
    project_state, task_state = {}, {}
    for item in result['items']:
        if result['view'] == 'summary' and 'criteria' in item:
            item['criteria_count'] = len(item.pop('criteria'))
        pid, tid = item['project'], item['task']
        if pid not in project_state:
            p = projects[pid]
            group = [t for t in tasks.values() if t['project']==pid]
            done = sum(t['status']=='done' for t in group)
            review = sum(t['status']=='review' for t in group)
            project_state[pid] = dict(title=p['title'],owner=p['owner'],members=list(p['members']),
                progress=dict(total=len(group),done=done,review=review,active=len(group)-done-review))
        if tid and tid not in task_state:
            t = tasks[tid]
            details = {k:t[k] for k in ('project','title','creator','assignee','reviewer','status','rev','updated','helper')
                       if k in t}
            # Pointers only. Do not spill unrequested quotations into a keyword- or time-filtered answer.
            details.update(delivery=None,review=None)
            if 'criteria' in t:
                details['criteria_count'] = len(t['criteria'])
            for event in reversed(t['history']):
                if event['op'] in ('approve','return','submit'):
                    role = 'delivery' if event['op']=='submit' else 'review'
                    details[role] = {k:event[k] for k in ('actor','op','at','rev')}
                    if 'checks' in event:
                        details[role]['passed'] = sum(event['checks'])
                    if role=='delivery':
                        break
            task_state[tid]=details
    return dict(result,current=dict(projects=project_state,tasks=task_state))


def _view(state, actor, action, args):
    if action in ('lookup','observe_lookup'):
        return _lookup(state,actor,args,action=='observe_lookup')
    if action == 'thread':
        return _thread(state, actor, args)
    if action == 'receipt':
        require(set(args) == {'key'})
        return _receipt(state, actor, args['key'])
    if action == 'read':
        require(set(args) == {'id'})
        return deepcopy(_visible_task(state, actor, args['id']))
    require(not args)
    projects = {pid: p for pid, p in state['projects'].items() if actor in p['members']}
    visible = (task for task in state['tasks'].values() if task['project'] in projects)
    if action == 'summary':
        return dict(count=sum(_todo(task, actor, projects) for task in visible))
    tasks = sorted(visible, key=lambda t: -t['updated'])
    return dict(projects=deepcopy(sorted(projects.values(), key=lambda p: -p['at'])),
                tasks=deepcopy(tasks), todo=[t['id'] for t in tasks if _todo(t, actor, projects)])


def dispatch(state, alias, action, args):
    require(type(alias) is str and alias in _MEMBERS, 403, '请核对当前成员。')
    require(type(action) is str and type(args) is dict)
    if action=='observe':
        require(alias=='star',403)
        if not args:
            return dict(readOnly=True,projects=[{k:p[k] for k in ('id','title','members')} for p in state['projects'].values()])
        page=_thread(state,alias,args,observing=True)
        return dict(readOnly=True,more=page['more'],next_before=page['next_before'],
                    messages=[dict(sender=m['actor'],at=m['at'],text=m.get('text') or m.get('title') or m['op'])
                              for m in page['items']])
    if action in READS:
        return _view(state, alias, action, args)
    require(action in WRITES)
    required = _FIELDS[action]
    require(required <= set(args) <= required | _OPTIONAL.get(action, set()))
    require('source' not in args or args['source'] == 'exchange')
    require('criteria' not in args or type(args['criteria']) is list)
    key = _id(args['key'])
    # One key per actor across all actions. A lost reply can be replayed even
    # after other members have moved the task beyond the original revision.
    request = _digest([alias, key])
    digest = _digest([action, args])
    receipt = state['requests'].get(request)
    if receipt:
        require(receipt['digest'] == digest, 409, '同一操作号不能更换内容。')
        require(_receipt(state, alias, key)['confirmed'], 404, '当前成员无法核对这次提交。')
        return dict(id=receipt['id'], rev=receipt['rev'], duplicate=True)

    at = max(time.time_ns() // 1_000_000, state['clock'] + 1)
    if action == 'post':
        rid = _visible_project(state, alias, args['project'])['id']
        text = _text(args['text'])
        posts = state.setdefault('posts', {}).setdefault(rid, [])
        rev = len(posts) + 1
        posts.append(dict(actor=alias, at=at, rev=rev, text=text, request=request))
    elif action in ('project', 'create'):
        rid, rev = request[:32], 1
        require(rid not in state['projects'] and rid not in state['tasks'],
                409, '记录号已存在，请换用新操作号。')
        if action == 'project':
            state['projects'][rid] = _project(rid, alias, args['title'], args['members'], at)
        else:
            project = _visible_project(state, alias, args['project'])
            state['tasks'][rid] = _new_task(rid, alias, project, args['title'], args['text'],
                                            args['assignee'], args['reviewer'], at,
                                            args.get('source', ''), criteria=args.get('criteria'))
    else:
        task = _visible_task(state, alias, args['id'])
        require(type(args['rev']) is int and args['rev'] > 0, 400, '请核对任务版本。')
        require(args['rev'] == task['rev'], 409, '任务已有更新，请刷新后再操作。')
        _advance(task, state['projects'][task['project']], alias, action, args, at)
        rid, rev = task['id'], task['rev']
    state['requests'][request] = dict(id=rid, rev=rev, digest=digest)
    if action == 'post':
        state['requests'][request]['action'] = action
    state['clock'] = at
    return dict(id=rid, rev=rev, duplicate=False)
