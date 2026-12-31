"""Single-writer store with sealed control history and mirrored immutable objects. No socket, business credentials or Core needed for rescue."""
from contextlib import contextmanager, closing
from hashlib import sha256
from pathlib import Path
import hmac
import json
import os
import re
import secrets
import sqlite3
import stat
import time

ROOT=Path(__file__).resolve().parent
DEFAULT=ROOT/'sample-vault-06'
FORMAT='ldc.integration.06'
LIMIT=32*1024*1024
LAB=object()  # Isolated legacy tests only. No CLI or HTTP profile selection.


class Locked(RuntimeError):
    pass


def guard(ok,why='证据不完整，保持关闭'):
    if not ok:raise Locked(why)


def blob(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def hashof(value):
    return sha256(blob(value)).hexdigest()


def code():
    return secrets.token_hex(16)


def identifier(value):
    guard(isinstance(value,str) and re.fullmatch('[a-f0-9]{32}',value),'编号格式错误')
    return value


def pairs(items):
    data=dict(items)
    guard(len(items)==len(data))
    return data


def decode(b):
    guard(isinstance(b,bytes) and 0<len(b)<=LIMIT)
    value=json.loads(b,object_pairs_hook=pairs)
    guard(blob(value)==b,'记录编码不一致')
    return value


def node(path,folder=False):
    s=path.lstat()
    guard(not getattr(s,'st_file_attributes',0)&0x400 and not stat.S_ISLNK(s.st_mode),'禁止链接或重解析点')
    guard(stat.S_ISDIR(s.st_mode) if folder else stat.S_ISREG(s.st_mode) and s.st_nlink==1,'文件类型错误')
    return s.st_dev,s.st_ino


def read(path):
    node(path)
    with path.open('rb') as f:
        raw=f.read(LIMIT+1)
    guard(0<len(raw)<=LIMIT)
    return raw


def sync_dir(p):
    if os.name=='nt':return
    d=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(d)
    finally:os.close(d)


def put(path,content,replace=False):
    guard(0<len(content)<=LIMIT,'控制记录过大')
    node(path.parent,True)
    if replace:node(path)
    tmp=path.with_name('.writing-'+code()) if replace else path
    with os.fdopen(os.open(tmp,os.O_CREAT|os.O_WRONLY|os.O_EXCL|getattr(os,'O_BINARY',0),0o600),'wb') as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    if replace:os.replace(tmp,path)
    sync_dir(path.parent)
    guard(read(path)==content,'文件读回不一致')


@contextmanager
def db(path,*,create=False,readonly=False,full=True):
    if create:
        os.close(os.open(path,os.O_WRONLY|os.O_EXCL|os.O_CREAT,0o600))
    identity=node(path)
    for tail in ['-journal','-wal','-shm']:
        aux=path.with_name(path.name+tail)
        if os.path.lexists(aux):node(aux)
    mode='ro' if readonly else 'rw'
    with closing(sqlite3.connect(path.as_uri()+'?mode='+mode,uri=True,timeout=1)) as c:
        c.execute('PRAGMA trusted_schema=OFF')
        c.execute('PRAGMA temp_store=MEMORY')
        if not readonly:
            guard(c.execute('PRAGMA journal_mode=DELETE').fetchone()[0]=='delete')
            c.execute('PRAGMA synchronous=EXTRA')
        if full:guard(c.execute('PRAGMA quick_check').fetchall()==[('ok',)],'数据库自检失败')
        with c:yield c
    guard(node(path)==identity)
    if create:sync_dir(path.parent)


class Fence:
    def __init__(self,path):
        self.path=path
        self.identity=node(path)
        self.f=path.open('r+b',buffering=0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            raise Locked('写端正在使用，先停服再救援') from None

    def check(self):
        guard(not self.f.closed and node(self.path)==self.identity,'写端锁已改变')

    def close(self):
        self.f.close()


def delta(old,new):
    return {k:v for k,v in new.items() if k not in old or hashof(old[k])!=hashof(v)}


class Store:
    """Control commits first. An interrupted run cannot reopen through the ordinary start path."""
    def __init__(self,home,create=False,backup_dir=None,*,access=None):
        self.lab=access is LAB
        self.ring=None
        if create and not self.lab:
            from keyring06 import recovery_key,password
            guard(access and not access.rescue,'首次创建须先保管恢复材料')
            recovery_key(access.recovery)
            if os.name!='nt':password(access.machine)
        raw=Path(home).absolute()
        if self.lab:
            from tempfile import gettempdir
            temp_root=Path(gettempdir()).resolve()
            guard(raw.parent.resolve().is_relative_to(temp_root) and raw.parent.resolve()!=temp_root,
                  '回归测试只允许使用隔离临时目录')
            if backup_dir:
                guard(Path(backup_dir).resolve().is_relative_to(temp_root))
        node(raw.parent,True)
        self.home=raw.parent.resolve(strict=True)/raw.name
        from vault import Vault,root_path
        self.home=root_path(raw)
        self.control=self.home.with_name('.'+self.home.name+'.ldc06-control')
        self.archive=root_path(backup_dir or self.home.with_name(self.home.name+'-backups'))
        for other in (self.home,self.control):
            guard(not self.archive.is_relative_to(other) and not other.is_relative_to(self.archive),'备份位置须独立')
        self.location=sha256(os.path.normcase(str(self.archive)).encode()).hexdigest()
        self.live=self.home/'data'
        self.keyfile=self.control/'operator'/('test.key' if self.lab else 'root.wrapped')
        self.db=self.control/'events.db'
        self.witness=self.control/'operator'/'witness'
        self.head=None
        self.opened=False
        self.closed=False
        self.failed=False
        self.fault=lambda where:None
        self.fresh=create
        lock=self.control/'writer.lock'
        if create:
            guard(not any(os.path.lexists(p) for p in (self.home,self.control,self.archive)),'目标已存在，初始化不会覆盖现有资料')
            self.home.mkdir(mode=0o700)
            sync_dir(self.home.parent)
            for d in (self.control,self.archive,self.live,self.keyfile.parent):d.mkdir(mode=0o700)
            sync_dir(self.home.parent)
            sync_dir(self.archive.parent)
            put(lock,b'LDC06')
            if self.lab:put(self.keyfile,secrets.token_bytes(32))
        self.roots={d:node(d,True) for d in (self.control,self.keyfile.parent,self.archive)}
        if os.path.lexists(self.home):self.roots[self.home]=node(self.home,True)
        if os.path.lexists(self.live):self.roots[self.live]=node(self.live,True)
        self.fence=Fence(lock)
        try:
            self.target=sha256(os.path.normcase(str(self.home)).encode()).hexdigest()
            if self.lab:
                guard(not (self.control/'operator'/'root.wrapped').exists())
                self.files=Vault(self,create)
                self.key=read(self.keyfile)
            else:
                from keyring06 import Ring,Access
                from sealed import ProtectedVault
                self.ring=Ring(self,access or Access(),create)
                self.files=ProtectedVault(self,create)
                self.key=self.ring.mac
            guard(len(self.key)==32)
            if not create:
                self.head=self.load()
                if self.ring:
                    self.ring.select(self.head['wrap'])
                    self.ring.verify(self.head['keys'])
                self.verify_chain()
        except BaseException:
            self.fence.close()
            raise

    def __enter__(self):return self

    def __exit__(self,*args):
        self.close()

    def close(self):
        if not self.closed:
            self.closed=True
            self.fence.close()

    def sign(self,kind,value):
        return hmac.digest(self.key,blob([FORMAT,kind,value]),'sha256').hex()

    def pack(self,kind,value):
        raw=blob({'body':value,'mac':self.sign(kind,value)})
        return self.ring.pack(kind,raw) if self.ring else raw

    def unpack(self,kind,b):
        obj=decode(self.ring.unpack(kind,b) if self.ring else b)
        guard(set(obj)=={'body','mac'} and hmac.compare_digest(obj['mac'],self.sign(kind,obj['body'])),'签名或来源不符')
        return obj['body']

    def fence_check(self):
        guard(not self.closed and not self.failed)
        self.fence.check()
        guard(all(node(p,True)==i for p,i in self.roots.items()),'目录证据改变')
        guard(read(self.keyfile)==(self.ring.wrap if self.ring else self.key),'密钥已改变')
        if self.ring:
            for k in self.ring.ids:self.ring.load(k)

    def load(self):
        self.fence_check()
        with db(self.db,readonly=True) as c:
            raw=c.execute('SELECT body FROM authority').fetchall()
        guard(len(raw)==1,'控制记录不唯一')
        h=self.unpack('authority',raw[0][0])
        guard(h['target']==self.target and h['location']==self.location and h['format']==FORMAT,'控制记录不属于此目录')
        guard(self.unpack('witness',read(self.witness))==hashof(h),'控制记录与独立见证不一致')
        guard(h['last']<=time.time_ns(),'本机时间回退，禁止自动开放')
        return h

    def current(self):
        guard(self.load()==self.head,'控制记录已变化')
        return self.head

    def transition(self,change,event=None,first=False):
        if not first:self.current()
        h={**(self.head or {}),**change,'last':time.time_ns()}
        h['control']=(self.head or {}).get('control',0)+1
        h['prior']=hashof(self.head)
        packed=self.pack('authority',h)
        guard(len(packed)<=LIMIT)
        try:
            with db(self.db,create=first) as c:
                if first:
                    c.execute('CREATE TABLE authority(id INTEGER PRIMARY KEY CHECK(id=1),body BLOB NOT NULL)')
                    c.execute('CREATE TABLE changes(seq INTEGER PRIMARY KEY,body BLOB NOT NULL)')
                    c.execute('CREATE TABLE audit(id INTEGER PRIMARY KEY,body BLOB NOT NULL)')
                if event is not None:
                    c.execute('INSERT INTO changes VALUES(?,?)',(h['seq'],self.pack('event',event)))
                c.execute('INSERT OR REPLACE INTO authority VALUES(1,?)',(packed,))
                record={k:h[k] for k in ('prior','control','last','seq','w','generation','phase','active','chain')}
                record['now']=hashof(h)
                c.execute('INSERT INTO audit VALUES(?,?)',(h['control'],self.pack('audit',record)))
            if event and not first:self.fault('before_witness')
            put(self.witness,self.pack('witness',hashof(h)),replace=not first)
            guard(self.load()==h)
            self.head=h
        except BaseException:
            self.failed=True
            raise
        return h

    def verify_chain(self,base=None):
        h=self.current()
        prev=hashof(None)
        seq=-1
        w=0
        chain=''
        result=None
        with db(self.db,readonly=True) as c:
            n=0
            for i,b in c.execute('SELECT id,body FROM audit ORDER BY id'):
                rec=self.unpack('audit',b)
                n+=1
                guard(n==i==rec['control'] and rec['prior']==prev,'控制历史缺口')
                prev=rec['now']
            guard(n==h['control'] and prev==hashof(h),'控制历史回退')
            for i,b in c.execute('SELECT seq,body FROM changes ORDER BY seq'):
                e=self.unpack('event',b)
                seq+=1
                guard(seq==i==e['seq'] and e['site']==h['site'] and e['prev']==chain,'增量记录断链')
                w+=int(e['restrict'])
                guard(e['w']==w,'限制记录有缺口')
                chain=hashof(e)
                if base and i==base['seq']:
                    guard(chain==base['chain'] and base['w']==w,'快照位置不匹配')
                    result=dict(base['state'])
                elif result is not None:
                    result.update(e['patch'])
                if result is not None:guard(hashof(result)==e['hash'],'重建摘要异常')
            guard(seq==h['seq'] and w==h['w'] and chain==h['chain'] and e['hash']==h['hash'],'增量记录不足')
        if base:guard(result is not None and hashof(result)==h['hash'],'无法追至最新确认点')
        return result

    def path(self,ref):
        node(self.live,True)
        return self.live/(identifier(ref)+'.sqlite')

    def write(self,ref,data,new=False):
        path=self.path(ref)
        with db(path,create=new) as c:
            if new:c.execute('CREATE TABLE parts(name TEXT PRIMARY KEY,raw BLOB NOT NULL)')
            c.executemany('INSERT OR REPLACE INTO parts VALUES(?,?)',[(k,self.ring.encrypt('part/'+k,blob(v)) if self.ring else blob(v)) for k,v in data.items()])
        return self.read(ref)

    def read(self,ref):
        with db(self.path(ref),readonly=True) as c:
            data={k:decode(self.ring.decrypt('part/'+k,v) if self.ring else v) for k,v in c.execute('SELECT name,raw FROM parts')}
        guard(hashof(data)==self.head['hash'],'主库和独立控制记录不一致，请停服救援')
        return data

    def initialize(self,data):
        guard(self.fresh and not self.head)
        event=dict(site=code(),seq=0,w=0,prev='',hash=hashof(data),patch={},restrict=False,kind='create')
        initial=dict(format=FORMAT,wrap=self.ring.slot if self.ring else '',wraps=1,keys=self.ring.ids if self.ring else [],rotations=[],target=self.target,location=self.location,site=event['site'],seq=0,w=0,chain=hashof(event),
                     hash=event['hash'],active=code(),phase='clean',generation=0,backups={},candidate=None)
        self.transition(initial,event,first=True)
        self.write(initial['active'],data,True)
        self.files.make(initial['active'])
        self.fresh=False
        self.backup()

    def start(self):
        h=self.current()
        guard(h['phase']=='clean','上次未正常结束，须先离线核验和救援')
        guard(h['backups'],'首次初始化未完成，缺少登记的基础快照')
        self.verify_chain()
        data=self.read(h['active'])
        self.files.open(h['active'],data)
        self.transition(dict(phase='open',generation=h['generation']+1,candidate=None))
        self.opened=True
        self.data=data
        # A live grant, card or receipt must never mutate the last committed checkpoint.
        return decode(blob(data))

    def ready(self):
        h=self.current()
        guard(self.opened and h['phase']=='open' and hashof(self.data)==h['hash'],'写端代次不符')
        self.read(h['active'])

    def commit(self,new,kind,restrict=False):
        self.ready()
        self.verify_chain()
        h=self.head
        guard(set(new)==set(self.data),'存储分区异常')
        event=dict(site=h['site'],seq=h['seq']+1,w=h['w']+int(restrict),prev=h['chain'],
                   hash=hashof(new),patch=delta(self.data,new),restrict=restrict,kind=kind)
        guard(len(blob(event))<LIMIT-1024 and len(blob(new))<LIMIT-4096,'控制区已满，请停写')
        try:
            self.fault('before_control')
            self.transition(dict(seq=event['seq'],w=event['w'],chain=hashof(event),hash=event['hash']),event)
            self.fault('after_control')
            self.data=self.write(h['active'],event['patch'])
            self.fault('after_data')
        except BaseException:
            self.failed=True
            raise

    def stop(self):
        try:
            if self.opened and not self.failed:
                self.ready()
                self.verify_chain()
                self.transition(dict(phase='clean'))
                self.opened=False
        finally:self.close()

    def rotate(self,request):
        self.ready()
        guard(self.ring and not self.ring.rescue)
        self.verify_chain()
        self.files.audit(self.data,self.head['active'])
        self.files.audit(self.data)
        for batch in self.head['backups']:self.rebuild(batch)
        try:
            self.ring.add()
            self.fault('before_key_switch')
            self.transition(dict(keys=self.ring.ids,rotations=self.head['rotations']+[request],candidate=None))
            self.fault('after_key_switch')
            self.verify_chain()
            return self.backup()
        except BaseException:
            self.failed=True
            raise

    def backup(self):
        h=self.current()
        guard(h['phase']=='clean' or self.opened,'异常终止后仅允许救援')
        self.verify_chain()
        batch=code()
        state=self.read(h['active'])
        self.files.audit(state,h['active'])
        self.files.audit(state)
        obj=dict(format=FORMAT,site=h['site'],batch=batch,seq=h['seq'],w=h['w'],chain=h['chain'],state=state)
        raw=self.pack('backup',obj)
        f=self.archive/(batch+'.ldcb')
        put(f,raw)
        guard(self.unpack('backup',read(f))==obj,'备份读回不符')
        entries=dict(h['backups'])
        entries[batch]=dict(epoch=len(h['keys']),sha=sha256(raw).hexdigest(),seq=h['seq'],w=h['w'],number=len(entries)+1)
        self.transition(dict(backups=entries,candidate=None))
        return batch

    def rebuild(self,batch):
        h=self.current()
        item=h['backups'].get(identifier(batch))
        guard(item,'无此已登记快照')
        raw=read(self.archive/(batch+'.ldcb'))
        guard(sha256(raw).hexdigest()==item['sha'],'快照字节不符，请用另一批已核验快照')
        obj=self.unpack('backup',raw)
        guard(obj['site']==h['site'] and obj['batch']==batch and obj['format']==FORMAT)
        guard(item['seq']==obj['seq'] and item['w']==obj['w'])
        state=self.verify_chain(obj)
        self.files.audit(state)
        return state

    def info(self):
        h=self.head
        latest=max(h['backups'],key=lambda x:h['backups'][x]['number'])
        return dict(generation=h['generation'],seq=h['seq'],w=h['w'],count=len(h['backups']),
                    last=latest,covered=h['backups'][latest]['seq'])

    def stage(self,batch,validate):
        guard(self.lab or self.ring.rescue,'请在独立救援终端核对两份材料')
        guard(not self.opened,'救援需独占且停服')
        result=self.rebuild(batch)
        validate(result)
        for path in (self.home,self.live):
            if path not in self.roots:
                guard(not os.path.lexists(path))
                path.mkdir(mode=0o700)
                sync_dir(path.parent)
                self.roots[path]=node(path,True)
        ref=code()
        self.files.restore(ref,result)
        other=self.write(ref,result,True)
        validate(other)
        approve=code()
        proposal=dict(ref=ref,batch=batch,challenge=hashof(approve),until=time.time_ns()+300*10**9)
        self.transition(dict(candidate=proposal))
        return approve

    def promote(self,approve,validate):
        guard(not self.opened and (self.lab or self.ring.rescue))
        h=self.current()
        plan=h['candidate']
        guard(plan and hashof(identifier(approve))==plan['challenge'] and time.time_ns()<plan['until'],'确认码不符或已经失效')
        rebuilt=self.rebuild(plan['batch'])
        actual=self.read(plan['ref'])
        guard(actual==rebuilt,'救援副本与最新证据不一致')
        validate(actual)
        self.files.audit(actual,plan['ref'])
        guard(time.time_ns()<plan['until'],'确认已超时')
        self.transition(dict(phase='clean',active=plan['ref'],generation=h['generation']+1,candidate=None))
        return self.info()
