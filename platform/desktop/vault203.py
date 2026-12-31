"""Portable HXW business backup v1. No profile, credential store or network access.

Only authenticated bytes go to the business importer, which validates its own
schema. The wire format and the human-readable recovery code are documented in
evidence/云端接口.md. This module deliberately has no dependency on the old home.
"""
from base64 import b32decode, b32encode
from contextlib import ExitStack, contextmanager
from functools import wraps
from hashlib import file_digest, sha256
from hmac import compare_digest
import os
from pathlib import Path
import re
import secrets
import stat
import struct

from cryptography.exceptions import InvalidTag, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


VERSION = 1
EXTENSION = '.hxwbak'
MAX_PAYLOAD = 512 * 1024 * 1024
_MAGIC = b'HXWVLT\r\n'
_SUITE = 1
_HEADER = struct.Struct('>8sBBQ32s12s')
_TAG = 16
MIN_SIZE = _HEADER.size + 1 + _TAG
MAX_SIZE = _HEADER.size + MAX_PAYLOAD + _TAG
_INFO = b'hxw/vault/1/hxw-business/1/aes-256-gcm'
_ROOT = Path(__file__).resolve().parents[1]
_REGISTRATION = ('.ldc13-install.json', '.ldc203-layout.json')
_KEY = '请使用完整的 HXW1 离线恢复密钥，并核对抄录。'
_BAD = '恢复密钥不匹配，或备份不完整、已变化、格式不受支持。请保留原件。'
_SIZE = '备份内容为空或超过 512 MiB，未写入文件。'
_PATH = '请选择已有的独立本机目录和 .hxwbak 文件，避开程序、数据、链接和 S 盘。'
_IO = '无法安全读写备份，请检查目录、文件占用、权限、可用内存和磁盘空间。'
_EXISTS = '目标已存在，未覆盖任何文件。请另选一个文件名。'


class VaultError(ValueError):
    """Safe to display. Never interpolate a path, key or data into this error."""


def _public(fn):
    @wraps(fn)
    def safe(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except VaultError:
            raise
        except InvalidTag:
            raise VaultError(_BAD) from None
        except (OSError, ValueError, TypeError, OverflowError, MemoryError,
                UnsupportedAlgorithm, struct.error):
            raise VaultError(_IO) from None
    return safe


def _encode(seed):
    # Three checksum bytes help detect transcription errors. Only AEAD
    # authentication, never this checksum, establishes file integrity.
    body = b32encode(seed + sha256(seed).digest()[:3]).decode('ascii')
    return 'HXW1-' + '-'.join(body[i:i+8] for i in range(0, 56, 8))


@_public
def generate_recovery_key():
    """Return once to the local owner. Never log it or persist it with the file."""
    return _encode(secrets.token_bytes(32))


def _seed(text):
    if type(text) is not str or not text.isascii() or len(text) > 128:
        raise VaultError(_KEY)
    compact = text.strip().upper().replace('-', '').replace(' ', '')
    if not re.fullmatch(r'HXW1[A-Z2-7]{56}', compact):
        raise VaultError(_KEY)
    seed = b32decode(compact[4:])[:32]
    if not compare_digest(_encode(seed).replace('-', ''), compact):
        raise VaultError(_KEY)
    return seed


def normalize_recovery_key(recovery_key):
    """Validate the offline code before starting an expensive snapshot."""
    return _encode(_seed(recovery_key))


def _cipher(seed, salt):
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=_INFO).derive(seed)
    return AESGCM(key)


def _header(header, size):
    if not MIN_SIZE <= size <= MAX_SIZE or len(header) != _HEADER.size:
        raise VaultError(_BAD)
    magic, version, suite, length, salt, nonce = _HEADER.unpack(header)
    if (magic, version, suite) != (_MAGIC, VERSION, _SUITE) or size != _HEADER.size + length + _TAG:
        raise VaultError(_BAD)
    return salt, nonce


@_public
def decrypt_backup(ciphertext, recovery_key):
    """Authenticate a complete bytes object locally before releasing any data."""
    seed = _seed(recovery_key)
    if type(ciphertext) is not bytes:
        raise VaultError(_BAD)
    head = ciphertext[:_HEADER.size]
    salt, nonce = _header(head, len(ciphertext))
    return _cipher(seed, salt).decrypt(nonce, memoryview(ciphertext)[_HEADER.size:], head)


# Restrict file operations to local Windows storage. Hold each ancestor
# against deletion/rename, open reparse points themselves, and publish by
# handle so a replaced temporary pathname cannot be used as the source.
if os.name == 'nt':
    import ctypes as c
    from ctypes import wintypes as w
    import msvcrt

    _kernel = c.WinDLL('kernel32', use_last_error=True)

    def _bind(name, result, *args):
        fn = getattr(_kernel, name)
        fn.restype, fn.argtypes = result, args
        return fn

    _drive = _bind('GetDriveTypeW', w.UINT, w.LPCWSTR)
    _open = _bind('CreateFileW', w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                  w.DWORD, w.DWORD, w.HANDLE)
    _close = _bind('CloseHandle', w.BOOL, w.HANDLE)
    _set = _bind('SetFileInformationByHandle', w.BOOL, w.HANDLE, c.c_int, w.LPVOID, w.DWORD)


def _handle(path, *, folder=False, new=False):
    # Directory: FILE_READ_ATTRIBUTES, share read/write but deny delete.
    # Input: GENERIC_READ, share read only. Temp: read/write/delete, exclusive.
    access = 0x80 if folder else 0xC0010000 if new else 0x80000000
    sharing = 3 if folder else 0 if new else 1
    mode = 1 if new else 3  # CREATE_NEW / OPEN_EXISTING
    flags = 0x00200000 | (0x02000000 if folder else 0)  # OPEN_REPARSE_POINT / BACKUP_SEMANTICS
    handle = _open(str(path), access, sharing, None, mode, flags, None)
    if handle == w.HANDLE(-1).value:
        raise c.WinError(c.get_last_error())
    return handle


@contextmanager
def _location(value, *, export_seed=None):
    path = Path(value)
    if (os.name != 'nt' or not re.fullmatch(r'[A-Za-z]:\\', path.anchor)
            or path.drive.upper() == 'S:' or path.suffix.lower() != EXTENSION
            or path.parent == Path(path.anchor)
            or any(part.endswith((' ', '.')) or Path(part).is_reserved()
                   or re.search(r'[<>:"|?*\x00-\x1f]', part) for part in path.parts[1:])
            or _drive(path.anchor) not in (2, 3)):
        raise VaultError(_PATH)
    if export_seed is not None and _encode(export_seed).replace('-', '') in (
            str(path).upper().replace('-', '').replace(' ', '')):
        raise VaultError('文件名和目录中不能包含恢复密钥，请另选位置。')
    # Only the unpacked candidate may run synthetic round-trips inside checks.
    lab = (_ROOT / 'checks' in path.parents
           and not any(os.path.lexists(_ROOT / marker) for marker in _REGISTRATION))
    if not lab and path.is_relative_to(_ROOT):
        raise VaultError(_PATH)
    with ExitStack() as pinned:
        for parent in reversed(path.parents):
            pinned.callback(_close, _handle(parent, folder=True))
            entry = parent.lstat()
            if not stat.S_ISDIR(entry.st_mode) or entry.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise VaultError(_PATH)
            if lab and not parent.is_relative_to(_ROOT / 'checks'):
                continue
            # The QA installer and its sibling backup folder can both be
            # under checks of an unpacked, never registered distribution.
            # Ignore only that enclosing distribution's source manifest.
            outer_checks = (path.drive.upper() == 'X:' and parent/'checks' in path.parents
                            and parent/'checks' in _ROOT.parents)
            if (parent.name in ('单机数据', '体验数据')
                    or re.fullmatch(r'(?:HXW-20|LDC-4[678])-[a-f0-9]{32}', parent.name, re.I)
                    or (not outer_checks and os.path.lexists(parent / 'LDC13.sha256'))
                    or any(os.path.lexists(parent / marker) for marker in (
                        *_REGISTRATION, '.desktop48.install',
                        'owner13.wrapped', 'pending13.wrapped', 'accounts18.wrapped'))):
                raise VaultError(_PATH)
        if path.parent.resolve(strict=True) != path.parent:
            raise VaultError(_PATH)
        yield path


def _regular(file):
    st = os.fstat(file.fileno())
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1
            or st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise VaultError(_PATH)
    return st.st_size


def _rename_new(handle, path):
    # FILE_RENAME_INFO, ReplaceIfExists=FALSE. Allocate by UTF-16 units so
    # names outside the BMP are not truncated.
    name = str(path)
    length = len(name.encode('utf-16-le'))

    class Rename(c.Structure):
        _fields_ = [('replace', w.DWORD), ('root', w.HANDLE), ('length', w.DWORD),
                    ('name', w.WCHAR * (length // 2 + 1))]

    info = Rename(0, None, length, name)
    if not _set(handle, 3, c.byref(info), c.sizeof(info)):  # FileRenameInfo
        error = c.get_last_error()
        if error in (80, 183):
            raise VaultError(_EXISTS)
        raise c.WinError(error)


@contextmanager
def _stream(path, *, writing=False):
    target = path.with_name('.hxw-' + secrets.token_hex(16) + '.part') if writing else path
    handle = _handle(target, new=writing)
    with ExitStack() as cleanup:
        try:
            fd = msvcrt.open_osfhandle(handle, os.O_BINARY | (os.O_RDWR if writing else os.O_RDONLY))
        except BaseException:
            cleanup.callback(_close, handle)
            raise
        cleanup.callback(os.close, fd)
        file = cleanup.enter_context(os.fdopen(fd, 'r+b' if writing else 'rb', closefd=False))
        try:
            _regular(file)
            yield file
            if writing:
                _rename_new(handle, path)
        except BaseException:
            if writing:
                # Mark only the exact handle we created for deletion on close.
                flag = c.c_ubyte(1)
                _set(handle, 4, c.byref(flag), c.sizeof(flag))  # FileDispositionInfo
            raise


def _write(file, head, body):
    digest = sha256()
    for part in (head, body):
        if file.write(part) != len(part):
            raise VaultError(_IO)
        digest.update(part)
    file.flush()
    os.fsync(file.fileno())
    size = len(head) + len(body)
    file.seek(0)
    if _regular(file) != size or file_digest(file, 'sha256').digest() != digest.digest():
        raise VaultError(_IO)
    return dict(version=VERSION, size=size, sha256=digest.hexdigest())


@_public
def export_backup(destination, payload, recovery_key):
    """Publish a new fully encrypted file. Never replace a backup or stage plaintext."""
    seed = _seed(recovery_key)
    if type(payload) is not bytes or not 1 <= len(payload) <= MAX_PAYLOAD:
        raise VaultError(_SIZE)
    with _location(destination, export_seed=seed) as path:
        if os.path.lexists(path):
            raise VaultError(_EXISTS)
        salt, nonce = secrets.token_bytes(32), secrets.token_bytes(12)
        head = _HEADER.pack(_MAGIC, VERSION, _SUITE, len(payload), salt, nonce)
        body = _cipher(seed, salt).encrypt(nonce, payload, head)
        with _stream(path, writing=True) as file:
            return _write(file, head, body)


@_public
def _read(source):
    with _location(source) as path, _stream(path) as file:
        size = _regular(file)
        _header(file.read(_HEADER.size), size)  # Bound even sparse or malformed inputs before allocation.
        file.seek(0)
        raw = file.read(size)
        if len(raw) != size or file.read(1):
            raise VaultError(_BAD)
        return raw


def open_backup(source, recovery_key, *, expected_sha256=None):
    """Check any preview commitment and authenticate the same bytes, without reopening the file."""
    normalized = normalize_recovery_key(recovery_key)
    raw = _read(source)
    digest = sha256(raw).hexdigest()
    if expected_sha256 is not None and (
            type(expected_sha256) is not str or not re.fullmatch('[a-f0-9]{64}', expected_sha256)
            or not compare_digest(digest, expected_sha256)):
        raise VaultError('文件与刚才核验的备份不一致，请重新核验后再恢复。')
    return decrypt_backup(raw, normalized), dict(version=VERSION, size=len(raw), sha256=digest)


def import_backup(source, recovery_key, *, expected_sha256=None):
    """Only return the authenticated payload. This operation never writes a file."""
    return open_backup(source, recovery_key, expected_sha256=expected_sha256)[0]


def verified_ciphertext(source, recovery_key):
    """Return the exact immutable ciphertext authenticated here, with no second read."""
    normalized = normalize_recovery_key(recovery_key)
    raw = _read(source)
    decrypt_backup(raw, normalized)
    return raw


def verify_backup(source, recovery_key):
    """Verify the envelope only. Business schema checks belong to the importer."""
    raw = verified_ciphertext(source, recovery_key)
    return dict(version=VERSION, size=len(raw), sha256=sha256(raw).hexdigest())
