"""Private handoff client. No conversation reader, auto-forward, retry or local cache."""
import re
import json
from hashlib import sha256
import time


def _empty(reason):
    return dict(scope='private', items=[], reason=reason)


def _id(item):
    return type(item) is str and re.fullmatch('[0-9a-f]{32}', item)


def _read(client, name, args, limit):
    # Never use an earlier response after revocation or timeout. A workspace
    # should keep functioning without a handoff if the archive is unavailable.
    try:
        data = client.invoke(name, args)
        if (data.get('scope') != 'private' or type(data['items']) is not list
                or len(data['items']) > limit):
            return _empty('invalid')
        seen = set()
        found = []
        for row in data['items']:
            if (row['scope'] != 'private' or row['status'] != 'live'
                    or row['current_status'] != 'live' or row['historical'] is not False
                    or not _id(row['id']) or not _id(row['version']) or row['latest'] != row['version']
                    or row['kind'] not in ('待办', '笔记', '约定', '偏好')
                    or row['layer'] not in ('recent', 'core', 'long')
                    or type(row['text']) is not str or len(row['text']) > 240
                    or type(row['until']) is not int or row['until'] < 0):
                return _empty('invalid')
            if row['until'] and row['until'] <= time.time_ns() // 1000000:
                continue
            if row['id'] in seen:
                return _empty('invalid')
            seen.add(row['id'])
            # Never append source bodies, arbitrary fields, credentials, route
            # or session identifiers to a private startup handoff.
            found.append({k: row[k] for k in ('id', 'version', 'kind', 'title', 'topic',
                'text', 'truncated', 'editable', 'finishable', 'source', 'at', 'created',
                'until', 'layer', 'scope', 'number', 'status')})
        return dict(scope='private', items=found)
    except Exception:
        return _empty('unavailable')


def resume(client, *, topic='', audience='private', enabled=False, limit=3):
    """Opt in only in the account owner's private context. Treat output as data."""
    if enabled is not True:
        return _empty('disabled')
    if audience != 'private':
        return _empty('not_private')
    if type(limit) is not int or not 1 <= limit <= 5 or type(topic) is not str or len(topic) > 28:
        return _empty('invalid')
    args = dict(limit=limit)
    if topic:
        args['topic'] = topic
    return _read(client, 'personal_resume', args, limit)


def search(client, *, topic='', q='', audience='private', limit=5):
    if audience != 'private':
        return _empty('not_private')
    if (type(topic) is not str or type(q) is not str or not (topic or q)
            or type(limit) is not int or not 1 <= limit <= 10):
        return _empty('invalid')
    args = {k: v for k, v in dict(topic=topic, q=q, limit=limit).items() if v}
    return _read(client, 'personal_search', args, limit)


def change(client, action, **args):
    """Send once. Ambiguous writes are reconciled only by the original receipt."""
    if action not in ('personal_record', 'personal_revise', 'personal_finish', 'personal_pause'):
        raise ValueError('请核对私人记忆操作。')
    key = args['request_id']
    try:
        result = client.invoke(action, args)
        if result.get('confirmed') is True:
            return _confirmed(result, action, key, args)
    except Exception as error:
        if getattr(error, 'status', 0) in (400, 403, 404, 409):
            raise
    return _confirmed(client.invoke('personal_receipt', dict(request_id=key)), action, key, args)


def _confirmed(result, action, key, args):
    raw = json.dumps([action, args], ensure_ascii=False, sort_keys=True,
                     separators=(',', ':'), allow_nan=False).encode('utf8')
    if not (result.get('request_id') == key and result.get('confirmed') is True
            and result.get('digest') == sha256(raw).hexdigest()
            and result.get('scope') == 'private' and result.get('action') == action
            and _id(result.get('id')) and _id(result.get('version'))
            and ('id' not in args or args['id'] == result['id'])
            and ('kind' not in args or args['kind'] == result['kind'])):
        raise RuntimeError('私人记忆操作未确认，请保留原号核对，勿重发。')
    return result
