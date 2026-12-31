"""Reviewed sample conversations only. The desk supplies selections, never paths or text."""
from datetime import date
import hashlib
import json
import re

from bridge import ROOT, Changed, Invalid, Unavailable, check, n
from records import clean

FORMAT = 'ldc.synthetic.history/1'
_SAMPLE_SHA256 = None


def _id(value):
    check(type(value) is str and re.fullmatch('[A-Za-z0-9_-]{1,64}', value),
          '会话或发言缺少稳定编号。')
    return value


def normalize(bundle):
    """Pure adapter for a synthetic event export. No path, service or archive access."""
    check(type(bundle) is dict and set(bundle) == {'format', 'sessions'}
          and bundle['format'] == FORMAT, '历史样本格式不符。')
    sessions = bundle['sessions']
    check(type(sessions) is list and 0 < len(sessions) <= 32)
    filtered = dict(agent=0, tool=0, context=0, duplicate=0, other=0)
    items = []
    known = set()
    for session in sessions:
        check(type(session) is dict and set(session) == {'id', 'title', 'date', 'topic', 'turns'})
        key = _id(session['id'])
        check(key not in known, '会话编号重复，请先核对来源。')
        known.add(key)
        day = session['date']
        try:
            check(type(day) is str and len(day) == 10 and date.fromisoformat(day).isoformat() == day)
        except ValueError:
            raise Invalid('样本中的日期无效。') from None
        turns = session['turns']
        check(type(turns) is list and len(turns) <= 2000)
        seen = {}
        lines = []
        for turn in turns:
            check(type(turn) is dict and type(turn.get('type')) is str)
            kind, role = turn['type'], turn.get('role')
            if kind != 'message' or role not in ('user', 'assistant'):
                tags = {'subagent': 'agent', 'tool': 'tool', 'context': 'context'}
                filtered[tags.get(role if kind == 'message' and type(role) is str else kind, 'other')] += 1
                continue
            check(set(turn) == {'type', 'role', 'id', 'who', 'when', 'text'})
            uid = _id(turn['id'])
            check(type(turn['when']) is str and
                  re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', turn['when'], re.ASCII))
            if uid in seen:
                check(seen[uid] == turn, '同一发言编号对应不同内容，已停止整理。')
                filtered['duplicate'] += 1
                continue
            seen[uid] = turn
            lines.append(dict(who=clean(turn['who'], 40), when=day + ' ' + turn['when'],
                              text=clean(turn['text'], 64000, exact=True)))
        if lines:
            check(len(lines) <= 400 and len(n.blob(lines)) <= 1024*1024,
                  '单份对话超出原话档案容量，请先分段。')
            items.append(dict(id=key, title=clean(session['title'], 90),
                              topic=clean(session['topic'], 28), date=day,
                              lines=lines, count=len(lines)))
    return dict(items=items, filtered=filtered)


def _sample():
    path = ROOT / 'samples' / 'history11.json'
    try:
        n.node(path.parent, True)
        n.node(path)
        with path.open('rb') as handle:
            raw = handle.read(65537)
    except Exception:
        raise Invalid('未找到可以核验的内置合成样本。') from None
    check(len(raw) <= 65536 and
          hashlib.sha256(raw.replace(b'\r\n', b'\n').strip()).hexdigest() == _SAMPLE_SHA256,
          '内置合成样本已更改，请核对体验包。')
    return normalize(json.loads(raw))


def _key(ar, session_id):
    # Independent of selection order, the current preview and the displayed conversation title.
    return n.hashof([FORMAT, ar.v.ns, ar.v.member, session_id])[:32]


def _state(ar, item):
    name = ar.v.prefix + _key(ar, item['id']) + '.json'
    ids = [rid for rid, row in ar.rows.items() if row['name'] == name]
    if not ids:
        return 'new', ''
    if len(ids) == 1:
        rid = ids[0]
        entry = ar.current[rid]
        if ar._status(entry) == 'paused':
            return 'paused', ''
        if (ar._status(entry) == 'live' and entry['kind'] == '原话'
                and entry.get('origin') == 'fixture'
                and all(entry[k] == item[k] for k in ('title', 'topic'))
                and ar._item(rid)['lines'] == item['lines']):
            return 'imported', rid
    return 'conflict', ''


def _commit(ar, item, scope):
    key = _key(ar, item['id'])
    status, rid = _state(ar, item)
    if status == 'new':
        req = dict(op='create', kind='原话', title=item['title'], topic=item['topic'],
                   lines=item['lines'], key=key, history_date=item['date'])
        rid = ar._write(req, allow_fixture=True)['id']
        ar._load(True)
    elif status != 'imported':
        raise Changed('原档案已停用或编号有冲突，请刷新预览。')
    # Verify the original write even on retries. Never recreate a paused document.
    receipt = ar.v.c.receipt('files', key, scope=scope)
    check(receipt['id'] == rid and _state(ar, item) == ('imported', rid),
          '没有核对到原档案与回执，请重新预览。')
    return dict(id=item['id'], archive_id=rid, receipt=key, title=item['title'],
                status='imported' if status == 'new' else 'duplicate')


def history(archive, action, args):
    """Called inside the archive worker under v.lock after _load(write)."""
    check(type(args) is dict and action in ('preview', 'import'))
    write = action == 'import'
    check(set(args) == ({'confirm', 'ids', 'digest'} if write else set()),
          '仅支持随包合成样本，不接收文件、路径或聊天内容。')
    scope = archive.scope
    sample = _sample()
    digest = n.hashof([FORMAT, archive.v.ns, archive.v.member, archive.v.entry, scope, sample])
    index = {item['id']: item for item in sample['items']}
    for item in sample['items']:
        item['status'], item['archive_id'] = _state(archive, item)
        if item['status'] in ('paused', 'conflict'):
            item['lines'] = []
    result = dict(sample, digest=digest, writable=archive.writable)
    if write:
        check(args['confirm'] is True, '请先预览并确认要导入的会话。')
        if args['digest'] != digest:
            raise Changed('预览与当前来源或身份不一致，请重新预览。')
        ids = args['ids']
        check(type(ids) is list and 0 < len(ids) <= len(index)
              and all(type(i) is str and i in index for i in ids)
              and len(set(ids)) == len(ids), '请勾选有效的合成会话。')
        if any(index[i]['status'] not in ('new', 'imported') for i in ids):
            raise Changed('有档案已停用或存在冲突，请重新预览。')
        if not archive.writable or archive.v.scope(True)[0] != scope:
            raise Unavailable('当前档案空间不可写。')
        # Each document is a durable unit. An interrupted batch may be retried as a whole.
        receipts = [_commit(archive, index[i], scope) for i in ids]
        saved = sum(r['status'] == 'imported' for r in receipts)
        result = dict(imported=saved, duplicates=len(ids)-saved, receipts=receipts)
    if archive.v.scope(write)[0] != scope:
        raise Unavailable('本次授权已改变，请重新预览。')
    return result
