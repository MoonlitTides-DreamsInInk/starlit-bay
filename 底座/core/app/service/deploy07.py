"""Offline installation, inspection and recovery. All mutations require local, exclusive ownership."""
import os
from contextlib import contextmanager
from pathlib import Path
import socket
import time
from hashlib import sha256

from storage import guard,node,read,put,blob,decode,Fence,code,Locked
from vault import root_path
from registry import Registered
from projects import validate
from watch07 import capacity
import win07

def free_port(port):
    guard(type(port) is int and (port==0 or 1024<=port<=65535),'端口需在 1024 到 65535 之间')
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        try:s.bind(('127.0.0.1',port))
        except OSError:raise Locked('本机端口不可用，未替换其他进程') from None
        return s.getsockname()[1]

def digest(raw):return sha256(raw).hexdigest()

def inventory(folder,files):
    # Reject additional files too, including shadow imports and stale bytecode.
    pending=[folder]
    expected=set(files)|{'modules'}
    while pending:
        base=pending.pop()
        node(base,True)
        for p in base.iterdir():
            name=p.relative_to(folder).as_posix()
            guard(name in expected,'部署目录有未登记项目，请停服核对')
            expected.remove(name)
            if name=='modules':pending.append(p)
            else:guard(digest(read(p))==files[name],'部署文件校验失败，请停服核对')
    guard(not expected,'部署文件不完整')

def copy_release(source,dest,files):
    dest.mkdir()
    (dest/'modules').mkdir()
    for k,h in files.items():
        b=read(source/k)
        guard(digest(b)==h,'发布文件已变化')
        put(dest/k,b)
    inventory(dest,files)
    win07.verify_private(dest)
    win07.verify_private(dest/'worker07.py')

class Instance:
    def __init__(self,root,files):
        self.root=root_path(root)
        win07.disk(self.root)
        self.ops=self.root/'ops'
        self.home=self.root/'vault'
        self.archive=self.root/'backup'
        self.program=self.root/'runtime'
        self.config=self.root/'deployment.json'
        self.lock=self.ops/'manager.lock'
        self.files=files
        self.release=digest(blob(files))

    def layout(self):
        for path in (self.root,self.ops):
            node(path,True)
            win07.verify_private(path,path==self.root)
        for path in (self.lock,self.config):
            node(path)
            win07.verify_private(path)

    def create(self,source,port,access,*,demo=False):
        guard(type(demo) is bool and not (demo and self.root==Path(self.root.anchor, 'DataCenter', 'LDC-Local', 'instance')),
              '正式目录不能创建演练实例')
        guard(port and port==free_port(port))
        guard(not os.path.lexists(self.root),'目标已存在，不会覆盖或补建')
        guard(capacity(self.root.parent) in ('ok','low'),'本地容量不足或读数不可用')
        win07.private(self.root)
        self.ops.mkdir()
        put(self.lock,b'LDC07')
        with self.exclusive(initial=True):
            copy_release(source,self.program,self.files)
            with Registered(self.home,True,self.archive,access=access,demo=demo) as store:
                record=dict(profile='core-152',site=store.head['site'],target=store.target,
                            release=self.release,host='127.0.0.1',port=port)
                put(self.config,store.pack('deployment07',record))
                self.configured(store)
            self.layout()
            with self.offline() as store:
                guard(self.diagnose(store)['state']=='clean')
        return self

    @contextmanager
    def exclusive(self,initial=False):
        if not initial:self.layout()
        fence=Fence(self.lock)
        try:yield fence
        finally:fence.close()

    def configured(self,store):
        d=store.unpack('deployment07',read(self.config))
        guard(type(d.get('port')) is int and 1024<=d['port']<=65535)
        guard(d==dict(profile='core-152',site=store.head['site'],target=store.target,
                      release=self.release,host='127.0.0.1',port=d['port']),'部署登记不符')
        return d['port']

    @contextmanager
    def offline(self,access=None):
        self.layout()
        for p in (self.root/'.vault.ldc06-control',self.archive):
            node(p,True)
            win07.verify_private(p)
        if os.path.lexists(self.home):
            node(self.home,True)
            win07.verify_private(self.home)
        with Registered(self.home,False,self.archive,access=access) as store:
            self.configured(store)
            yield store

    def plan(self,store):
        """Consider older bases only if they reconstruct the exact newest committed state."""
        h=store.current()
        for batch in sorted(h['backups'],key=lambda b:h['backups'][b]['number'],reverse=True):
            try:
                validate(store.rebuild(batch))
                return batch
            except (OSError,ValueError,Locked):continue
        raise Locked('所有快照都无法追至最新确认点，请保留现场')

    def diagnose(self,store):
        h=store.current()
        main=True
        try:
            d=store.confirm_owner(store.read(h['active']))
            validate(d)
            store.files.audit(d,h['active'])
        except Exception:main=False
        try:batch=self.plan(store)
        except Locked:batch=None
        state='blocked' if not batch else 'recover' if not main or h['phase']!='clean' else 'clean'
        return dict(state=state,main=main,dirty=h['phase']!='clean',candidate=bool(h['candidate']),
                    generation=h['generation'],seq=h['seq'],restrictions=h['w'],
                    batch=h['backups'][batch]['number'] if batch else None)

    def ready(self,store):
        h=store.current()
        guard(h['phase']=='clean','上次未正常停服，请运行 inspect 和 recover')
        guard(not h['candidate'],'有待确认的救援副本，请先执行 recover')
        guard(capacity(self.root) in ('ok','low'),'本地容量不足或读数不可用')
        inventory(self.program,self.files)
        win07.verify_private(self.program)
        batch=self.plan(store)
        return free_port(self.configured(store)),batch

    def restore(self,store,confirm):
        guard(store.ring.rescue,'异常恢复需要两份离线材料')
        before=self.diagnose(store)
        guard(before['state']=='recover' or (before['state']=='clean' and before['candidate']),
              '没有可执行的异常恢复，请先离线核对')
        batch=self.plan(store)
        ticket=store.stage(batch,validate)
        # The short-lived challenge is displayed only by the local operator console.
        if not confirm(before,ticket):return None
        store.promote(ticket,validate)
        after=self.diagnose(store)
        guard(after['state']=='clean' and after['seq']==before['seq'] and
              after['restrictions']==before['restrictions'] and not after['candidate'])
        return after

    def repair(self,source):
        """Restore exactly the pinned program bytes, keep the old tree for inspection."""
        with self.offline() as store:
            guard(self.configured(store))
            staging=self.root/('staged-'+code())
            copy_release(source,staging,self.files)
            if os.path.lexists(self.program):
                node(self.program,True)
                self.program.rename(self.root/('retired-'+code()))
            staging.rename(self.program)
            inventory(self.program,self.files)
