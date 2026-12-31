"""First-party format 2. Pinned releases plus independently signed updates."""
from base64 import b64decode, b64encode
from hashlib import sha256
from io import BytesIO
import re
import struct
import zipfile

from . import locales130
from .hxwmod104 import _json, _keys, _plain, _require, read_json

try:
    from .trust110 import RELEASES, BOOK_DIGESTS
except ModuleNotFoundError as err:
    if err.name != __package__ + '.trust110':
        raise
    # A missing release ledger never grants trust to unsigned code.
    RELEASES, BOOK_DIGESTS = {}, {}


IDS = ('archive-room', 'exchange', 'collaboration', 'memory')
MAX_BYTES = 1_048_576
NAMES = dict(zip(IDS, ('档案室', '交流', '协作', '记忆库')))
SCOPES = dict(zip(IDS, ('archive', 'talk', 'work', 'memory')))

# No globs. The runtime also uses these exact logical paths to route resources.
_LEGACY = {
    IDS[0]: (
        *('archive/' + name + '.py' for name in (
            'agents', 'bridge', 'curate11', 'daily_record12', 'folders', 'history11',
            'history_events11', 'lab', 'organizer11', 'profiles', 'records', 'searchindex')),
        'modules/archive_worker.py', 'web/index.html',
        *('web/' + name + ext for name in ('room', 'folders', 'profiles', 'library', 'memory', 'organize11')
          for ext in ('.css', '.js')),
    ),
    IDS[1]: ('modules/exchange.py', 'modules/social17.py',
             'web/exchange.css', 'web/exchange.js', 'web/social17.css', 'web/social17.js'),
    IDS[2]: ('modules/collaboration.py', 'web/collaboration.css', 'web/collaboration.js'),
}
_BILINGUAL = {mid: files + (locales130.FILE,) for mid, files in _LEGACY.items()}
PATHS = {
    'archive-room': ('archive/history11.py', 'archive/history_events11.py',
                     'web/folders.css', 'web/folders.js', 'web/organize11.css', 'web/organize11.js',
                     locales130.FILE),
    'exchange': _BILINGUAL['exchange'],
    'collaboration': _BILINGUAL['collaboration'],
    'memory': ('archive/daily_record12.py', 'archive/curate11.py',
               'web/memory.css', 'web/memory.js', locales130.FILE),
}
# Historical archive packages contain the former combined desktop and memory UI.
_MAX_FILES = max(map(len, (*_BILINGUAL.values(), *PATHS.values())))


def paths(mid, version):
    """Select one reviewed layout by ID and version, never by ZIP contents."""
    number = tuple(map(int, version.split('.')))
    layouts = PATHS if number >= (1, 4, 0) else _BILINGUAL if number >= (1, 3, 0) else _LEGACY
    _require(mid in layouts, _DAMAGED)
    return layouts[mid]


_META = {'id', 'name', 'version', 'scope', 'summary'}
_FIELDS = _META | {'admin', 'assistant', 'changes', 'tool'}
_LIMITS = {'manifest.json': 8192, 'admin.json': 32768, 'assistant.json': 32768, 'changes.txt': 1200}
_DENIED = '当前底座未收录这个业务包的完整摘要，请核对版本和来源。'
_DAMAGED = '业务模块包结构或内容与清单不一致，请重新选择原包。'


def _check_book(book):
    _keys(book, _FIELDS)
    mid = book['id']
    _require(type(mid) is str and mid in IDS and type(book['version']) is str
             and re.fullmatch(r'(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}', book['version'])
             and (mid != 'memory' or tuple(map(int, book['version'].split('.'))) >= (1, 4, 0))
             and book['name'] == NAMES[mid] and book['scope'] == SCOPES[mid]
             and book['tool'] == {'kind': 'business'}, _DAMAGED)
    _plain(book['summary'], 200)
    _plain(book['changes'], 300)
    for role in ('admin', 'assistant'):
        guide = book[role]
        _keys(guide, {'title', 'steps', 'notes'})
        _plain(guide['title'], 64)
        for key in ('steps', 'notes'):
            lines = guide[key]
            _require(type(lines) is list and (0 if key == 'notes' else 1) <= len(lines) <= 12, _DAMAGED)
            for line in lines:
                _plain(line, 300)


def encode(book, files):
    """Canonical ZIP. Building does not add the result to the trust ledger."""
    _check_book(book)
    expected = paths(book['id'], book['version'])
    _keys(files, set(expected))
    if locales130.FILE in files:
        locales130.read(files[locales130.FILE])
    parts = {'admin.json': _json(book['admin']), 'assistant.json': _json(book['assistant']),
             'changes.txt': book['changes'].encode('utf-8'), **{name: files[name] for name in expected}}
    manifest = {key: book[key] for key in _META}
    manifest.update(format=2, api=1, kind='business',
                    files={name: sha256(data).hexdigest() for name, data in parts.items()})
    stream = BytesIO()
    with zipfile.ZipFile(stream, 'w', allowZip64=False) as package:
        for name, data in (('manifest.json', _json(manifest)), *parts.items()):
            _require(type(data) is bytes and 0 < len(data) <= _LIMITS.get(name, MAX_BYTES), _DAMAGED)
            item = zipfile.ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            package.writestr(item, data, compress_type=zipfile.ZIP_STORED)
    raw = stream.getvalue()
    _require(len(raw) <= MAX_BYTES, '业务包不能超过 1 MiB。')
    return raw



# An Ed25519 signature covers both the canonical payload and the retained guide.
# The trailer is a fixed-size ZIP comment. Authenticate it BEFORE opening the ZIP.
_TAG = b'HXW2-Ed25519-1\0'
_TAIL = len(_TAG)+32+64
_SIGNED = struct.pack('<H', _TAIL) + _TAG


def statement(digest, book_digest):
    return _TAG + digest + book_digest


def newer(version):
    return (type(version) is str and re.fullmatch(r'(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}',version)
            and tuple(int(part) for part in version.split('.')) > (1,1,0))


def independent(mid, version):
    # Keep accepting already-issued independent revisions between 1.1 and 1.2.
    # Exact host releases cannot be replaced by new content with the same number.
    return (mid in IDS and newer(version) and (mid, version) not in RELEASES
            and (mid != 'memory' or tuple(map(int, version.split('.'))) >= (1, 4, 0)))


def _verify(payload_digest, metadata_digest, proof):
    try:
        from .publisher110 import PUBLIC_KEY
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(PUBLIC_KEY).verify(proof,statement(payload_digest,metadata_digest))
    except Exception:
        raise ValueError('未通过幻星湾发布签名核验。请重新获取原包。') from None


def with_signature(body,book,proof):
    _require(body[-2:]==b'\0\0' and len(body)+_TAIL<=MAX_BYTES, _DAMAGED)
    meta=sha256(_json(book)).digest()
    _verify(sha256(body).digest(),meta,proof)
    return body[:-2]+_SIGNED+meta+proof


def is_business(raw):
    return (type(raw) is bytes and 0 < len(raw) <= MAX_BYTES
            and (sha256(raw).hexdigest() in BOOK_DIGESTS or raw[-(_TAIL+2):].startswith(_SIGNED)))


def _open(raw):
    digest = sha256(raw).hexdigest()
    if raw[-(_TAIL+2):].startswith(_SIGNED):
        body = raw[:-(_TAIL+2)]+b'\0\0'
        meta, proof = raw[-96:-64],raw[-64:]
        _verify(sha256(body).digest(),meta,proof)
        return body,digest,meta.hex(),proof
    _require(digest in BOOK_DIGESTS,_DENIED)
    return raw,digest,BOOK_DIGESTS[digest],None


def _decode(raw):
    # Never even open a ZIP with executable payloads before pinning all its bytes.
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, '请选择不超过 1 MiB 的业务包。')
    body,digest,meta,proof=_open(raw)
    try:
        with zipfile.ZipFile(BytesIO(body)) as archive:
            items = archive.infolist()
            _require(0 < len(items) <= len(_LIMITS) + _MAX_FILES, _DAMAGED)
            _require(not archive.comment and items[0].orig_filename == 'manifest.json'
                     and all(not item.flag_bits and not item.extra and not item.comment
                             and item.external_attr == 0o100644 << 16
                             and item.compress_type == zipfile.ZIP_STORED
                             and 0 < item.file_size == item.compress_size <= _LIMITS.get(item.orig_filename,
                                 locales130.MAX_BYTES if item.orig_filename == locales130.FILE else MAX_BYTES)
                             for item in items)
                     and sum(item.file_size for item in items) <= MAX_BYTES, _DAMAGED)
            manifest = read_json(archive.read(items[0]))
            _keys(manifest, _META | {'format', 'api', 'kind', 'files'})
            mid, version = manifest['id'], manifest['version']
            _require(type(mid) is str and mid in IDS and type(version) is str, _DENIED)
            pinned = RELEASES.get((mid, version))
            if pinned is not None:
                # 1.1 was pinned as a whole signed file. Its stored digest and
                # historical guides retain the original signed-file semantics.
                _require(pinned == digest and bool(proof) == (version == '1.1.0'), _DENIED)
            else:
                _require(proof and independent(mid, version), _DENIED)
            _require([i.orig_filename for i in items] == [*_LIMITS, *paths(mid, version)], _DAMAGED)
            parts = {i.orig_filename: archive.read(i) for i in items[1:]}
        book = {key: manifest[key] for key in _META}
        book.update(admin=read_json(parts.pop('admin.json')), assistant=read_json(parts.pop('assistant.json')),
                    changes=parts.pop('changes.txt').decode('utf-8'), tool={'kind': 'business'})
        # Recreate every byte, including all per-file hashes and protocol fields.
        _require(encode(book, parts)==body and sha256(_json(book)).hexdigest()==meta, _DAMAGED)
        if pinned is None:
            book.update(proof=proof.hex())
            digest=sha256(body).hexdigest()
        return dict(book, digest=digest, blob=b64encode(raw).decode('ascii')), parts
    except (zipfile.BadZipFile, OSError, EOFError, RuntimeError, OverflowError, UnicodeError, struct.error):
        raise ValueError(_DAMAGED) from None


def parse(raw: bytes) -> dict:
    return _decode(raw)[0]


def _record(record, need_blob):
    _require(type(record) is dict, _DAMAGED)
    has_blob = 'blob' in record
    signed = 'proof' in record
    _keys(record, _FIELDS | {'digest'} | ({'blob'} if has_blob else set()) | ({'proof'} if signed else set()))
    book = {k: record[k] for k in _FIELDS}
    _check_book(book)
    digest = record['digest']
    if signed:
        _require(independent(book['id'],book['version']) and
                 type(digest) is str and re.fullmatch('[0-9a-f]{64}',digest) and
                 type(record['proof']) is str and re.fullmatch('[0-9a-f]{128}',record['proof']), _DAMAGED)
        _verify(bytes.fromhex(digest),sha256(_json(book)).digest(),bytes.fromhex(record['proof']))
    else:
        _require(type(digest) is str and RELEASES.get((book['id'], book['version'])) == digest
                 and sha256(_json(book)).hexdigest()==BOOK_DIGESTS.get(digest),_DENIED)
    # Uninstalled versions keep only text. Titles, both guides, permissions,
    # release notes and the original digest are still authenticated together.
    if not has_blob:
        _require(not need_blob, '这个版本没有可用的程序，请重新选择对应的业务包。')
        return
    blob = record['blob']
    _require(type(blob) is str and 0 < len(blob) <= ((MAX_BYTES + 2) // 3) * 4, _DAMAGED)
    try:
        raw = b64decode(blob, validate=True)
    except ValueError:
        raise ValueError(_DAMAGED) from None
    _require(len(raw)<=MAX_BYTES and b64encode(raw).decode('ascii')==blob,_DAMAGED)
    if signed:
        _require(raw.endswith(_SIGNED+sha256(_json(book)).digest()+bytes.fromhex(record['proof']))
                 and sha256(raw[:-(_TAIL+2)]+bytes(2)).hexdigest()==digest,_DAMAGED)
    else:
        _require(sha256(raw).hexdigest()==digest,_DAMAGED)
    return raw


def validate(record):
    """Check the persisted metadata and, if present, the exact pinned binary."""
    _record(record, False)


def payload(record) -> dict[str, bytes]:
    """Reverify the actual package before returning any executable bytes."""
    return _decode(_record(record, True))[1]


def load_payload(raw: bytes, mid: str) -> dict[str, bytes]:
    """Single pass over one worker frame, bound to its assigned module."""
    _require(type(mid) is str and mid in IDS, '模块标识无效。')
    book, parts = _decode(raw)
    _require(book['id'] == mid, '业务包与指定模块不一致。')
    return parts
