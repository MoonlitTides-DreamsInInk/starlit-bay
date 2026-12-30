"""Optional offline .hxwres v1 cache. Only the host chooses a cache and binds modules.

One resource per file, no extraction, path fields, decoders, URLs or entry points.
A trusted module declaration pins the canonical manifest and hence every block.
"""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import sqlite3
import stat
import struct

MAGIC = b'HXWRES\x01\n'
BLOCK = 4 * 1024**2
MAX_SIZE = 64 * 1024**3
MAX_HEADER = 2 * 1024**2
MAX_RESOURCES = 1024
MAX_BINDINGS = 256
KINDS = ('glb', 'png', 'wav')
_APP = 0x48585231
_VERSION = r'(?:0|[1-9][0-9]{0,5})'
_BAD = '资源清单格式、大小或摘要不符。'
_PATH = '请使用独立的本机目录和普通文件，不使用链接或重定向。'


class ResourceError(ValueError):
    """A resource failure must not change module or business data."""


def _require(ok, message=_BAD):
    if not ok:
        raise ResourceError(message)


def _slug(value):
    _require(type(value) is str and re.fullmatch('[a-z][a-z0-9-]{0,31}', value))
    return value


def _digest(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}', value)


def _identity(key, version):
    _slug(key)
    _require(type(version) is str and re.fullmatch(rf'{_VERSION}\.{_VERSION}\.{_VERSION}', version))


def _ref(item):
    _require(type(item) is dict and item.keys() == {'id', 'version', 'digest'})
    _identity(item['id'], item['version'])
    _require(_digest(item['digest']))
    return dict(item)


def _requirements(references):
    _require(type(references) is list and len(references) <= MAX_BINDINGS)
    refs = [_ref(r) for r in references]
    _require(len({r['id'] for r in refs}) == len(refs), '同一模块只能指定一个资源版本。')
    return refs


def _encode(meta):
    return json.dumps(meta, sort_keys=True, separators=(',', ':')).encode('ascii')


def _parse(raw):
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_HEADER)
    try:
        meta = json.loads(raw.decode('ascii'))
    except (ValueError, RecursionError):
        raise ResourceError(_BAD) from None
    _require(type(meta) is dict and meta.keys() == {'id', 'version', 'kind', 'size', 'hashes'})
    _identity(meta['id'], meta['version'])
    size, hashes = meta['size'], meta['hashes']
    _require(meta['kind'] in KINDS and type(size) is int and 0 < size <= MAX_SIZE)
    _require(type(hashes) is list and len(hashes) == (size + BLOCK - 1) // BLOCK and all(map(_digest, hashes)))
    _require(raw == _encode(meta))  # Reject duplicate keys, alternate encodings and trailing data.
    ref = dict(id=meta['id'], version=meta['version'], digest=sha256(MAGIC + raw).hexdigest())
    return meta, ref


def _path(value):
    path = Path(value).absolute()
    _require(path.name and '..' not in path.parts, _PATH)
    if os.name == 'nt':
        _require(len(path.drive) == 2 and all(':' not in p and p == p.rstrip(' .')
                and not Path(p).is_reserved() for p in path.parts[1:]), _PATH)
    for parent in reversed(path.parents):
        _node(parent, directory=True)
    return path


def _node(path, directory=False):
    info = path.lstat()
    regular = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    _require(regular and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT, _PATH)
    return info


def _header(stream):
    _require(stream.read(len(MAGIC)) == MAGIC)
    n = int.from_bytes(stream.read(4), 'little')
    _require(0 < n <= MAX_HEADER)
    raw = stream.read(n)
    _require(len(raw) == n)
    meta, ref = _parse(raw)
    _require(os.fstat(stream.fileno()).st_size == stream.tell() + meta['size'])
    return raw, meta, ref


def _block(meta, index, data):
    size = meta['size']
    _require(type(data) is bytes and len(data) == min(BLOCK, size - index * BLOCK)
             and sha256(data).hexdigest() == meta['hashes'][index], '资源块缺失或损坏，请补装对应版本。')
    # Only outer format checks. Rendering and external links remain outside this interface.
    if index == 0:
        kind = meta['kind']
        if kind == 'glb':
            _require(24 <= size < 2**32 and size % 4 == 0 and data[:12] == struct.pack('<4sII', b'glTF', 2, size)
                     and data[16:20] == b'JSON' and 4 <= int.from_bytes(data[12:16], 'little') <= size - 20)
        elif kind == 'png':
            _require(size >= 45 and data[:16] == b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                     and all(0 < x < 2**31 for x in struct.unpack('>II', data[16:24])))
        elif kind == 'wav':
            _require(size >= 44 and data[:4] == b'RIFF' and data[8:16] == b'WAVEfmt ' and
                     int.from_bytes(data[4:8], 'little') == size - 8)
    return data


def _stream(source, meta):
    for i in range(len(meta['hashes'])):
        yield i, _block(meta, i, source.read(BLOCK))
    _require(not source.read(1))


def build(source, target, key, version):
    """Two bounded passes. Never overwrite an existing file."""
    src, out = _path(source), _path(target)
    _identity(key, version)
    kind, size = src.suffix.lower()[1:], _node(src).st_size
    _require(kind in KINDS and 0 < size <= MAX_SIZE and out.suffix.lower() == '.hxwres')
    with src.open('rb') as fp:
        hashes = [sha256(fp.read(BLOCK)).hexdigest() for _ in range((size + BLOCK - 1) // BLOCK)]
        raw = _encode(dict(id=key, version=version, kind=kind, size=size, hashes=hashes))
        meta, ref = _parse(raw)
        fp.seek(0)
        with out.open('xb') as sink:
            created = os.fstat(sink.fileno())
            try:
                sink.write(MAGIC + len(raw).to_bytes(4, 'little') + raw)
                for _, block in _stream(fp, meta):
                    sink.write(block)
                sink.flush()
                os.fsync(sink.fileno())
            except BaseException:
                sink.close()
                if os.path.samestat(_node(out), created):
                    out.unlink()
                raise
    return ref


def inspect(source, *, verify=False):
    """Cheap preview or explicit full pass. A digest alone is not proof of authorship."""
    path = _path(source)
    _require(path.suffix.lower() == '.hxwres')
    _node(path)
    with path.open('rb') as fp:
        _, meta, ref = _header(fp)
        if verify:
            for _ in _stream(fp, meta):
                pass
    return dict(ref=ref, kind=meta['kind'], size=meta['size'], blocks=len(meta['hashes']), verified=bool(verify))


class ResourceStore:
    """The private cache holds public redistributable bytes only, never the user's originals."""

    def __init__(self, folder, *, quota=128 * 1024**3):
        _require(type(quota) is int and 0 < quota <= 1024**4)
        self.quota = quota
        root = _path(folder)
        root.mkdir(mode=0o700, exist_ok=True)
        self._root = _node(root, True)
        self._file = root / 'hxwres-v1.sqlite'
        if not any(root.iterdir()):
            with self._file.open('xb'):
                pass
            with self._db(create=True) as db:
                db.executescript(f'''
                    PRAGMA auto_vacuum=FULL;
                    BEGIN IMMEDIATE;
                    PRAGMA application_id={_APP};
                    CREATE TABLE assets (id TEXT, version TEXT, digest TEXT UNIQUE NOT NULL,
                                         size INTEGER NOT NULL, header BLOB NOT NULL, PRIMARY KEY(id,version));
                    CREATE TABLE parts (digest TEXT REFERENCES assets(digest) ON DELETE CASCADE, ordinal INTEGER,
                                        data BLOB NOT NULL, PRIMARY KEY(digest,ordinal));
                    CREATE TABLE uses (owner TEXT, digest TEXT REFERENCES assets(digest),
                                       PRIMARY KEY(owner,digest));
                ''')
        with self._db():
            pass

    @contextmanager
    def _db(self, *, write=False, create=False):
        path = self._file
        _require(os.path.samestat(_node(_path(path).parent, True), self._root), _PATH)
        _node(path)
        for suffix in ('-journal', '-wal', '-shm'):
            extra = path.with_name(path.name + suffix)
            if os.path.lexists(extra):
                _node(extra)
        db = sqlite3.connect(path, timeout=5, isolation_level=None)
        try:
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA foreign_keys=ON')
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, BLOCK + 4096)
            if not create:
                _require(db.execute('PRAGMA application_id').fetchone() == (_APP,), '缓存目录未通过核对。')
                db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db
            db.commit()
        finally:
            db.close()  # Any exception rolls back the current transaction.

    @staticmethod
    def _lookup(db, ref):
        row = db.execute('SELECT header, size FROM assets WHERE digest=? AND id=? AND version=?',
                         (ref['digest'], ref['id'], ref['version'])).fetchone()
        _require(row, '缺少指定资源，请先安装对应版本。')
        meta, found = _parse(row[0])
        _require(ref == found and meta['size'] == row[1])
        return meta

    @staticmethod
    def _get(db, meta, digest, i):
        row = db.execute('SELECT data FROM parts WHERE digest=? AND ordinal=?', (digest, i)).fetchone()
        return _block(meta, i, row[0] if row else None)

    def _state(self, db, ref, verify):
        row = db.execute('SELECT digest FROM assets WHERE id=? AND version=?', (ref['id'], ref['version'])).fetchone()
        if not row:
            return 'missing'
        if row[0] != ref['digest']:
            return 'conflict'
        try:
            meta = self._lookup(db, ref)
            num = len(meta['hashes'])
            coverage = db.execute('SELECT count(*),min(ordinal),max(ordinal) FROM parts WHERE digest=?', row)
            _require(coverage.fetchone() == (num, 0, num - 1))
            if verify:
                for i in range(num):
                    self._get(db, meta, ref['digest'], i)
            return 'verified' if verify else 'present'
        except ResourceError:
            return 'damaged'

    def plan(self, references, *, verify=False):
        """Inspect a module's exact dependencies without changing its current bindings."""
        with self._db() as db:
            return [dict(ref=r, state=self._state(db, r, verify)) for r in _requirements(references)]

    def install(self, source, expected=None):
        """Import a verified copy. A same-digest reimport also repairs damaged blocks."""
        path = _path(source)
        _require(path.suffix.lower() == '.hxwres')
        _node(path)
        with path.open('rb') as fp, self._db(write=True) as db:
            raw, meta, ref = _header(fp)
            if expected is not None:
                _require(ref == _ref(expected), '所选文件不是本次确认的资源版本。')
            digest = ref['digest']
            old = db.execute('SELECT digest FROM assets WHERE id=? AND version=?',
                             (ref['id'], ref['version'])).fetchone()
            _require(not old or old[0] == digest, '同一资源版本内容不同，请核对来源。')
            count, used = db.execute('SELECT count(*),coalesce(sum(size),0) FROM assets WHERE digest!=?',
                                     (digest,)).fetchone()
            _require(count < MAX_RESOURCES and used + meta['size'] <= self.quota, '资源数量或缓存容量不足。')
            if old:
                db.execute('DELETE FROM parts WHERE digest=?', (digest,))
                db.execute('UPDATE assets SET size=?,header=? WHERE digest=?', (meta['size'], raw, digest))
            else:
                db.execute('INSERT INTO assets VALUES (?,?,?,?,?)', (ref['id'], ref['version'], digest, meta['size'], raw))
            for i, data in _stream(fp, meta):
                db.execute('INSERT INTO parts VALUES (?,?,?)', (digest, i, data))
        return ref

    def bind(self, module_id, references, *, verify=False):
        """Replace all dependencies as one unit. The host supplies the authenticated module ID."""
        _slug(module_id)
        refs = _requirements(references)
        with self._db(write=True) as db:
            db.execute('DELETE FROM uses WHERE owner=?', (module_id,))
            for ref in refs:
                _require(self._state(db, ref, verify) in ('present', 'verified'), '资源缺失、冲突或损坏，已保留原引用。')
                db.execute('INSERT INTO uses VALUES (?,?)', (module_id, ref['digest']))

    def release(self, module_id):
        self.bind(module_id, [])

    def remove(self, reference):
        ref = _ref(reference)
        with self._db(write=True) as db:
            self._lookup(db, ref)
            key = (ref['digest'],)
            _require(not db.execute('SELECT 1 FROM uses WHERE digest=?', key).fetchone(),
                     '还有模块在使用这份资源，请先解除引用。')
            db.execute('DELETE FROM assets WHERE digest=?', key)

    def blocks(self, module_id, reference, *, first=0, count=None):
        """Recheck the binding on every block. Never hold a transaction while the consumer pauses."""
        _slug(module_id)
        ref = _ref(reference)
        key = (module_id, ref['digest'])
        with self._db() as db:
            meta = self._lookup(db, ref)
        total = len(meta['hashes'])
        _require(type(first) is int and 0 <= first < total)
        if count is None:
            count = total - first
        _require(type(count) is int and 0 < count <= total - first)
        for i in range(first, first + count):
            with self._db() as db:
                _require(db.execute('SELECT 1 FROM uses WHERE owner=? AND digest=?', key).fetchone(),
                         '本模块没有这份资源的使用权。')
                data = self._get(db, meta, ref['digest'], i)
            yield data

    def status(self, *, verify=False):
        """Catalog view. Do not label an unread asset content-verified."""
        with self._db() as db:
            rows = []
            for key, version, digest, size in db.execute('SELECT id,version,digest,size FROM assets ORDER BY id,version'):
                ref = dict(id=key, version=version, digest=digest)
                owners = [r[0] for r in db.execute('SELECT owner FROM uses WHERE digest=? ORDER BY owner', (digest,))]
                try:
                    state = self._state(db, _ref(ref), verify)
                except ResourceError:
                    state = 'damaged'
                rows.append(dict(ref=ref, size=size, owners=owners, state=state))
            return rows
