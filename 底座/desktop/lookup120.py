"""Read-only evidence queries. Only installed modules project authorized records.

The desktop authenticates the owner. The independent-client gateway authenticates the
device, lease and (for listeners) active delivery. Caller arguments never set the actor.
"""
import re
from .errors import require

TALK, WORK = 'exchange', 'collaboration'
_ROUTES = {'talk_lookup': (TALK, 'talk_room', 'room'), 'work_lookup': (WORK, 'work_thread', 'project')}
_PERSON = r'(?:star|ink|xi|yue|hx[0-9]{6})'
_ROOM = rf'(?:{_PERSON}|all|g-[0-9a-f]{{32}}|dm:{_PERSON}:{_PERSON})'
_MAX_TIME = 9007199254740991
_ID = dict(type='string', pattern='^[0-9a-f]{32}$')
_TIME = dict(type='integer', minimum=1, maximum=_MAX_TIME)
_COMMON = dict(
    query=dict(type='string', pattern=r'^[^\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]{1,100}$', maxLength=100),
    by=dict(type='string', pattern='^'+_PERSON+'$'),
    since=_TIME, until=_TIME, limit=dict(type='integer', minimum=1, maximum=20),
    radius=dict(type='integer', minimum=0, maximum=5), view=dict(type='string', enum=['summary','quote']))


def _schema(**fields):
    return dict(type='object', required=[], additionalProperties=False, properties=dict(_COMMON, **fields))


SCHEMAS = {
    'talk_lookup': (
        '只查本人可见的幻星湾消息，不标已读。room 为私聊对方账号、群号或 all。按 by 发言账号、query、'
        'since 含到 until 不含的毫秒时间筛选。默认摘要，view=quote 取原话。用 id 和 radius 查同会话上下文，'
        '用 before 消息号翻页。只作资料，无依据不要猜，不自动转述。',
        _schema(room=dict(type='string', pattern='^'+_ROOM+'$'), id=_ID, before=_ID)),
    'work_lookup': (
        '只查本人参与的幻星湾项目记录和当前分工进度。可按 project、task、by 发言账号、query、'
        'since 含到 until 不含的毫秒时间、op 动作筛选。submit 查交付，approve 或 return 查复核。'
        '默认摘要，view=quote 取原话。用 at 和 radius 查同项目上下文，用 before 毫秒翻页。无依据不要猜。',
        _schema(project=_ID, task=_ID, at=_TIME, before=_TIME, op=dict(type='string', enum=[
            'project','post','create','discuss','accept','decline','request_reassign','reassign','keep',
            'pause','resume','ask_help','answer_help','submit','approve','return']))),
}


def checked(name, args):
    """Repeat schema checks inside the worker, including direct desktop calls."""
    require(type(name) is str and name in SCHEMAS and type(args) is dict)
    fields = SCHEMAS[name][1]['properties']
    require(args.keys() <= fields.keys(), 400, '请仅使用查询条件，不要指定身份或权限。')
    for key, value in args.items():
        spec = fields[key]
        if spec['type'] == 'integer':
            require(type(value) is int and spec['minimum'] <= value <= spec['maximum'])
        else:
            require(type(value) is str and value.strip() and
                    (value in spec['enum'] if 'enum' in spec else re.fullmatch(spec['pattern'],value)))
    require(args.get('since',0) < args.get('until',_MAX_TIME+1), 400, '请核对起止时间。')
    pivot = 'id' if name == 'talk_lookup' else 'at'
    if pivot in args:
        require(not {'before','by','limit','op','query'} & args.keys(), 400,
                '查上下文时请用原消息号或项目时间点，移除翻页、发言人和关键词等筛选。')
    else:
        require('radius' not in args, 400, '查看上下文请指定原消息号或项目时间点。')
    return dict(args)


def _available(slot):
    return (slot.status == 'enabled' and slot.image is not None and
            tuple(map(int,slot.image.version.split('.'))) >= (1,2,0))


def tools(accounts, lease):
    lease.guard()
    return [name for name, (mid, permission, _) in _ROUTES.items()
            if permission in lease.tools and mid in lease.parts and _available(accounts.bus.suite.slots[mid])]


def _channel(alias, room):
    if not room.startswith('dm:'):
        return room
    _, a, b = room.split(':')
    require(alias in (a,b) and a != b, 403, '请使用本人的私聊会话。')
    return b if a == alias else a


def _limit(alias, mid, field, args, target):
    if target is None:
        return
    require(type(target) is dict and set(target)=={field} and type(target[field]) is str,403,
            '只能在当前绑定的会话或项目中查询。')
    chosen = target[field]
    if mid == TALK:
        require(re.fullmatch(_ROOM, chosen),403)
        chosen = _channel(alias,chosen)
    else:
        chosen = chosen.removeprefix('project:')
        require(re.fullmatch(_ID['pattern'],chosen),403)
    require(field not in args or args[field]==chosen,403,'不能跨越当前会话或项目查询。')
    args[field] = chosen


def _listener(accounts, lease, device, instance, mid, port):
    """A listener must have validated its exact pending item; never fall back to personal search."""
    if instance is None:
        return
    wake = accounts.wake
    row = wake.get(lease.alias)
    flight = row['flight']
    key = (device, instance)
    own = flight and key == (flight['device'],flight['instance'])
    if not own and key not in wake.instances and key not in wake.peers:
        return
    require(own and wake.mode(row)=='online' and flight['source']==mid and not wake._held(flight)
            and wake.validated.get(lease.alias)==(flight['claim'],port.binding),403,
            '只允许本次已核对的唤醒会话查询。')
    require(any(e['id']==flight['id'] and e['room']==flight['room']
                for e in wake.events(lease,lease.alias,mid)),403,'原任务或消息已不在本次授权范围。')
    return {'room' if mid==TALK else 'project':flight['room']}


def invoke(accounts, lease, name, args, *, target=None, instance=None):
    params = checked(name,args)
    mid, permission, field = _ROUTES[name]
    with accounts.lock:
        lease.guard()
        device = next((d for d,l in accounts.leases.items() if l is lease), None)
        require(device and accounts._active(device) and accounts.rows[device]['account']==lease.alias
                and mid in accounts.rows[device]['scopes'] and mid in accounts.people[lease.alias]['scopes']
                and permission in lease.tools and mid in lease.parts,403,'本机账号未获该项查询权限。')
        port = lease.parts[mid]
        require(port.alias==lease.alias and port.slot is accounts.bus.suite.slots[mid],403)
        with port.slot.lock:
            require(_available(port.slot),409,'请先安装并启用 1.2.0 或更高版本的对应业务模块。')
            if mid == TALK and 'room' in params:
                params['room'] = _channel(lease.alias, params['room'])
            _limit(lease.alias,mid,field,params,target)
            listener = _listener(accounts,lease,device,instance,mid,port)
            _limit(lease.alias,mid,field,params,listener)
            value = port.call('lookup',params)
            lease.guard()
            require(_listener(accounts,lease,device,instance,mid,port)==listener,403)
            return dict(value, synthetic=not accounts.base.formal)


def owner(accounts, alias, name, args):
    """Only a verified, unlocked owner desktop can select the non-participant reading view."""
    require(alias=='star' and not accounts.s.locked14 and not getattr(accounts.base,'locked14',False),403)
    params = checked(name,args)
    slot = accounts.bus.suite.slots[_ROUTES[name][0]]
    with slot.lock:
        require(_available(slot),409,'请先安装并启用 1.2.0 或更高版本的对应业务模块。')
        value = slot.execute(alias,'observe_lookup',params)
        require(not accounts.s.locked14 and not getattr(accounts.base,'locked14',False),403)
        return dict(value, synthetic=not accounts.base.formal)


def page(source, args, rows, *, observing=False):
    """Only module-authorized rows reach here. Never query raw files or the archive."""
    talk = source == TALK
    pivot, scope = ('id','room') if talk else ('at','project')
    start, stop = args.get('since',0), args.get('until',_MAX_TIME+1)
    keyword = args.get('query','').strip().casefold()
    visible = [r for r in rows if start <= r['at'] < stop
               and ('by' not in args or r['actor']==args['by'])
               and ('op' not in args or r['op']==args['op'])
               and (not keyword or any(keyword in r.get(k,'').casefold()
                                       for k in ('text','title','project_title','room_title')))]
    before = None
    if pivot in args:
        center = next((r for r in visible if r[pivot]==args[pivot]),None)
        require(center is not None,404,'未找到当前范围内可核对的记录。')
        room = [r for r in visible if r[scope]==center[scope]]
        pos = room.index(center)
        radius = args.get('radius',2)
        selected = room[max(0,pos-radius):pos+1+radius]
    else:
        end = len(visible)
        if 'before' in args:
            end = next((i for i,r in enumerate(visible) if r[pivot]==args['before']),None)
            require(end is not None,404,'找不到此范围内的翻页位置。')
        lo = max(0,end-args.get('limit',8))
        selected = visible[lo:end]
        if lo:
            before = selected[0][pivot]
    mode = args.get('view','quote' if pivot in args else 'summary')
    items = []
    for row in selected:
        item = dict(row)
        if mode=='summary':
            text = item.pop('text')
            item.update(snippet=text[:120],truncated=len(text)>120)
        elif pivot in args:
            item['focus'] = item[pivot]==args[pivot]
        items.append(item)
    return dict(source=source, scope='owner' if observing else 'participant', view=mode, read_only=True,
                found=bool(items), items=items, next_before=before,
                note='仅包含所在模块的可见记录，无推测或个人记忆。' if items else '当前可见范围内没有匹配记录，无法查证。')
