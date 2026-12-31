"""Portable projections for the independently sealed desktop modules.

The exchange index is unfolded to the committed transcript only. Attachment
links are checked against their original sealed payload before being reduced to
business IDs. No imported path, DPAPI blob or authorization is ever installed.
"""
from hashlib import sha256
import re

from . import exchange20, manualmedia104, member_memory120, recovery13, staging
from .catalog import SIDES
from .foundation import n, dpapi
from .outbox import eligible, operation, Outbox
from . import work_schema110 as schema
from modules import attachments, memory_store

_ID = re.compile('[a-f0-9]{32}')
_DIGEST = re.compile('[a-f0-9]{64}')
_AREAS = {'memories': '记忆区', 'attachments': '资料附件', 'staging': '暂存区', 'outbox': '待归档'}
_BAD = '模块记录或所属账号无法核对，未完成迁移。'


def _check(value):
    n.require(value, _BAD)


def _tag(home, site, area, key):
    return n.blob([recovery13._AREAS[area], str(home), site]) + key.encode()


def _open(path, tag, digest):
    raw = n.read(path)
    _check(sha256(raw).hexdigest() == digest)
    return n.decode(dpapi(raw, tag, True))


def _queue(row, site, bindings):
    if row['state'] in ('removed', 'delivered'):
        return row
    _check(set(row) == {'alias', 'caller', 'args', 'binding', 'state', 'at'}
           and row['state'] in ('pending', 'held') and row['binding']['site'] == site
           and row['binding']['member'] == bindings[row['alias']]['member'])
    # The old module generation and scope can never re-authorize delivery.
    return dict(alias=row['alias'], caller=row['caller'], args=row['args'], state='held', at=row['at'])


def read(home, site, tree, bindings):
    result = {field: {} for field in (*_AREAS, 'slots', 'links')}
    if manualmedia104.FILE in tree:
        result['manual104'] = manualmedia104.project(home, site, tree[manualmedia104.FILE], set(bindings))
    if member_memory120.FILE in tree:
        result['review120'] = member_memory120.project(home, site, tree[member_memory120.FILE],
                                                       set(bindings), portable=True)
    for mid in SIDES:
        name = mid+'.wrapped'
        if name in tree:
            state = _open(home/name, n.blob(['suite-1', site, str(home), mid]), tree[name])
            if mid == 'exchange':
                state = exchange20.Pages(home, site).unpack(state, tree)
            result['slots'][mid] = state
    areas = {area: field for field, area in _AREAS.items()}
    tables = {n.hashof(['attachment-links', a]): a for a in bindings}
    for name, digest in tree.items():
        path = home/name
        area, key = path.parent.name, path.stem
        if path.parent == home or area not in areas:
            continue
        row = _open(path, _tag(home, site, area, key), digest)
        if path.suffix == '.links':
            alias = tables[key]
            _check(area == '资料附件' and type(row) is dict and row)
            for rid, link in row.items():
                ref = link['key']
                _check(_DIGEST.fullmatch(ref) and ref not in result['links']
                       and tree[area+'/'+ref+'.wrapped'] == link['seal'])
                record = result['attachments'].get(ref)
                if record is None:
                    record = _open(path.parent/(ref+'.wrapped'), _tag(home, site, area, ref), link['seal'])
                _check(record['owner'] == alias and link == dict(attachments._file(record), key=ref, seal=link['seal']))
                result['links'][ref] = rid
        else:
            if area == '待归档':
                row = _queue(row, site, bindings)
            result[areas[area]][key] = row
    return result


def _exchange(state, aliases):
    # Validate the backup roster itself, without starting an absent module or
    # substituting the current machine's users for the ones in the backup.
    schema.exchange_index(state, aliases)
    for key, row in state.get('operations', {}).items():
        receipt = row['receipt']
        _check(_DIGEST.fullmatch(key) and set(row) == {'stamp', 'receipt'} and _DIGEST.fullmatch(row['stamp'])
               and set(receipt) == {'id', 'mode', 'revision'} and receipt['id'] in state['groups']
               and receipt['mode'] in ('create', 'invite', 'remove', 'leave', 'transfer', 'announce')
               and type(receipt['revision']) is int and 0 < receipt['revision'] <= state['groups'][receipt['id']]['revision'])


def _work(state, aliases):
    fields = {'projects', 'tasks', 'requests', 'clock'}
    _check(fields <= set(state) <= fields | {'posts'} and type(state['clock']) is int
           and 0 <= state['clock'] < 9007199254740991 and len(n.blob(state)) <= 16*1024*1024)
    projects, tasks = state['projects'], state['tasks']
    _check(set(state.get('posts', {})) <= projects.keys())
    for pid, p in projects.items():
        members = p['members']
        _check(set(p) == {'id', 'title', 'members', 'owner', 'at'} and p['id'] == pid and _ID.fullmatch(pid)
               and type(members) is list and len(members) == len(set(members)) >= 2
               and set(members) <= aliases and p['owner'] == members[0] and 0 <= p['at'] <= state['clock'])
        schema._text(p['title'], 40, title=True)
    for pid, posts in state.get('posts', {}).items():
        for rev, row in enumerate(posts, 1):
            _check(set(row) == {'actor', 'at', 'rev', 'text', 'request'} and row['rev'] == rev
                   and row['actor'] in projects[pid]['members'] and 0 <= row['at'] <= state['clock']
                   and state['requests'][row['request']]['id'] == pid)
            schema._text(row['text'])
    for tid, task in tasks.items():
        project = projects[task['project']]
        events = task['history']
        _check(_ID.fullmatch(tid) and tid not in projects and task['creator'] in project['members']
               and task['source'] in ('', 'exchange') and len(events) == task['rev'] > 0)
        first = next((e['from_assignee'] for e in events if e['op'] == 'reassign'), task['assignee'])
        current = schema._new_task(tid, task['creator'], project, task['title'], task['text'],
                                   first, task['reviewer'], task['at'], task['source'],
                                   criteria=events[0].get('criteria'))
        for event in events[1:]:
            _check(event['actor'] in project['members'] and event['at'] > current['updated'])
            schema._advance(current, project, event['actor'], event['op'], event, event['at'])
        _check(current == task and current['updated'] <= state['clock'])
    for key, row in state['requests'].items():
        rid, rev = row['id'], row['rev']
        _check(_DIGEST.fullmatch(key) and _DIGEST.fullmatch(row['digest']) and type(rev) is int
               and 0 < rev and set(row) in ({'id', 'rev', 'digest'}, {'id', 'rev', 'digest', 'action'}))
        if 'action' in row:
            _check(row['action'] == 'post' and state['posts'][rid][rev-1]['request'] == key)
        elif rid in tasks:
            _check(rev <= tasks[rid]['rev'] and (rev != 1 or rid == key[:32]))
        else:
            _check(rev == 1 and rid in projects and rid == key[:32])


def _temporary(data, aliases):
    _check(len(data['staging']) <= staging.MAX_RECORDS and len(data['outbox']) <= 2048)
    for key, row in data['staging'].items():
        _check(row['owner'] in aliases and type(row['expires']) is int)
        if 'receipt' in row:
            fields = {'receipt', 'expires', 'digest', 'owner', 'source'}
            _check(fields <= set(row) <= fields | {'edits', 'recipient'} and type(row.get('edits', [])) is list)
        else:
            fields = {'owner', 'source', 'created', 'expires', 'data'}
            _check(fields <= set(row) <= fields | {'rev', 'original', 'edits', 'updated', 'history120'}
                   and type(row.get('edits', {})) is dict
                   and all(_DIGEST.fullmatch(v) for v in row.get('edits', {}).values()))
        _check(all(_DIGEST.fullmatch(k) for k in row.get('edits', ())))
        info = staging.Staging._metadata(key, row)
        _check(_DIGEST.fullmatch(info['digest']) and info.get('recipient', 'star') in aliases)
    for key, row in data['outbox'].items():
        if row['state'] == 'held':
            _check(set(row) == {'alias', 'caller', 'args', 'state', 'at'} and row['alias'] in aliases
                   and row['caller'] in ('desk', 'assistant', 'exchange', 'collaboration', 'synthetic-publisher')
                   and type(row['at']) is int and eligible(row['args']) and Outbox.key(row) == key)
            operation(row['caller'], row['args']['request_id'])
        else:
            _check(set(row) == {'key', 'expires', 'digest', 'id', 'state'} and row['key'] == key
                   and row['state'] in ('delivered', 'removed') and _DIGEST.fullmatch(row['digest'])
                   and type(row['expires']) is int and (_ID.fullmatch(row['id']) if row['state'] == 'delivered'
                                                      else row['id'] == ''))


def validate(data, aliases, documents, modules):
    # Older hxw-business/1 backups have no manual. Keep the field absent
    # through import and the final logical comparison for those libraries.
    required = {*_AREAS, 'links', 'slots'}
    _check(type(data) is dict and required <= data.keys() <= required | {'manual104', 'review120'}
           and all(type(v) is dict for v in data.values()))
    if 'manual104' in data:
        manualmedia104.validate(data['manual104'], aliases)
    if any(meta.get('timed') for rows in documents.values() for meta in rows.values()):
        from .manual104 import supports_timed
        _check(supports_timed(data.get('manual104', {}).get('modules', {})))
    if 'review120' in data:
        member_memory120.validate(data['review120'], aliases, portable=True, documents=documents)
    for field in _AREAS:
        _check(all(_DIGEST.fullmatch(key) for key in data[field]))
    slots = data['slots']
    _check(set(slots) == set(modules).intersection(SIDES))
    if 'exchange' in slots:
        _exchange(slots['exchange'], aliases)
    if 'collaboration' in slots:
        _work(slots['collaboration'], aliases)
    for key, row in data['memories'].items():
        _check(row['owner'] in aliases)
        memory_store.MemoryStore._validate(key, row)
        for v in row['versions']:
            if row['kind'] == 'mark':
                _check(v['version'] in documents[row['owner']][row['id']]['versions'])
            else:
                _check(set(v.get('recipients', [])) <= aliases)
    links = data['links']
    _check(len(data['attachments']) <= attachments.MAX_RECORDS and links.keys() == data['attachments'].keys())
    for key, row in data['attachments'].items():
        _check(set(row) == {'owner', 'id', 'title', 'filename', 'content'} and row['owner'] in aliases
               and attachments._key(row['owner'], row['id']) == key)
        attachments._file(row)
        doc = documents[row['owner']][links[key]]
        _check(doc['kind'] == '资料' and doc['record'] == sha256(('attachment-06/'+row['id']).encode()).hexdigest()[:32])
    _temporary(data, aliases)


def _put(path, tag, value, limit):
    raw = dpapi(n.blob(value), tag)
    _check(len(raw) <= limit)
    n.put(path, raw)
    return sha256(raw).hexdigest(), len(raw)


def write(home, site, data, bindings, challenge):
    """Create each file exclusively. Only the caller can publish the completed home."""
    _check(n.read(home/'.importing203') == challenge)
    if 'manual104' in data:
        manualmedia104.rebuild(home, site, data['manual104'], set(bindings), challenge)
    if 'review120' in data:
        member_memory120.rebuild(home, site, data['review120'], set(bindings), challenge)
    for mid, state in data['slots'].items():
        if mid == 'exchange':
            state = exchange20.Pages(home, site).prepare(state)
        _put(home/(mid+'.wrapped'), n.blob(['suite-1', site, str(home), mid]), state, 32*1024*1024)
    limits = dict(memories=memory_store.MAX_SEALED, attachments=attachments.MAX_WRAPPED,
                  staging=staging.MAX_BYTES, outbox=32*1024*1024)
    for field, area in _AREAS.items():
        if not data[field]:
            continue
        root = n.private_folder(home/area)
        total = 0
        links = {}
        for key, record in data[field].items():
            if field == 'outbox' and record['state'] == 'held':
                binding = dict(site=site, member=bindings[record['alias']]['member'])
                record = dict(record, binding=binding)
            digest, size = _put(root/(key+'.wrapped'), _tag(home, site, area, key), record, limits[field])
            total += size
            if field == 'attachments':
                row = dict(attachments._file(record), key=key, seal=digest)
                links.setdefault(record['owner'], {})[data['links'][key]] = row
        if field == 'attachments':
            _check(total + len(data[field])*attachments._LINK_BYTES <= attachments.MAX_BYTES)
            for alias, rows in links.items():
                key = n.hashof(['attachment-links', alias])
                _put(root/(key+'.links'), _tag(home, site, area, key), rows, len(rows)*attachments._LINK_BYTES)
        if field == 'staging':
            _check(total <= staging.MAX_BYTES)
