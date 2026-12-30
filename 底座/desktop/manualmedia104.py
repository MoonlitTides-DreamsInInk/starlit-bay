"""One optional manual record. Only validated business data may cross installations."""
from hashlib import sha256
import os
from threading import Lock

from .foundation import _location, dpapi, n

FILE = 'manual104.wrapped'
MAX_BYTES = 16 * 1024 * 1024
_BAD = '手册记录无法核验，请保留原库及备份。'
_LARGE = '手册记录超过 16 MiB，请先核对已安装的模块和历史版本。'
_lock = Lock()


def _tag(home, site):
    return n.blob(['desktop-manual-v1', str(home), site])


def validate(data, aliases):
    # The same allowlist applies to historical versions, local writes and
    # portable documents. A declaration never registers a core capability.
    from .manual104 import validate as check
    n.require(type(data) is dict, _BAD)
    raw = n.blob(data)
    n.require(len(raw) <= MAX_BYTES, _LARGE)
    check(data, aliases)
    return raw


def _decode(home, site, raw, aliases):
    plain = dpapi(raw, _tag(home, site), True)
    n.require(len(plain) <= MAX_BYTES, _LARGE)
    data = n.decode(plain)
    validate(data, aliases)
    return data


def read(home, site, aliases=None):
    """Opening a pre-manual library never creates a file or changes its backup."""
    home = _location(home)
    path = home/FILE
    with _lock:
        if not os.path.lexists(path):
            return None
        return _decode(home, site, n.read(path), aliases)


def write(home, site, data, aliases=None):
    """Publish a complete record inside the caller's desktop session."""
    from .recovery13 import before_commit
    home = _location(home)
    path = home/FILE
    plain = validate(data, aliases)
    with _lock:
        identity = n.node(home, True)
        old = n.read(path) if os.path.lexists(path) else None
        if old is None:
            if data == dict(schema=1, modules={}, seen={}):
                return
        elif _decode(home, site, old, aliases) == data:
            return
        temp = home/('.manual104-' + n.code())
        try:
            n.put(temp, dpapi(plain, _tag(home, site)))
            n.require(n.node(home, True) == identity and (old is None or n.read(path) == old), _BAD)
            before_commit(home)
            if old is None:
                temp.rename(path)  # No replacement on Windows.
            else:
                os.replace(temp, path)
        finally:
            if os.path.lexists(temp):
                n.node(temp)
                temp.unlink()
        n.require(_decode(home, site, n.read(path), aliases) == data, _BAD)


def project(home, site, digest, aliases):
    """Called under the offline lock, including the final pre-publication check."""
    raw = n.read(home/FILE)
    n.require(sha256(raw).hexdigest() == digest, _BAD)
    return _decode(home, site, raw, aliases)


def rebuild(home, site, data, aliases, challenge):
    """Exclusive creation in an unpublished import. Never copy a Windows seal."""
    n.require(n.read(home/'.importing203') == challenge, _BAD)
    plain = validate(data, aliases)
    n.put(home/FILE, dpapi(plain, _tag(home, site)))
