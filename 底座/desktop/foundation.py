"""Shared workstation primitives and the separate synthetic host. No business dependency."""
from contextlib import contextmanager, suppress
from pathlib import Path
from threading import RLock
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
from install13 import data_home, installed
FORMAL_HOME = data_home(ROOT) if installed(ROOT) else None
sys.path.insert(0, str(ROOT/'core'/'app'))
import core152 as core
from keyring06 import dpapi

n = core.n
from .bay_roster import LABELS
FILES = {'ink': 'member.wrapped', 'yue': 'member-yue.wrapped', 'xi': 'member-xi.wrapped',
         'star': 'member-star.wrapped', 'owner': 'operator.wrapped'}


def _location(folder):
    """Common guard for the host's local module stores."""
    path = Path(folder)
    allowed = path == FORMAL_HOME if FORMAL_HOME else path == ROOT/'体验数据' or ROOT/'checks' in path.parents
    n.require(allowed and path == path.resolve(), '仅支持本版工作台或测试目录。')
    if path == FORMAL_HOME:
        n.node(path, True)
        n.node(path/'主库', True)
        n.node(path/'owner13.wrapped')
        n.require(not any(os.path.lexists(path/name) for name in ('pending13.wrapped','.importing203')),
                  '请先完成单机登记或导入。')
    return path


def _demo_location(folder):
    path = _location(folder)
    n.require(path != FORMAL_HOME and not any(os.path.lexists(path/item) for item in
                      ('主库', 'owner13.wrapped', 'pending13.wrapped')),
              '这里有单机库登记，请使用单机入口。')
    return path


def check_stopped(folder):
    state = core.inspect_store(_demo_location(folder)/'独立示例库')
    n.require(state.get('status') == 'stopped' and state.get('owner_proof'),
              '未核实合成库正常停服，请保留现场。')
    return True


def _enroll(host, owner, label, *, principal='agent', device_label=None):
    def act(op, **args):
        return owner.action(owner.call('/state'), op, args, n.code())

    invitation = act('invite')['id']
    card = next(x['card'] for x in owner.call('/state')['invitations'] if x['id'] == invitation)
    owner.call('/import', dict(card=card, profile=dict(name=label, alias='', bio='', color='blue')))
    member = act('approve', invitation=invitation)['id']
    device = act('device', member=member, label=device_label or label+'体验端', route='local',
                 principal=principal, channel='workbench')
    password = n.code()
    client = host.connect(owner.home)
    _, fp = client.authenticate('pair', password, ticket=device['code'])
    pending = owner.call('/state')['security']['pending']
    request = next(x for x in pending if x['device'] == device['id'])
    n.require(request['fingerprint'] == fp, '本机设备指纹不一致。')
    act('approveDevice', device=device['id'], id=request['id'])
    act('fileGrant', device=device['id'], room='mine', mode='write')
    return dict(site=client.site, member=member, device=device['id'], fp=fp, password=password)


class Foundation:
    """Never pass this host object or the operator's session to an extension."""
    formal = False

    def __init__(self, folder, owner):
        self.labels = LABELS.copy()
        self.members = {}
        self._folder = folder
        self._owner = owner
        self._lock = RLock()
        # Initial sample writes and module registration both advance the core sequence.
        self.module_write = RLock()
        self._closed = False

    def _binding(self, alias, value=None):
        if alias not in FILES:
            import re
            n.require(re.fullmatch('hx[0-9]{6}',alias),'合成账号编号无效。')
        path = self._folder/FILES.get(alias,'member-'+alias+'.wrapped')
        tag = n.blob(['desktop-synthetic-04', str(self._folder), self._owner.site, alias])
        if value is not None:
            n.put(path, dpapi(n.blob(value), tag))
        item = n.decode(dpapi(n.read(path), tag, True))
        n.require(self._owner.site == item['site'] and (value is None or value == item),
                  '合成身份封装与本库不一致。')
        return item

    def _login(self, client, alias):
        item = self._binding(alias)
        n.require(client.site == item['site'], '目标库不匹配。')
        mode, _ = client.authenticate('login', item['password'], fp=item['fp'])
        n.require(mode == ('owner' if alias == 'owner' else 'client'), '本机身份类型不符。')
        if alias != 'owner':
            state = client.call('/state')
            n.require(state['member'] == item['member'] and state['device'] == item['device'],
                      '本机成员与设备不一致。')

    def _list(self, client, alias):
        n.require(not self._closed, '底座已关闭。')
        if client.keys is not None:
            try:
                return client.call('/modules/list')
            except n.Refusal as ex:
                if ex.status != 401:
                    raise
        # Only revisit the read path; never repeat an uncertain write.
        self._login(client, alias)
        return client.call('/modules/list')

    def member(self, alias):
        with self._lock:
            n.require(alias in self.members, '没有这个本机成员。')
            client = self.members[alias]
            self._list(client, alias)
            return client

    def registration(self, module_id):
        with self._lock:
            result = self._list(self._owner, 'owner')
            n.require(result['api'] == 1, '底座接口版本不符。')
            return next((row for row in result['modules']
                         if row['manifest']['id'] == module_id), None)

    def _change(self, operation, manifest, row=None):
        args = dict(operation=operation)
        if row is None:
            args['manifest'] = manifest
        else:
            args.update(id=manifest['id'], revision=row['revision'])
        key = n.code()
        with self.module_write:
            result = self._owner.action(self._owner.call('/state'), 'module', args, key)
        receipt = self._owner.receipt('admin', key)
        current = self.registration(manifest['id'])
        n.require(current and current['manifest'] == manifest and
                  receipt['result'] == result == dict(id=manifest['id'], status=current['status'],
                                                     revision=current['revision']),
                  '登记结果与回执不符，请重新核对。')
        return current

    def install(self, manifest):
        """Bind an exact first-party manifest. No import, file or command from the registry."""
        with self._lock:
            n.require(type(manifest) is dict and type(manifest.get('id')) is str, '模块清单无效。')
            row = self.registration(manifest['id'])
            if row is None:
                row = self._change('register', manifest)
            n.require(n.blob(row['manifest']) == n.blob(manifest), '已有其他版本或能力清单，请先核对。')
            return row if row['status'] == 'enabled' else self._change('enable', manifest, row)

    def disable(self, module_id):
        with self._lock:
            row = self.registration(module_id)
            if row is None or row['status'] == 'disabled':
                return row
            return self._change('disable', row['manifest'], row)

    def add_account(self, alias, label, create=False):
        # The registry, not any client, chooses the account ID and owns the core session.
        with self._lock, self.module_write:
            if alias in self.members:return
            path=self._folder/('member-'+alias+'.wrapped')
            if not os.path.lexists(path):
                n.require(create and not getattr(self,'locked14',False),'缺少账号登记或管理界面尚未解锁。')
                self._list(self._owner,'owner')
                self._binding(alias,_enroll(self._host18,self._owner,alias.upper(),
                              device_label=alias.upper()+'本机端' if self.formal else None))
            client=self._host18.connect(self._profile18)
            self._login(client,alias)
            self.members[alias]=client
            self.labels={**self.labels,alias:label}

    def _close(self):
        with self._lock:
            self._closed = True
            for client in (*self.members.values(), self._owner):
                with suppress(Exception):
                    client.logout()
            self.members.clear()


@contextmanager
def open_base(folder, *, progress=None):
    """Create or reopen only the host's own example. Never auto-install an application."""
    folder = _demo_location(folder)
    if folder == ROOT/'体验数据' or not os.path.lexists(folder):
        n.private_folder(folder)
    else:
        n.node(folder, True)
    root = folder/'独立示例库'
    first = not os.path.lexists(root)
    if first:
        n.require(not any(os.path.lexists(folder/f) for f in FILES.values()),
                  '发现旧的合成登记，已停止建库。')
        pair = n.emergency()
        location = core.new_store(root, pair, pair)
    else:
        n.require(all((folder/f).is_file() for f in FILES.values()),
                  '体验成员或管理员登记不完整，请保留目录。')
        location = core.deploy46.paths(root)
    with core.running(root) as (host, owner):
        base = Foundation(folder, owner)
        try:
            if first:
                password = n.code()
                mode, fp = owner.authenticate('claim', password, name='示例管理员',
                                              ticket=host.command('code')['code'])
                n.require(mode == 'owner', '请核对合成库初始化状态。')
                base._binding('owner', dict(site=owner.site, fp=fp, password=password))
            for index, (alias, name) in enumerate(base.labels.items(), 1):
                if progress:progress(index,len(base.labels))
                if first:
                    base._binding(alias, _enroll(host, owner, name))
                client = host.connect(location.profile)
                base.members[alias] = client
                base._login(client, alias)
            n.require(len({c.call('/state')['member'] for c in base.members.values()}) == len(LABELS),
                      '合成身份重复。')
            from .accounts18 import Registry
            base._host18,base._profile18=host,location.profile
            base.accounts=Registry(base,first)
            yield base
        finally:
            base._close()
