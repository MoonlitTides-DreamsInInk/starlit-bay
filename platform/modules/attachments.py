"""Opt-in attachments for the desktop archive.

The host selects a single verified desk file, commits the archive item, then
binds its ID. This store never opens, scans, extends or removes staging items.
"""
from pathlib import Path
import base64
import hashlib
import os
import re
import threading

from desktop.foundation import LABELS, _location, dpapi, n
from desktop.recovery13 import before_commit
from desktop.outbox import DeliveryError, require
from desktop.staging import MAX_FILE, _payload
from desktop.transit import FORMATS


MAX_BYTES = 128 * 1024 * 1024
MAX_RECORDS = 1024
MAX_WRAPPED = ((MAX_FILE + 2) // 3) * 4 + 8192
_KEY = re.compile('[0-9a-f]{64}')
_RID = re.compile('[0-9a-f]{32}')
_TEMP = re.compile(r'\.attachment-[0-9a-f]{32}')
_LINK_BYTES = 2048  # Reserved per file, including the first encrypted link header.


def _member(alias):
    require(type(alias) is str and (alias in LABELS or re.fullmatch('hx[0-9]{6}', alias)),
            403, '请核对当前成员。')


def _key(alias, stage_id):
    _member(alias)
    require(type(stage_id) is str and _KEY.fullmatch(stage_id), 400, '请核对暂存编号。')
    return n.hashof(['desk-attachment', alias, stage_id])


def _archive_id(rid):
    require(type(rid) is str and _RID.fullmatch(rid), 400, '请核对档案编号。')


def _file(row):
    # Use the staging validator for Windows filenames and canonical, bounded Base64.
    payload, size = _payload(row['owner'], dict(request_id=row['id'], kind='file', title=row.get('title'),
                                              filename=row.get('filename'), content=row.get('content')))
    name = payload['filename']
    require(Path(name).suffix.lower() in FORMATS, 400, '暂不支持该文件格式。')
    if 'size' in row:
        require(type(row['size']) is int and row['size'] == size, 409, '暂存文件大小不一致。')
    digest = hashlib.sha256(base64.b64decode(payload['content'])).hexdigest()
    return dict(name=name, size=size, digest=digest)


def _metadata(link):
    return {field: link[field] for field in ('name', 'size', 'digest')}


class AttachmentStore:
    """Immutable payloads and a separate, atomically published binding table per member."""

    def __init__(self, folder, site):
        folder = _location(Path(folder))
        if not os.path.lexists(folder):
            n.private_folder(folder)
        self._parent = n.node(folder, True)
        self.root = n.private_folder(folder / '资料附件')
        self._identity = n.node(self.root, True)
        self._tag = n.blob(['ldc-attachments-v1', str(folder), site])
        self.lock = threading.RLock()
        self.damaged = set()
        self._sizes = {}
        self._seals = {}
        for path in self.root.iterdir():
            if _TEMP.fullmatch(path.name):
                try:
                    n.node(path)
                    path.unlink()
                except Exception:
                    self.damaged.add(path.name)
            elif path.suffix == '.wrapped' and _KEY.fullmatch(path.stem):
                try:
                    self._sizes[path.stem] = path.lstat().st_size
                    n.node(path)
                except Exception:
                    self.damaged.add(path.stem)
                    self._sizes[path.stem] = MAX_WRAPPED

    def _check_root(self):
        try:
            require(n.node(self.root.parent, True) == self._parent and
                    n.node(self.root, True) == self._identity)
        except Exception:
            raise DeliveryError(503, '资料附件目录已变化，请保留原目录。') from None

    def _path(self, key, links=False):
        self._check_root()
        require(_KEY.fullmatch(key))
        return self.root / (key + ('.links' if links else '.wrapped'))

    def _sealed(self, key, *, links=False, expected=None):
        path = self._path(key, links)
        require(key not in self.damaged, 409, '附件记录无法核验，请保留原件。')
        try:
            require(path.lstat().st_size <= (_LINK_BYTES * MAX_RECORDS if links else MAX_WRAPPED))
            sealed = n.read(path)
            seal = hashlib.sha256(sealed).hexdigest()
            require(self._seals.get(key, seal) == seal and (expected is None or expected == seal))
            self._seals[key] = seal
            return sealed
        except Exception:
            self.damaged.add(key)
            raise DeliveryError(409, '附件记录已变化，请保留原件。') from None

    def _open(self, key, *, links=False, expected=None):
        raw = self._sealed(key, links=links, expected=expected)
        try:
            return n.decode(dpapi(raw, self._tag + key.encode(), True))
        except Exception:
            self.damaged.add(key)
            raise DeliveryError(409, '附件记录无法核验，请保留原件。') from None

    def _publish(self, key, value, *, links=False):
        path = self._path(key, links)
        require(key not in self.damaged, 409, '原记录无法核验，不可覆盖。')
        sealed = dpapi(n.blob(value), self._tag + key.encode())
        if links:
            require(len(sealed) <= len(value) * _LINK_BYTES, 409, '附件绑定表超过上限。')
        else:
            count = len(self._sizes) + 1
            require(count <= MAX_RECORDS and len(sealed) <= MAX_WRAPPED and
                    sum(self._sizes.values()) + len(sealed) + count * _LINK_BYTES <= MAX_BYTES,
                    409, '资料附件空间已满，请保留暂存原件。')
        temp = self.root / ('.attachment-' + n.code())
        try:
            n.put(temp, sealed)
            self._check_root()
            before_commit(self.root.parent)
            if links and key in self._seals:
                self._sealed(key, links=True)
                os.replace(temp, path)
            else:
                require(not os.path.lexists(path), 409, '附件记录已存在，请重新核对。')
                os.rename(temp, path)
        finally:
            self._check_root()
            if os.path.lexists(temp):
                n.node(temp)
                temp.unlink()
        self._seals[key] = hashlib.sha256(sealed).hexdigest()
        if not links:
            self._sizes[key] = len(sealed)

    def _links(self, alias):
        _member(alias)
        key = n.hashof(['attachment-links', alias])
        if key not in self._seals and not os.path.lexists(self._path(key, True)):
            return key, {}
        links = self._open(key, links=True)
        try:
            require(type(links) is dict and 0 < len(links) <= MAX_RECORDS)
            used = set()
            for rid, entry in links.items():
                _archive_id(rid)
                require(set(entry) == {'key', 'seal', 'name', 'size', 'digest'} and
                        all(_KEY.fullmatch(entry[k]) for k in ('key', 'seal', 'digest')) and
                        entry['key'] not in used and type(entry['size']) is int and
                        0 < entry['size'] <= MAX_FILE and type(entry['name']) is str)
                used.add(entry['key'])
            return key, links
        except Exception:
            self.damaged.add(key)
            raise DeliveryError(409, '无法核验原附件绑定，请保留原件。') from None

    def _load(self, alias, key, expected=None):
        require(key in self._sizes, 404, '未找到本人的附件。')
        row = self._open(key, expected=expected)
        try:
            require(set(row) == {'id', 'owner', 'title', 'filename', 'content'} and
                    row['owner'] == alias and _key(alias, row['id']) == key)
            return row, _file(row)
        except Exception:
            self.damaged.add(key)
            raise DeliveryError(409, '无法核验附件，请保留原件。') from None

    def put(self, alias, row):
        _member(alias)
        require(type(row) is dict)
        row = row.copy()
        require(row.get('kind') == 'file' and row.get('state') == 'stored',
                400, '请选择仍在暂存的文件。')
        require(row.get('owner') == alias and row.get('source', 'desk') == 'desk',
                403, '只能留存本人从书桌选择的文件。')
        key = _key(alias, row.get('id'))
        info = _file(row)
        data = {k: row[k] for k in ('id', 'owner', 'title', 'filename', 'content')}
        with self.lock:
            if key in self._sizes:
                prior, _ = self._load(alias, key)
                require(prior == data, 409, '同一暂存编号已有不同附件。')
            else:
                self._publish(key, data)
            return info

    def bind(self, alias, stage_id, rid):
        key = _key(alias, stage_id)
        _archive_id(rid)
        with self.lock:
            table, links = self._links(alias)
            existing = links.get(rid)
            require((existing and existing['key'] == key) or
                    (not existing and all(v['key'] != key for v in links.values())),
                    409, '附件或档案已有其他绑定。')
            _, info = self._load(alias, key, existing['seal'] if existing else None)
            if not existing:
                links[rid] = dict(info, key=key, seal=self._seals[key])
                self._publish(table, links, links=True)
            return info

    def linked(self, alias, stage_id):
        key = _key(alias, stage_id)
        with self.lock:
            _, links = self._links(alias)
            for rid, item in links.items():
                if item['key'] == key:
                    self._sealed(key, expected=item['seal'])
                    return rid
            return ''

    def _confirmed(self, item):
        self._sealed(item['key'], expected=item['seal'])
        return _metadata(item)

    def metadata(self, alias, rid):
        """Verify only this document's attachment. Missing links and damaged files differ."""
        _member(alias)
        _archive_id(rid)
        with self.lock:
            _, links = self._links(alias)
            return self._confirmed(links[rid]) if rid in links else None

    def bindings(self, alias):
        with self.lock:
            _, links = self._links(alias)
            result = {}
            for rid, item in links.items():
                try:
                    result[rid] = self._confirmed(item)
                except DeliveryError as error:
                    if error.status != 409:
                        raise
            return result

    def read(self, alias, rid):
        _member(alias)
        _archive_id(rid)
        with self.lock:
            _, links = self._links(alias)
            require(rid in links, 404, '未找到本人已绑定的附件。')
            item = links[rid]
            row, info = self._load(alias, item['key'], item['seal'])
            require(info == _metadata(item), 409, '附件信息已变化，请保留原件。')
            return dict(info, content=row['content'])
