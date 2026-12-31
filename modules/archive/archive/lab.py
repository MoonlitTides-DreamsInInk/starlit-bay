"""Isolated synthetic household. No caller-provided paths or production discovery."""
from contextlib import contextmanager
from pathlib import Path
import os
from bridge import ROOT, core, n, mount, check, Unavailable
from records import Archive
from profiles import LABELS
from keyring06 import dpapi

def action(a,op,**args):
    return a.action(a.call('/state'),op,args,n.code())

def enroll(host,admin,label,*,principal='human'):
    inv=action(admin,'invite')['id']
    card=next(r['card'] for r in admin.call('/state')['invitations'] if r['id']==inv)
    admin.call('/import',dict(card=card,profile=dict(name=label,alias='',bio='',color='blue')))
    mid=action(admin,'approve',invitation=inv)['id']
    dev=action(admin,'device',member=mid,label=label+'体验端',route='local',principal=principal,channel='workbench')
    c=host.connect(admin.home)
    password=n.code()
    _,fp=c.authenticate('pair',password,ticket=dev['code'])
    pair=next(r for r in admin.call('/state')['security']['pending'] if r['device']==dev['id'])
    check(fp==pair['fingerprint'])
    action(admin,'approveDevice',device=dev['id'],id=pair['id'])
    action(admin,'fileGrant',device=dev['id'],room='mine',mode='write')
    return dict(fp=fp,password=password,device=dev['id'],member=mid,site=c.site)

def login(host,loc,binding):
    c=host.connect(loc.profile)
    check(c.site==binding['site'])
    mode,_=c.authenticate('login',binding['password'],fp=binding['fp'])
    check(mode=='client' and c.call('/state')['member']==binding['member'] and c.call('/state')['device']==binding['device'])
    return Archive(c)

def fixture(ar):
    return

class Household:
    """Only the host can select an already paired, independent synthetic member."""
    def __init__(self):
        self.members = {}
        self.labels = LABELS.copy()

    def close(self):
        for ar in self.members.values():
            try:
                ar.v.c.logout()
            except Exception:
                pass
        self.members.clear()


def _secondary(ar, alias):
    return


@contextmanager
def household(folder, *, seed=True):
    folder = Path(folder)
    check(folder.resolve() == folder and folder.is_dir() and
          (folder == ROOT/'体验数据' or folder.is_relative_to(ROOT/'checks')))
    root = folder/'独立示例库'
    pool = Household()
    files = {alias: folder/('member.wrapped' if alias == 'ink' else f'member-{alias}.wrapped')
             for alias in pool.labels}
    first = not os.path.lexists(root)
    if first:
        check(not any(os.path.lexists(f) for f in files.values()), '存在旧的示例设备登记，已停止。')
        pair = n.emergency()
        loc = core.new_store(root, pair, pair)
    else:
        loc = core.deploy46.paths(root)
        check(all(f.is_file() for f in files.values()),
              '示例设备登记不完整。请保留现场，另解压一份体验包。')
    with core.running(root) as (host, admin):
        try:
            if first:
                admin.authenticate('claim', n.code(), name='示例管理员', ticket=host.command('code')['code'])
                mount(admin, 'enable', mount(admin, 'register', None))
            for alias, label in pool.labels.items():
                context = n.blob(['archive-synthetic-02', str(root), alias])
                if first:
                    binding = enroll(host, admin, label, principal='agent')
                else:
                    binding = n.decode(dpapi(n.read(files[alias]), context, True))
                ar = login(host, loc, binding)
                ar._lab_alias = alias
                pool.members[alias] = ar
                if first:
                    if seed:
                        if alias == 'ink':
                            fixture(ar)
                        else:
                            _secondary(ar, alias)
                    n.put(files[alias], dpapi(n.blob(binding), context))
            if first:
                admin.logout()
            check(len({x.v.member for x in pool.members.values()}) == len(pool.labels))
            check(len({x.v.ns for x in pool.members.values()}) == len(pool.labels))
            yield pool
        finally:
            pool.close()


@contextmanager
def sandbox(folder, *, seed=True):
    """Compatibility entry for the original one-window integration checks."""
    with household(folder, seed=seed) as pool:
        yield pool.members['ink']
