"""First-use enrollment and password-gated local workbench, separate from the lab."""
from contextlib import contextmanager
from pathlib import Path
import os
import re

from .foundation import Foundation, FORMAL_HOME, ROOT, core, n, dpapi, _enroll
from .recovery13 import before_commit
from install13 import CREATED, _created, data_home
from keyring06 import password as _valid_password
from registry import text as _valid_name

HOME = FORMAL_HOME or ROOT / '单机数据'
FILES = {a: a + '13.wrapped' for a in ('owner', 'star')}
PENDING = 'pending13.wrapped'
_BOUND = '单机登记与这份主库不匹配，请保留原目录。'
_INCOMPLETE = '首次登记尚未完成，请保留现场。不能覆盖已有成员或重新建库。'


def _location(home):
    home = Path(home)
    allowed = home == HOME == data_home(ROOT) if FORMAL_HOME else ROOT / 'checks' in home.parents
    n.require(allowed
              and not any(p in ('.', '..') or p.endswith((' ', '.')) or ':' in p
                          for p in home.parts[1:]), '请使用这份工作台的单机目录。')
    for path in reversed(home.parents):
        n.node(path, True)
    if os.path.lexists(home):
        n.node(home, True)
        n.win07.verify_private(home, True)
        n.require(not any(os.path.lexists(home / f) for f in
                          ('独立示例库', 'member.wrapped', 'operator.wrapped', 'ink13.wrapped',
                           'yue13.wrapped', '.importing203')), _BOUND)
    return home


def bind_created(home):
    """Bind a freshly created external library to this installation, including its file identity."""
    if FORMAL_HOME and HOME.parent != ROOT:
        n.require(Path(home) == HOME and not os.path.lexists(ROOT/CREATED), _BOUND)
        n.put(ROOT/CREATED, _created(HOME))
        n.require(data_home(ROOT) == HOME, _BOUND)


def _password(password):
    try:
        _valid_password(password)
    except ValueError:
        raise n.Problem('请使用 15 至 128 个字符的口令，不能全为空白或含控制符。') from None


def validate(name, password):
    try:
        _valid_name(name).encode()
    except ValueError:
        raise n.Problem('请填写 1 至 24 字的显示名，去掉首尾空格和特殊控制符。') from None
    _password(password)
    return True


def _sealed(home, file, value=None):
    path = home / file
    tag = n.blob(['desktop-personal-13', os.path.normcase(str(home)), file])
    if value is not None:
        n.put(path, dpapi(n.blob(value), tag))
    data = n.decode(dpapi(n.read(path), tag, True))
    n.require(type(data) is dict and (value is None or data == value), _BOUND)
    return data


def _file(alias):
    if alias in FILES:
        return FILES[alias]
    n.require(isinstance(alias, str) and re.fullmatch('hx[0-9]{6}', alias), _BOUND)
    return 'member-' + alias + '.wrapped'


def _read(home, site, alias):
    value = _sealed(home, _file(alias))
    expected = {'site', 'fp', 'name'} if alias == 'owner' else {
        'site', 'fp', 'member', 'device', 'password'}
    if alias == 'owner' and 'backup101' in value:
        n.require(type(value['backup101']) is str and re.fullmatch('[a-f0-9]{64}', value['backup101']), _BOUND)
        expected.add('backup101')
    n.require(set(value) == expected and value['site'] == site, _BOUND)
    return value


def _offline(home):
    state = core.inspect_store(home / '主库')
    n.require(state.get('status') == 'stopped' and state.get('owner_proof')
              and state.get('usage') == 'local', '请先核实这份单机库已认领并正常停服。')
    return state['site']


def _complete(home):
    from .accounts18 import read_registry
    site = _offline(home)
    aliases = [*FILES, *read_registry(home, site)['people']]
    rows = [_read(home, site, alias) for alias in aliases]
    n.require(len({x['fp'] for x in rows}) == len(rows)
              and len({x['device'] for x in rows[1:]}) == len(rows) - 1
              and len({x['member'] for x in rows[1:]}) == len(rows) - 1, _BOUND)
    return True


def has_accounts(home):
    from .accounts18 import read_registry
    return bool(read_registry(home, _offline(home))['people'])


def check_stopped(home):
    home = _location(home)
    n.require(not os.path.lexists(home / PENDING), _INCOMPLETE)
    return _complete(home)


def status(home):
    """Neither start the host nor turn damage into an offer to initialize."""
    try:
        home = _location(home)
        if not os.path.lexists(home):
            return 'empty'
        if os.path.lexists(home / PENDING):
            _sealed(home, PENDING)
            return 'pending'
        check_stopped(home)
        return 'stopped'
    except Exception:
        return 'blocked'


class _Local(Foundation):
    formal = True

    def __init__(self, home, owner, name, password):
        super().__init__(home, owner)
        self.labels = {'star': name}
        self._session_password = password

    def _binding(self, alias, value=None):
        n.require(not self._closed, '单机工作台已退出，请重新登录。')
        if value is not None:
            n.require(alias not in FILES and value['site'] == self._owner.site, _BOUND)
            before_commit(self._folder)
            _sealed(self._folder, _file(alias), value)
        return _read(self._folder, self._owner.site, alias)

    def _attach_accounts(self, host, first=False):
        from .accounts18 import Registry
        self._host18, self._profile18 = host, self._owner.home
        self.accounts = Registry(self, first)

    def _login(self, client, alias):
        if alias != 'owner':
            return super()._login(client, alias)
        row = self._binding('owner')
        mode, fp = client.authenticate('login', self._session_password, fp=row['fp'])
        n.require(mode == 'owner' and fp == row['fp']
                  and client.call('/state')['owner'] == row['name'], _BOUND)

    def _close(self):
        self._session_password = None
        super()._close()

    def _join(self, host, alias):
        client = host.connect(self._owner.home)
        self.members[alias] = client
        self._login(client, alias)

    def _enroll_missing(self, host):
        # Resume at whole-member boundaries only. Never replay an uncertain
        # invitation, approval, pairing, or grant left by an interrupted run.
        state = self._owner.call('/state')
        present = [a for a in self.labels if os.path.lexists(self._folder / FILES[a])]
        records = [self._binding(a) for a in present]
        n.require(present == list(self.labels)[:len(present)]
                  and len(state['invitations']) == len(present)
                  and all(r['stage'] == 'accepted' for r in state['invitations'])
                  and {r['id'] for r in state['members']} == {r['member'] for r in records}
                  and {r['id'] for r in state['devices']} == {r['device'] for r in records}
                  and all(r['state'] == 'bound' for r in state['devices']), _INCOMPLETE)
        for alias, label in self.labels.items():
            if alias not in present:
                record = _enroll(host, self._owner, label, principal='human', device_label='本人工作台')
                _sealed(self._folder, FILES[alias], record)
            self._join(host, alias)


def _initialize(home, password, first, *, fresh_public140=False):
    pending = _sealed(home, PENDING)
    name = pending['name']
    validate(name, password)
    if not first:
        n.require(os.path.lexists(home / FILES['owner']), _INCOMPLETE)
        n.require(_read(home, _offline(home), 'owner')['name'] == name, _BOUND)
    with core.running(home / '主库') as (host, owner):
        base = _Local(home, owner, name, password)
        try:
            if first:
                mode, fp = owner.authenticate('claim', password, name=name,
                                              ticket=host.command('code')['code'])
                n.require(mode == 'owner', _INCOMPLETE)
                # Save only the owner's identifier. Even the protected registration
                # never contains the password, a remember token, or recovery codes.
                identity = dict(site=owner.site, fp=fp, name=name)
                if 'portable' in pending:
                    from hashlib import sha256
                    identity['backup101'] = sha256(n.blob(pending['portable'])).hexdigest()
                _sealed(home, FILES['owner'], identity)
            else:
                base._login(owner, 'owner')
            base._enroll_missing(host)
            base._attach_accounts(host, first=not os.path.lexists(home / 'accounts18.wrapped'))
            if fresh_public140:
                # Import calls _initialize directly. Only an explicitly new
                # public installation starts without mandatory confirmation.
                from .member_memory120 import initialize_pending
                initialize_pending(home, owner.site, base.labels)
        finally:
            base._close()
    _complete(home)
    if 'portable' in pending:
        from . import portable101
        portable101.register(home, pending['portable'])
    (home / PENDING).unlink()
    return True


def create(home, pair, confirmation, name, password, *, portable=None):
    """The owner claims this installation. Assistants join only after separate approval."""
    home = _location(home)
    validate(name, password)
    n.require(type(pair) in (tuple, list) and type(confirmation) in (tuple, list)
              and len(pair) == 2 and tuple(pair) == tuple(confirmation)
              and all(type(v) is str for v in pair), '请按顺序核对两份恢复材料。')
    n.assist.recovery_key(pair)
    n.require(not os.path.lexists(home), '目录已经存在，请勿重新初始化。')
    n.win07.private(home)  # exclusive creation, never adopt an old or empty folder
    bind_created(home)
    _sealed(home, PENDING, dict(name=name, portable=portable) if portable else dict(name=name))
    core.new_store(home / '主库', tuple(pair), tuple(confirmation))
    return _initialize(home, password, True, fresh_public140=True)


def finish_pending(home, password):
    home = _location(home)
    n.require(os.path.lexists(home / PENDING), '没有待完成的首次登记。')
    return _initialize(home, password, False)


@contextmanager
def open_formal(home, password):
    """No member connection or business object before a successful owner login."""
    from . import recovery13
    home = _location(home)
    _password(password)
    with recovery13.session(home), core.running(home / '主库') as (host, owner):
        name = _read(home, owner.site, 'owner')['name']
        base = _Local(home, owner, name, password)
        try:
            base._login(owner, 'owner')
            for alias in base.labels:
                base._join(host, alias)
            base._attach_accounts(host)
            yield base
        finally:
            base._close()
