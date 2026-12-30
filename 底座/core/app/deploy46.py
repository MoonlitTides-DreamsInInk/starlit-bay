"""Local release. A 1.50.0 site also needs an explicit in-place installation seal."""
from contextlib import contextmanager, nullcontext, closing
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import time

import native_core as n
from keyring06 import dpapi
from remember import HomeBinding
from storage import db

MARKER = b'LDC-independent-core-152\n'
ORIGIN = '.ldc-core152.install'
_INVALID = '请使用独立底座程序和原安装目录。不能接管其他目录、链接或已有资料。'
_INCOMPLETE = '停机恢复尚未完成。请在原位置继续恢复，不要重新初始化。'


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def data(self):
        return self.root / 'core-data152'

    @property
    def instance(self):
        return self.data / 'instance'

    home = instance

    @property
    def profile(self):
        return self.data / 'profile'

    @property
    def launch(self):
        return self.data / 'launch.json'


def _base(base):
    root = Path(base)
    n.require(os.name == 'nt' and re.fullmatch(r'[a-zA-Z]:\\', root.anchor)
              and root != Path(root.anchor) and all(
                  part not in ('.', '..') and not part.endswith(('.', ' ')) and ':' not in part
                  for part in root.parts[1:]) and
              not root.is_relative_to(Path(root.anchor, 'DataCenter', 'LDC-Local')), _INVALID)
    for part in (*reversed(root.parents), root, root / 'app'):
        n.node(part, True)
    n.require(root.resolve(strict=True) == root and
              n.read(root / 'app' / 'edition48.txt') == MARKER, _INVALID)
    n.win07.disk(root)
    return Paths(root)


def _check(path, folder=False, private=False):
    key = n.node(path, folder)
    n.win07.verify_private(path, private)
    return list(key)


def _origin_identity(p):
    marker = p.root / ORIGIN
    return n.blob(['local-release-48', os.path.normcase(str(p.root)), n.node(p.root, True),
                   n.node(marker), _check(p.data, True, True), _check(p.profile, True, True),
                   _check(p.data / 'deployment.lock')])


def _identity(p):
    stamp = n.read(p.root / ORIGIN)
    identity = _origin_identity(p)
    n.require(stamp == MARKER, _INVALID)
    return identity


def _load(base):
    p = _base(base)
    identity = _identity(p)
    seal = p.data / '.installed'
    _check(seal)
    n.require(dpapi(n.read(seal), identity, True) == b'installed-core-152', _INVALID)
    if os.path.lexists(p.instance):
        _check(p.instance, True, True)
    if os.path.lexists(p.launch):
        _check(p.launch)
    return p


def paths(base):
    """Validate the final installation and fail closed during an offline switch."""
    p = _load(base)
    n.require(not os.path.lexists(p.data / '.restoring'), _INCOMPLETE)
    return p


installed = paths


def provision(base):
    """A second run verifies the original registration. Never reconstruct missing parts."""
    p = _base(base)
    marker = p.root / ORIGIN
    if os.path.lexists(marker) or os.path.lexists(p.data):
        return paths(base)
    # Only consider the chosen package directory. Do not find or inspect older sites.
    for child in p.root.iterdir():
        name = child.name.casefold()
        n.require(name not in {'instance', 'vault', '.desktop48.install', 'ldc.desktop.exe', '.desktop48.running'}
                  and not re.fullmatch(r'data\d+|deployment(?:-\d+)?\.json|\.desktop\d+\.(?:running|install)', name),
                  '当前目录已有其他版本或安装留痕，请将完整程序解压到新目录。')
    # Commit the reservation before the first data directory. A crash or loss of
    # core-data152 must never make this location indistinguishable from a new package.
    # Public marker contains the edition string only. Private proof stays in core-data152.
    n.put(marker, MARKER)
    n.win07.private(p.data)
    n.win07.private(p.profile)
    n.put(p.data / 'deployment.lock', b'48')
    n.put(p.data / '.installed', dpapi(b'installed-core-152', _identity(p)))
    return paths(base)


def pending(base):
    """Check before opening either desktop. Resume only while holding its shared lock."""
    return os.path.lexists(_load(base).data / '.restoring')


_STALE = '实例、权限、停服代次或资料已有变化。请保留现场并另做备份，禁止覆盖。'
_BAD_POINT = '隔离备份不完整、被改动或不属于本次安装。'
_LOCKS = {'ops/manager.lock': b'LDC07', '.vault.ldc06-control/writer.lock': b'LDC06'}
_CURRENT = '1.52.0-core'


def _id(value):
    n.require(isinstance(value, str) and re.fullmatch('[a-f0-9]{32}', value), _BAD_POINT)
    return value


def _folder(path, create=False):
    if create and not os.path.lexists(path):
        n.win07.private(path)
    _check(path, True, True)
    return path


def _seal(p, kind, record):
    return dpapi(n.blob(record), _identity(p) + kind.encode('ascii'))


def _unseal(p, kind, path):
    _check(path)
    return n.decode(dpapi(n.read(path), _identity(p) + kind.encode('ascii'), True))


@contextmanager
def _exclusive(base, recovering=False):
    p = _load(base) if recovering else paths(base)
    lock = p.data / 'deployment.lock'
    _check(lock)
    with closing(n.Fence(lock)) as fence:
        n.require(pending(base) == recovering, _INCOMPLETE)
        yield p
        fence.check()


def _transfer(path, target, lock):
    before = _check(path)
    digest = sha256()
    with path.open('rb', buffering=0) as source, (
            target.open('xb') if target is not None else nullcontext()) as dest:
        if lock:
            # The first byte is locked by the service's Windows Fence. It is a
            # constant marker, not data. Check the rest; never copy lock handles.
            source.seek(1)
            n.require(source.read(len(lock)) == lock[1:], _STALE)
            digest.update(lock)
            if dest:
                dest.write(lock)
        else:
            while block := source.read(1024 * 1024):
                digest.update(block)
                if dest:
                    dest.write(block)
        if dest:
            dest.flush()
            os.fsync(dest.fileno())
    n.require(before == _check(path), _STALE)
    return digest.hexdigest()


def _tree(root, dest=None, *, locked=False):
    """Digest every relative path, including empty directories. No link traversal."""
    _folder(root)
    if dest is not None:
        n.win07.private(dest)
    index = {}
    queue = [root]
    while queue:
        parent = queue.pop()
        _check(parent, True)
        for path in parent.iterdir():
            name = path.relative_to(root).as_posix()
            target = None if dest is None else dest / name
            if stat.S_ISDIR(path.lstat().st_mode):
                _check(path, True)
                if target is not None:
                    target.mkdir()
                index[name] = None
                queue.append(path)
            else:
                index[name] = _transfer(path, target, _LOCKS.get(name) if locked else None)
    n.require(all(index.get(key) == sha256(raw).hexdigest() for key, raw in _LOCKS.items()), _STALE)
    return index


def _build(p, version):
    n.require(version == _CURRENT, _INVALID)
    return n.Instance(p.instance, n.FILES)


def _version(p):
    return _CURRENT

def _readonly_cycles(store, point, owner, port, *, unfinished=False):
    """Accept only exact open/stop pairs, optionally ending on a single verified open.
    The verified chain itself stays current. Neither data nor generation is reverted.
    """
    h = store.current()
    old = point['report']
    count = h['generation'] - old['generation']
    steps = 2 * count - int(unfinished)
    first = h['control'] - steps
    n.require(steps >= 0 and first > 0 and h['phase'] == ('open' if unfinished else 'clean')
              and old['seq'] == h['seq']
              and old['restrictions'] == h['w'] and old['site'] == h['site'], _STALE)
    total = 0
    with db(store.db, readonly=True) as conn:
        for control, raw in conn.execute('SELECT id,body FROM audit WHERE id>=? ORDER BY id', (first,)):
            record = store.unpack('audit', raw)
            if not total:
                origin = dict(owner, anchor=record['now'])
                n.require(n.hashof([origin, h['site'], port, h['hash']]) == point['proof'], _STALE)
            n.require(control == first + total and record['phase'] == ('open' if total % 2 else 'clean')
                      and record['generation'] == old['generation'] + (total + 1) // 2
                      and all(record[k] == h[k] for k in ('seq', 'w', 'active', 'chain')), _STALE)
            total += 1
    n.require(total == steps + 1, _STALE)


@contextmanager
def _stopped(p, version, *, allow_runtime_damage=False, reverting=None, seal_info=None):
    i = _build(p, version)
    with i.exclusive() as manager, i.offline() as store:
        if not allow_runtime_damage:
            n.inventory(i.program, i.files)
        head = store.current()
        owner = n.owner_snapshot(store)
        n.require(owner['status'] == 'stopped' and owner['usage'] == 'local'
                  and head['phase'] == 'clean' and not head['candidate'], '请先正常停服并核对原管理员。')
        home = HomeBinding(p.profile)
        status = dict(owner, site=head['site'])
        n.require(home.verify(status) == dict(site=head['site'], owner=owner['owner_proof'], claimed=True),
                  n.OWNER_HELP)
        state = store.rebuild(i.plan(store))
        n.require(state == store.confirm_owner(store.read(head['active'])), _STALE)
        store.files.audit(state, head['active'])
        books = store.files.scan(state, store.files.primary(head['active']))
        files = sum(not item['trash'] for book in books.values() for item in book.items.values())
        report = dict(site=head['site'], seq=head['seq'], restrictions=head['w'],
                      generation=head['generation'], projects=len(state['permits']),
                      files=files, version=version)
        # owner.anchor includes the complete signed authority (also generation and
        # restrictive events). A side-by-side program switch alone keeps it equal.
        port = i.configured(store)
        proof = n.hashof([owner, head['site'], port, head['hash']])
        if reverting:
            _readonly_cycles(store, reverting, owner, port)
        if seal_info is not None:
            seal_info.update(owner=owner['owner_proof'], slot=head['wrap'], target=store.target,
                             location=store.location, config=i.config.name, runtime=i.program.name)
        yield report, proof
        manager.check()
        store.current()
        n.require(home.verify(status)['owner'] == owner['owner_proof'], n.OWNER_HELP)


def _point(p, point_id, full=True):
    uid = _id(point_id)
    root = _folder(_folder(p.data / 'points') / uid)
    doc = _unseal(p, 'point-' + uid, root / 'seal')
    n.require(doc['report']['id'] == uid, _BAD_POINT)
    if full:
        n.require({f.name for f in root.iterdir()} == {'seal', 'instance'}
                  and _tree(root / 'instance') == doc['tree'], _BAD_POINT)
    return root / 'instance', doc


def backup(base):
    """Cold copy of the local service, including its sealed catalog and recovery chain.
    The original Windows profile, current user and absolute path remain required.
    """
    with _exclusive(base) as p, _stopped(p, _version(p)) as (report, proof):
        points = _folder(p.data / 'points', True)
        uid = n.code()
        temp = points / ('.writing-' + uid)
        n.win07.private(temp)
        tree = _tree(p.instance, temp / 'instance', locked=True)
        n.require(tree == _tree(temp / 'instance') == _tree(p.instance, locked=True), _BAD_POINT)
        report.update(id=uid, created=int(time.time()))
        doc = dict(report=report, proof=proof, tree=tree)
        n.put(temp / 'seal', _seal(p, 'point-' + uid, doc))
        n.require(_unseal(p, 'point-' + uid, temp / 'seal') == doc, _BAD_POINT)
        temp.rename(points / uid)
        return report


def list_backups(base):
    """Read only complete, sealed headers. A full byte check is done by verify/restore."""
    p = paths(base)
    if not os.path.lexists(p.data / 'points'):
        return []
    rows = [_point(p, path.name, False)[1]['report'] for path in _folder(p.data / 'points').iterdir()
            if re.fullmatch('[a-f0-9]{32}', path.name)]
    return sorted(rows, key=lambda item: item['created'], reverse=True)


def verify(base, point_id):
    """Verify the backup bytes and bind them to this stopped original owner."""
    with _exclusive(base) as p:
        _, doc = _point(p, point_id)
        try:
            with _stopped(p, _version(p), allow_runtime_damage=True, reverting=doc) as (report, proof):
                n.require(report['version'] == doc['report']['version'], _STALE)
                _check_change(p, doc['tree'], _tree(p.instance, locked=True), False)
                return dict(doc['report'], current=True,
                            mode='exact' if doc['proof'] == proof else 'readonly',
                            backup_generation=doc['report']['generation'], generation=report['generation'])
        except n.Problem as exc:
            if str(exc) != _STALE:
                raise
            return dict(doc['report'], current=False, mode='stale')


# Only the signed control history plus advisory status logs may change during
# complete read-only cycles. Caller must first check the original audit anchor.
_CYCLING = ('ops/current.json', 'ops/events.json', '.vault.ldc06-control/events.db',
            '.vault.ldc06-control/operator/witness')


def _overlay(stage, latest, target, changed):
    """Update only a newly staged clone. Source and recovery point are immutable."""
    for name in _CYCLING:
        if name in changed and target.get(name) != changed[name]:
            final = stage / name
            pending = final.with_name('.staging-' + n.code())
            n.require(_transfer(latest / name, pending, None) == changed[name], _STALE)
            if os.path.lexists(final):
                _check(final)
            os.replace(pending, final)
            target[name] = changed[name]
    return target


def _check_change(p, before, actual, rollback):
    """Permit a damaged runtime only. Never discard extra files or updated data."""
    i = n.Instance(p.instance, n.FILES)
    prefix = i.program.name + '/'
    def program(key):
        return key == i.program.name or key.startswith(prefix)
    n.require(not rollback, _STALE)
    n.require(set(actual) <= set(before).union(_CYCLING)
              and all(program(key) or (key in actual and (key in _CYCLING or actual[key] == value))
                      for key, value in before.items()), _STALE)

def _activate(p, stage):
    # Windows rename cannot replace an existing destination.
    n.require(not os.path.lexists(p.instance), _STALE)
    stage.rename(p.instance)


def _resume(p):
    journal = p.data / '.restoring'
    record = _unseal(p, 'switch', journal)
    if record.get('kind') == 'external47':
        import recovery47
        return recovery47.resume_switch(p, record)
    frozen = _id(record['frozen'])
    branch = _folder(_folder(p.data / 'frozen') / frozen)
    old, stage = branch / 'source', branch / 'replacement'
    _, doc = _point(p, record['id'])
    n.require(n.hashof(doc) == record['point'], _BAD_POINT)
    if not os.path.lexists(old):
        # An interruption before the first rename leaves the original in place.
        n.require(_check(p.instance, True, True) == record['origin']
                  and _check(stage, True, True) == record['replacement']
                  and n.hashof(_tree(stage)) == record['target'], _STALE)
        with _stopped(p, record['version'], allow_runtime_damage=True) as (_, proof):
            n.require(proof == record['proof']
                      and n.hashof(_tree(p.instance, locked=True)) == record['source'], _STALE)
        p.instance.rename(old)
    n.require(_check(old, True, True) == record['origin']
              and n.hashof(_tree(old)) == record['source'], _STALE)
    if os.path.lexists(stage):
        n.require(_check(stage, True, True) == record['replacement']
                  and n.hashof(_tree(stage)) == record['target'], _STALE)
        _activate(p, stage)
    n.require(_check(p.instance, True, True) == record['replacement'], _STALE)
    expected = dict(doc['report'], generation=record['generation'])
    with _stopped(p, expected['version']) as (report, proof):
        n.require(record['proof'] == proof and all(expected[k] == v for k, v in report.items())
                  and n.hashof(_tree(p.instance, locked=True)) == record['target'], _STALE)
    n.require(_unseal(p, 'switch', journal) == record, _STALE)
    journal.rename(branch / 'completed')
    return dict(expected, frozen=frozen)


def resume(base):
    """Resume a journaled operation. Never adopt an occupied or changed destination."""
    with _exclusive(base, recovering=True) as p:
        return _resume(p)


def _switch(base, point_id, rollback):
    with _exclusive(base) as p:
        version = _version(p)
        source, doc = _point(p, point_id)
        n.require(not rollback and doc['report']['version']==version, _STALE)
        with _stopped(p, version, allow_runtime_damage=not rollback,
                      reverting=doc) as (report, proof):
            current = _tree(p.instance, locked=True)
            _check_change(p, doc['tree'], current, rollback)
            frozen = n.code()
            branch = _folder(p.data / 'frozen', True) / frozen
            n.win07.private(branch)
            stage = branch / 'replacement'
            target = _tree(source, stage)
            n.require(target == doc['tree'], _BAD_POINT)
            _overlay(stage, p.instance, target, current)
            n.require(_tree(stage) == target, _BAD_POINT)
            record = dict(id=point_id, point=n.hashof(doc), frozen=frozen, version=version,
                          target=n.hashof(target), proof=proof, generation=report['generation'],
                          origin=_check(p.instance, True, True), source=n.hashof(current),
                          replacement=_check(stage, True, True))
            n.put(branch / 'ready', _seal(p, 'switch', record))
            n.require(_unseal(p, 'switch', branch / 'ready') == record, _STALE)
            (branch / 'ready').rename(p.data / '.restoring')
        return _resume(p)


def restore(base, point_id):
    """Freeze the current instance, then restore to its now-empty bound path."""
    return _switch(base, point_id, False)
