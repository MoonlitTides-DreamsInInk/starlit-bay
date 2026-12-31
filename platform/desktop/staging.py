"""Single-host temporary storage for trusted local ports, separate from archive delivery."""
from pathlib import Path, PureWindowsPath
import base64
import binascii
import hashlib
import os
import re
import threading
import time

from .foundation import LABELS, _location, n, dpapi
from .recovery13 import before_commit
from .outbox import DeliveryError, require

DAY = 86400
DAYS = {'draft': 30, 'context': 7, 'file': 7, 'message': 30}
RECEIPT_TTL = 30 * DAY
MAX_FILE = 4 * 1024 * 1024
MAX_BYTES = 64 * 1024 * 1024       # Sealed data, including base64 and short receipts.
MAX_ACTIVE = 256
MAX_REVISIONS = 1024              # Keep request digests through explicit removal or expiry.
MAX_RECORDS = 1024                 # Acknowledging a delivery reuses its existing slot.
_KEY = re.compile('[0-9a-f]{64}')
_TEMP = re.compile(r'\.stage-[0-9a-f]{32}')


def _identity(alias, source, *, manager=False):
    require(type(alias) is str and (alias in LABELS or re.fullmatch('hx[0-9]{6}',alias)), 403, '请确认暂存成员。')
    require((manager and source is None) or
            (type(source) is str and re.fullmatch('[a-zA-Z][a-zA-Z0-9_.-]{0,63}', source)),
            403, '请核对暂存来源。')


def _text(value, limit):
    require(type(value) is str and value.strip() and len(value) <= limit and
            not re.search(r'[\0\ud800-\udfff]', value), 400, '请核对暂存文字和长度。')


def _payload(owner, data):
    require(type(data) is dict)
    kind = data.get('kind')
    require(type(kind) is str and kind in DAYS)
    fields = {'request_id', 'kind', 'title', 'important'}
    fields.update({'filename', 'content'} if kind == 'file' else {'text'})
    if kind == 'message':
        fields.add('recipient')
        recipient = data.get('recipient')
        require(type(recipient) is str and (recipient in LABELS or re.fullmatch('hx[0-9]{6}',recipient)) and recipient != owner,
                400, '请指定另一位合成成员。')
    require(not data.keys() - fields, 400, '含有未定义的暂存字段。')
    request = data.get('request_id')
    require(type(request) is str and re.fullmatch('[a-zA-Z0-9_-]{8,96}', request))
    _text(data.get('title'), 90)
    item = {'important': False, **data}
    require(type(item['important']) is bool)
    if kind != 'file':
        _text(item.get('text'), 4000)
        return item, len(item['text'].encode('utf8'))
    filename = item.get('filename')
    _text(filename, 150)
    require(not re.search(r'[<>:"/\\|?*\x00-\x1f]', filename)
            and not filename.endswith((' ', '.')) and not PureWindowsPath(filename).is_reserved(),
            400, '临时文件只接受文件名。')
    content = item.get('content')
    require(type(content) is str and content, 400, '请选择非空文件。')
    require(len(content) <= (MAX_FILE + 2) // 3 * 4, 413, '单个文件最多 4 MiB。')
    try:
        raw = base64.b64decode(content, validate=True)
    except (ValueError, binascii.Error):
        raise DeliveryError(400, '文件编码无效。') from None
    require(len(raw) <= MAX_FILE, 413, '单个文件最多 4 MiB。')
    require(base64.b64encode(raw).decode('ascii') == content, 400, '文件编码无效。')
    return item, len(raw)


def _key(owner, source, request):
    return n.hashof(['staging-v1', owner, source, request])


class Staging:
    """The caller supplies authenticated aliases and source, never a path from the UI."""
    def __init__(self, folder, site, *, clock=time.time):
        folder = _location(Path(folder))
        if not os.path.lexists(folder):
            n.private_folder(folder)
        n.node(folder, True)
        self.root = n.private_folder(folder / '暂存区')
        self._root_id = n.node(self.root, True)
        self._tag = n.blob(['ldc-staging-v1', str(folder), site])
        self.clock = clock
        self.lock = threading.RLock()
        self.damaged = set()
        self._rows = {}            # Metadata only. No file contents or message bodies in the index.
        self._sizes = {}
        self._seals = {}
        for path in self.root.iterdir():
            if _TEMP.fullmatch(path.name):
                # A crash before renaming did not commit this request.
                try:
                    n.node(path)
                    path.unlink()
                except Exception:
                    self.damaged.add(path.name)
                continue
            key = path.stem
            if path.suffix != '.wrapped' or not _KEY.fullmatch(key):
                continue
            try:
                self._sizes[key] = path.lstat().st_size
                _, details = self._load(key)
                self._rows[key] = details
            except Exception:
                self.damaged.add(key)
        self.sweep()

    def _now(self):
        return int(self.clock())

    def _path(self, key):
        require(_KEY.fullmatch(key) and n.node(self.root, True) == self._root_id, 503,
                '暂存目录已变化，请保留原目录。')
        return self.root / (key + '.wrapped')

    @staticmethod
    def _metadata(key, record):
        owner, source = record['owner'], record['source']
        _identity(owner, source)
        require(type(record['expires']) is int)
        if 'receipt' in record:
            require(record['receipt'] in ('received', 'removed') and _KEY.fullmatch(record['digest']))
            return record.copy()
        data, size = _payload(owner, record['data'])
        require(_key(owner, source, data['request_id']) == key and type(record['created']) is int)
        details = dict(owner=owner, source=source, created=record['created'], expires=record['expires'],
                       size=size, important=data['important'], kind=data['kind'], title=data['title'],
                       digest=n.hashof(data))
        if data['kind'] in ('draft', 'context'):
            require(re.fullmatch('[a-f0-9]{32}', record['rev']))
            details['rev'] = record['rev']
            details['digest'] = record.get('original', details['digest'])
            details['edits'] = record.get('edits', {})
        if 'history120' in record or 'updated' in record:
            history = record['history120']
            require(data['kind'] == 'context' and type(record['updated']) is int
                    and record['created'] <= record['updated'] < record['expires']
                    and type(history) is list and 0 < len(history) <= len(details['edits']) <= MAX_REVISIONS)
            revisions, operations = {record['rev']}, set()
            for old in history:
                require(set(old) == {'rev', 'title', 'text', 'at', 'edit'} and
                        re.fullmatch('[a-f0-9]{32}', old['rev']) and old['rev'] not in revisions
                        and type(old['at']) is int and 0 <= old['at'] <= record['updated']
                        and old['edit'] in details['edits'] and old['edit'] not in operations)
                _text(old['title'], 90)
                _text(old['text'], 4000)
                revisions.add(old['rev'])
                operations.add(old['edit'])
        if 'recipient' in data:
            details['recipient'] = data['recipient']
        return details

    def _load(self, key):
        try:
            path = self._path(key)
            require(path.lstat().st_size <= MAX_BYTES)
            sealed = n.read(path)
            seal = hashlib.sha256(sealed).digest()
            require(self._seals.get(key, seal) == seal, 409)
            value = n.decode(dpapi(sealed, self._tag + key.encode(), True))
            details = self._metadata(key, value)
            self._seals[key] = seal
            return value, details
        except Exception:
            self.damaged.add(key)
            raise DeliveryError(409, '该项无法核验，请保留原件。') from None

    def _commit(self, key, record):
        """Write and verify a sealed sibling before the only publication step."""
        path = self._path(key)
        info = self._metadata(key, record)
        raw = dpapi(n.blob(record), self._tag + key.encode())
        if 'receipt' not in record:
            require(sum(self._sizes.values()) - self._sizes.get(key, 0) + len(raw) <= MAX_BYTES,
                    409, '暂存空间已满，请先清理已不需要的内容。')
        temp = self.root / ('.stage-' + n.code())
        try:
            n.put(temp, raw)
            before_commit(self.root.parent)
            if key in self._rows:
                n.node(path)
                os.replace(temp, path)
            else:
                # Windows rename refuses existing destinations.
                os.rename(temp, path)
        finally:
            if os.path.lexists(temp):
                n.node(temp)
                temp.unlink()
        self._rows[key] = info
        self._sizes[key] = len(raw)
        self._seals[key] = hashlib.sha256(raw).digest()

    def _find(self, alias, key, source):
        _identity(alias, source, manager=True)
        require(type(key) is str and _KEY.fullmatch(key), 404)
        row = self._rows.get(key)
        require(row and self._visible(row, alias, source), 404, '未找到当前身份可用的暂存项。')
        require(key not in self.damaged, 409, '该项无法核验，请保留原件。')
        return row

    @staticmethod
    def _visible(row, alias, source):
        return (source is None or row['source'] == source) and alias in (row['owner'], row.get('recipient'))

    def _view(self, key):
        meta = self._rows[key].copy()
        if 'receipt' in meta:
            return dict(id=key, state=meta['receipt'])
        del meta['digest']
        edited = bool(meta.pop('edits', None))
        state = 'pending' if meta['kind'] == 'message' else 'stored'
        if meta['expires'] <= self._now():
            state = 'expired'
        # The opt-in applies to the original revision only. A normal edit is private staging.
        if meta['kind'] == 'context':
            meta['resumable'] = meta['source'] == 'continuity' and not edited and state == 'stored'
        return dict(meta, id=key, state=state)

    def seen(self, owner, source, request_id):
        _identity(owner, source)
        require(type(request_id) is str and re.fullmatch('[a-zA-Z0-9_-]{8,96}', request_id))
        key = _key(owner, source, request_id)
        with self.lock:
            return key in self.damaged or key in self._rows or any(
                key in record.get('edits', ()) for record in self._rows.values())

    def put(self, owner, source, args):
        _identity(owner, source)
        data, _ = _payload(owner, args)
        key = _key(owner, source, data['request_id'])
        with self.lock:
            require(key not in self.damaged, 409, '原请求无法核验，请勿重新提交。')
            previous = self._rows.get(key)
            if previous is not None:
                self._load(key)
                require(previous['digest'] == n.hashof(data), 409, '原请求号对应的内容不同。')
                require(previous.get('receipt') != 'removed', 409, '原请求已移除，请使用新操作号。')
                return self._view(key)
            require(not self.seen(owner, source, data['request_id']), 409, '此请求号已用于其他操作。')
            require(len(self._sizes) < MAX_RECORDS and
                    sum('receipt' not in x for x in self._rows.values()) < MAX_ACTIVE,
                    409, '暂存条数已达上限，请稍后再试。')
            now = self._now()
            value = dict(owner=owner, source=source, created=now, expires=now + DAYS[data['kind']] * DAY,
                         data=data)
            if data['kind'] in ('draft', 'context'):
                value['rev'] = n.code()
            self._commit(key, value)
            return self._view(key)

    def list(self, alias, source=None):
        _identity(alias, source, manager=True)
        with self.lock:
            items = [self._view(k) for k, row in self._rows.items()
                     if k not in self.damaged and 'receipt' not in row and self._visible(row, alias, source)]
            return sorted(items, key=lambda x: (-x['created'], x['id']))

    def read(self, alias, id, source=None):
        with self.lock:
            row = self._find(alias, id, source)
            require('receipt' not in row, 404, '本次暂存内容已清理。')
            value, _ = self._load(id)
            return {**self._view(id), **value['data']}

    def context(self, alias, id, version='', *, request_id=''):
        """Host-only memory lookup. Other staging interfaces expose just the current copy."""
        with self.lock:
            row = self._find(alias, id, None)
            require(row.get('kind') == 'context' and row['owner'] == alias and row['expires'] > self._now(),
                    404, '即时暂存已移除或到期。')
            value, _ = self._load(id)
            edits = value.get('edits', {})
            old = value.get('history120', [])
            if request_id:
                edit = _key(alias, row['source'], request_id)
                for i, rev in enumerate(old):
                    if rev['edit'] == edit:
                        return old[i+1]['rev'] if i+1 < len(old) else row['rev']
                return None
            current = dict(rev=row['rev'], at=value.get('updated', 0 if edits else row['created']),
                           title=value['data']['title'], text=value['data']['text'])
            versions = [current, *reversed(old)]
            selected = next((r for r in versions if r['rev'] == (version or row['rev'])), None)
            require(selected, 404, '该版本未保留。')
            return dict(title=selected['title'], text=selected['text'], version=selected['rev'],
                        current=row['rev'], at=selected['at']*1000, created=row['created']*1000,
                        expires=row['expires']*1000, historyComplete=len(old) == len(edits),
                        history=[dict(version=r['rev'], at=r['at']*1000,
                                      changes=[label for field,label in (('title','标题'),('text','正文'))
                                               if i+1 < len(versions) and r[field] != versions[i+1][field]])
                                 for i,r in enumerate(versions)])

    def revise(self, alias, id, rev, args, source=None):
        """Replace one draft atomically. The original put retains its first digest and identifier."""
        with self.lock:
            row = self._find(alias, id, source)
            require(alias == row['owner'] and row.get('kind') in ('draft', 'context'),
                    403, '只能修订本人保存的草稿和工作上下文。')
            require(type(args) is dict and set(args) == {'request_id', 'title', 'text', 'important'})
            data, _ = _payload(alias, dict(args, kind=row['kind']))
            operation = _key(alias, row['source'], data['request_id'])
            digest = n.hashof(data)
            value, _ = self._load(id)
            edits = value.setdefault('edits', {})
            if operation in edits:
                require(edits[operation] == digest, 409, '同一修订号对应的内容不同。')
                return self._view(id)
            require(not self.seen(alias, row['source'], data['request_id']), 409, '修订号已用于其他操作。')
            require(type(rev) is str and row['rev'] == rev, 409, '内容已被更新，请先重新查看。')
            require(len(edits) < MAX_REVISIONS, 409, '此项的修订次数已达上限，请另存一份。')
            if row['kind'] == 'context':
                # Earlier releases retained only edit digests. Never invent
                # missing content or dates. All history expires with this item.
                previous = value.get('updated', 0 if edits else row['created'])
                value.setdefault('history120', []).append(dict(rev=row['rev'], edit=operation, at=previous,
                    title=value['data']['title'], text=value['data']['text']))
                value['updated'] = max(self._now(), row['created'], previous)
            edits[operation] = digest
            data['request_id'] = value['data']['request_id']
            value.update(data=data, original=row['digest'], rev=n.code(),
                         expires=max(row['expires'], self._now() + DAYS[row['kind']] * DAY))
            self._commit(id, value)
            return self._view(id)

    def _finish(self, key, action):
        row = self._rows[key]
        require(row.get('receipt', action) == action, 409, '暂存项已处理。')
        self._load(key)
        if 'receipt' not in row:
            final = dict(receipt=action, expires=self._now() + RECEIPT_TTL,
                         digest=row['digest'], owner=row['owner'], source=row['source'])
            if row.get('edits'):
                final['edits'] = list(row['edits'])
            if action == 'received':
                final['recipient'] = row['recipient']
            self._commit(key, final)
        return self._view(key)

    def ack(self, alias, id, source=None):
        with self.lock:
            row = self._find(alias, id, source)
            require(alias == row.get('recipient'), 403, '只有收件人可以确认查收。')
            return self._finish(id, 'received')

    def remove(self, alias, id, source=None):
        with self.lock:
            row = self._find(alias, id, source)
            require(alias == row['owner'], 403, '只有所有者可以移除。')
            return self._finish(id, 'removed')

    def extend(self, alias, id, source=None):
        with self.lock:
            row = self._find(alias, id, source)
            require(alias == row['owner'] and 'receipt' not in row, 403, '仅所有者可延长现有内容。')
            value, _ = self._load(id)
            value['expires'] = max(self._now(), row['expires']) + DAYS[row['kind']] * DAY
            self._commit(id, value)
            return self._view(id)

    def sweep(self, alias=None):
        """Remove expired temporary payloads, never an unacknowledged message or important item."""
        if alias is not None:
            _identity(alias, None, manager=True)
        changed = 0
        with self.lock:
            now = self._now()
            for key, row in list(self._rows.items()):
                if alias is not None and row['owner'] != alias:
                    continue
                if key in self.damaged or now < row['expires']:
                    continue
                try:
                    if 'receipt' in row:
                        self._load(key)
                        path = self._path(key)
                        n.node(path)
                        before_commit(self.root.parent)
                        path.unlink()
                        del self._rows[key], self._sizes[key], self._seals[key]
                    elif row['kind'] != 'message' and not row['important']:
                        self._finish(key, 'removed')
                    else:
                        continue
                    if alias is None or 'receipt' not in row:
                        changed += 1
                except DeliveryError:
                    if key not in self.damaged:
                        raise
        return changed
