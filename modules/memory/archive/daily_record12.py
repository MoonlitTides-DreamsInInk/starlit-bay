"""Daily progress in the archive worker. Reuse the vault's original version receipts."""
from bridge import Changed, Unavailable, check, n
from desktop.daily_memory12 import READS, valid
from records import finishable, MEMORY, now
from desktop import personal120 as personal


def _receipt(ar, key, request_id, expected=None):
    value = ar.v.c.receipt('files', key, scope=ar.scope)
    rid, version = value['id'], value['version']
    row = ar.rows.get(rid)
    check(row and row['name'] == version['name'], '未找到可核对的日常记录。')
    # Compare the originally committed revision, even after a manual correction.
    original = ar.v.read(ar.scope, row, version)
    marker = original.get('daily12')
    check(marker and marker['action'] in ('memory_checkpoint', 'memory_finish'),
          '未找到对应的日常操作回执。')
    if expected is not None and marker != expected:
        raise Changed('同一操作号已用于其他内容，请先核对回执。')
    return dict(request_id=request_id, confirmed=True, action=marker['action'],
                id=rid, version=version['id'], kind=original['kind'])


def _write(ar, key, name, args):
    marker = dict(action=name, digest=n.hashof([name, args]))
    request_id = args['request_id']
    try:
        prior = _receipt(ar, key, request_id, marker)
    except n.Refusal as error:
        # The file service uses 404 for an unknown receipt. It independently
        # rechecks the scope and original operation key at begin and finish.
        if error.status != 404:
            raise
    else:
        return dict(**prior, duplicate=True, confirmed_write=True)
    if name == 'memory_checkpoint':
        request = dict(op='create', key=key, title=args['title'], text=args['text'].strip(),
                       topic=args.get('topic', '日常续接'), kind=args['kind'])
    else:
        row = ar.rows.get(args['id'])
        if not row or row['latest']['id'] != args['version']:
            raise Changed('未找到可办结的当前版本，请重新读取日常进度。')
        check(finishable(ar.current[args['id']]) and row['total'] == 1,
              '只能办结本人写下、未经改动的日常待办。')
        request = dict(op='finish', key=key, id=args['id'], etag=row['etag'])
    saved = ar._write(request, agent=True, daily=marker)
    ar._load(True)
    receipt = _receipt(ar, key, request_id, marker)
    check(receipt['id'] == saved['id'], '日常操作未核对，请按原操作号查询。')
    return dict(**receipt, duplicate=bool(saved.get('duplicate')), confirmed_write=True)


def _settle(ar):
    # Keep the scan and all its source material in the private worker. With
    # automatic organization off, never inventory or read source documents.
    from organizer11 import policy
    from curate11 import curate
    scope,_=ar.v.scope(True)
    if 'archive-room' not in ar.features or not policy(ar)['enabled']:
        return dict(created=0)
    ar._load(True)
    check(scope==ar.scope)
    scan=curate(ar,'scan',{})
    keys=[item['key'] for item in scan['items'] if item['selectable'] and not item['warning']]
    created=0
    if keys and not scan['more']:
        created=curate(ar,'stage',dict(keys=keys[:20]))['created']
    if ar.v.scope(True)[0]!=scope:
        raise Unavailable('个人记忆授权已变化，请核对。')
    return dict(created=created)


def dispatch(ar, request):
    if type(request.get('daily12')) is str and request['daily12'] in personal.SCHEMAS:
        return _personal(ar, request)
    check(set(request) == {'name', 'daily12', 'arguments'})
    name, args = request['daily12'], request['arguments']
    if name=='settle12':
        check(request['name']=='archive_write' and args=={})
        with ar.v.lock:
            return _settle(ar)
    check(valid(name, args))
    write = name not in READS
    check(request['name'] == ('archive_write' if write else 'archive_receipt'))
    with ar.v.lock:
        ar._load(write)
        scope = ar.scope
        # Separate from ordinary archive, earlier agent, and other member requests.
        key = n.hashof(['daily-progress/12', ar.v.ns, args['request_id']])[:32]
        result = (_write(ar, key, name, args) if write
                  else _receipt(ar, key, args['request_id']))
        if ar.scope != scope or ar.v.scope(write)[0] != scope:
            raise Unavailable('个人记忆授权已变化，请核对。')
        return result


# Independent clients share one member vault across workspaces. Visibility,
# operation keys and changes are always evaluated within that member's scope.
_WEEK = 7 * 86400000


def _eligible(item):
    return item['kind'] in MEMORY and item['topic'] not in personal.RESERVED


def _editable(item):
    return (item.get('origin') == 'agent' and item.get('personal120')
            and item.get('daily12', {}).get('action') in ('personal_record', 'personal_revise')
            and item['status'] == 'live' and item['kind'] in ('待办', '笔记')
            and not item.get('source'))


def _view(ar, rid, pins, version='', *, detail=False):
    row = ar.rows[rid]
    item = ar._item(rid, version)
    status = ar._status(item)
    latest = row['latest']['id']
    version = version or latest
    current = ar._status(ar.current[rid])
    check(_eligible(item) and status not in ('paused', 'hidden'), '未找到可核对的私人要点。')
    historical = version != latest
    editable = bool(_editable(item) and not historical and current == 'live')
    meta = item.get('personal120', {})
    source = meta.get('source') or {'manual': '本人记录', 'agent': '助手记录',
                                    'fixture': '合成示例'}.get(item.get('origin'), '未标注')
    size = 1024 if detail else 240
    out = dict(id=rid, version=version, latest=latest, historical=historical,
               scope='private', status=status, current_status=current, kind=item['kind'],
               title=item['title'], topic=item['topic'], text=item['text'][:size],
               truncated=len(item['text']) > size, source=source,
               reference=item.get('source') if 'archive-room' in ar.features else None,
               created=meta.get('created'), at=item['at'], number=item['number'],
               until=meta.get('until', 0), layer=pins.get(version, 'recent'),
               editable=editable, finishable=editable and item['kind'] == '待办')
    return out


def _lookup(ar, name, args, pins):
    if name == 'personal_source':
        rid = args['id']
        item = ar.current.get(rid)
        check(item and _eligible(item) and ar._status(item) not in ('hidden', 'paused'),
              '未找到可核对的私人要点。')
        return _view(ar, rid, pins, args.get('version', ''), detail=True)
    topic = personal.normalized(args.get('topic', ''))
    query = personal.normalized(args.get('q', ''))
    resume = name == 'personal_resume'
    limit = args.get('limit', 3 if resume else 5)
    cutoff = now() - _WEEK
    candidates = []
    for rid, item in ar.current.items():
        if not _eligible(item) or ar._status(item) != 'live':
            continue
        if topic and topic != personal.normalized(item['topic']):
            continue
        version = ar.rows[rid]['latest']['id']
        layer = pins.get(version, 'recent')
        if resume and item['kind'] == '笔记' and layer == 'recent' and item['at'] < cutoff:
            continue
        rank = (0 if item['kind'] == '待办' else 1 if layer == 'core'
                else 2 if item['kind'] in ('偏好', '约定') else 3 if layer == 'long' else 4)
        candidates.append((rank if resume else 0, -item['at'], rid))
    found = []
    seen = set()
    for _, _, rid in sorted(candidates):
        item = ar.current[rid]
        title = personal.normalized(item['title'])
        identity = (item['kind'], personal.normalized(item['topic']))
        if (identity, title) in seen:
            continue
        seen.add((identity, title))
        full = ar._item(rid)
        if query and not any(query in personal.normalized(full[k]) for k in ('title', 'topic', 'text')):
            continue
        result = _view(ar, rid, pins)
        if result['status'] != 'live':
            continue
        if query and result['truncated']:
            # Anchor the excerpt on a match in the original Chinese/ASCII body.
            offset = full['text'].casefold().find(query)
            if offset >= 240:
                start = max(0, offset - 46)
                result.update(text=full['text'][start:start+240], offset=start)
        found.append(result)
        if len(found) >= limit:
            break
    return dict(scope='private', items=found)


def _distill(points):
    # Local extractive draft only. Never scan a client's history or silently
    # shorten a point. Return any overflow count so it can be reviewed.
    kept, seen, overflow = [], set(), 0
    for value in points:
        point = ' '.join(value.split())
        key = personal.normalized(point).rstrip('。.!！')
        check(key, '请提供明确的简短要点。')
        if key in seen:
            continue
        seen.add(key)
        if len('；'.join(kept + [point])) > 240:
            overflow += 1
        else:
            kept.append(point)
    return dict(scope='private', text='；'.join(kept), kept=len(kept),
                duplicates=len(points) - len(seen), overflow=overflow, saved=False)


def _proof(ar, key, request_id, expected=None):
    try:
        result = ar.v.c.receipt('files', key, scope=ar.scope)
    except n.Refusal as error:
        if error.status != 404:
            raise
        return dict(request_id=request_id, confirmed=False)
    rid, version = result['id'], result['version']
    row = ar.rows.get(rid)
    check(row and row['name'] == version['name'], '未找到可核对的私人要点回执。')
    original = ar.v.read(ar.scope, row, version)
    marker = original.get('daily12') or {}
    check(marker.get('action') in personal.WRITES and marker.get('key') == key
          and personal.valid_meta(original.get('personal120')), '未找到对应的私人要点回执。')
    if expected is not None and expected != marker:
        raise Changed('此操作号已用于其他内容，请先查询回执。')
    return dict(request_id=request_id, confirmed=True, action=marker['action'], id=rid,
                version=version['id'], kind=original['kind'], at=original['at'],
                scope='private', digest=marker['digest'])


def _unique(ar, request):
    title, text = (personal.normalized(request[k]) for k in ('title', 'text'))
    for rid, item in ar.current.items():
        if (rid == request.get('id') or item['kind'] != request['kind']
                or personal.normalized(item['topic']) != personal.normalized(request['topic'])
                or ar._status(item) != 'live'):
            continue
        if (title == personal.normalized(item['title'])
                or text == personal.normalized(ar._item(rid)['text'])):
            raise Changed('此话题已有同名或相同要点，请核对编号和当前版本后再修订。')


def _change(ar, name, args, key, preflight):
    marker = dict(action=name, digest=n.hashof([name, args]), key=key)
    prior = _proof(ar, key, args['request_id'], marker)
    if prior['confirmed']:
        return dict(**prior, duplicate=True, confirmed_write=True)
    stamp = now()
    if name == 'personal_record':
        request = dict(op='create', key=key, kind=args['kind'], topic=args['topic'].strip())
        meta = dict(created=stamp, scope='private', until=0)
    else:
        rid = args['id']
        row = ar.rows.get(rid)
        if not row or row['latest']['id'] != args['version']:
            raise Changed('当前版本无法核对，请先重新查阅本人要点。')
        item = ar.current[rid]
        check(_editable(item) and ar._status(item) == 'live', '该要点已停用、过期或需要在档案室处理。')
        request = dict(id=rid, key=key, etag=row['etag'],
                       op={'personal_revise': 'edit', 'personal_finish': 'finish',
                           'personal_pause': 'pause'}[name])
        meta = dict(item['personal120'])
        if name == 'personal_revise':
            request.update(topic=item['topic'], kind=item['kind'])
        if name == 'personal_finish':
            check(item['kind'] == '待办', '只能办结待办。')
    if request['op'] in ('create', 'edit'):
        meta.update(source=args['source'].strip(), until=args.get('until', meta['until']))
        request.update(title=args['title'].strip(), text=args['text'].strip())
        if request['op'] == 'edit':
            previous = ar._item(request['id'])
            check(meta != previous['personal120'] or any(request[k] != previous[k] for k in ('title','text')),
                  '此版本没有改动。')
        _unique(ar, request)
    check(personal.valid_meta(meta) and (not meta['until'] or meta['until'] > now()), '请核对有效期限。')
    if preflight:
        return dict(ready=True)
    saved = ar._write(request, agent=True, daily=marker, personal=meta)
    ar._load(True)
    proof = _proof(ar, key, args['request_id'], marker)
    check(proof['confirmed'] and proof['id'] == saved['id'], '请按原操作号查询回执。')
    return dict(**proof, duplicate=bool(saved.get('duplicate')), confirmed_write=True)


def _personal(ar, request):
    name, args = request['daily12'], request.get('arguments')
    check(personal.valid(name, args))
    query = name in ('personal_resume', 'personal_search', 'personal_source')
    preflight = request.get('preflight') is True
    if preflight:
        check(name in ('personal_record', 'personal_revise') and args.get('until'))
    extra = {'pins'} if query else {'preflight'} if preflight else set()
    check(set(request) == {'name', 'daily12', 'arguments'} | extra)
    check(request['name'] == personal._permission(name))
    write = name in personal.WRITES
    with ar.v.lock:
        if name == 'personal_distill':
            ar.v.scope()
            return _distill(args['points'])
        ar._load(write)
        scope = ar.scope
        if query:
            result = _lookup(ar, name, args, request['pins'])
        else:
            # The M01 receipt is scoped by member and device. A stable action
            # key allows a portable rebuild to reissue the same scoped proof.
            key = n.hashof(['personal/120', args['request_id']])[:32]
            result = (_change(ar, name, args, key, preflight) if write
                      else _proof(ar, key, args['request_id']))
        if ar.scope != scope or ar.v.scope(write)[0] != scope:
            raise Unavailable('个人记忆授权已变化，请重新连接。')
        return result
