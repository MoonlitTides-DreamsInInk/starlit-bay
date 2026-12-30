"""Deterministic suggestions over this member's current, readable archive only."""
from collections import defaultdict
import hashlib
import re
import unicodedata

from bridge import Changed, ID, check, n


LABEL = re.compile(r'^(约定|决定|决定事项|偏好|喜好|待办|待办事项|下一步|TODO)\s*[:：]\s*(.+)', re.I)
PREFERENCE = re.compile(r'^(?:我(?:更|比较|最|一直|不再|不)?(?:喜欢|偏好|习惯|爱用)|我讨厌).+')
PLAN = re.compile(r'^(?:下一步(?:要|是)?|下次(?:要|记得)|记得要|请记得|别忘了)[，,：: ]*(.+)')
AGREEMENT = re.compile(r'^(?:我们(?:说好|约好|约定|决定)|以后统一|就这么定了[，,:：])[，,:： ]*(.+)')
UNCERTAIN = re.compile(r'^(?:如果|是否|能否|要不要|也许|可能|假如|假设|暂不|已取消|取消[，,:： ])|[吗呢嘛吧]$')
FIELD = re.compile(r'^(.{1,40}?)(?:改为|改用|换成|采用|使用|设为|定为|选用|选择|用|是|为|[:：=])(.+)$')
SENTENCE = re.compile(r'[^。！？；!?;\r\n]+[。！？；!?;]?')
PAGE, MAX_GROUPS, MAX_SOURCES = 80, 1024, 128


def _norm(text):
    return ' '.join(unicodedata.normalize('NFC', text).split()).rstrip('。!！；;.')


def _classify(sentence):
    """Only affirmative cues. Never treat a question or the rest of a file as a decision."""
    if sentence.endswith(('?', '？')):
        return
    raw = re.sub(r'^(?:[-*•] |[0-9]+[.、)]\s*)', '', sentence).strip()
    body = _norm(raw)
    if m := LABEL.fullmatch(body):
        label, body = m.groups()
        kind = ('偏好' if label in ('偏好', '喜好') else
                '约定' if label in ('约定', '决定', '决定事项') else '待办')
        reason = '原文标为「' + label + '」'
    elif PREFERENCE.fullmatch(body):
        kind, reason = '偏好', '发言人直接表达了喜好或习惯'
    elif PLAN.fullmatch(body):
        kind, reason = '待办', '原文写明下一步要做的事'
    elif m := AGREEMENT.fullmatch(body):
        kind, body, reason = '约定', m[1], '原文写明共同决定'
    else:
        return
    body = body.strip()
    if len(body) >= 2 and not UNCERTAIN.search(body):
        return kind, body, reason


def _identity(topic, kind, text, who):
    # “我喜欢……” from two speakers must never collapse into one person's preference.
    personal = kind == '偏好' or text.startswith('我')
    return topic, kind, who if personal else '', _norm(text)


def _subject(identity):
    topic, kind, who, text = identity
    if kind == '约定' and (m := FIELD.fullmatch(text)):
        return topic, kind, who, m[1].strip()
    if kind == '偏好' and (m := re.fullmatch(r'我(?:喜欢|不喜欢|不再喜欢|讨厌)(.+)', text)):
        return topic, kind, who, m[1].strip()


def _scan(ar, source=None, topic=None):
    docs = [rid for rid, item in ar.current.items() if item['kind'] in ('原话', '资料')
            and (not topic or item['topic'] == topic)
            and ar._status(item) == 'live' and (not source or rid == source)]
    if source and not docs:
        raise Changed('原话或资料已不可用，请刷新。')
    docs.sort(key=lambda rid: (ar.current[rid]['at'], rid), reverse=True)
    previous = {row['name'] for row in ar.rows.values()}
    groups = {}
    for count, rid in enumerate(docs[:MAX_SOURCES], 1):
        doc = ar._item(rid)
        version = ar.rows[rid]['latest']['id']
        parts = doc['lines'] if doc['kind'] == '原话' else (
            dict(text=line, who='') for line in doc['text'].split('\n'))
        for index, part in enumerate(parts):
            for match in SENTENCE.finditer(part['text']):
                quote = match[0].strip()
                if len(quote) > 400 or not (found := _classify(quote)):
                    continue
                kind, body, reason = found
                identity = _identity(doc['topic'], kind, body, part['who'])
                location = dict(id=rid, version=version, index=index)
                key = hashlib.sha256(n.blob(['curate/11', ar.v.ns, location, identity])).hexdigest()[:32]
                copies = 1
                if identity in groups:
                    # Prefer an already handled source, including a paused or edited
                    # suggestion, even if another copy was added more recently.
                    if ar.v.prefix + key + '.json' not in previous:
                        groups[identity]['copies'] += 1
                        continue
                    copies += groups[identity]['copies']
                elif len(groups) >= MAX_GROUPS:
                    return groups, count, True
                title = (identity[2] + ' · ' if identity[2] else '') + body
                groups[identity] = dict(
                    key=key, kind=kind, title=title[:48] + ('…' if len(title)>48 else ''),
                    text=body, topic=doc['topic'], reason=reason, copies=copies,
                    source=dict(**location, title=doc['title'], who=part['who'], text=quote))
    return groups, min(len(docs), MAX_SOURCES), len(docs) > MAX_SOURCES


def _compare(ar, groups, others):
    """Match active, pending, completed and out-of-date records without exposing paused text."""
    exact, related, review = {}, defaultdict(list), defaultdict(list)
    names = {row['name']: rid for rid, row in ar.rows.items()}
    for rid, item in ar.current.items():
        if item['kind'] not in ('约定', '偏好', '待办'):
            continue
        status = ar._status(item)
        if status in ('hidden', 'paused'):
            continue
        ref = item.get('source')
        who = ''
        if ref and ar.current[ref['id']]['kind'] == '原话':
            who = ar._item(ref['id'])['lines'][ref['index']]['who']
        text = ar._item(rid)['text']
        if len(text) > 400:
            continue
        identity = _identity(item['topic'], item['kind'], text, who)
        entry = dict(id=rid, title=item['title'], text=text, status=status)
        if status == 'review':
            review[ref['id'], item['kind'], ref['index']].append(entry)
            continue
        exact[identity] = entry
        if subject := _subject(identity):
            related[subject].append(entry)

    for identity, row in {**others, **groups}.items():
        ref = row['source']
        rid = names.get(ar.v.prefix + row['key'] + '.json')
        if not rid and identity in others:
            rid = names.get(ar.v.prefix + others[identity]['key'] + '.json')
        if rid:
            old = ar.current[rid]
            # The same record may since have been confirmed, revised, finished or paused.
            if old.get('origin') != 'agent' or old.get('kind') != row['kind']:
                raise Changed('候选编号与已有条目不符，请先核对。')
            if ar._status(old) in ('hidden', 'paused'):
                exact[identity] = None
            else:
                exact[identity] = dict(id=rid, title=old['title'], text=ar._item(rid)['text'][:400],
                                       status=ar._status(old))
        if identity not in exact and (subject := _subject(identity)):
            related[subject].append(dict(id=ref['id'], version=ref['version'], index=ref['index'],
                                         title=ref['title'], text=row['text'], status='candidate'))

    for identity, row in groups.items():
        ref = row['source']
        warning, links = '', []
        if identity in exact:
            warning = 'duplicate'
            if exact[identity]:
                links = [exact[identity]]
        else:
            subject = _subject(identity)
            if subject:
                links = [v for v in related[subject] if _norm(v['text']) != identity[-1]][:3]
            if links:
                warning = 'conflict'
            elif prior := review.get((ref['id'], row['kind'], ref['index'])):
                warning, links = 'review', prior[:3]
        row.update(warning=warning, related=links, selectable=warning != 'duplicate')


def curate(archive, action, args):
    """Called with the per-member vault lock held after Archive._load(write)."""
    check(action in ('scan', 'stage') and type(args) is dict)
    required = {'keys'} if action == 'stage' else set()
    check(required <= args.keys() <= required | {'source'})
    if 'source' in args:
        check(type(args['source']) is str and ID(args['source']), '请选择一份可用的原话或资料。')
    if action == 'stage':
        keys = args['keys']
        check(type(keys) is list and 1 <= len(keys) <= 20
              and all(type(k) is str and ID(k) for k in keys) and len(set(keys)) == len(keys),
              '请一次选择 1 至 20 条不同的候选。')
    groups, scanned, more = _scan(archive, args.get('source'))
    others = {}
    if args.get('source') and groups:
        # A single-file suggestion can conflict with or repeat another document.
        topic = archive.current[args['source']]['topic']
        others, _, incomplete = _scan(archive, topic=topic)
        more |= incomplete
    _compare(archive, groups, others)
    if action == 'scan':
        rows = sorted(groups.values(), key=lambda item: not item['selectable'])
        items, size = [], 0
        for row in rows[:PAGE]:
            size += len(n.blob(row)) + 1
            if size > 380 * 1024:
                break
            items.append(row)
        return dict(items=items, scanned=scanned, more=more or len(rows)>len(items),
                    writable=archive.writable)

    # Reconstruct the whole batch from current sources before the first write.
    by_key = {row['key']: row for row in groups.values()}
    if any(k not in by_key for k in keys):
        raise Changed('候选或出处已变化，请重新整理。')
    result, written = [], {}
    for key in keys:
        row = by_key[key]
        if not row['selectable']:
            rid = row['related'][0]['id'] if row['related'] else ''
            result.append(dict(id=rid, duplicate=True))
            continue
        location = {field:row['source'][field] for field in ('id', 'version', 'index')}
        req = dict(op='create', key=key, kind=row['kind'], text=row['text'],
                   title=row['title'], topic=row['topic'], source=location)
        record = archive._write(req, agent=True)
        if not record.get('duplicate'):
            written[record['id']] = location
        result.append(dict(id=record['id'], duplicate=bool(record.get('duplicate'))))
    if written:
        # Vault.commit checked the original receipt. Re-read the durable, pending
        # records under the same private grant before acknowledging the batch.
        archive._load(True)
        for rid, location in written.items():
            item = archive.current.get(rid)
            check(item and archive._status(item) == 'pending' and item['source'] == location,
                  '没有核对到待确认记录，请重新整理核对。')
    created = len(written)
    return dict(items=result, created=created, duplicates=len(keys)-created)
