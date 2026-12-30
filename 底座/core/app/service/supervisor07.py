"""The parent owns the job and private console. No named control socket or PID-based termination."""
import os
import queue
import subprocess
import sys
import threading
import time
from contextlib import contextmanager

import win07
from storage import blob,decode,guard,read,put,Locked,Fence,code,identifier
from deploy07 import inventory
from watch07 import STALE,SAMPLE

HEARTBEAT=4
DEADLINE=15
HEALTH={'ok','watch','alert','checking','busy','unknown','full','stale'}
STATES=HEALTH|{'starting','draining','stopped','abnormal','blocked','restored','repair','ready','stalled'}
LABELS=dict(ok='运行中',watch='容量偏低，待复查',alert='容量告警',checking='容量回升，待复查',
            busy='写端忙，待复查',unknown='容量未知',full='容量不足，停止接收请求',stale='读数过期',
            starting='正在核验',draining='正在收尾',stopped='正常停服',abnormal='异常中止，须离线核验',
            blocked='启动检查未通过',restored='已恢复，尚未启动',repair='程序已修复，须核查库',
            ready='初始化完成',stalled='未收到有效回报，请核查管理终端',offline='管理进程未持锁，须离线核验')

class Journal:
    """Advisory metadata only. No file here grants access or proves a clean shutdown."""
    def __init__(self,instance):
        self.i=instance
        self.path=instance.ops/'events.json'
        self.current=instance.ops/'current.json'
        self.stop=instance.ops/'stop.request'
        self.run=code()
        self.last=None
        self.events=[]
        if self.path.exists():
            try:
                rows=decode(read(self.path))
                self.events=[dict(at=x['at'],state=x['state']) for x in rows[-63:]
                    if x['state'] in STATES and type(x['at']) is int and 0<=time.time()-x['at']<=604800]
            except Exception:pass

    def note(self,state):
        guard(state in STATES)
        now=int(time.time())
        if state!=self.last:
            self.events=[x for x in self.events[-63:] if 0<=now-x['at']<=604800]+[dict(at=now,state=state)]
            put(self.path,blob(self.events),self.path.exists())
            self.last=state
        put(self.current,blob(dict(at=now,state=state,run=self.run)),self.current.exists())

    def requested(self):
        return self.stop.exists() and read(self.stop)==self.run.encode('ascii')

def observe(instance,stop=False):
    instance.layout()
    try:f=Fence(instance.lock)
    except Locked:pass
    else:
        f.close()
        return 'offline'
    path=instance.ops/'current.json'
    if not path.exists():return 'stalled'
    x=decode(read(path))
    guard(x['state'] in STATES and type(x['at']) is int)
    if not -1<=time.time()-x['at']<=DEADLINE:return 'stalled'
    if x['state'] not in HEALTH|{'starting','draining'}:return 'stalled'
    if stop:
        guard(x['state'] in HEALTH,'正在切换，请稍后再核对')
        dest=instance.ops/'stop.request'
        put(dest,identifier(x['run']).encode('ascii'),dest.exists())
    return x['state']

class Child:
    def __init__(self,instance):
        self.i=instance
        self.process=self.job=None
        self.messages=queue.Queue(maxsize=4)

    def reader(self):
        try:
            while True:
                line=self.process.stdout.readline(4096)
                if not line.endswith(b'\n'):break
                self.messages.put_nowait(decode(line[:-1]))
        except Exception:pass
        try:self.messages.put_nowait(None)
        except queue.Full:pass

    def receive(self,timeout):
        try:out=self.messages.get(timeout=timeout)
        except queue.Empty:raise Locked('等待服务进程超时，保持关闭') from None
        guard(isinstance(out,dict) and isinstance(out.get('result'),str),'服务进程中断，须离线核验')
        return out

    def exchange(self,data,timeout=DEADLINE):
        stream=self.process.stdin
        stream.write(blob(data)+b'\n')
        stream.flush()
        return self.receive(timeout)

    def open(self,port,access,base):
        self.job=win07.Job()
        self.process=p=subprocess.Popen(
            [sys.executable,'-IBu','-X','utf8',str(self.i.program/'worker07.py')],
            cwd=self.i.program,env=win07.environment(),close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.job.attach(p)
        self.thread=threading.Thread(target=self.reader,daemon=True)
        self.thread.start()
        p.stdin.write(b'LDC07-ATTACHED\n')
        p.stdin.flush()
        greeting=self.receive(DEADLINE)
        guard(greeting==dict(result='isolated',pid=p.pid))
        recovery=access.recovery if access and access.rescue else None
        return self.exchange(dict(port=port,recovery=recovery,files=self.i.files,base=base),120)['result']

    def close(self):
        if self.job:self.job.close()
        if self.process:
            p=self.process
            try:p.wait(4)
            except subprocess.TimeoutExpired:
                # Assignment can fail before the launch gate. Terminate only our own child handle.
                p.kill()
                p.wait(5)
            if hasattr(self,'thread'):self.thread.join(3)
            for stream in (p.stdout,p.stdin):
                # A forcibly exited peer can leave a buffered pipe in a failed state.
                try:stream.close()
                except OSError:pass

class Service:
    """All commands are serialized by a single supervisor loop."""
    def __init__(self,instance,access=None):
        self.i=instance
        self.access=access
        self.child=None
        self.stopped=False

    def start(self):
        self.journal=Journal(self.i)
        self.journal.note('starting')
        with self.i.offline(self.access) as store:
            self.port,base=self.i.ready(store)
        self.origin='http://127.0.0.1:'+str(self.port)
        self.child=Child(self.i)
        self.last_good=time.monotonic()
        self.last_verify=self.last_good
        state=self.child.open(self.port,self.access,base)
        guard(state in HEALTH-{'busy','full','stale'})
        self.journal.note(state)
        self.next=time.monotonic()+HEARTBEAT

    def pulse(self):
        self.fence.check()
        now=time.monotonic()
        if now-self.last_verify>=SAMPLE:
            self.i.layout()
            inventory(self.i.program,self.i.files)
            self.last_verify=now
        peak=self.child.job.verify()
        state=self.child.exchange(dict(op='probe',peak=peak))['result']
        guard(state in HEALTH)
        self.journal.note(state)
        if state!='busy':self.last_good=now
        guard(now-self.last_good<=STALE,'写端持续无响应')
        self.next=now+HEARTBEAT
        return state

    def command(self,op):
        guard(op in ('lock','code','backup'))
        return self.child.exchange(dict(op=op),120 if op=='backup' else DEADLINE)

    def stop(self):
        try:self.journal.note('draining')
        except OSError:pass  # still attempt to close the write end on a full volume
        result=self.child.exchange(dict(op='stop'),60)
        guard(result==dict(result='stopped') and self.child.process.wait(8)==0)
        with self.i.offline(self.access) as store:
            guard(store.head['phase']=='clean' and not store.head['candidate'])
            validate_head(store)
        self.journal.note('stopped')
        self.stopped=True

    def close(self):
        try:
            if self.child:self.child.close()
        finally:
            if not self.stopped and hasattr(self,'journal'):
                self.journal.note('abnormal' if self.child else 'blocked')

    @contextmanager
    def running(self):
        with self.i.exclusive() as self.fence:
            try:
                self.start()
                yield self
                if not self.stopped:self.stop()
            finally:self.close()

def validate_head(store):
    from projects import validate
    h=store.current()
    data=store.confirm_owner(store.read(h['active']))
    validate(data)
    store.files.audit(data,h['active'])
    store.files.audit(data)
