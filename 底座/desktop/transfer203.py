"""Owner-authorized, offline, whole-store migration into one unused installation.

Backups include business objects and any verified first-party module bundles
stored in the manual. They contain no login, device secret, recovery shares,
storage key or executable path. Verification never starts a bundled worker.
A destination is private and unavailable until all data has been read back.
"""
from contextlib import ExitStack, contextmanager
from functools import wraps
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from .foundation import ROOT, core, n
from . import identity13 as ids, recovery13 as media, vault203
from . import transfer_archive203 as archive, transfer_modules203 as modules
from .accounts18 import read_registry, valid_text
from .catalog import ARCHIVE, ROOM, SIDES
from .device18 import ACCOUNT, COLORS, ID, KEY, SCOPES
from .wake19 import HOSTS, LABELS
from storage import pairs
from install13 import VERSION

_FORMAT = 'hxw-business/1'
_MARKER = '.importing203'
_MODULES = {ROOM: ARCHIVE, **SIDES}
_BAD = '业务内容不完整、版本不支持或本机状态无法核对。请保留原库和备份。'
_USED = '仅可恢复到从未建库的新安装。已有目录、身份和数据不会被覆盖。'
_STOP = '请先核对原库并正常停服，完成待处理的本机恢复后再导出。'
_TOO_BIG = '迁移包的业务内容超过 512 MiB，未生成迁移包。'
_ABORT = '迁移未完成，新库未开放。请保留原库和迁移包，在新的独立安装重试。'


def _public(fn):
    @wraps(fn)
    def safe(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except vault203.VaultError as error:
            raise n.Problem(str(error)) from None
        except n.Problem:
            raise
        except Exception:
            raise n.Problem(_BAD) from None
    return safe


def _check(value):
    n.require(value, _BAD)


def _project(registry):
    """Omit the entire device table. Preserve delivery deduplication, never a claim."""
    wake = {}
    for alias, row in registry.get('wake19', {}).items():
        f = row['flight']
        held = {k: f[k] for k in ('id', 'kind', 'room', 'source', 'host')} if f else None
        wake[alias] = dict(since=row['since'], done=row['done'], failed=row['failed'], held=held)
    return dict(people=registry['people'], next=registry['next'], delivery=wake)


def _new_registry(old, data):
    _check(old['people'] == old['devices'] == {})
    new = dict(old, people=data['people'], next=data['next'])
    for alias, row in data['delivery'].items():
        held = row['held']
        flight = dict(held, device='', instance='', boot='', until=0) if held else None
        new.setdefault('wake19', {})[alias] = dict(mode='offline', flight=flight, recent=[],
              done=row['done'], failed=row['failed'], since=row['since'])
    return new


def _accounts(data):
    _check(set(data) == {'people', 'next', 'delivery'} and type(data['people']) is dict
           and type(data['next']) is int and 1 <= data['next'] <= 1000000)
    names = set()
    for alias, row in data['people'].items():
        _check(ACCOUNT.fullmatch(alias) and 0 < int(alias[2:]) < data['next']
               and set(row) == {'account', 'name', 'bio', 'color', 'scopes', 'created', 'frozen'}
               and row['account'] == alias and row['color'] in COLORS
               and type(row['created']) is int and type(row['frozen']) is bool)
        name = valid_text(row['name'], 18).casefold()
        valid_text(row['bio'], 96, True)
        _check(name not in names)
        names.add(name)
        scopes = row['scopes']
        _check(type(scopes) is list and 1 <= len(scopes) <= len(SCOPES) and set(scopes) <= set(SCOPES)
               and len(scopes) == len(set(scopes)))
    for alias, row in data['delivery'].items():
        _check(alias in data['people'] and set(row) == {'since', 'done', 'failed', 'held'}
               and (row['since'] is None or type(row['since']) is int)
               and type(row['failed']) is int and row['failed'] >= 0
               and all(ID.fullmatch(k) and (v == '' or ID.fullmatch(v)) for k, v in row['done'].items()))
        held = row['held']
        if held is not None:
            _check(set(held) == {'id', 'kind', 'room', 'source', 'host'}
                   and ID.fullmatch(held['id']) and held['id'] not in row['done']
                   and held['source'] in SIDES and held['kind'] in LABELS and held['host'] in HOSTS
                   and (held['room'] != 'all' or held['source'] == 'exchange' and held['kind'] == 'mention')
                   and re.fullmatch(r'(?:all|dm:(?:star|hx[0-9]{6}):(?:star|hx[0-9]{6})|(?:g-|project:)[a-f0-9]{32})',
                                    held['room']))
    return {'star', *data['people']}


def _validate(doc):
    _check(type(doc) is dict and set(doc) == {'format', 'accounts', 'modules', 'archives', 'desktop'}
           and doc['format'] == _FORMAT and type(doc['modules']) is dict
           and doc['modules'].keys() <= _MODULES.keys()
           and all(s in ('enabled', 'disabled') for s in doc['modules'].values())
           and (not doc['archives'] or ROOM in doc['modules']))
    aliases = _accounts(doc['accounts'])
    docs = archive.validate_records(doc['archives'], aliases)
    records = doc['desktop']
    modules.validate(records, aliases, docs, doc['modules'])
    slots = records['slots']
    people = doc['accounts']['people']
    return dict(accounts=len(people), frozen=sum(p['frozen'] for p in people.values()),
                messages=len(slots.get('exchange', {}).get('messages', ())),
                tasks=len(slots.get('collaboration', {}).get('tasks', {})),
                archives=sum(len(group) for group in docs.values()), memories=len(records['memories']),
                attachments=len(records['attachments']))


def _capture(p, password, *, new=False):
    """Run under the desktop lock. Recheck both the control head and module tree."""
    home = p.root.parent
    stamp = media._stamp(p)
    n.require(stamp.get('state') != 'restoring' and not core.deploy46.pending(p.root), _STOP)
    ids._complete(home)
    with core.deploy46._exclusive(p.root):
        point, witness, _ = media._heads(p)
        n.require(point == witness, _STOP)
        inst = n.registered_build(p.instance)
        with inst.exclusive(), inst.offline() as store:
            head = store.current()
            n.require(head['phase'] == 'clean' and not head['candidate']
                      and n.owner_snapshot(store)['status'] == 'stopped', _STOP)
            site = head['site']
            state = store.read(head['active'])
            tree = media._snapshot(home)
            n.require(stamp.get('state') != 'ready' or tree == stamp['tree'], _STOP)
            registry = read_registry(home, site)
            if new:
                _check(registry['devices'] == {} and all(row['mode'] == 'offline'
                       for row in registry.get('wake19', {}).values()))
                _check(not any(media._GRANTS.fullmatch(f.name) or f.name.startswith('terminal18-')
                               for f in home.iterdir()))
            accounts = _project(registry)
            aliases = _accounts(accounts)
            extensions = {}
            for mid, row in state['extensions'].items():
                _check(row['manifest'] == _MODULES[mid])
                extensions[mid] = row['status']
            records, bindings = archive.read(home, store, state, aliases, password)
            media._check_seals(home, tree, site)
            desktop = modules.read(home, site, tree, bindings)
            _check(tree == media._snapshot(home) and store.current() == head)
            return dict(format=_FORMAT, accounts=accounts, modules=extensions,
                        archives=records, desktop=desktop)


def _open(source, key, expected_sha256=None):
    payload, info = vault203.open_backup(source, key, expected_sha256=expected_sha256)
    return decode(payload, info)


def decode(payload, info):
    # The core decoder is intentionally limited to 32 MiB per control record.
    # A whole portable backup can contain many independently validated records.
    doc = json.loads(payload, object_pairs_hook=pairs)
    _check(n.blob(doc) == payload)
    del payload
    return doc, dict(info, counts=_validate(doc))


@_public
def export_backup(home, destination, recovery_key, password):
    """Read a stopped original under its own locks and publish only ciphertext."""
    home = ids._location(home)
    ids._password(password)
    key = vault203.normalize_recovery_key(recovery_key)
    n.require(not Path(destination).is_relative_to(home), '请将迁移包保存在独立目录。')
    with media._lock(home) as p:
        doc = _capture(p, password)
        counts = _validate(doc)
        payload = n.blob(doc)
        del doc
        n.require(len(payload) <= vault203.MAX_PAYLOAD, _TOO_BIG)
        info = vault203.export_backup(destination, payload, key)
        digest = sha256(payload).digest()
        del payload
        check, _ = vault203.open_backup(destination, key, expected_sha256=info['sha256'])
        _check(sha256(check).digest() == digest)
    return dict(info, counts=counts, message='加密迁移包已生成并解密读回。请将迁移密钥与文件分开保管。')


@_public
def verify_backup(source, recovery_key):
    """No original Windows profile, registration or destination is needed here."""
    _, report = _open(source, recovery_key)
    return dict(report, message='迁移包已解密并核对业务记录。仅可恢复到未建库的新安装，设备需重新申请。')


def _enroll(home, doc, name, password):
    """Fresh device proofs for internal workbench clients only, never assistant terminals."""
    with core.running(home/'主库') as (host, owner):
        base = ids._Local(home, owner, name, password)
        try:
            base._login(owner, 'owner')
            base._join(host, 'star')
            base._attach_accounts(host)
            for alias, row in doc['accounts']['people'].items():
                base.add_account(alias, row['name'], True)
            base.accounts.save(_new_registry(base.accounts.data, doc['accounts']))
            for mid, status in doc['modules'].items():
                base.install(_MODULES[mid])
                if status == 'disabled':
                    base.disable(mid)
            return owner.site
        finally:
            base._close()


def _restore(home, doc, pair, name, password, challenge, portable=None):
    ids._sealed(home, ids.PENDING, dict(name=name, portable=portable) if portable else dict(name=name))
    core.new_store(home/'主库', pair, pair)
    ids._initialize(home, password, True)
    site = _enroll(home, doc, name, password)
    aliases = {'star', *doc['accounts']['people']}
    bindings = archive.write(home, doc['archives'], aliases, password, challenge)
    modules.write(home, site, doc['desktop'], bindings, challenge)
    # Full logical equality includes disabled modules, read receipts, source
    # references, private history and immutable payloads, without old grants.
    with media._lock(home) as p:
        _check(_capture(p, password, new=True) == doc)


def _empty(home):
    home = ids._location(home)
    n.require(not os.path.lexists(home) and
              (home != ids.HOME or not os.path.lexists(ROOT/ids.CREATED)), _USED)
    return home


@contextmanager
def _pinned(path):
    """Pin the exact directory and its ancestors against Windows rename/reparse races."""
    with ExitStack() as handles:
        for parent in (*reversed(path.parents), path):
            handles.callback(vault203._close, vault203._handle(parent, folder=True))
            n.node(parent, True)
        _check(path.resolve(strict=True) == path)
        yield n.node(path, True)


def _create(home, doc, pair, name, password, portable=None):
    # The core binds the final path as well as its directory identity. Renaming
    # a staged store into place would invalidate those proofs. Reserve the final
    # path exclusively and publish only by removing a fail-closed marker.
    with _pinned(home.parent) as parent:
        _empty(home)
        n.win07.private(home)
        identity = n.node(home, True)
        marker = home/_MARKER
        challenge = n.code().encode()
        try:
            n.put(marker, challenge)
            with _pinned(home) as actual:
                _check(actual == identity)
                _restore(home, doc, pair, name, password, challenge, portable)
                _check(n.node(home, True) == identity and n.read(marker) == challenge)
                ids.bind_created(home)
                if home == ids.HOME and home.parent == ROOT:
                    n.put(ROOT/ids.CREATED, (VERSION + '\n').encode('ascii'))
                marker.unlink()
        except Exception:
            # Never delete or repurpose pre-existing content. External layouts
            # retain the blocked directory to preserve their registration.
            try:
                if ((home != ids.HOME or home.parent == ROOT)
                        and not (home == ids.HOME and os.path.lexists(ROOT/ids.CREATED))
                        and n.node(home.parent, True) == parent and n.node(home, True) == identity
                        and n.read(marker) == challenge):
                    home.rename(home.with_name('.import203-'+n.code()))
            except Exception:
                pass
            raise n.Problem(_ABORT) from None


@_public
def import_backup(home, source, recovery_key, pair, confirmation, name, password, *, expected_sha256, portable_code=None):
    """Confirm the previewed ciphertext again before reserving an unused installation."""
    home = _empty(home)
    ids.validate(name, password)
    n.require(type(pair) in (tuple, list) and type(confirmation) in (tuple, list)
              and len(pair) == 2 and tuple(pair) == tuple(confirmation) and all(type(x) is str for x in pair),
              '请按顺序核对新库的两份恢复码。')
    n.assist.recovery_key(pair)
    n.require(type(expected_sha256) is str and KEY.fullmatch(expected_sha256), '请先核验迁移包。')
    from . import portable101
    if portable_code is not None and len(recovery_key.replace(' ', '').replace('-', '')) <= 16:
        n.require(portable101.normalized(portable_code)==portable101.normalized(recovery_key), _BAD)
        doc, report = portable101.open_package(source, recovery_key, expected_sha256)
    else:
        doc, report = _open(source, recovery_key, expected_sha256)
    n.require(all(name.casefold() != p['name'].casefold() for p in doc['accounts']['people'].values()),
              '管理员显示名与已有成员重复，请另选显示名。')
    plan = None if portable_code is None else portable101.prepare(portable_code, pair)
    _create(home, doc, tuple(pair), name, password, plan)
    return dict(report, message='新库已恢复并逐项读回。请用新口令登录，重新核准设备。待归档内容需本人确认。')
