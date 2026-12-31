"""Storage contracts shared between module workers and offline reconstruction.

These validators have no live module imports, roster, credential or filesystem
access. Project the same task events and validate the same transcript on either
side of a transfer, including after an owner has removed every business package.
"""
import re

from desktop.errors import require


_WORKING = ('active', 'returned')
_OWNER_PENDING = ('declined', 'reassign_requested')
_INTERRUPTED = _OWNER_PENDING + ('paused', 'help_requested')
# None restores the exact stage interrupted by a request or pause.
_FLOW = {
    'accept': ('assignee', ('assigned',), 'active'),
    'decline': ('assignee', ('assigned',), 'declined'),
    'request_reassign': ('assignee', _WORKING, 'reassign_requested'),
    'reassign': ('owner', _OWNER_PENDING, 'assigned'),
    'keep': ('owner', _OWNER_PENDING, None),
    'pause': ('assignee', _WORKING, 'paused'),
    'resume': ('assignee', ('paused',), None),
    'ask_help': ('assignee', _WORKING, 'help_requested'),
    'answer_help': ('helper', ('help_requested',), None),
    'submit': ('assignee', _WORKING, 'review'),
    'approve': ('reviewer', ('review',), 'done'),
    'return': ('reviewer', ('review',), 'returned'),
}

def _text(value, limit=4000, *, title=False):
    require(type(value) is str and value.strip() and len(value) <= limit and
            not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]', value) and
            (not title or not re.search(r'[\t\r\n\u2028\u2029]', value)),
            400, f'请填写有效文字，最多 {limit} 字。')
    return value.strip() if title else value


# Optional on creation for compatibility with old packages and task histories.
# The position of each criterion is fixed for all subsequent review rounds.
CRITERIA = dict(type='array', minItems=1, maxItems=12, uniqueItems=True,
                items=dict(type='string', minLength=1, maxLength=160,
                           pattern=r'^(?=[\s\S]*\S)[^\u0000-\u001f\u007f-\u009f\u2028\u2029\ud800-\udfff]+$'))
CHECKS = dict(type='array', minItems=1, maxItems=12, items=dict(type='boolean'))


def _criteria(values):
    require(type(values) is list and 1 <= len(values) <= CRITERIA['maxItems'],
            400, '验收标准须为 1 至 12 项，无清单时请省略。')
    rows = [_text(value, CRITERIA['items']['maxLength'], title=True) for value in values]
    require(len(set(rows)) == len(rows), 400, '验收标准不能重复。')
    return rows


def _new_task(tid, actor, project, title, text, assignee, reviewer, at, source='', *, criteria=None):
    require(type(assignee) is str and type(reviewer) is str and
            assignee in project['members'] and reviewer in project['members'],
            400, '执行人和复核人必须是项目成员。')
    require(assignee != reviewer, 400, '请指定另一位成员复核。')
    task = dict(id=tid, project=project['id'], title=_text(title, 90, title=True),
                text=_text(text), creator=actor, assignee=assignee, reviewer=reviewer,
                source=source, status='assigned', rev=1, at=at, updated=at,
                history=[dict(op='create', actor=actor, at=at, text='', rev=1)])
    if criteria is not None:
        task['criteria'] = _criteria(criteria)
        task['history'][0]['criteria'] = task['criteria'].copy()
    return task


def _advance(task, project, actor, action, args, at):
    status = task['status']
    text = args.get('text', '')
    if action != 'accept' and not (action == 'approve' and text == ''):
        text = _text(text)
    rev = task['rev'] + 1
    change = dict(op=action, actor=actor, at=at, text=text, rev=rev)
    # Only a fresh review event can carry the outcome. Old checklists are
    # never inferred from the latest delivery or inherited after a return.
    require('criteria' not in args and ('checks' not in args or
            (action in ('approve', 'return') and 'criteria' in task)))
    if action == 'discuss':
        require(status != 'done', 409, '已办结的任务不再追加讨论。')
    else:
        role, allowed, target = _FLOW[action]
        member = project['owner'] if role == 'owner' else task.get(role)
        require(actor == member, 403, '这一步需要指定的成员操作。')
        require(status in allowed, 409, '当前任务状态不支持此操作，请刷新。')
        require(task['assignee'] != task['reviewer'], 409, '请核对执行人和复验人。')
        if action in ('approve', 'return') and 'criteria' in task:
            checks = args.get('checks')
            require(type(checks) is list and len(checks) == len(task['criteria'])
                    and all(type(item) is bool for item in checks),
                    400, '请按本轮验收标准逐项核对。')
            require(action != 'approve' or all(checks), 400, '全部验收标准通过后才能办结。')
            change['checks'] = checks.copy()
        if action == 'reassign':
            assignee = args['assignee']
            require(type(assignee) is str and assignee in project['members'] and
                    assignee not in (task['assignee'], task['reviewer']),
                    400, '请从原执行人和复验人以外的项目成员中选择新执行人。')
            change.update(from_assignee=task['assignee'], assignee=assignee)
            task['assignee'] = assignee
        elif action == 'ask_help':
            helper = args['helper']
            require(type(helper) is str and helper in project['members'] and helper != actor,
                    400, '请选择另一位项目成员协助。')
            task['helper'] = change['helper'] = helper
        if target is None:
            target = task.get('previous_status')
            require(target in (('assigned',) if status == 'declined' else _WORKING),
                    409, '请核对任务中断前的状态。')
        if target in _INTERRUPTED:
            task['previous_status'] = status
        elif status in _INTERRUPTED:
            task.pop('previous_status', None)
            task.pop('helper', None)
        status = target
    task['history'].append(change)
    task.update(status=status, rev=rev, updated=at)


def check_task_commit(before, after, actor, action, args, tid):
    """Block an older worker that would discard criteria or skip review.

    The host reprojects just the affected task, without importing the worker
    or changing the format of legacy tasks. Replays do not commit new state.
    """
    if action == 'create' and 'criteria' in args:
        expected = _new_task(tid, actor, before['projects'][args['project']],
                             args['title'], args['text'], args['assignee'], args['reviewer'],
                             after['clock'], args.get('source', ''), criteria=args['criteria'])
    elif 'criteria' in before['tasks'].get(args.get('id'), {}):
        prior = before['tasks'][args['id']]
        require(tid == prior['id'] and args.get('rev') == prior['rev'], 409)
        expected = dict(prior, history=prior['history'].copy())
        _advance(expected, before['projects'][prior['project']], actor, action, args, after['clock'])
    else:
        return
    current = after['tasks'].get(tid)
    require(current == expected and
            all(type(flag) is bool for flag in current['history'][-1].get('checks', ())),
            409, '请更新协作模块后再核对验收标准。')


# Transcript format 1, including group membership and quote boundaries.
MAX_TEXT = 2000
COLORS=('ocean','mint','gold','iris','rose','slate')
GROUP=re.compile(r'g-[a-f0-9]{32}')
_FIELDS = {'id', 'sender', 'to', 'text', 'at', 'reply_to', 'read_by'}
_ID = re.compile(r'[0-9a-f]{32}')
_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]')


class Rows(dict):
    def __init__(self,state):
        super().__init__()
        self.state=state
        self.positions={}
        self.receipts={}
        self.automatic=set()


def group(room):
    return type(room) is str and bool(GROUP.fullmatch(room))


def valid_room(alias, room, members):
    return type(room) is str and (room == 'all' or group(room) or room in members and room != alias)


def _room_for(row, alias):
    """A direct room is always identified by the *other* member, in either direction."""
    if group(row['to']):
        return row['to'] if alias in row['audience'] else None
    if row['to']=='all' and alias not in row.get('audience',('star','ink','yue','xi')):return None
    if row['to'] == 'all' or row['sender'] == alias:
        return row['to']
    if row['to'] == alias:
        return row['sender']
    return None


def _body(text):
    return type(text) is str and len(text) <= MAX_TEXT and text.strip() and not _CONTROL.search(text)


def _check_rooms(state, valid, members):
    for k in ('groups','prefs','profiles','operations'):
        valid(type(state.get(k,{})) is dict)
    for room,g in state.get('groups',{}).items():
        valid(group(room) and type(g) is dict and set(g)=={'name','owner','revision','joined','announcement'})
        valid(type(g['joined']) is dict and set(g['joined'])<=set(members) and
              (g['owner'] in g['joined'] if g['joined'] else g['owner']=='') and
              all(type(n) is int and 0<=n<=len(state['messages']) for n in g['joined'].values()) and
              type(g['revision']) is int and g['revision']>0 and
              type(g['name']) is str and type(g['announcement']) is str)
    for actor,p in state.get('profiles',{}).items():
        valid(actor in members and type(p) is dict and set(p)=={'nickname','color','bio'}
              and p['color'] in COLORS and type(p['nickname']) is str and type(p['bio']) is str)
    for actor,entries in state.get('prefs',{}).items():
        valid(actor in members and type(entries) is dict)
        for room,p in entries.items():
            valid((room == 'all' or room in members and room != actor
                   or actor in state.get('groups',{}).get(room,{}).get('joined',{}))
                  and type(p) is dict and set(p)=={'pinned','muted'}
                  and all(type(x) is bool for x in p.values()))


def exchange_index(state, members):
    """Check room boundaries and backward-only references before exposing any content."""
    def valid(ok):
        require(ok, 409, '交流记录无法核验，请保留原件。')

    valid(type(state) is dict and {'version','messages'} <= set(state) <= {'version','messages','groups','prefs','profiles','operations'} and
          type(state['version']) is int and state['version'] == 1 and
          type(state['messages']) is list)
    _check_rooms(state, valid, members)
    rows = Rows(state)
    for row in state['messages']:
        valid(type(row) is dict and _FIELDS <= set(row) <= _FIELDS | {'request_reply','audience','silent'})
        mid, sender, room = row['id'], row['sender'], row['to']
        requested = row.get('request_reply', False)
        if room=='all' and 'audience' in row:
            valid(type(row['audience']) is list and sender in row['audience'] and all(x in members for x in row['audience']))
        elif group(room):
            valid(room in state.get('groups',{}) and type(row.get('audience')) is list
                  and sender in row['audience'] and all(type(a) is str and a in members for a in row['audience']))
        else:
            valid('audience' not in row)
        valid(type(row.get('silent',[])) is list and all(type(a) is str and a in members for a in row.get('silent',[])))
        valid(type(requested) is bool and (not requested or type(room) is str and room in members))
        valid(type(mid) is str and _ID.fullmatch(mid) and mid not in rows and
              type(sender) is str and sender in members and valid_room(sender, room, members) and
              type(row['at']) is int and row['at'] >= 0 and _body(row['text']))
        readers = row['read_by']
        valid(type(readers) is list and sender in readers and len(readers) <= len(members) and
              all(type(a) is str and a in members and _room_for(row, a) for a in readers) and
              len(readers) == len(set(readers)))
        parent = row['reply_to']
        valid(type(parent) is str and (not parent or
              parent in rows and _room_for(rows[parent], sender) == room))
        rows.positions[mid] = len(rows)
        rows[mid] = row
    return rows
