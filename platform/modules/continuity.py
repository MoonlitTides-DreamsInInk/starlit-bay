"""Archive add-on for the workbench. All archive contents go through the live worker.
Personal marks are version pins. Only an independently composed brief can leave the private view.
"""
import base64
import hashlib
import re
import time
from desktop.outbox import DeliveryError, require
from .memory_store import MemoryStore

WEEK = 7 * 86400 * 1000
ORIGINAL = ('原话', '资料')
JOT = 'continuity'
LAYERS = ('recent', 'long', 'core')


def default_layer(row):
    return 'original' if row['kind'] in ORIGINAL else 'recent'


def effective(row, mark):
    # A reference under review may still have exactly the old record version.
    layer = default_layer(row)
    if mark and mark['version'] == row['version'] and (row['status'] == 'live' or mark['layer'] == layer):
        return mark
    return dict(id=row['id'], version=row['version'], rev=mark['rev'] if mark else 0,
                layer=layer, favorite=False, tags=[])


def excerpt(item, size=480):
    text = item['text']
    return dict(id=item['id'], title=item['title'], text=text[:size],
                truncated=len(text)>size or item.get('next_offset') is not None)


class Continuity:
    def __init__(self, bus):
        self.bus = bus
        self.store = MemoryStore(bus.supervisor.folder, bus.base.members['star'].site)
        self.authors = {}
        self.attachments = None

    def _inventory(self, alias):
        rows = self.bus.supervisor.invoke(alias, 'desk', {'op':'list'})['items']
        return {row['id']: row for row in rows if row['status'] != 'paused'}

    def _instant(self, alias):
        store = self.bus.transit.store
        if not store:
            return []
        # Metadata for the signed-in owner, never temporary files, messages, or drafts.
        return [dict(id=t['id'], title=t['title'], at=t['created']*1000,
                     expires=t['expires']*1000, resumable=t.get('resumable', False))
                for t in store.list(alias)
                if t['kind'] == 'context' and t['state'] == 'stored' and t['owner'] == alias]

    def _visible_authors(self, authors):
        current = set()
        for owner in authors:
            try:
                self.bus.check(owner)
                current.add(owner)
            except DeliveryError:
                pass
        return current

    def _observe(self, alias, authors):
        allowed = self._visible_authors(authors)
        old = self.authors.get(alias)
        if old and old[1] != allowed:
            self.bus.changes[alias] += 1
        self.authors[alias] = (authors, allowed)
        return allowed

    def changed(self, alias):
        # Use the same transition on a heartbeat and a list, so a second window
        # cannot silently consume the first one's revocation notification.
        with self.bus.serial:
            pair = self.authors.get(alias)
            if pair and pair[0]:
                self._observe(alias, pair[0])

    def _list(self, alias, writable):
        rows = self._inventory(alias)
        stored = self.store.marks(alias)
        marks = {rid:effective(item, stored.get(rid)) for rid,item in rows.items()}
        briefs = self.store.shared(alias)
        authors = {item['owner'] for item in briefs} - {alias}
        allowed = self._observe(alias, authors)
        shared = [item for item in briefs if item['owner'] == alias or item['owner'] in allowed]
        return dict(marks=marks, shared=shared, instant=self._instant(alias), writable=writable)

    def _mark(self, alias, args):
        rid = args.get('id')
        require(type(rid) is str)
        row = self._inventory(alias).get(rid)
        require(row, 404, '此档案不可用，请刷新。')
        require(row['version'] == args.get('version'), 409, '原文已经变化，请核对新版。')
        if row['kind'] in ORIGINAL or row['status'] != 'live':
            require(args.get('layer') == default_layer(row), 409, '仅可提升已生效的个人记忆。')
        else:
            require(args.get('layer') in LAYERS)
        return self.store.mark(alias, args)

    def _jot(self, alias, args):
        require(set(args) == {'key','title','text'} and type(args['key']) is str
                and re.fullmatch('[0-9a-f]{32}', args['key']))
        for name, length in [('title',90), ('text',4000)]:
            value = args[name]
            require(type(value) is str and value.strip() and len(value) <= length, 400, '请核对暂记字数。')
        payload = dict(kind='context', request_id=args['key'], title=args['title'].strip(), text=args['text'])
        return self.bus.transit.handle(alias, dict(op='transit',action='put',args=payload), JOT)

    def _files(self):
        if self.attachments is None:
            from .attachments import AttachmentStore
            self.attachments = AttachmentStore(self.bus.supervisor.folder, self.bus.base.members['star'].site)
        return self.attachments

    def attach(self, alias, args):
        """Keep the selected staged copy. The worker remains the sole writer of the document."""
        require(set(args) == {'id'} and type(args['id']) is str
                and re.fullmatch('[0-9a-f]{64}', args['id']))
        stage_id = args['id']
        item = self.bus.transit.handle(alias, dict(op='transit', action='read', id=stage_id))
        require(item['state'] == 'stored' and item['kind'] == 'file' and item['owner'] == alias,
                409, '只可留存本人的未到期文件。')
        files = self._files()
        meta = files.put(alias, item)
        existing = files.linked(alias, stage_id)
        if existing:
            require(existing in self._inventory(alias), 409, '原资料已停用，请先恢复。')
            return dict(id=existing, duplicate=True)
        # Stable worker key also covers a crash between the document commit and the link.
        key = hashlib.sha256(('attachment-06/' + stage_id).encode('ascii')).hexdigest()[:32]
        lines = ['随附文件  ' + meta['name'], '文件大小  ' + str(meta['size']) + ' 字节']
        if meta['name'].lower().endswith(('.txt','.md','.csv','.json')):
            raw = base64.b64decode(item['content'], validate=True)
            try:
                body = raw.decode('utf-8-sig')
                if body.strip() and '\x00' not in body:
                    lines += ['',body[:64000]]
                    if len(body)>64000:
                        lines.append('这里只索引开头 64000 字，附件保留完整内容。')
            except UnicodeError:
                pass
        result = self.bus.supervisor.invoke(alias, 'desk', dict(op='create', kind='资料', key=key,
                   title=item['title'], topic='文件留存', filename='附件说明.txt', text='\n'.join(lines)))
        files.bind(alias, stage_id, result['id'])
        return result

    def describe(self, alias, doc):
        if doc.get('kind') == '资料':
            try:
                meta = self._files().metadata(alias, doc['id'])
                if meta:
                    doc['attachment'] = meta
            except Exception:
                # An unavailable attachment must not take down ordinary document reads.
                doc['attachment_unavailable'] = True
        return doc

    def attachment(self, alias, args):
        require(set(args) == {'id'} and type(args['id']) is str)
        row = self._inventory(alias).get(args['id'])
        require(row and row['kind'] == '资料' and row['status']=='live', 404, '当前资料不可用。')
        return self._files().read(alias, row['id'])

    def handle(self, alias, body):
        action = body.get('action')
        require(action in ('list', 'mark', 'jot', 'share', 'revoke', 'history', 'attach', 'attachment'))
        args = {k:v for k,v in body.items() if k not in ('op', 'action')}
        write = action not in ('list', 'history', 'attachment')
        binding, writable = self.bus.check(alias, write)
        notify = {alias}
        if action == 'list':
            require(not args)
            result = self._list(alias, writable)
        elif action == 'history':
            result = dict(items=self.store.history(alias, args))
        elif action == 'mark':
            result = self._mark(alias, args)
        elif action == 'attach':
            result = self.attach(alias, args)
        elif action == 'attachment':
            result = self.attachment(alias, args)
        elif action == 'jot':
            result = self._jot(alias, args)
        else:
            # Notify removed readers as well. They must drop the previously visible detail.
            if 'id' in args:
                previous = self.store.history(alias, {'id':args['id']})[-1]
                notify.update(previous.get('recipients', ()))
            if action == 'share':
                users = args.get('recipients')
                require(type(users) is list and 0 < len(users) < len(self.bus.base.labels))
                for target in users:
                    require(type(target) is str and target in self.bus.base.labels and target != alias)
                    try:
                        self.bus.check(target)
                    except DeliveryError as error:
                        if error.status in (401,403,404):
                            raise DeliveryError(409, '有收件人暂不可用，请重新选择。') from None
                        raise
                result = self.store.share(alias, args)
                notify.update(users)
            else:
                result = self.store.revoke(alias, args)
        if write:
            for target in notify:
                self.bus.changes[target] += 1
        require(self.bus.check(alias, write)[0] == binding, 403, '成员授权已改变。')
        return result

    def _evidence(self, alias, entry, cache):
        ref = entry.get('source')
        if not ref:
            return
        locator = {key:ref[key] for key in ('id','version','index')}
        identity = tuple(locator.values())
        if identity not in cache:
            record = self.bus.supervisor.invoke(alias, 'agent',
                dict(name='archive_context', arguments=dict(**locator, radius=0)))
            require(record['status'] == 'live' and not record['historical']
                    and record['version'] == ref['version'], 409, '出处已变化，请重新查阅。')
            line = record['lines'][0]
            cache[identity] = dict(**locator, kind=record['kind'], title=record['title'],
                who=line.get('who',''), when=line.get('when',''), text=line['text'][:320],
                truncated=line['truncated'] or len(line['text']) > 320)
        entry['evidence'] = cache[identity]

    def recall(self, alias, result):
        # Resolve only authorised hits. Standalone originals retain their exact match position.
        marks = self.store.marks(alias)
        refs = {}
        for hit in result['items']:
            hit['layer'] = effective(hit, marks.get(hit['id']))['layer']
            if hit['kind'] in ORIGINAL:
                if not hit.get('matches'):continue
                hit['source'] = {k:hit[k] for k in ('id','version','index')}
            else:
                detail = self.bus.supervisor.invoke(alias,'agent',dict(name='archive_read',
                         arguments=dict(id=hit['id'], version=hit['version'])))
                require(detail['status'] == 'live' and not detail['historical'],409,'命中内容已改变。')
                hit['source'] = detail.get('source')
            self._evidence(alias, hit, refs)
        return result

    def brief(self, alias, topic):
        pins={m['version']:m['layer'] for m in self.store.marks(alias).values()
              if m['layer'] in ('long','core')}
        view=self.bus.supervisor.invoke(alias,'desk',dict(op='brief11',pins=pins,topic=topic))
        if not topic:
            count=0
            for meta in self._instant(alias):
                if not meta['resumable']:continue
                data=self.bus.transit.store.read(alias,meta['id'],JOT)
                if data.get('resumable') and data['rev']:
                    view['items'].append(dict(**excerpt(data,320),group='instant',expires=meta['expires']))
                    count+=1
                if count==3:break
        return dict(alias=alias,topic=topic,items=view['items'])

    def resume(self, alias, topic, result):
        """Explicitly bounded private handoff. The agent has no shared-write or promotion operation."""
        out = {name:[] for name in (*LAYERS, 'instant')}
        out['instant_count'] = 0
        if not topic:
            for meta in self._instant(alias):
                if not meta['resumable']:
                    continue
                out['instant_count'] += 1
                if len(out['instant']) < 3:
                    data = self.bus.transit.store.read(alias, meta['id'], JOT)
                    if data.get('resumable') and data['rev']:
                        out['instant'].append(dict(**excerpt(data), expires=meta['expires']))
        marks = self.store.marks(alias)
        cutoff = time.time_ns()//1_000_000 - WEEK
        for rid, row in self._inventory(alias).items():
            if row['status'] != 'live' or row['kind'] in ORIGINAL or (topic and row['topic'] != topic):
                continue
            # Work handoffs have separate, live source validation in work_memory.recent.
            if not topic and row.get('origin') == 'agent' and row['topic'] in ('助手工作笔记', '助手工作待办'):
                continue
            layer = effective(row, marks.get(rid))['layer']
            if len(out[layer]) >= 3 or (layer == 'recent' and row['at'] < cutoff):
                continue
            # Resolve the exact authorised version. No excerpts from obsolete or unconfirmed records.
            item = self.bus.supervisor.invoke(alias, 'agent',
                       dict(name='archive_read', arguments=dict(id=rid, version=row['version'])))
            if item['status'] != 'live' or item.get('historical') or item['version'] != row['version']:
                continue
            out[layer].append(dict(**excerpt(item), version=row['version'], kind=row['kind'],
                                   topic=row['topic'], at=row['at'], source=item.get('source')))
        refs = {}
        for key in ('next_steps', 'decisions', *LAYERS):
            for item in result.get(key, out.get(key))[:1]:
                self._evidence(alias, item, refs)
        result.update(out)
        return result
