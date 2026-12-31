"""Bound, private work summaries. No additional store or automatic transcript capture."""
import re

from .errors import DeliveryError, require

_READ = {'exchange': 'talk_read', 'collaboration': 'work_read'}
_TOPIC = {'笔记': '助手工作笔记', '待办': '助手工作待办'}
_FIELDS = {'request_id', 'origin', 'id', 'rev', 'kind', 'title', 'text'}
_KEY = r'[A-Za-z0-9_-]{8,96}'
_ID = r'[a-f0-9]{32}'
_FOOTER = re.compile(rf'工作来源 (exchange|collaboration) ({_ID}) v([1-9][0-9]{{0,15}})\n操作号 ({_KEY})')
_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]')
_PREVIEW = 160


def _valid_text(value, limit):
    return type(value) is str and 0 < len(value) <= limit and value.strip() and not _CONTROL.search(value)


def _source_version(lease, origin, rid):
    # The bound source worker enforces room visibility or project membership.
    record = lease.call(_READ[origin], dict(id=rid))
    require(record.get('id') == rid, 409, '来源编号不符。')
    if origin == 'exchange':
        return 1
    current, history = record.get('rev'), record.get('history')
    require(type(current) is int and current > 0 and type(history) is list and len(history) == current
            and all(type(change) is dict and type(change.get('rev')) is int and change['rev'] == number
                    for number, change in enumerate(history, 1)), 409, '无法核对任务版本记录。')
    return current


def _confirmed(lease, key, rid):
    receipt = lease.call('archive_receipt', dict(request_id=key))
    return (receipt.get('request_id') == key and receipt.get('confirmed') is True
            and receipt.get('id') == rid)


def remember(lease, args):
    """Save only the supplied summary and a source locator under the original request ID."""
    require(type(args) is dict and set(args) == _FIELDS)
    key, kind, title, text = (args[k] for k in ('request_id', 'kind', 'title', 'text'))
    origin, rid, rev = (args[k] for k in ('origin', 'id', 'rev'))
    require(type(key) is str and re.fullmatch(_KEY, key) and type(rid) is str and re.fullmatch(_ID, rid)
            and type(origin) is str and origin in _READ and type(rev) is int and rev > 0
            and type(kind) is str and kind in _TOPIC)
    require(_valid_text(title, 90) and not re.search(r'[\r\n\t\u2028\u2029]', title)
            and _valid_text(text, 400), 400, '请填写 90 字以内的标题和 400 字以内的合成要点。')
    require({'archive_write', 'archive_receipt', _READ[origin]} <= set(lease.tools),
            403, '本次连接需要来源读取及本人档案写入授权。')
    # Use the same lock order as Suite.archive. No task transition can slip
    # between the version check and acceptance by the existing archive outbox.
    with lease.parts[origin].slot.lock:
        require(_source_version(lease, origin, rid) == rev, 409, '请核对来源版本，消息版本固定为 1，任务使用当前版本。')
        # Archive "source" is reserved for excerpts from original archive files.
        # Cross-module locators belong in the private note, never in that field.
        body = f'{text}\n\n工作来源 {origin} {rid} v{rev}\n操作号 {key}'
        result = lease.call('archive_write', dict(request_id=key, kind=kind, title=title,
                                                   topic=_TOPIC[kind], text=body))
    source = dict(origin=origin, id=rid, rev=rev)
    require(result.get('request_id') == key, 503, '写入未确认，请按原操作号查询。')
    if result.get('confirmed_write') is False and result.get('state') in ('held', 'pending'):
        return dict(request_id=key, state=result['state'], confirmed=False, confirmed_write=False,
                    source=source, kind=kind)
    saved = result.get('id')
    require(result.get('confirmed_write') is True and result.get('requires_confirmation') is False
            and type(saved) is str and re.fullmatch(_ID, saved) and _confirmed(lease, key, saved),
            503, '工作记忆回执未确认，请按原操作号查询。')
    return dict(request_id=key, id=saved, duplicate=result['duplicate'], confirmed=True,
                confirmed_write=True, requires_confirmation=False, source=source, kind=kind)


def _entry(lease, row, kind, versions):
    locator = dict(id=row['id'])
    if 'version' in row:
        locator['version'] = row['version']
    doc = lease.call('archive_read', locator)
    if (any(doc.get(k) != value for k, value in locator.items())
            or doc.get('kind') != kind or doc.get('topic') != _TOPIC[kind]
            or doc.get('status') != 'live' or doc.get('historical') is not False
            or doc.get('origin') != 'agent' or doc.get('number') != 1 or doc.get('source')
            or doc.get('next_offset') is not None):
        return None
    text, split, footer = doc['text'].rpartition('\n\n')
    match = _FOOTER.fullmatch(footer)
    if not (split and match and _valid_text(text, 400)):
        return None
    origin, rid, revision, key = match.groups()
    if _READ[origin] not in lease.tools or not _confirmed(lease, key, doc['id']):
        return None
    rev = int(revision)
    # Share only a checked version number within this one resume call.
    if (origin, rid) not in versions:
        versions[origin, rid] = _source_version(lease, origin, rid)
    current = versions[origin, rid]
    if rev > current:
        return None
    source = dict(origin=origin, id=rid, rev=rev, current_rev=current, historical=rev != current)
    return dict(id=doc['id'], version=doc['version'], kind=kind, title=doc['title'],
                text=text[:_PREVIEW], truncated=len(text) > _PREVIEW, source=source)


def recent(lease):
    """Look up this lease's current notes and open next steps, without resuming stale tasks."""
    out = dict(recent=[], next_steps=[])
    if 'archive_current' not in lease.tools:
        return out
    # Two topics keep a burst of to-dos from displacing the last three notes.
    history, versions = [], {}
    for kind, topic in _TOPIC.items():
        view = lease.call('archive_current', dict(topic=topic))
        fresh = {row['id']: row for row in view['recent'][:3]}
        rows = view['next_steps'][:5] if kind == '待办' else fresh.values()
        for row in rows:
            try:
                item = _entry(lease, fresh.get(row['id'], row), kind, versions)
            except DeliveryError as exc:
                if exc.status not in (400, 403, 404, 409):
                    raise
                # A deleted source or a receipt under an old grant is not a
                # reason to revive it. A revoked lease must still fail closed.
                if exc.status == 403:
                    lease.call('member_me', {})
                continue
            if not item:
                continue
            if kind == '待办' and not item['source']['historical']:
                out['next_steps'].append(item)
            elif item['id'] in fresh:
                history.append((fresh[item['id']]['at'], item))
    history.sort(key=lambda pair: pair[0], reverse=True)
    out['recent'] = [item for _, item in history[:3]]
    return out
