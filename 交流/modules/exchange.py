"""Local conversations. Only the host supplies the actor and commits state."""
import hashlib
import re
import time

from desktop.errors import require
from desktop.work_schema110 import (
    _ID, _CONTROL, _body, _room_for, valid_room, exchange_index,
)


from modules import social17 as social
READS = social.READS | frozenset(('list', 'room', 'read', 'summary', 'receipt', 'inbox', 'lookup', 'observe_lookup'))
WRITES = social.WRITES | frozenset(('send', 'seen'))
from desktop.bay_roster import LABELS as MEMBERS
MAX_QUERY = 100
_KEY = re.compile(r'[a-zA-Z0-9_-]{8,96}')


def _valid_room(alias, room):
    return valid_room(alias, room, MEMBERS)


_NOTICE_TYPES = frozenset(('direct', 'group'))


def _notice_rows(state, alias, categories):
    """Host-only. Keep the committed order, including messages with identical clocks."""
    require(type(alias) is str and alias in MEMBERS, 403)
    rows = _index(state)
    rooms = {r: [] for r in social.rooms(state, alias)
             if ('direct' if r in MEMBERS else 'group') in categories}
    for row in rows.values():
        room = _visible_room(rows, row, alias)
        if room in rooms and row['sender'] != alias and alias not in row.get('silent', []):
            rooms[room].append(('direct' if room in MEMBERS else 'group', row['id']))
    return rooms


def _index(state):
    rows = exchange_index(state, MEMBERS)
    for mid, row in rows.items():
        parent, sender = row['reply_to'], row['sender']
        if (parent and row['text']=='已收到这条合成消息。'
                and mid==_message_id(sender,'reply18-'+parent)):
            rows.automatic.add(mid)
            rows.receipts.setdefault(parent,[]).append(row)
    return rows


def _visible_room(rows, row, alias):
    return _room_for(row, alias) if social.visible(rows, alias, row) else None


def _find(rows, alias, mid, room=None):
    require(type(mid) is str and _ID.fullmatch(mid), 400, '请核对消息编号。')
    row = rows.get(mid)
    actual = _visible_room(rows, row, alias) if row else None
    require(actual and (room is None or actual == room), 404, '未找到此会话中可见的消息。')
    return row


def _pending(rows):
    """Only the addressee quoting the exact request completes it, even across reloads."""
    pending = set()
    for row in rows.values():
        if row.get('request_reply'):
            pending.add(row['id'])
        parent = row['reply_to']
        if parent in pending and rows[parent]['to'] == row['sender'] and row['id'] not in rows.automatic:
            pending.remove(parent)
    return pending


def _inbox(rows, alias):
    pending = _pending(rows)
    items, unread = [], {}
    for row in rows.values():
        room = _visible_room(rows, row, alias)
        if not room:
            continue
        mid = row['id']
        if alias not in row['read_by']:
            if room not in unread:
                unread[room] = dict(id=mid, room=room, at=row['at'], text=row['text'][:80],
                                    kind='unread', count=0)
                items.append(unread[room])
            unread[room]['count'] += 1
        if mid in pending:
            items.append(dict(id=mid, room=room, at=row['at'], text=row['text'][:80],
                              kind='waiting' if row['sender'] == alias else 'reply'))
    for item in items:
        room = item['room']
        if social.group(room):
            item['group_name'] = rows.state['groups'][room]['name']
        item['muted'] = social.pref(rows.state, alias, room)['muted']
    return dict(items=items, unread=sum(item['count'] for item in unread.values()))


def _view(rows, alias, row, pending):
    # Only one level of quotation. The index already verified the same audience.
    parent = rows.get(row['reply_to'])
    if parent and not _visible_room(rows, parent, alias):
        parent = None
    quote = {key: parent[key] for key in ('id', 'sender', 'text')} if parent else None
    view = dict(id=row['id'], room=_room_for(row, alias), sender=row['sender'],
                text=row['text'], at=row['at'], reply_to=row['reply_to'] if parent else '',
                quote=quote, read_by=row['read_by'].copy(),
                automatic=row['id'] in rows.automatic,
                acknowledged=any(_visible_room(rows,r,alias) for r in rows.receipts.get(row['id'],())))
    if row.get('request_reply'):
        view.update(request_reply=True, reply_pending=row['id'] in pending)
    return view


def _meta(rows, alias, room, messages, labels):
    people = list(MEMBERS) if room == 'all' else [alias, room]
    # Only the host supplies display names. A name never determines visibility.
    group = '海湾小组' if labels is None else '全员交流'
    names = MEMBERS if labels is None else labels
    result = social.details(rows.state,room) if social.group(room) else dict(
        id=room,title=group if room=='all' else names[room], members=people,
        kind='public' if room=='all' else 'direct',
        conversation='all' if room=='all' else 'dm:'+':'.join(sorted(people)))
    return dict(result,unread=sum(alias not in m['read_by'] for m in messages),
                **social.pref(rows.state,alias,room))


def _list(rows, alias, labels):
    pending = _pending(rows)
    rooms = {room: [] for room in social.rooms(rows.state, alias)}
    # Use commit order even when the clock changes or multiple sends share a timestamp.
    latest = dict.fromkeys(rooms, -1)
    for i, row in enumerate(rows.values()):
        room = _visible_room(rows, row, alias)
        if room:
            rooms[room].append(row)
            latest[room] = i
    items = []
    for room in sorted(rooms, key=latest.get, reverse=True):
        messages = rooms[room]
        last = _view(rows, alias, messages[-1], pending) if messages else None
        items.append(dict(_meta(rows, alias, room, messages, labels), last=last))
    items.sort(key=lambda r:not r['pinned'])
    return dict(rooms=items, people=social.contacts(rows.state,alias,labels),owner=alias==social.OWNER, unread=sum(x['unread'] for x in items))


def _message_id(alias, key):
    require(type(key) is str and _KEY.fullmatch(key), 400, '请核对发送操作号。')
    return hashlib.sha256(f'exchange-v1:{alias}:{key}'.encode('ascii')).hexdigest()[:32]


def _send(state, rows, alias, room, args):
    required = {'room', 'key', 'text'}
    require(required <= args.keys() <= required | {'reply_to', 'request_reply'})
    key, text, parent = args['key'], args['text'], args.get('reply_to', '')
    requested = args.get('request_reply', False)
    require(type(requested) is bool)
    require(not requested or room in MEMBERS, 400, '仅私聊可选择「请回复」。')
    mid = _message_id(alias, key)
    require(_body(text), 400, '请输入非空消息，最多 2000 字。')
    require(type(parent) is str)
    if parent:
        _find(rows, alias, parent, room)
    # Legacy messages and an explicit false have the same retry identity.
    fields = dict(sender=alias, to=room, text=text, reply_to=parent)
    if mid in rows:
        require(_visible_room(rows, rows[mid], alias) == room, 409)
        require(rows[mid].get('request_reply', False) == requested and
                all(rows[mid][k] == v for k, v in fields.items()), 409,
                '原发送操作号对应的会话、文字、引用或回复要求不同。')
        return dict(id=mid, duplicate=True)
    if requested:
        fields['request_reply'] = True
    if room=='all':fields['audience']=list(MEMBERS)
    if social.group(room):
        fields['audience'] = list(state['groups'][room]['joined'])
    silent = [a for a in MEMBERS if a!=alias and _room_for(fields,a) and
              social.pref(state,a,_room_for(fields,a))['muted']]
    if silent:
        fields['silent'] = silent
    state['messages'].append(dict(fields, id=mid, at=time.time_ns() // 1_000_000, read_by=[alias]))
    return dict(id=mid, duplicate=False)


def _summary(rows,alias):
    pending = [m for m in rows.values() if alias not in m['read_by'] and _visible_room(rows,m,alias)]
    audible = [m for m in pending if alias not in m.get('silent',[]) and
               not social.pref(rows.state,alias,_room_for(m,alias))['muted']]
    return dict(count=len(pending),notify_count=len(audible),latest=audible[-1]['id'] if audible else '')


def summaries(state,members):
    rows=_index(state)
    return {alias:_summary(rows,alias) for alias in members}


def _lookup(rows, alias, args, observing):
    """A nonparticipant DM needs both the owner view and a specific conversation."""
    from desktop.lookup120 import checked, page
    require(not observing or alias == social.OWNER,403)
    args = checked('talk_lookup',args)
    chosen = args.get('room')
    if chosen and chosen.startswith('dm:'):
        _, one, two = chosen.split(':')
        require(one != two and (observing or alias in (one,two)),403)
        chosen = 'dm:' + ':'.join(sorted((one,two)))
    elif chosen and not observing:
        require(chosen in social.rooms(rows.state,alias),403,'该会话不可用。')

    def events():
        for row in rows.values():
            dest, author = row['to'],row['sender']
            private = dest in MEMBERS
            address = 'dm:'+':'.join(sorted((dest,author))) if private else dest
            room = _visible_room(rows,row,alias)
            if observing and not room:
                if private and chosen != address:
                    continue
                room = address
            if not room or (chosen and chosen not in (room,address)):
                continue
            parent = row['reply_to']
            if parent and not observing and _visible_room(rows,rows[parent],alias)!=room:
                parent = ''
            if private:
                title = MEMBERS[room] if room in MEMBERS else ' · '.join(MEMBERS[x] for x in sorted((dest,author)))
            elif dest == 'all':
                title = '全员交流'
            else:
                title = rows.state['groups'][dest]['name']
            yield dict(id=row['id'],at=row['at'],actor=author,actor_name=MEMBERS[author],
                       room=room,room_title=title,conversation=address,
                       kind='dm' if private else 'public' if dest=='all' else 'group',
                       text=row['text'],reply_to=parent,automatic=row['id'] in rows.automatic)

    return page('exchange',args,events(),observing=observing)


def dispatch(state, alias, action, args, *, labels=None):
    require(type(alias) is str and alias in MEMBERS, 403, '请核对当前成员。')
    require(type(action) is str and action in READS | WRITES and type(args) is dict)
    rows = _index(state)
    if action in ('lookup','observe_lookup'):
        return _lookup(rows,alias,args,action=='observe_lookup')
    if action in social.READS | social.WRITES:
        return social.dispatch(state,alias,action,args,labels)
    if action in ('list', 'summary', 'inbox'):
        require(not args)
        if action == 'inbox':
            return _inbox(rows, alias)
        if action == 'summary':
            return _summary(rows,alias)
        return _list(rows, alias, labels)
    if action == 'read':
        require(set(args) == {'id'})
        return _view(rows, alias, _find(rows, alias, args['id']), _pending(rows))
    if action == 'receipt':
        require(set(args) == {'key'})
        mid = _message_id(alias, args['key'])
        row = rows.get(mid)
        if not row or row['sender'] != alias or not _visible_room(rows, row, alias):
            return dict(confirmed=False)
        return dict(confirmed=True, id=mid, action='send', rev=0)

    room = args.get('room')
    require(_valid_room(alias, room), 400, '请选择另一位成员或小组。')
    require(social.active(state, alias, room), 403, '已不在该群。')
    if action == 'send':
        return _send(state, rows, alias, room, args)
    messages = [row for row in rows.values() if _visible_room(rows, row, alias) == room]
    if action == 'seen':
        require(set(args) == {'room', 'id'})
        end = _find(rows, alias, args['id'], room)
        # A later arrival must stay unread even when a stale window acknowledges this one.
        for row in messages:
            if alias not in row['read_by']:
                row['read_by'].append(alias)
            if row is end:
                break
        return dict(unread=sum(alias not in m['read_by'] for m in messages))

    require(action == 'room' and set(args)<={'room','query','limit',*social.CURSORS})
    query = args.get('query', '')
    require(type(query) is str and len(query) <= MAX_QUERY and not _CONTROL.search(query),
            400, '检索词最多 100 字。')
    query = query.strip().casefold()
    pending = _pending(rows)
    hits = [m for m in messages if query in m['text'].casefold()] if query else messages
    page=social.page(hits,args)
    page['first_unread']=next((m['id'] for m in messages if alias not in m['read_by']),'')
    page['messages']=[_view(rows,alias,m,pending) for m in page['messages']]
    return dict(_meta(rows,alias,room,messages,labels),**page)


def initial(*, formal=False):
    return dict(version=1, messages=[])
