"""Windows-only local LDC. Trusted manager and workbench use distinct interfaces."""
import ctypes
from contextlib import closing, contextmanager
import os
import queue
import re
import socket
import struct
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from hashlib import sha256
from http.client import HTTPConnection

import assist
from assist import FILES, SVC, Access, Instance, CheckedInstance, inventory, win07
from client06 import Credentials
from deploy07 import free_port, copy_release
from keyring06 import emergency, un64
from storage import Fence, code, blob, decode, guard, hashof, node, put, read, Locked
from supervisor07 import Service as _LocalService, observe, HEALTH, LABELS


class Problem(Exception):
    """Only locally written, credential-free messages may be displayed."""


def require(condition, message):
    if not condition:
        raise Problem(message)


def private_folder(path):
    if not os.path.lexists(path):
        win07.private(path)
    node(path, True)
    win07.verify_private(path, True)
    return path


def registered_build(root,cls=Instance):
    return cls(root,FILES)
OWNER_HELP = ('实例号或原唯一管理员未通过核验。请保留原目录，核对原实例和停服记录。'
              '若仅丢失设备或口令，请在控制台选择「忘记密码或设置协助凭证」，不要重新初始化或认领。')


def owner_snapshot(store):
    """Check the original enrollment and the current binding under the offline lock."""
    h=store.current()
    return _owner_evidence(store, h, store.read(h['active']))


def _owner_evidence(store, h, state):
    """Check the owner on a verified reconstruction before completing a torn write."""
    data=store.confirm_owner(state)
    owner=data['owner']
    auth=data['security']
    if owner is None:
        require(h['seq']==0 and not store.claim_seal and not any(auth.values()),OWNER_HELP)
        return dict(status='claim',usage=data['usage'],owner_proof='',anchor=hashof(h))

    # A later recovery can replace the device, never the original owner or receipt.
    claims=[k for k,r in data['receipts'].items() if r and r.get('op')=='claim']
    history=[v for v in auth['events'] if v['event'] in ('claim','recover','rebind')]
    require(claims==[owner['request']] and history and history[0]['event']=='claim'
            and all(e['device']=='owner' and e['event']==('claim' if not i else 'recover' if i%2 else 'rebind')
                    for i,e in enumerate(history)),OWNER_HELP)
    receipt=data['receipts'][owner['request']]
    require(receipt.get('result',{}).get('id')==owner['id']
            and receipt['hash']==hashof([owner['request'],history[0]['fingerprint']]),OWNER_HELP)
    accounts=[k for k,a in auth['accounts'].items() if a['id']==owner['id']]
    links=[k for k,b in auth['bindings'].items() if b['actor']=='owner']
    if auth['locked']:
        require(not accounts and not links and history[-1]['event']=='recover',OWNER_HELP)
    else:
        require(accounts==links==['owner'] and auth['accounts']['owner']['type']=='human'
                and history[-1]['event']!='recover'
                and auth['bindings']['owner']['fingerprint']==history[-1]['fingerprint'],OWNER_HELP)
    return dict(status='locked' if auth['locked'] else 'stopped',usage=data['usage'],
                owner_proof=hashof([h['site'],store.claim_seal,owner['id']]),anchor=hashof(h))


def check_start(store,status,*,upgrade=False):
    current=owner_snapshot(store)
    require(status.get('site')==store.head['site'] and
            all(status.get(k)==v for k,v in current.items() if k!='anchor'),OWNER_HELP)
    require(not upgrade or current['status']=='stopped',OWNER_HELP)
    require(status.get('anchor')==current['anchor'] and
            all(status.get(k)==store.head[k] for k in ('seq','generation')),
            '停服记录已变化。请在原实例重新核查后再启动。')


class RecoveryInstance(CheckedInstance):
    def snapshot(self,store):
        original=owner_snapshot(store)
        require(original['owner_proof'],OWNER_HELP)
        return dict(super().snapshot(store),owner_proof=original['owner_proof'])


def inspect(root):
    if not os.path.lexists(root):
        return dict(status='empty')
    i = Instance(root, FILES)
    status = observe(i)
    if status != 'offline':
        return dict(status=status)
    i = registered_build(root)
    with i.exclusive(), i.offline() as store:
        inventory(i.program, i.files)
        d = i.diagnose(store)
        h = store.current()
        result = dict(d, port=i.configured(store), site=h['site'], status='blocked')
        if d['state'] == 'clean' and not d['candidate']:
            result.update(owner_snapshot(store))
        return result


def create(root, port, pair, proof, *, demo=False):
    require(pair == proof and len(pair) == 2, '两份回填都必须与刚才显示的原文一致。')
    require(not os.path.lexists(root), '实例目录已存在，不能重新初始化。')
    free_port(port)
    Instance(root, FILES).create(SVC, port, Access(recovery=pair), demo=demo)
    return inspect(root)


def rescue_check(root, pair):
    instance = registered_build(root,RecoveryInstance)
    return instance.check(Access(rescue=True, recovery=pair))


class BoundInstance(Instance):
    def ready(self, store):
        check_start(store,self.expected)
        require(self.configured(store)==self.expected.get('port'),
                '实例或端口已变化，请重新核对。')
        return super().ready(store)


class Service(_LocalService):
    """Record freshness before the first write, confirm only after a clean stop."""
    _external_ticket = None

    def start(self):
        root = self.i.root
        if root.name == 'instance' and root.parent.name == 'core-data152':
            import recovery47
            self._external_ticket = recovery47.before_start(root)
        return super().start()

    @contextmanager
    def running(self):
        with super().running() as service:
            yield service
        if self.stopped and self._external_ticket:
            import recovery47
            recovery47.after_stop(self.i.root, self._external_ticket)


class Host:
    """Single thread owns the lock, job, worker pipes and heartbeat. No HTTP management."""
    def __init__(self, root):
        self.root = root
        self.commands = queue.Queue()
        self.done = Future()
        self.started = Future()
        self.thread = None
        self.start_guard = threading.Lock()

    def start(self, status, recovery=None):
        with self.start_guard:
            require(not self.thread, '本轮服务已启动，请返回原窗口。')
            self.thread = threading.Thread(target=self._run, args=(dict(status), recovery),
                                           name='ldc-supervisor', daemon=False)
            self.thread.start()
        return self.started.result()

    def _run(self, status, recovery):
        try:
            require(not status.get('upgrade'),'独立底座不支持接管其他版本。')
            if recovery is not None:
                inst = RecoveryInstance(self.root, FILES)
                inst.approved = status
                access = Access(rescue=True, recovery=recovery)
            else:
                require(status['status'] in ('claim','stopped'), '实例需要先离线核查。')
                inst = BoundInstance(self.root, FILES)
                inst.expected = status
                access = None
            with Service(inst, access).running() as srv:
                self.allow_claim=not access and status.get('status')=='claim'
                srv.access = None
                recovery = access = None
                self.started.set_result((srv.port, status['site'], srv.child.process.pid))
                while True:
                    guard(srv.child.process.poll() is None)
                    if srv.journal.requested():
                        break
                    if time.monotonic() >= srv.next and srv.pulse() == 'full':
                        break
                    try:
                        op, reply = self.commands.get(timeout=.20)
                    except queue.Empty:
                        continue
                    if op == 'stop':
                        break
                    try:
                        reply.set_result(srv.command(op))
                    except Exception as exc:
                        reply.set_exception(exc)
                        raise
            self.done.set_result(True)
        except BaseException as exc:
            if not self.started.done():
                self.started.set_exception(exc)
            self.done.set_result(False)

    def connect(self,home):
        require(self.started.done() and not self.done.done(),'本轮服务已结束，请返回控制台重新核查。')
        port,site,pid=self.started.result()
        client=Client(port,home,site,pid)
        require(client.mode!='claim' or self.allow_claim,OWNER_HELP)
        if client.mode!='claim':self.allow_claim=False
        return client

    def command(self, op):
        require(not self.done.done() and self.started.done(), '服务已停止或未就绪。')
        require(op in ('backup', 'code', 'lock'), '操作不可用。')
        ticket = Future()
        self.commands.put((op, ticket))
        while not ticket.done():
            require(not self.done.done(), '管理连接中断，结果待核实。')
            time.sleep(.03)
        return ticket.result()

    def stop(self):
        if not self.thread:
            return
        if not self.done.done():
            self.commands.put(('stop', None))
        self.thread.join()
        require(self.done.result(), '正常停服未确认，请保留现场并执行离线核验。')


def listener(port):
    # TCP_TABLE_OWNER_PID_LISTENER, IPv4. Never send a secret to a different listener.
    table = ctypes.windll.iphlpapi.GetExtendedTcpTable
    n = ctypes.c_ulong()
    table(None, ctypes.byref(n), False, socket.AF_INET, 3, 0)
    for _ in range(3):
        require(4 <= n.value <= 16777216, '无法核对本机端口。')
        raw = ctypes.create_string_buffer(n.value)
        rc = table(raw, ctypes.byref(n), False, socket.AF_INET, 3, 0)
        if rc == 122:
            continue
        require(rc == 0, '无法核对监听进程。')
        pids = [pid for state, ip, p, _, _, pid in
                struct.iter_unpack('<6I', raw.raw[4:4+24*struct.unpack_from('<I',raw)[0]])
                if state == 2 and ip == 0x0100007F and socket.ntohs(p & 65535) == port]
        require(len(pids)==1, '本机服务未监听该端口，或端口有冲突。')
        return pids[0]
    raise Problem('端口正在变化，请重新核对。')


class Refusal(Problem):
    def __init__(self, status):
        self.status = status
        super().__init__({400:'请检查格式、长度或必填项。',401:'身份核验失败。请检查口令、配对状态或重新登录。',
                          403:'本次身份口令核验未通过，未执行该操作。',404:'当前端无法访问该记录，请核对项目和授权。',409:'状态已改变或申请已过期，请刷新后核对。',
                          413:'请求过大，请缩减内容。',422:'本次写入将超过容量限制，未保存。请核对用量和在传预留，保留原件并联系管理员。'}.get(status,'服务尚未确认本次操作。'))


class Client:
    def __init__(self, port, home, expected='', pid=None):
        require(1024 <= port <= 65535, '端口必须在 1024 至 65535 之间。')
        self.port, self.home = port, home
        self.pid = pid or listener(port)
        self.keys = None
        self.remembered = False
        self.site = expected
        self.check()

    def call(self, path, payload=None, extra=None):
        binary = path == '/files/chunk'
        raw = payload if binary else blob(payload or {})
        c = HTTPConnection('127.0.0.1', self.port, timeout=35)
        headers = {'Content-Type':'application/octet-stream' if binary else 'application/json',
                   'Origin':'http://127.0.0.1:'+str(self.port)}
        if not (path.startswith('/auth/') or path == '/apply'):
            require(self.keys and self.keys.token, '请先登录。')
            headers.update(self.keys.headers(path,raw,extra))
        try:
            c.connect()
            require(listener(self.port)==self.pid, '端口对应进程已更换。已中止发送，请重新连接。')
            c.request('POST',path,raw,headers)
            res = c.getresponse()
            if res.status != 200:
                raise Refusal(res.status)
            limit = 1048576 if path=='/files/read' else 32*1024*1024
            size = int(res.getheader('Content-Length','-1'))
            require(0 <= size <= limit, '返回内容大小异常。')
            value = res.read(size)
            require(len(value)==size, '返回不完整，操作结果待核实。')
            return value if path=='/files/read' else decode(value)
        finally:
            c.close()

    def check(self):
        info = self.call('/auth/info')
        require(set(info)=={'site','mode'} and re.fullmatch('[0-9a-f]{32}', info['site']) and
                info['mode'] in ('claim','recover','done','login') and
                (not self.site or info['site']==self.site), '实例不符，连接已停止。')
        require(info['mode']!='claim' or getattr(self,'mode','claim')=='claim',OWNER_HELP)
        self.site,self.mode = info['site'],info['mode']
        self.directory = self.home / self.site
        return self.mode

    def profiles(self):
        if not self.directory.exists():
            return []
        private_folder(self.directory)
        return [p.name for p in sorted(self.directory.iterdir(),key=lambda p:p.stat().st_mtime,reverse=True)
                if re.fullmatch('[0-9a-f]{64}',p.name) and p.is_dir()]

    def load(self, fp):
        require(fp in self.profiles(), '未找到该设备。')
        folder = self.directory / fp
        node(folder, True)
        win07.verify_private(folder)
        k = Credentials.load(folder)
        require(k.site==self.site and k.channel=='workbench' and k.fingerprint()==fp, '设备与本实例不匹配。')
        return k

    def authenticate(self, op, password, *, name='', ticket='', fp=''):
        require(15<=len(password)<=128, '身份口令需要 15 至 128 个字符。')
        require(op in ('claim','recover','pair','login') and self.check()==('login' if op=='pair' else op),
                '实例阶段已变，请重新连接。')
        enroll = op!='login'
        require(not enroll or re.fullmatch('[0-9a-f]{32}',ticket), '请输入 32 位登记码或配对码。')
        k = Credentials(self.site,'workbench') if enroll else self.load(fp)
        challenge = self.call('/auth/challenge',k.begin(ticket if enroll else ''))
        m = decode(un64(challenge['message']))
        proof = k.prove(challenge,password,name,op='pair' if enroll else 'login')
        if enroll:
            require((m[5]=='owner')==(op!='pair') and m[6]==hashof(ticket), '请核对申请类型。')
            private_folder(self.home)
            private_folder(self.directory)
            k.save(self.directory/k.fingerprint())
            k = self.load(k.fingerprint())
        result = self.call('/auth/prove',proof)
        if op=='pair':
            guard(result==dict(kind='pending',fingerprint=k.fingerprint()))
        elif op=='recover':
            guard(result['kind']=='recovered')
        else:
            guard(result['kind'] in ('owner','client'))
            self.mode='login'
            k.token=result['token']
            self.keys=k
            self.remembered=False
        return result['kind'], k.fingerprint()

    def resume(self,item):
        require(self.check()=='login' and item['site']==self.site and time.time()<item['until'],
                '本机登录凭证已过期，请使用口令登录。')
        k=self.load(item['fp'])
        challenge=self.call('/auth/challenge',dict(k.begin(),op='resume'))
        out=self.call('/auth/prove',k.prove(challenge,item['secret'],op='resume'))
        guard(out['kind'] in ('owner','client'))
        k.token=out['token']
        self.keys=k
        self.remembered=True

    def remember(self,password):
        ticket=self.call('/security/remember',dict(password=password))
        self.remembered=True
        return dict(ticket,site=self.site,fp=self.keys.fingerprint())

    def logout(self,*,forget=True):
        try:
            if self.keys:
                self.call('/logout' if forget else '/disconnect')
        finally:
            self.keys=None

    def action(self, state, op, args, key):
        return self.call('/action',dict(seq=state['seq'],op=op,args=args,key=key))

    def receipt(self, group, key, project='', scope=None):
        require(re.fullmatch('[0-9a-f]{32}',key), '请输入完整的 32 位操作号。')
        if group=='admin':
            return self.call('/query',dict(key=key))
        if group=='files':
            return self.call('/files/receipt',dict(**scope,key=key))
        raise Problem('本版仅包含管理和文件回执。')


    def upload(self, path, scope, meta, key, limit, step=lambda *a:None):
        node(path)
        size=path.stat().st_size
        require(size <= limit, '文件超出当前实例的大小限制。')
        with path.open('rb') as stream:
            digest=sha256()
            while block:=stream.read(1048576):
                digest.update(block)
            item=self.call('/files/begin',dict(**scope, **meta, key=key, bytes=size, sha=digest.hexdigest()))
            if 'committed' in item:
                return item['committed']
            uid,offset=item['upload'],item['offset']
            try:
                stream.seek(offset)
                while offset<size:
                    chunk=stream.read(min(size-offset,1048576))
                    require(chunk, '源文件已变化，请重新核对。')
                    r=self.call('/files/chunk',chunk,{'X-Upload':uid,'X-Offset':str(offset)})
                    offset+=len(chunk)
                    guard(r['offset']==offset)
                    step(offset,size)
                require(not stream.read(1), '源文件已变化。')
            except Exception:
                try:self.call('/files/abort',dict(upload=uid))
                except Exception:pass
                raise
            return self.call('/files/finish',dict(**scope,upload=uid,key=key))

    def download(self,scope,rid,v,path=None,step=lambda *a:None):
        import io
        import tempfile
        if path:
            require(not os.path.lexists(path), '目标已存在，请另选文件名。')
        else:
            require(v['bytes']<=65536, '只支持预览 64 KiB 以内的文本。')
        offset=0
        digest=sha256()
        tmp=None
        try:
            if path:
                stream=tempfile.NamedTemporaryFile(dir=path.parent,prefix='.ldc-',delete=False)
                tmp=Path(stream.name)
            else:
                stream=io.BytesIO()
            with stream:
                while True:
                    data=self.call('/files/read',dict(**scope,id=rid,version=v['id'],offset=offset,length=1048576))
                    guard(len(data)==min(1048576,v['bytes']-offset))
                    stream.write(data)
                    digest.update(data)
                    offset+=len(data)
                    step(offset,v['bytes'])
                    if offset==v['bytes']:break
                require(digest.hexdigest()==v['sha'], '内容校验失败。')
                # Recheck version access even for empty files.
                self.call('/files/history',dict(**scope,id=rid,page=0))
                if not path:
                    return stream.getvalue().decode('utf-8-sig')
                stream.flush()
                os.fsync(stream.fileno())
            tmp.rename(path)  # Windows rename is exclusive
            tmp=None
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)


class Receipts:
    """Store opaque pending request IDs only. Never store requests, replies or passwords."""
    def __init__(self, client):
        self.folder=client.directory / client.keys.fingerprint()
        self.path=self.folder/'receipts.wrapped'
        self.entropy=blob(['ldc.desktop.receipts',client.site,client.keys.fingerprint()])
        self.gate=self.folder/'receipts.gate'
        if not os.path.lexists(self.gate):
            try:put(self.gate,b'1')
            except FileExistsError:pass
        self.read()

    def read(self):
        from keyring06 import dpapi
        if not os.path.lexists(self.path):return {}
        return decode(dpapi(read(self.path),self.entropy,True))

    def save(self,data):
        from keyring06 import dpapi
        put(self.path,dpapi(blob(data), self.entropy),self.path.exists())

    def begin(self,group,slot,key):
        tag=hashof([group,slot])
        with closing(Fence(self.gate)):
            data=self.read()
            require(tag not in data,'此范围有结果待核实。请先按原号查阅。')
            data[tag]=key
            self.save(data)

    def get(self,group,slot):
        return self.read().get(hashof([group,slot]),'')

    def finish(self,group,slot,key):
        tag=hashof([group,slot])
        with closing(Fence(self.gate)):
            data=self.read()
            if data.get(tag)==key:
                del data[tag]
                self.save(data)
