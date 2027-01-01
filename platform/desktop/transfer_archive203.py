"""Only first-party archive documents cross sites, including revisions and metadata.

Each member's private vault is addressed by their stable desktop alias. Site,
device, space, namespace, scope proofs and the signed event chain are local.
"""
from hashlib import sha256
import re

from .catalog import ROOM
from . import personal120
from .foundation import core, n
from . import identity13 as ids
from keyring06 import matches
from projects import validate
from vault import CHUNK, Index

_ID = re.compile('[a-f0-9]{32}')
_DIGEST = re.compile('[a-f0-9]{64}')
_META = ('profile', 'folders', 'organizer11', 'codexnames')
_LIMIT = CHUNK + 16384
_KINDS = ('原话', '资料', '约定', '待办', '偏好', '笔记')
_BAD = '档案正文、版本或所属成员无法核对，已停止迁移。'


def _check(ok):
    n.require(ok, _BAD)


def _bindings(home, store, state, aliases, password):
    """Verify the current owner and bind each alias to exactly one local vault."""
    head, auth = store.current(), state['security']
    site = head['site']
    owner = ids._read(home, site, 'owner')
    fp = auth['bindings']['owner']['fingerprint']
    _check(_ID.fullmatch(site) and owner['fp'] == fp and _DIGEST.fullmatch(fp)
           and owner['name'] == state['owner']['name'])
    profile = core.deploy46.paths(home/'主库').profile / site
    n.node(profile, True)
    n.node(profile/fp, True)
    n.win07.verify_private(profile/fp)
    keys = n.Credentials.load(profile/fp)
    _check(keys.site == site and keys.channel == 'workbench' and keys.fingerprint() == fp)
    from .portable101 import _Writer
    if isinstance(password, _Writer):
        password.check(home, site, fp)
    else:
        n.require(type(password) is str and matches(password, auth['accounts']['owner']['password']),
                  '请核对本库管理员口令。')
    bindings = {}
    for alias in aliases:
        row = ids._read(home, site, alias)
        member, did = row['member'], row['device']
        account, device = state['members'][member], state['devices'][did]
        _check(device['state'] == 'bound' and device['member'] == member
               and auth['bindings'][did]['fingerprint'] == row['fp']
               and (alias == 'star' or account['name'] == alias.upper()))
        space = account['private']
        grant = state['file_grants'][did]['mine']
        _check(grant['mode'] == 'write' and grant['bound'] == [member, space])
        namespace = store.sign('module-namespace-v1', [state['platform'], ROOM, member])
        stamp = store.sign('file-scope', [space, 'mine', member, did, grant])
        bindings[alias] = dict(member=member, device=did, space=space, ns=namespace, stamp=stamp)
    _check(len(bindings) == len(state['members']) == len(state['devices'])
           and {b['member'] for b in bindings.values()} == set(state['members'])
           and set(state['catalog']) <= {b['space'] for b in bindings.values()})
    return bindings


def _filename(namespace, record):
    _check(record in _META or _ID.fullmatch(record))
    return ('am-' if record in _META else 'ar-') + namespace[:28] + '-' + record + '.json'


def _body(binding, record, item):
    return n.blob(dict(format='archive/1', member=binding['member'], space=binding['ns'],
                       record=record, item=item))


def read(home, store, state, aliases, password):
    """Called with the instance and desktop stopped and exclusively locked."""
    bindings = _bindings(home, store, state, aliases, password)
    objects = store.files.primary(store.head['active'])
    books = store.files.scan(state, objects)
    result = {}
    for alias, b in bindings.items():
        book = books.get(b['space'])
        if not book:
            continue
        rows = result[alias] = []
        for event in book.receipts.values():
            _check(event['op'] in ('create', 'revise') and event['actor'] == b['member']
                   and event['tags'] == ['档案室'] and not event['folder'])
            v = event['version']
            size, digest = v['bytes'], v['sha']
            _check(0 < size <= _LIMIT)
            raw = b''.join(objects.blocks(objects.at(digest), digest, size))
            _check(len(raw) == size and sha256(raw).hexdigest() == digest)
            doc = n.decode(raw)
            record, item = doc['record'], doc['item']
            _check(event['name'] == v['name'] == _filename(b['ns'], record)
                   and _body(b, record, item) == raw)
            rows.append(dict(id=event['id'], version=v['id'], record=record, at=v['at'], item=item))
    return result, bindings


def _metadata(record, item, records):
    _check(set(item) == {'type', 'payload'} and item['type'] == record)
    payload = item['payload']
    _check(type(payload) is dict and len(n.blob(payload)) <= 384*1024)
    if record == 'codexnames':
        from .codex_labels import valid_names
        _check(valid_names(payload))
    elif record == 'organizer11':
        _check(set(payload) == {'enabled'} and type(payload['enabled']) is bool)
    elif record == 'profile':
        _check(set(payload) == {'schema', 'fields'} and payload['schema'] == 'profile/1')
        fields = payload['fields']
        _check(set(fields) == set('nickname role anniversary introduction personality values hobbies '
                                  'favorites dislikes communication boundaries habits strengths goals '
                                  'notes avatar'.split()) and all(type(s) is str for s in fields.values()))
    else:
        _check({'nodes', 'links'} <= set(payload) <= {'nodes', 'links', 'last'})
        nodes = {}
        for row in payload['nodes']:
            _check(set(row) == {'id', 'parent', 'name'} and _ID.fullmatch(row['id'])
                   and row['id'] not in nodes and type(row['name']) is str)
            nodes[row['id']] = row['parent']
        seen = {''}
        for fid in nodes:
            path = set()
            while fid not in seen:
                _check(fid in nodes and fid not in path)
                path.add(fid)
                fid = nodes[fid]
            seen.update(path)
        _check(all(rid in records and fid in nodes for rid, fid in payload['links'].items()))
        if 'last' in payload:
            last = payload['last']
            _check(set(last) == {'key', 'digest', 'id'} and _ID.fullmatch(last['key'])
                   and _DIGEST.fullmatch(last['digest']) and (not last['id'] or _ID.fullmatch(last['id'])))


def _item(item, records):
    fields = {'kind', 'origin', 'title', 'topic', 'source', 'number', 'status', 'at', 'request'}
    _check(fields <= set(item) <= fields | {'previous', 'daily12', 'personal120', 'lines', 'history_date', 'text', 'filename', 'codex'})
    kind = item['kind']
    _check(kind in _KINDS and item['origin'] in ('manual', 'agent', 'fixture')
           and item['status'] in ('paused', 'live', 'done', 'pending')
           and type(item['number']) is int and item['number'] > 0 and type(item['at']) is int
           and _DIGEST.fullmatch(item['request']) and type(item['topic']) is str
           and type(item['title']) is str and 0 < len(item['title']) <= 90)
    if item['status'] == 'paused':
        _check(item['previous'] in ('live', 'done', 'pending'))
    if 'codex' in item:
        ref=item['codex']
        _check(kind=='原话' and item['origin']=='manual' and (item['topic'] in ('Codex','DSH') or re.fullmatch('[a-z][a-z0-9-]{1,31}',item['topic'])) and
               item['source'] is None and type(ref) is dict and set(ref)=={'thread','parent','part','total'}
               and type(ref['thread']) is str and _DIGEST.fullmatch(ref['thread'])
               and type(ref['parent']) is str and (not ref['parent'] or _DIGEST.fullmatch(ref['parent']))
               and ref['thread']!=ref['parent'] and type(ref['part']) is int and type(ref['total']) is int
               and 1<=ref['part']<=ref['total']<=99999)
    if 'personal120' in item:
        _check(personal120.valid_meta(item['personal120']) and kind in ('待办', '笔记')
               and item['origin'] == 'agent' and item['source'] is None
               and item['status'] != 'pending')
    if 'daily12' in item:
        marker = item['daily12']
        _check(type(marker) is dict and _DIGEST.fullmatch(marker['digest']))
        if 'personal120' in item:
            action = marker['action']
            _check(set(marker) == {'action', 'digest', 'key'} and action in personal120.WRITES
                   and _ID.fullmatch(marker['key']) and item['status'] ==
                   {'personal_pause':'paused', 'personal_finish':'done'}.get(action,'live')
                   and (action != 'personal_finish' or kind == '待办'))
        else:
            _check(set(marker) == {'action', 'digest'} and marker['action'] in ('memory_checkpoint', 'memory_finish'))
    if kind == '原话':
        _check(type(item['lines']) is list and 0 < len(item['lines']) <= 400)
        for line in item['lines']:
            _check(set(line) == {'who', 'text', 'when'} and all(type(x) is str for x in line.values()))
    else:
        _check(type(item['text']) is str and 0 < len(item['text'].encode()) <= CHUNK and 'lines' not in item)
        if kind == '资料':
            _check(type(item['filename']) is str and len(item['filename']) <= 128)
    ref = item['source']
    if ref is not None:
        _check(set(ref) == {'id', 'version', 'index'} and type(ref['index']) is int and ref['index'] >= 0
               and ref['id'] in records and ref['version'] in records[ref['id']]['versions']
               and records[ref['id']]['kind'] in ('原话', '资料'))


def validate_records(archives, aliases):
    """Check every revision, including cross-references, within its own alias."""
    _check(type(archives) is dict and archives.keys() <= aliases)
    documents = {}
    for alias, rows in archives.items():
        _check(type(rows) is list and rows)
        records = documents[alias] = {}
        names, identifiers, versions = {}, {}, set()
        actions = set()
        for row in rows:
            _check(set(row) == {'id', 'version', 'record', 'at', 'item'} and type(row['at']) is int)
            rid, vid, record, item = (row[k] for k in ('id', 'version', 'record', 'item'))
            _check(_ID.fullmatch(rid) and _ID.fullmatch(vid) and type(item) is dict
                   and names.setdefault(record, rid) == rid and identifiers.setdefault(rid, record) == record
                   and vid not in versions and len(n.blob(item)) <= _LIMIT)
            versions.add(vid)
            if record in _META:
                _metadata(record, item, records)
                continue
            _check(_ID.fullmatch(record))
            _item(item, records)
            marker = item.get('daily12', {})
            if rid not in records:
                _check(record not in actions)
                actions.add(record)
            if marker.get('action') in personal120.WRITES:
                key = marker['key']
                if marker['action'] == 'personal_record':
                    _check(rid not in records and key == record)
                else:
                    _check(rid in records and key not in actions)
                    actions.add(key)
            meta = records.setdefault(rid, dict(kind=item['kind'], record=record, versions=set()))
            _check(meta['record'] == record and meta['kind'] == item['kind'] and vid not in meta['versions'])
            if item.get('personal120', {}).get('until'):
                meta['timed'] = True
            meta['versions'].add(vid)
    return documents


def _publish(files, raw):
    """Both replicas must be durable before their catalog tip can be committed."""
    digest = sha256(raw).hexdigest()
    if len(raw) <= CHUNK:
        for repo in (files.objects, files.mirror):
            repo.publish(raw, digest, len(raw))
    else:
        # Core's bytes API accepts one block. Larger objects use its encrypted spool.
        path = files.temp(n.code())
        with path.open('xb') as f:
            identity = n.node(path)
            for offset in range(0, len(raw), CHUNK):
                f.write(files.upload_block(path.stem, offset, raw[offset:offset+CHUNK]))
        try:
            for repo in (files.objects, files.mirror):
                repo.publish(path, digest, len(raw))
        finally:
            _check(n.node(path) == identity)
            path.unlink()
    return digest


def _rebuild(files, site, b, rows):
    """Rebuild a fresh immutable event chain. Preserve archive and version IDs."""
    index = Index()
    for row in rows:
        rid, record, at = row['id'], row['record'], row['at']
        prior = index.items.get(rid)
        name = _filename(b['ns'], record)
        raw = _body(b, record, row['item'])
        _check(len(raw) <= _LIMIT and (not prior or prior['name'] == name))
        v = dict(id=row['version'], at=at, name=name, note='私人档案',
                 bytes=len(raw), sha=_publish(files, raw))
        # Private memory receipts must remain queryable after re-pairing.
        key = row['item'].get('daily12', {}).get('key')
        if key is None:
            key = record if not prior and record not in _META else n.code()
        request = dict(room='mine', stamp=b['stamp'], key=key, name=name, folder='',
                       tags=['档案室'], note=v['note'], id=rid if prior else '',
                       base=prior['etag'] if prior else '', bytes=v['bytes'], sha=v['sha'])
        event = dict(op='revise' if prior else 'create', id=rid, space=b['space'], actor=b['member'],
                     device=b['device'], stamp=b['stamp'], request=n.hashof([b['device'], b['member'], key]),
                     requestHash=n.hashof(request), base=request['base'], etag=n.code(), at=at,
                     name=name, folder='', tags=request['tags'], version=v, upload=n.code(),
                     site=site, n=index.head['count']+1, prev=index.head['tip'])
        index.apply(event, _publish(files, n.blob(event)))
    return index.head


def write(home, archives, aliases, password, challenge):
    """Only the new, exclusively reserved installation is eligible for this commit."""
    _check(n.read(home/'.importing203') == challenge)
    with core.deploy46._exclusive(home/'主库') as p:
        instance = n.registered_build(p.instance)
        with instance.exclusive(), instance.offline() as store:
            _check(store.head['phase'] == 'clean' and not store.head['candidate'])
            state = store.start()
            validate(state)
            _check(not state['catalog'])
            bindings = _bindings(home, store, state, aliases, password)
            for alias, rows in archives.items():
                b = bindings[alias]
                state['catalog'][b['space']] = _rebuild(store.files, store.head['site'], b, rows)
            if archives:
                validate(state)
                store.files.audit(state, store.head['active'])
                store.files.audit(state)
                _check(n.read(home/'.importing203') == challenge)
                store.commit(state, 'archive.import203')
            store.stop()
            return bindings
