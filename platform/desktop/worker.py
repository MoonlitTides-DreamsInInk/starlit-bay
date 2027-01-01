"""Archive child transport. No archive import or business code runs in the parent."""
import json
import os
from pathlib import Path
import queue
import re
import struct
import subprocess
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
WIRE = 1
MAX_JSON = 16 * 1024 * 1024
BLOCK = 1024 * 1024
HEADER = struct.Struct('!II')
READS = {'list', 'search', 'recall', 'read', 'resume', 'profile_get', 'folder_list', 'history11', 'curate11', 'brief11'}
WRITES = {'create','edit','pause','restore','confirm','relink','finish','undo',
          'folder_create','folder_move','folder_assign','folder_delete','folder_rename','profile_save','organizer11'}


class WorkerDown(Exception):
    def __init__(self, message='档案室进程已断开，请重新启动模块并按原号查收。'):
        super().__init__(message)


class Rejected(Exception):
    def __init__(self, status, message='请求不在本次档案授权范围内。'):
        super().__init__(message)
        self.status = status


def _read_exact(stream, length):
    data = bytearray()
    while len(data) < length:
        part = stream.read(length - len(data))
        if not part:
            raise EOFError()
        data.extend(part)
    return bytes(data)


def receive(stream):
    size, binary = HEADER.unpack(_read_exact(stream, HEADER.size))
    if not 0 < size <= MAX_JSON or binary > BLOCK:
        raise ValueError('invalid frame size')
    obj = json.loads(_read_exact(stream, size).decode('utf-8'))
    if type(obj) is not dict or 'binary' in obj:
        raise ValueError('invalid envelope')
    if binary:
        obj['binary'] = _read_exact(stream, binary)
    return obj


def send(stream, envelope, binary=b''):
    data = json.dumps(envelope, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':')).encode('utf-8')
    if not 0 < len(data) <= MAX_JSON or len(binary) > BLOCK:
        raise ValueError('oversize frame')
    # FileIO on Windows need not write the complete buffer in one call.
    frame = memoryview(HEADER.pack(len(data), len(binary)) + data + binary)
    while frame:
        count = stream.write(frame)
        if not count:
            raise BrokenPipeError()
        frame = frame[count:]
    stream.flush()


def _allow(condition):
    if not condition:
        raise Rejected(403)


class _Scope:
    """One authenticated ordinary client. Only this module's own files are exposed."""
    def __init__(self, client):
        self.client = client
        self.namespace = None
        self.stamp = None
        self.items = {}

    def owns(self, name):
        return (type(name) is str and
                (re.fullmatch(re.escape(self.prefix) + r'[0-9a-f]{32}\.json',name)
                 or name in self.metadata))

    def bind(self, ctx):
        ns = ctx['namespace']
        _allow(not self.namespace or self.namespace == ns)
        self.namespace = ns
        self.prefix = 'ar-' + ns[:28] + '-'
        self.metadata = {'am-' + ns[:28] + '-' + k + '.json' for k in ('folders','profile','organizer11','codexnames')}


class _Request:
    """Per-call authority. No worker-supplied member, paths, network settings or headers."""
    def __init__(self, scope, write, names_only=False):
        self.scope = scope
        self.write = write
        self.names_only = names_only
        self.context = None
        self.upload = None

    def _checked_receipt(self, result):
        _allow(self.scope.owns(result.get('version',{}).get('name')))
        return result

    def invoke(self, frame):
        path, data = frame.get('path'), frame.get('data')
        _allow(type(path) is str and type(data) is dict)
        _allow(set(frame) == ({'type','path','data','binary'} if path=='/files/chunk'
                              else {'type','path','data'}))
        scope = self.scope
        client = scope.client
        if path == '/modules/list':
            _allow(not data)
            state = client.call(path)
            rows = [row for row in state['modules'] if row['manifest']['id']=='archive-room']
            return dict(api=state['api'],modules=rows)
        if path == '/modules/context':
            _allow(set(data)=={'id','revision','api'} and data['id']=='archive-room' and data['api']==1)
            ctx = client.call(path, data)
            scope.bind(ctx)
            self.context = ctx
            return ctx
        _allow(self.context and self.context.get('private_access') in ('read','write'))
        if path == '/files/spaces':
            _allow(not data)
            rooms = [x for x in client.call(path)['spaces'] if x['room']=='mine']
            stamp = rooms[0]['stamp'] if rooms else None
            if stamp != scope.stamp:
                scope.stamp = stamp
                scope.items.clear()
            return dict(spaces=rooms)
        if path not in ('/files/abort','/files/chunk'):
            _allow(scope.stamp and data.get('room')=='mine' and data.get('stamp')==scope.stamp)
        if path == '/files/list':
            _allow(data.get('q') in (scope.prefix,*scope.metadata) and data.get('folder')=='*'
                   and data.get('trash') is False)
            result = client.call(path,data)
            rows = [x for x in result['items'] if scope.owns(x['name']) and '档案室' in x['tags']]
            scope.items.update({x['id']:x['name'] for x in rows})
            return dict(items=rows,total=result['total'],size=result['size'],revision=result['revision'])
        if path in ('/files/read','/files/history'):
            _allow(type(data.get('id')) is str and data['id'] in scope.items)
            return client.call(path,data)
        if path == '/files/receipt':
            _allow(set(data)=={'key','room','stamp'})
            return self._checked_receipt(client.receipt('files',data['key'],
                         scope=dict(room='mine', stamp=scope.stamp)))
        _allow(self.write and self.context['private_access']=='write')
        if path == '/files/begin':
            _allow(self.names_only == (data.get('name')=='am-'+scope.namespace[:28]+'-codexnames.json'))
            _allow(self.upload is None and scope.owns(data.get('name')) and data.get('folder')==''
                   and data.get('tags')==['档案室'] and data.get('note')=='私人档案'
                   and (data.get('id')=='' or scope.items.get(data.get('id'))==data['name'])
                   and type(data.get('bytes')) is int and 0 < data['bytes'] <= BLOCK + 16384)
            result = client.call(path,data)
            if 'committed' in result:
                self._checked_receipt(result['committed'])
            else:
                self.upload = result['upload']
            return result
        _allow(self.upload and data.get('upload')==self.upload)
        if path == '/files/chunk':
            _allow(set(data)=={'upload','offset'} and type(data['offset']) is int
                   and 0<=data['offset']<=BLOCK)
            return client.call(path,frame['binary'],{'X-Upload':self.upload,'X-Offset':str(data['offset'])})
        _allow(path in ('/files/finish','/files/abort'))
        result = client.call(path,data)
        self.upload = None
        return self._checked_receipt(result) if path=='/files/finish' else result

    def cleanup(self):
        if self.upload:
            try:
                self.scope.client.call('/files/abort',dict(upload=self.upload))
            except Exception:
                pass


class Worker:
    """One serial channel, per-call deadlines including all callbacks to the core."""
    def __init__(self, members, *, label_for=None, package=None, import_for=None, owner_session=False):
        self.package = package
        self._owner_session=owner_session
        # Only a separate single-account owner worker may opt in. The
        # desktop supervisor, desk, connectors and MCP never get this grant.
        self._import_for = import_for
        self.members = members
        self.label_for = label_for
        self._gate = threading.Lock()
        self._state = threading.Lock()
        self._proc = None
        self._scopes = {}

    @property
    def alive(self):
        p = self._proc
        return p is not None and p.poll() is None

    @property
    def pid(self):
        p = self._proc
        return p.pid if p is not None and p.poll() is None else None

    def _drop(self,p):
        with self._state:
            if self._proc is p:
                self._proc = None
                self._scopes = {}
        if p is not None:
            try:
                if p.poll() is None:
                    p.kill()
            except OSError:
                pass

    def stop(self):
        p = self._proc
        if p is not None:
            self._drop(p)
            try:
                p.wait(timeout=1)
            except subprocess.TimeoutExpired:
                return
            for stream in (p.stdin,p.stdout):
                try:stream.close()
                except OSError:pass

    def _bounded(self, timeout, operation, starting=False):
        end = time.monotonic()+timeout
        if timeout <= 0 or not self._gate.acquire(timeout=timeout):
            raise WorkerDown('档案室正忙，请稍后按原号核对。')
        try:
            if starting:
                if self.alive:
                    return
                self.stop()
                try:
                    # Do not forward personal settings, tool tokens or agent connection variables.
                    env = {k:os.environ[k] for k in ('SystemRoot','SystemDrive','WINDIR','TEMP','TMP')
                           if k in os.environ}
                    proc=subprocess.Popen([str(ROOT/'core/app/runtime/python.exe'),'-IBu','-X','utf8',
                          str(ROOT/'desktop/payload110.py'),'archive-room'],cwd=ROOT,env=env,stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0,
                          creationflags=subprocess.CREATE_NO_WINDOW)
                except OSError:
                    raise WorkerDown('档案室组件无法启动，请核对本机体验包。') from None
                with self._state:
                    self._proc = proc
                    self._scopes = {}
            else:
                proc=self._proc
                if proc is None or proc.poll() is not None:
                    raise WorkerDown()
            output=queue.Queue(maxsize=1)
            def pump():
                try:
                    output.put(operation(proc))
                except Rejected as err:
                    output.put(err)
                except Exception:
                    output.put(WorkerDown())
            threading.Thread(target=pump,name='archive-pipe',daemon=True).start()
            try:
                result=output.get(timeout=max(0,end-time.monotonic()))
            except queue.Empty:
                self._drop(proc)
                raise WorkerDown('档案室响应超时，已中止该进程，请按原操作号核对。') from None
            if isinstance(result,WorkerDown) or self._proc is not proc or proc.poll() is not None:
                self._drop(proc)
                raise WorkerDown()
            if isinstance(result,Rejected):
                raise result
            return result
        finally:
            self._gate.release()

    def start(self,timeout=12):
        def handshake(p):
            if not self.package:
                raise WorkerDown('档案室尚未安装。')
            view=memoryview(self.package)
            while view:
                count=p.stdin.write(view)
                if not count:raise WorkerDown()
                view=view[count:]
            p.stdin.flush()
            if receive(p.stdout) != dict(type='ready',wire=WIRE,module='archive-room'):
                raise WorkerDown()
        self._bounded(timeout,handshake,True)

    def request(self,alias,channel,payload,timeout=25):
        _allow(type(alias) is str and alias in self.members)
        correction = channel in ('owner_correction','member_correction')
        once = channel == 'codex_once'
        if once:
            _allow(self.label_for is not None and self._import_for == alias and
                   set(self.members)=={alias} and re.fullmatch('hx[0-9]{6}', alias) and
                   type(payload) is dict and ('provider' not in payload or self._owner_session) and (payload.get('action') in ('check','commit','names_check','names_commit')
                   or self._owner_session and payload.get('action') in ('anchors','outline','names_sync')))
        if type(payload) is not dict or not (once or correction or channel in ('desk','agent','health','seed','example130')):
            raise Rejected(400,'请求类型不正确。')
        if channel in ('health','seed') and payload:
            raise Rejected(400,'不接受额外参数。')
        if channel=='desk' and (type(payload.get('op')) is not str or payload['op'] not in READS|WRITES):
            raise Rejected(400,'档案操作不可用。')
        if channel=='example130':
            # This is a host control, never a desk op or a member tool.
            _allow(self.label_for is None and alias in ('star','ink','yue','xi')
                   and set(payload)=={'action','lang'} and payload['lang'] in ('zh-CN','en')
                   and (payload['action']=='probe' or
                        (payload['action']=='create' and alias in ('star','ink'))))
        if correction:
            _allow(payload.get('op')=='edit' and set(payload)=={'op','id','key','etag','title','topic','text'})
        writable=((once and payload['action'] in ('commit','names_commit','names_sync')) or correction or channel=='seed' or (channel=='example130' and payload['action']=='create')
                  or channel=='agent' and payload.get('name')=='archive_write'
                  or channel=='desk' and (payload['op'] in WRITES
                      or payload['op']=='history11' and payload.get('action')=='import'
                      or payload['op']=='curate11' and payload.get('action')=='stage'))
        def run(p):
            label = self.label_for(alias) if self.label_for else None
            if self.label_for:
                _allow(type(label) is str and label.strip() and channel not in ('seed','example130')
                       and not (channel == 'desk' and payload.get('op') == 'history11'))
            if alias not in self._scopes:self._scopes[alias]=_Scope(self.members[alias])
            proxy=_Request(self._scopes[alias],writable,once and payload['action'] in ('names_commit','names_sync'))
            try:
                send(p.stdin,dict(type='request',alias=alias,channel=channel,payload=payload,
                                  owner_label=label))
                while self._proc is p and p.poll() is None:
                    frame=receive(p.stdout)
                    kind=frame.get('type')
                    if kind=='return' and type(frame.get('value')) is dict:
                        return frame['value']
                    if kind=='refusal':
                        status=frame.get('status')
                        if status in (400,401,403,404,409,413,422):
                            raise Rejected(status,frame['message'])
                    if kind!='call' or self._proc is not p or p.poll() is not None:
                        raise WorkerDown()
                    try:
                        value=proxy.invoke(frame)
                    except Exception as exc:
                        code=getattr(exc,'status',None)
                        if code not in (400,401,403,404,409,413,422):
                            raise WorkerDown() from None
                        send(p.stdin,dict(type='denied',status=code))
                    else:
                        if isinstance(value,bytes):
                            send(p.stdin,dict(type='reply'),value)
                        else:
                            send(p.stdin,dict(type='reply',value=value))
                raise WorkerDown()
            finally:
                proxy.cleanup()
        return self._bounded(timeout,run)
