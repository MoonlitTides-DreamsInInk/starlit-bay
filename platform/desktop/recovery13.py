"""Cold media for one installed desktop. Restore only missing pieces, never a rollback.

The core's authenticated backup tracks its own writes. A second stop record
tracks the independent module files, even if a subsequent session deletes one.
Only a successful, matching restore can clear a pending restoration.
"""
from contextlib import closing, contextmanager
from functools import wraps
import os
from pathlib import Path
import re
from threading import Lock

from .foundation import ROOT, core, dpapi, n
from .errors import DeliveryError
from . import manualmedia104, member_memory120

_deploy = core.deploy46
_media = core.recovery47
_STAMP = 'desktop13.latest'
_PUBLISH = 'desktop203.publish'
_CONFLICT = '备份发布登记与现有记录不符，请保留原库及备份，勿覆盖或移除。'
_PENDING = 'pending13.wrapped'
_REGISTRY = 'accounts18.wrapped'
_MEDIA = re.compile(r'HXW-20-([a-f0-9]{32})')
_DYNAMIC = re.compile(r'(?:member|notice)-hx[0-9]{6}\.wrapped')
_GRANTS = re.compile(r'(?:link10-(?:ink|yue|xi|star|hx[0-9]{6})|resident14|service18|login102)\.wrapped')
_AREAS = {'记忆区': 'ldc-memory-v1', '资料附件': 'ldc-attachments-v1',
          '暂存区': 'ldc-staging-v1', '待归档': 'desktop-pending-1',
          '交流分段': 'bay-exchange-v2'}
_SLOTS = {'exchange.wrapped', 'collaboration.wrapped'}
_FILES = _SLOTS | {'notice-star.wrapped', 'archive-seeded.v1', _REGISTRY, manualmedia104.FILE,
                   member_memory120.FILE}
_BAD = '备份不完整、已变化或与原安装及 Windows 账户不符，请保留原件。'
_STALE = '请使用本库最近一次有效备份。禁止覆盖已有内容或把后续写入、撤权倒退。'
_WAIT = '上次恢复尚未完成，请选择同一份完整备份继续恢复。'
_PATH = '请选择已存在的独立本机备份目录，避开程序、数据目录和链接。'


def _public(fn):
    @wraps(fn)
    def safe(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (n.Locked, OSError, ValueError, TypeError, KeyError, DeliveryError) as error:
            raise n.Problem(_BAD) from error
    return safe


@contextmanager
def _lock(home):
    from .identity13 import HOME
    home = Path(home)
    n.require((home == HOME or ROOT/'checks' in home.parents)
              and '..' not in home.parts, '仅支持本版单机数据目录。')
    for parent in (*reversed(home.parents), home):
        n.node(parent, True)
    n.require(home.resolve(strict=True) == home and not os.path.lexists(home/_PENDING),
              '请先完成本版首次登记。')
    p = _deploy._load(home/'主库')  # Also usable while a core restore is journaled.
    path = p.data/'desktop13.lock'
    if not os.path.lexists(path):
        try:
            n.put(path, b'D13')
        except FileExistsError:
            pass
    try:
        fence = n.Fence(path)
    except n.Locked:
        raise n.Problem('单机工作台或维护操作正在运行，请先正常停服并退出。') from None
    with closing(fence):
        if os.path.lexists(p.data/_PUBLISH):
            n.require(_stamp(p).get('state') != 'restoring', _CONFLICT)
            with _deploy._exclusive(p.root):
                _advance(p)
        yield p
        fence.check()


def _stamp(p):
    path = p.data/_STAMP
    return _deploy._unseal(p, _STAMP, path) if os.path.lexists(path) else {}


def _first(path, raw):
    # Windows rename is a no-replace publication. A torn initial write can
    # leave an unrelated temporary file but never a partial signed record.
    temp = path.with_name('.writing-' + n.code())
    n.put(temp, raw)
    temp.rename(path)


def _record(p, data):
    path = p.data/_STAMP
    raw = _deploy._seal(p, _STAMP, data)
    if os.path.lexists(path):
        n.put(path, raw, replace=True)
    else:
        _first(path, raw)
    n.require(_stamp(p) == data, _BAD)


def _finish_run(p):
    """Reconcile the original core only, inside this installation's desktop lock.

    Never replay a module operation or change its freshness record. A restore
    in progress owns the instance until its matching media journal completes.
    """
    n.require(_stamp(p).get('state') != 'restoring' and not _deploy.pending(p.root), _WAIT)
    return core.reconcile_interrupted(p.root)


@_public
def prepare_start(home):
    """Cold console entry. A status query by itself never recovers or starts a host."""
    with _lock(home) as p:
        repaired = _finish_run(p)
        stamp = _stamp(p)
        if stamp.get('state') == 'ready':
            n.require(_snapshot(p.root.parent) == stamp['tree'],
                      '模块文件缺失或变化，请先核验最近的完整备份。')
        return repaired


def _directory(p, folder, *, create=False):
    path = Path(folder)
    # Keep cold media off the production drive, including for installations
    # there. Disposable checks also keep their media inside this build.
    n.require(path.drive.upper() != 'S:' and
              not path.is_relative_to(p.root.parent) and
              ((ROOT/'checks' in path.parents) if ROOT/'checks' in p.root.parents
               else not path.is_relative_to(ROOT))
              and not any(re.fullmatch(r'(?:LDC-1[34]|HXW-20)-[a-f0-9]{32}', x.name, re.I)
                          for x in (path, *path.parents) if create or x != path), _PATH)
    return _media._location(p, path, create=create)


def _paths(folder, *, strict=False):
    """Only committed store files. No cache, scratch file or assistant lease."""
    from .identity13 import FILES
    names = _FILES | set(FILES.values())
    for path in folder.iterdir():
        if path.name in names or _DYNAMIC.fullmatch(path.name):
            yield path
        elif path.name in _AREAS:
            _deploy._folder(path)
            for child in path.iterdir():
                if (re.fullmatch('[a-f0-9]{64}', child.stem) and
                        (child.suffix == '.wrapped' or
                         (path.name == '资料附件' and child.suffix == '.links'))):
                    yield child
                else:
                    n.require(not strict and child.suffix not in ('.wrapped', '.links'), _BAD)
        else:
            # Ignore live runtime entries and terminal keys in the installation.
            # The backup side must contain nothing except committed business data.
            n.require(not strict, _BAD)


def _snapshot(folder, *, target=None, strict=False):
    tree = {}
    for path in _paths(folder, strict=strict):
        key = path.relative_to(folder).as_posix()
        dst = None if target is None else target/key
        if dst is not None and dst.parent != target:
            n.private_folder(dst.parent)
        # Never stage the live device registry. A separately sealed copy with
        # invalidated grants is written after checking the current installation.
        tree[key] = _deploy._transfer(path, None if key == _REGISTRY else dst, None)
    return tree


def _check_seals(home, tree, site):
    """Before publishing media, check that independent sealed stores open here."""
    from .accounts18 import read_registry
    from .exchange20 import verify_tree
    registry = read_registry(home, site)
    expected = {'member-' + a + '.wrapped' for a in registry['people']}
    n.require(_REGISTRY in tree and expected == {k for k in tree if k.startswith('member-')}, _BAD)
    verify_tree(home, site, tree)
    if manualmedia104.FILE in tree:
        manualmedia104.project(home, site, tree[manualmedia104.FILE], {'star', *registry['people']})
    if member_memory120.FILE in tree:
        member_memory120.project(home, site, tree[member_memory120.FILE], {'star', *registry['people']})
    for name in tree:
        path = home/name
        if path.parent.name == '交流分段':
            continue  # verified against the exchange index by verify_tree
        if path.parent.name in _AREAS:
            tag = n.blob([_AREAS[path.parent.name], str(home), site]) + path.stem.encode()
        elif name in _SLOTS:
            tag = n.blob(['suite-1', site, str(home), path.stem])
        elif name.startswith('notice-'):
            tag = n.blob(['desktop-notice-v1', str(home), site]) + path.stem[7:].encode()
        else:
            continue  # identity13.check_stopped validates the account records.
        n.require(bool(dpapi(n.read(path), tag, True)), _BAD)


def _dormant(home, side, site):
    """Save a recovery-only registry. No active terminal key reaches the media."""
    from .accounts18 import read_registry, inactive_registry
    from .device18 import read_file, tag, write_file
    cold = inactive_registry(read_registry(home, site))
    n.require(all(r['state'] not in ('active', 'pending') and not r.get('key')
                  for r in cold['devices'].values()), _BAD)
    context = tag(home, 'registry/' + site)
    path = side/_REGISTRY
    write_file(path, cold, context)
    n.require(read_file(path, context) == cold, _BAD)
    return _deploy._transfer(path, None, None)


def _live(doc):
    return {**doc['tree'], _REGISTRY: doc['original']}


# All independent stores publish in the desktop host, including writes
# requested by a side worker. Each home has one fenced lifetime. Its first
# writer must persist and read back the invalidation *before* publication.
# The core has a separate authenticated write tracker.
_armed = {}
_commit_lock = Lock()


def before_commit(home):
    """Call before publishing or deleting a backed-up module file, not a temp."""
    with _commit_lock:
        if home in _armed:
            p, stamp = _armed[home]
            n.require(_stamp(p) == stamp, _STALE)
            _record(p, dict(stamp, state='changed'))
            del _armed[home]


@contextmanager
def session(home):
    """Surround the whole formal server lifetime, including all module shutdowns."""
    from .identity13 import check_stopped
    with _lock(home) as p:
        _finish_run(p)
        check_stopped(p.root.parent)
        stamp = _stamp(p)
        if stamp.get('state') != 'ready':
            yield
            return
        # Opening a clean session is not a write. Keep the signed point
        # ready across an interruption until a module is about to commit.
        home = p.root.parent
        n.require(_snapshot(home) == stamp['tree'],
                  '停服后模块文件缺失或变化，请先核验最近的完整备份。')
        with _commit_lock:
            n.require(home not in _armed, _STALE)
            _armed[home] = p, stamp
        try:
            yield
        finally:
            # Do not re-enable an invalidated point on equality: even a
            # newly written file could subsequently disappear entirely.
            with _commit_lock:
                untouched = _armed.pop(home, None)
            if untouched and _snapshot(home) != stamp['tree']:
                _record(p, dict(stamp, state='changed'))


def _read(p, folder):
    root = _deploy._folder(_directory(p, folder))
    match = _MEDIA.fullmatch(root.name)
    n.require(match, _BAD)
    uid = match.group(1)
    inner = root/('LDC-48-' + uid)
    side = _deploy._folder(root/'modules')
    n.require({x.name for x in root.iterdir()} == {'modules', 'seal', inner.name}, _BAD)
    doc = _deploy._unseal(p, 'desktop20-' + uid, root/'seal')
    n.require(doc['id'] == uid and re.fullmatch('[a-f0-9]{64}', doc['original'])
              and _REGISTRY in doc['tree'] and _snapshot(side, strict=True) == doc['tree'], _BAD)
    return doc, inner, side


def _status(p, doc, inner):
    reason = None
    stamp = _stamp(p)
    resume = stamp.get('state') == 'restoring'
    matched = (stamp.get('state') in ('ready', 'restoring') and
               stamp.get('id') == doc['id'] and stamp.get('tree') in (_live(doc), doc['tree']))
    actual = _snapshot(p.root.parent)
    missing = doc['tree'].keys() - actual.keys()
    # Only the transition already admitted by a signed restore journal may
    # substitute the dormant registry for the original one.
    unchanged = matched and (actual.items() <= stamp['tree'].items() or
                             resume and actual.items() <= doc['tree'].items())
    if _deploy.pending(p.root):
        # The core cannot verify an instance halfway through activation.
        # Verify the media independently, then resume only its signed journal.
        n.require(unchanged and resume, _WAIT)
        journal = _deploy._unseal(p, 'switch', p.data/'.restoring')
        _, data = _media._read(p, inner)
        n.require(journal.get('kind') == 'external47' and journal['report']['id'] ==
                  data['report']['id'] == doc['id'], _WAIT)
        current, mode = True, 'resume'
    else:
        if not resume:
            _finish_run(p)
        report = core.verify(p.root, inner)
        n.require(report['media_verified'] and report['id'] == doc['id'], _BAD)
        reason = report.get('reason')
        current = unchanged and report['current']
        mode = report['mode'] if current else 'stale'
        if mode == 'present' and (missing or resume):
            mode = 'resume' if resume else 'modules'
    result = dict(id=doc['id'], media_verified=True, files=len(doc['tree']),
                  current=current, mode=mode, eligible=current and mode != 'present')
    if not current and reason == 'unconfirmed-registration':
        result['reason'] = 'unconfirmed-registration'
    return result


def _heads(p):
    """Digests of the signed core point, its independent witness and the module point."""
    mark, witness = p.profile/_media._MARK, p.data/_media._WITNESS
    return [n.hashof(_deploy._unseal(p, 'latest47', mark)) if os.path.lexists(mark) else None,
            _deploy._unseal(p, 'witness47', witness) if os.path.lexists(witness) else None,
            n.hashof(_stamp(p))]


def _advance(p):
    """Finish a verified publication under both locks. Never undo any change.

    Only a prefix of this specific three-record commit may have reached disk.
    Missing live modules can be repaired later, with both recovery shares.
    """
    path = p.data/_PUBLISH
    journal = _deploy._unseal(p, _PUBLISH, path)
    old, point, stamp = journal['previous'], journal['point'], journal['stamp']
    n.require(point['state'] == stamp['state'] == 'ready' and
              point['point']['report']['id'] == stamp['id'] and
              len(old) == 3 and old[0] == old[1], _CONFLICT)
    digest = n.hashof(point)
    target = [digest, digest, n.hashof(stamp)]
    actual = _heads(p)
    n.require(any(actual == target[:i] + old[i:] for i in range(4)) and
              _snapshot(p.root.parent).items() <= stamp['tree'].items(), _CONFLICT)
    if actual[:2] != target[:2]:
        _media._record(p, point)
    if actual[2] != target[2]:
        _record(p, stamp)
    n.require(_heads(p) == target, _CONFLICT)
    path.unlink()


def _publish(p, folder, doc, tree, previous):
    """No registration changes before the complete, published directory passes."""
    with _deploy._exclusive(p.root):
        data, inner, _ = _read(p, folder)
        _, sealed = _media._read(p, inner)
        with _deploy._stopped(p, _deploy._CURRENT) as (status, proof):
            n.require(data == doc and sealed['report']['id'] == doc['id'] and
                      sealed['proof'] == proof and
                      all(sealed['report'][k] == v for k, v in status.items()) and
                      _snapshot(p.root.parent) == tree and _heads(p) == previous, _BAD)
        # This authenticated local intent is the commit decision. It contains
        # no path to removable media and is durable before changing either side.
        journal = dict(previous=previous, point=_media._new_point(sealed),
                       stamp=dict(id=doc['id'], tree=tree, state='ready'))
        _first(p.data/_PUBLISH, _deploy._seal(p, _PUBLISH, journal))
        _advance(p)


def _backup_locked(p, destination):
    """Shared by a manual backup and an already fenced automatic cold stop."""
    from .identity13 import check_stopped
    _finish_run(p)
    home = p.root.parent
    check_stopped(home)
    parent = _directory(p, destination, create=True)
    previous = _heads(p)
    n.require(previous[0] == previous[1], _CONFLICT)
    stage = parent/('.desktop20-' + n.code())
    n.win07.private(stage)
    side = n.private_folder(stage/'modules')
    tree = _snapshot(home, target=side)
    stamp = _stamp(p)
    n.require(stamp.get('state') != 'ready' or stamp['tree'] == tree, _STALE)
    site = core.inspect_store(p.root)['site']
    _check_seals(home, tree, site)
    media_tree = {**tree, _REGISTRY: _dormant(home, side, site)}
    n.require(media_tree == _snapshot(side, strict=True) and tree == _snapshot(home), _BAD)
    uid = _media.create(p.root, stage, prepare_only=True)['id']
    doc = dict(id=uid, tree=media_tree, original=tree[_REGISTRY])
    n.put(stage/'seal', _deploy._seal(p, 'desktop20-' + uid, doc))
    folder = parent/('HXW-20-' + uid)
    stage.rename(folder)
    _publish(p, folder, doc, tree, previous)
    return folder


@_public
def backup(home, destination):
    """Publish a fresh, verified cold copy. Retry unfinished registration first."""
    with _lock(home) as p:
        return _backup_locked(p, destination)


@_public
def verify(home, folder):
    """Media integrity, whether still current, and whether anything can be restored."""
    with _lock(home) as p:
        doc, inner, _ = _read(p, folder)
        return _status(p, doc, inner)


def _fill(home, side, doc, expected):
    tree = doc['tree']
    actual = _snapshot(home)
    n.require(actual.items() <= expected.items() or actual.items() <= tree.items(), _STALE)
    if _REGISTRY in actual and actual[_REGISTRY] != tree[_REGISTRY]:
        # Only this one record can change when repairing another file. Its
        # preimage must be exactly the active registry from the latest cold stop.
        path = home/_REGISTRY
        data = n.read(side/_REGISTRY)
        from hashlib import sha256
        n.require(sha256(data).hexdigest() == tree[_REGISTRY] and
                  _deploy._transfer(path, None, None) == expected[_REGISTRY] == doc['original'], _STALE)
        n.put(path, data, replace=True)
    for name in sorted(tree.keys() - actual.keys()):
        target = home/name
        if target.parent != home:
            n.private_folder(target.parent)
        temp = target.with_name('.recover13-' + n.code())
        n.require(_deploy._transfer(side/name, temp, None) == tree[name] ==
                  _deploy._transfer(temp, None, None), _BAD)
        # On Windows rename fails if a new file appeared in the meantime.
        temp.rename(target)
    n.require(_snapshot(home) == tree, _BAD)


@_public
def restore(home, folder, pair):
    """Require both original codes even if only a module file is missing."""
    from .identity13 import check_stopped
    with _lock(home) as p:
        home = p.root.parent
        doc, inner, side = _read(p, folder)
        status = _status(p, doc, inner)
        n.require(status['eligible'], _STALE)
        _, data = _media._read(p, inner)
        _media._authorize(inner, data['info'], pair)
        stamp = _stamp(p)
        _record(p, dict(stamp, state='restoring'))
        for path in home.iterdir():
            if _GRANTS.fullmatch(path.name):
                n.node(path)
                path.unlink()
        if _deploy.pending(p.root):
            _deploy.resume(p.root)
        elif status['mode'] in ('missing', 'registration'):
            core.restore(p.root, inner, pair)
        _fill(home, side, doc, stamp['tree'])
        check_stopped(home)
        _check_seals(home, doc['tree'], core.inspect_store(p.root)['site'])
        n.require(core.verify(p.root, inner)['current'] and
                  not any(_GRANTS.fullmatch(path.name) for path in home.iterdir()), _BAD)
        _record(p, dict(id=doc['id'], tree=doc['tree'], state='ready'))
        result = _status(p, doc, inner)
        n.require(result['mode'] == 'present' and result['current'], _BAD)
        return result

