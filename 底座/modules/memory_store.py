"""Synthetic desktop memory. Only the host supplies the authenticated alias.

Private records contain marks on archive versions. Shared entries are separately
authored summaries. One sealed file is the commit unit for an entry, its recent
versions and its request digests.
"""
from pathlib import Path
import hashlib
import os
import re
import threading
import time

from desktop.foundation import LABELS, _location, dpapi, n
from desktop.recovery13 import before_commit
from desktop.outbox import DeliveryError, require


KEEP = 32
MAX_SEALED = 4 * 1024 * 1024
_ID = re.compile('[0-9a-f]{32}')
_KEY = re.compile('[0-9a-f]{64}')
_TEMP = re.compile(r'\.memory-[0-9a-f]{32}')
_MARK = {'version', 'layer', 'favorite', 'tags'}
_SUMMARY = {'scope', 'project', 'recipients', 'title', 'text'}


def _member(alias):
    require(type(alias) is str and (alias in LABELS or re.fullmatch('hx[0-9]{6}',alias)), 403, '请核对当前成员。')


def _id(value):
    require(type(value) is str and _ID.fullmatch(value), 400, '请核对记录号或版本号。')
    return value


def _revision(rev, first=1):
    require(type(rev) is int and rev >= first, 400, '请核对修订序号。')
    return rev


def _text(value, limit, *, multiline=False):
    require(type(value) is str and value.strip() and len(value) <= limit and
            not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]', value) and
            (multiline or not re.search(r'[\t\r\n]', value)), 400, '请核对文字内容和长度。')
    return value if multiline else value.strip()


def _mark_fields(args):
    require(args['layer'] in ('recent', 'long', 'core', 'original') and type(args['favorite']) is bool)
    require(type(args['tags']) is list and len(args['tags']) <= 8, 400, '最多添加 8 个标签。')
    tags = [_text(tag, 20) for tag in args['tags']]
    require(len(set(tags)) == len(tags), 400, '标签不能重复。')
    return dict(version=_id(args['version']), layer=args['layer'], favorite=args['favorite'], tags=tags)


def _summary_fields(alias, args):
    scope = args['scope']
    require(scope in ('shared', 'project'))
    if scope == 'shared':
        require(args['project'] == '', 400, '共同记忆不填写项目名。')
        project = ''
    else:
        project = _text(args['project'], 40)
    people = args['recipients']
    require(type(people) is list and 0 < len(people) < 256 and
            all(type(p) is str and (p in LABELS or re.fullmatch('hx[0-9]{6}',p)) and p != alias for p in people) and
            len(set(people)) == len(people), 400, '请逐一指定其他可见成员。')
    return dict(scope=scope, project=project, recipients=people.copy(),
                title=_text(args['title'], 90), text=_text(args['text'], 4000, multiline=True))


def _mark_key(alias, rid):
    return n.hashof(['mark', alias, rid])


def _entry_key(rid):
    return n.hashof(['entry', rid])


class MemoryStore:
    """Single desktop host. Current archive visibility and version are checked by the host."""

    def __init__(self, folder, site):
        folder = _location(Path(folder))
        if not os.path.lexists(folder):
            n.private_folder(folder)
        self._folder_id = n.node(folder, True)
        self.root = n.private_folder(folder / '记忆区')
        self._root_id = n.node(self.root, True)
        self._tag = n.blob(['ldc-memory-v1', str(folder), site])
        self.lock = threading.RLock()
        self.damaged = set()
        self._seals = {}
        self._audience = {}  # kind, owner, current readers. No titles or bodies.
        self._issued = {}    # (author, operation) -> original sealed file
        for path in self.root.iterdir():
            if _TEMP.fullmatch(path.name):
                try:
                    n.node(path)
                    path.unlink()
                except Exception:
                    self.damaged.add(path.name)
            elif path.suffix == '.wrapped' and _KEY.fullmatch(path.stem):
                try:
                    record, seal = self._load(path.stem)
                    self._index(path.stem, record, seal)
                except DeliveryError:
                    self.damaged.add(path.stem)

    def _check_root(self):
        try:
            require(n.node(self.root.parent, True) == self._folder_id and
                    n.node(self.root, True) == self._root_id)
        except Exception:
            raise DeliveryError(503, '记忆目录已变化，请保留原目录。') from None

    def _path(self, key):
        self._check_root()
        require(_KEY.fullmatch(key))
        return self.root / (key + '.wrapped')

    @staticmethod
    def _validate(key, record):
        owner, rid = record['owner'], _id(record['id'])
        _member(owner)
        versions = record['versions']
        require(type(versions) is list and versions)
        fields = {'owner', 'id', 'kind', 'versions'}
        private = record['kind'] == 'mark'
        if private:
            require(set(record) == fields and key == _mark_key(owner, rid))
        else:
            require(record['kind'] == 'entry' and set(record) == fields | {'requests'} and
                    key == _entry_key(rid))
            ops = record['requests']
            require(type(ops) is dict and ops and all(_ID.fullmatch(k) and _KEY.fullmatch(v)
                                                      for k, v in ops.items()))
            require(len(ops) + int(versions[-1].get('revoked') is True) == versions[-1]['rev'])
        last = _revision(versions[-1]['rev'])
        if private:
            # Legacy mark histories held only the most recent 32 entries. Preserve
            # their actual revision numbers; never trim another mark on append.
            require(len(versions) == last or
                    KEEP <= len(versions) < last and all('at' not in v for v in versions[:KEEP]))
        else:
            require(len(versions) == min(KEEP, last))
        for rev, value in enumerate(versions, last - len(versions) + 1):
            require(_revision(value['rev']) == rev)
            if private:
                require(set(value) in (_MARK | {'rev'}, _MARK | {'rev', 'at'}))
                if 'at' in value:
                    require(type(value['at']) is int and 0 < value['at'] < 2**53)
                _mark_fields(value)
            else:
                require(type(value['at']) is int)
                if value.get('revoked') is True:
                    require(set(value) == {'rev', 'at', 'revoked'} and rev == last)
                else:
                    require(set(value) == _SUMMARY | {'rev', 'at'})
                    _summary_fields(owner, value)

    def _index(self, key, record, seal):
        owner = record['owner']
        readers = tuple(record['versions'][-1].get('recipients', ()))
        self._audience[key] = record['kind'], owner, readers
        self._seals[key] = seal
        for op in record.get('requests', ()):
            self._issued[owner, op] = key

    def _sealed(self, key):
        path = self._path(key)
        require(key not in self.damaged, 409, '该项无法核验，请保留原件。')
        try:
            require(path.lstat().st_size <= MAX_SEALED)
            data = n.read(path)
            seal = hashlib.sha256(data).digest()
            require(seal == self._seals.get(key, seal))
            return data, seal
        except Exception:
            self.damaged.add(key)
            raise DeliveryError(409, '该项已变化或无法核验，请保留原件。') from None

    def _load(self, key):
        data, seal = self._sealed(key)
        try:
            value = n.decode(dpapi(data, self._tag + key.encode(), True))
            self._validate(key, value)
            return value, seal
        except Exception:
            self.damaged.add(key)
            raise DeliveryError(409, '无法核验记忆记录，请保留原件。') from None

    def _append(self, key, record, value):
        # Never mutate a cached version. Only publish the audience after the rename succeeds.
        record['versions'] = record['versions'] + [value]
        if record['kind'] != 'mark':
            record['versions'] = record['versions'][-KEEP:]
        self._validate(key, record)
        path = self._path(key)
        require(key not in self.damaged, 409, '原记录待核对，不能覆盖。')
        data = dpapi(n.blob(record), self._tag + key.encode())
        # Leave room for an author to withdraw even at the size limit.
        reserve = 0 if value.get('revoked') else 1024
        require(len(data) + reserve <= MAX_SEALED, 409, '该项修订记录已满，请另建一条。')
        temp = self.root / ('.memory-' + n.code())
        try:
            n.put(temp, data)
            self._check_root()
            before_commit(self.root.parent)
            if key in self._seals:
                self._sealed(key)
                os.replace(temp, path)
            else:
                # Windows rename refuses an existing destination.
                require(not os.path.lexists(path), 409, '该项已存在，请重新核对。')
                os.rename(temp, path)
        finally:
            self._check_root()
            if os.path.lexists(temp):
                n.node(temp)
                temp.unlink()
        self._index(key, record, hashlib.sha256(data).digest())

    def _visible(self, alias, kind):
        _member(alias)
        self._check_root()
        for key, (item_kind, owner, readers) in self._audience.items():
            if (kind != item_kind or key in self.damaged or
                    (alias != owner and alias not in readers)):
                continue
            try:
                record, _ = self._load(key)
            except DeliveryError as error:
                if error.status == 409:
                    continue
                raise
            current = record['versions'][-1]
            if not current.get('revoked'):
                yield record, current

    def marks(self, alias):
        with self.lock:
            return {r['id']: dict(id=r['id'], **value) for r, value in self._visible(alias, 'mark')}

    def mark_history(self, alias, rid):
        """Authenticated owner scope. A missing old timestamp stays unknown."""
        _member(alias)
        key = _mark_key(alias, _id(rid))
        with self.lock:
            if key not in self._seals and key not in self.damaged:
                return []
            record, _ = self._load(key)
            require(record['owner'] == alias and record['id'] == rid and record['kind'] == 'mark', 403)
            return record['versions']

    def mark(self, alias, args):
        _member(alias)
        require(type(args) is dict and set(args) == _MARK | {'id', 'rev', 'confirm'})
        rid = _id(args['id'])
        rev = _revision(args['rev'], 0)
        fields = _mark_fields(args)
        require(type(args['confirm']) is bool and (fields['layer'] != 'core' or args['confirm']),
                400, '设为核心记忆需要本人明确确认。')
        key = _mark_key(alias, rid)
        with self.lock:
            if key in self._seals:
                record, _ = self._load(key)
                previous = record['versions'][-1]['rev']
            else:
                record = dict(kind='mark', owner=alias, id=rid, versions=[])
                previous = 0
            require(rev == previous, 409, '个人标记已更新，请先刷新。')
            if previous and all(record['versions'][-1][k] == v for k,v in fields.items()):
                return dict(id=rid, **record['versions'][-1])
            current = dict(rev=rev + 1, at=time.time_ns()//1000000, **fields)
            self._append(key, record, current)
            return dict(id=rid, **current)

    def shared(self, alias):
        with self.lock:
            items = []
            for record, current in self._visible(alias, 'entry'):
                item = dict(id=record['id'], owner=record['owner'], **current)
                if alias != record['owner']:
                    del item['recipients']
                items.append(item)
            return sorted(items, key=lambda item: (-item['at'], item['id']))

    def _owned(self, alias, key):
        info = self._audience.get(key)
        require(info and info[:2] == ('entry', alias), 404, '未找到本人可管理的记忆。')
        record, _ = self._load(key)
        return record

    def share(self, alias, args):
        _member(alias)
        require(type(args) is dict and set(args) in (_SUMMARY | {'key'}, _SUMMARY | {'key', 'id', 'rev'}))
        operation = _id(args['key'])
        fields = _summary_fields(alias, args)
        editing = 'id' in args
        rid = _id(args['id']) if editing else n.hashof(['new-entry', alias, operation])[:32]
        rev = _revision(args['rev']) if editing else 0
        key = _entry_key(rid)
        digest = n.hashof([rid, rev, fields])
        with self.lock:
            prior_key = self._issued.get((alias, operation))
            require(prior_key in (None, key), 409, '操作号已用于其他记忆。')
            if editing or prior_key:
                record = self._owned(alias, key)
                head = record['versions'][-1]
                require(not head.get('revoked'), 409, '此项已撤回。')
                if prior_key:
                    require(record['requests'][operation] == digest, 409, '同一操作号不能更换内容。')
                    return dict(id=rid, rev=head['rev'])
                require(head['rev'] == rev, 409, '摘要已更新，请先刷新。')
            else:
                require(key not in self._seals, 409, '已有同号记忆，请换用新操作号。')
                record = dict(kind='entry', owner=alias, id=rid, versions=[], requests={})
            record['requests'][operation] = digest
            current = dict(rev=rev + 1, at=time.time_ns() // 1_000_000, **fields)
            self._append(key, record, current)
            return dict(id=rid, rev=current['rev'])

    def revoke(self, alias, args):
        _member(alias)
        require(type(args) is dict and set(args) == {'id', 'rev'})
        rid, rev = _id(args['id']), _revision(args['rev'])
        key = _entry_key(rid)
        with self.lock:
            record = self._owned(alias, key)
            head = record['versions'][-1]
            require(not head.get('revoked') and head['rev'] == rev, 409, '摘要已更新或撤回，请先刷新。')
            self._append(key, record, dict(rev=rev + 1, at=time.time_ns() // 1_000_000, revoked=True))
            return dict(id=rid, rev=rev + 1)

    def history(self, alias, args):
        """Author-only, oldest retained revision first, including any final withdrawal."""
        _member(alias)
        require(type(args) is dict and set(args) == {'id'})
        rid = _id(args['id'])
        with self.lock:
            record = self._owned(alias, _entry_key(rid))
            return [dict(id=rid, owner=alias, **value) for value in record['versions']]
