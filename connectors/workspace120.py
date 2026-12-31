"""Trusted local workspace SDK. No credentials, messages or prompts in the route index.

Workspace(root, home, profile, host, workspace, *, formal=False, account=None)
uses only an existing local terminal. The same module runs as a JSON-lines
bridge for trusted plugins. Business sessions must use the scoped interface.
"""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
from pathlib import Path
import argparse
import importlib
import json
import os
import re
import sys
import threading
import time

PROTOCOL = 'bay.workspace/1'
VERSION = '1.2.0'
HERE = Path(__file__).resolve().parent
ACCOUNT = re.compile(r'hx[0-9]{6}')
MEMBER = re.compile(r'(?:star|ink|xi|yue|hx[0-9]{6})')
EVENT = re.compile(r'[a-f0-9]{32}')
SESSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,159}')
LEVELS = ('native', 'bridge', 'mapped')
HOSTS = ('codex', 'dsh')


def _check(condition, message='无法核对工作区身份或会话，已保留原目录。'):
    if not condition:
        raise ValueError(message)


def _companion(name):
    # Both the source tree and the flat client ZIP ship peers beside this file.
    path = HERE/(name+'.py')
    _check(path.resolve(strict=True) == path)
    if not __package__ and str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    module = importlib.import_module('.'+name, __package__) if __package__ else importlib.import_module(name)
    _check(Path(module.__file__).resolve(strict=True) == path)
    return module


def _id(*parts):
    return sha256(json.dumps([PROTOCOL, *parts], ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def _base(path):
    path = Path(path)
    _check(path.is_absolute() and re.fullmatch(r'[a-zA-Z]:', path.drive)
           and not any(part in ('.', '..') or ':' in part or part.endswith((' ', '.')) for part in path.parts[1:])
           and path.resolve() == path, '请指定本机绝对路径，不能使用链接或相对路径。')
    return path


def conversation(account, event):
    """Use verified event metadata, never a title, nickname or a prompt fragment."""
    _check(type(event) is dict and type(event.get('id')) is str and EVENT.fullmatch(event['id']))
    room, sender, kind = (event.get(k) for k in ('room', 'sender', 'kind'))
    _check(type(room) is str and type(sender) is str and type(kind) is str and sender != account)
    _check(MEMBER.fullmatch(sender) or sender == 'system')
    if kind == 'dm':
        _check(sender != 'system' and room in ('dm:'+sender+':'+account, 'dm:'+account+':'+sender))
        room = 'dm:'+':'.join(sorted((account, sender)))
        source = 'exchange'
    elif room == 'all' or re.fullmatch(r'g-[0-9a-f]{32}', room):
        _check(kind == 'mention')
        source = 'exchange'
    else:
        _check(re.fullmatch(r'project:[0-9a-f]{32}', room) and kind not in ('dm', 'mention')
               and re.fullmatch('[a-z_]{2,32}', kind))
        source = 'collaboration'
    _check(event.get('source', source) == source)
    return room


class Workspace:
    """Local terminal lifetime with a private, per-identity persistent route index."""

    def __init__(self, root, home, profile, host, workspace, *, formal=False, account=None):
        self.root, self.home, self.parent = map(_base, (root, home, workspace))
        _check(host in HOSTS and type(formal) is bool and type(profile) is str and
               not profile.startswith(('trial-', 'demo19-')) and
               (account is None or type(account) is str and ACCOUNT.fullmatch(account)))
        _check(not self.parent.is_relative_to(self.home) and
               (not self.parent.is_relative_to(self.root) or self.root/'checks' in self.parent.parents),
               '工作区父目录应独立于工作台程序和数据目录。')
        source = self.root/'desktop/device18.py'
        _check(source.resolve(strict=True) == source)
        if str(self.root) not in sys.path:
            sys.path.insert(0, str(self.root))
        from desktop import device18
        from desktop.errors import DeliveryError
        from desktop.foundation import n, FORMAL_HOME
        _check(Path(device18.__file__).resolve() == source)
        self.local, self.win, self.failure = device18, n.win07, DeliveryError
        self.host, self.profile, self.account, self.formal = host, profile, account, formal
        self.client = device18.Local(self.home, profile, formal=formal, expected=account)
        checks = self.root/'checks'
        self.isolated = not FORMAL_HOME and checks in self.home.parents and checks in self.parent.parents
        self.identity = self.workspace = self.boot = ''
        self.state, self.reconnects, self.tools = 'starting', 0, ()
        self.lock = threading.RLock()
        self.owned = {}
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *ignored):
        self.close()

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            self.owned.clear()
            self.client.close()
            self.state = 'closed'

    def _mount(self, site, account):
        identity = _id(site, account, self.host, os.path.normcase(str(self.parent)), self.formal)
        _check(not self.identity or self.identity == identity)
        self.parent.mkdir(parents=True, exist_ok=True)
        for directory in (*reversed(self.parent.parents), self.parent):
            self.local.node(directory, True)
        self.anchor = self.parent/(self.host+'-'+identity[:16])
        folder = self.anchor/'幻星湾'
        self.path = self.anchor/'workspace120.wrapped'
        self.fence = self.anchor/'workspace120.lock'
        # Only the process that exclusively creates the directory may initialize
        # it. A missing or corrupted index is never grounds to adopt old files.
        try:
            self.win.private(self.anchor)
            fresh = True
        except FileExistsError:
            fresh = False
        self.local.node(self.anchor, True)
        self.win.verify_private(self.anchor, True)
        if fresh:
            self.win.private(folder)
            self.local.put(self.fence, b'0')
        else:
            for _ in range(40):
                if self.path.exists():
                    break
                time.sleep(.025)
        self.context = self.local.blob([PROTOCOL, identity, self.local.node(self.anchor, True),
                                        self.local.node(folder, True)])
        if fresh:
            self.local.write_file(self.path, dict(identity=identity, routes={}, pending={}, done={}), self.context)
        self.identity, self.workspace = identity, str(folder)
        self.account = self.client.expected = account

    @contextmanager
    def _index(self):
        """Serialize read-modify-write across all plugins and processes on Windows."""
        import msvcrt
        from desktop.link_local import node
        with self.lock:
            _check(not self.closed and self.identity and self.context == self.local.blob(
                [PROTOCOL, self.identity, node(self.anchor, True), node(Path(self.workspace), True)]))
            node(self.fence)
            with self.fence.open('r+b', buffering=0) as f:
                for retry in range(81):
                    try:
                        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        if retry == 80:
                            raise
                        time.sleep(.025)
                try:
                    data = self.local.read_file(self.path, self.context)
                    _check(data['identity'] == self.identity and set(data) == {'identity','routes','pending','done'})
                    before = self.local.blob(data)
                    yield data
                    if before != self.local.blob(data):
                        self.local.write_file(self.path, data, self.context)
                finally:
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)

    def _receipt(self, eid):
        if 'wake_receipt' not in self.tools:
            return False
        receipt = self.client.invoke('wake_receipt', {'id':eid})
        return receipt.get('event') == eid and receipt.get('confirmed') is True

    def _recover(self):
        with self._index() as data:
            pending = list(data['pending'])
        # Never keep the index lock over IPC. A missing receipt is not a retry.
        for eid in pending:
            if self._receipt(eid):
                self._finish(eid, recovered=True)

    def _status(self, state):
        self.state = state
        result = dict(state=state, protocol=PROTOCOL, host=self.host, synthetic=self.client.synthetic,
                      account=self.account or '', reconnects=self.reconnects)
        if state == 'active':
            result.update(identity=self.identity, workspace=self.workspace, tools=list(self.tools))
        else:
            self.owned.clear()
        return result

    def connect(self):
        """Recheck the terminal and server boot. Never apply, rotate or switch accounts here."""
        with self.lock:
            _check(not self.closed)
            try:
                route = self.client.route()
                status = self.client.invoke('account_status', {})
                _check(status.get('synthetic') is self.client.synthetic)
                if status['state'] != 'active':
                    return self._status(status['state'])
                account = status['account']
                _check(ACCOUNT.fullmatch(account) and self.account in (None, account))
                if 'member_me' not in status.get('tools', ()):
                    return self._status('waiting')
                changed = route['boot'] != self.boot or self.state != 'active'
                if changed:
                    me = self.client.invoke('member_me', {})
                    _check(me['alias'] == me['account'] == account and me['synthetic'] is self.client.synthetic
                           and me['version'] == VERSION and self.client.route() == route)
                    self._mount(route['site'], account)
                    self.owned.clear()
                    self.tools = tuple(me['tools'])
                    self._recover()
                    if self.boot:
                        self.reconnects += 1
                    self.boot = route['boot']
                self.tools = tuple(status['tools'])
                if 'wake_set' in self.tools:
                    w = self.client.invoke('wake_status', {})
                    _check(w.get('account') == account)
                    if w.get('fresh') is True and w.get('authorized') is True and w.get('enabled') is True:
                        self.client.invoke('wake_set', dict(mode='online', initial=True))
                return self._status('active')
            except self.failure as exc:
                if exc.status == 503:
                    return self._status('disconnected')
                self._status('blocked')
                raise
            except Exception:
                self._status('blocked')
                raise

    def _active(self):
        _check(self.state == 'active' and not self.closed and self.client.route()['boot'] == self.boot)
        current = self.client.invoke('account_status', {})
        _check(current['state'] == 'active' and current['account'] == self.account)

    def _route(self, item, key, eid, state):
        return dict(state=state, key=key, identity=self.identity, workspace=self.workspace,
                    account=self.account, host=self.host, event=eid, **item)

    def reserve(self, event):
        """Only after wake_validate. A previous incomplete event always returns held."""
        with self.lock:
            self._active()
            self._recover()
            room = conversation(self.account, event)
            key, eid = _id(self.identity, room), event['id']
            with self._index() as data:
                routes, pending, done = data['routes'], data['pending'], data['done']
                item = routes.get(key, dict(room=room, session='', level='unbound'))
                _check(item['room'] == room and pending.get(eid, key) == done.get(eid, key) == key)
                if eid in done:
                    state = 'duplicate'
                elif eid in pending or key in pending.values():
                    state = 'held'
                else:
                    state = 'resume' if item['session'] else 'new'
                    routes[key] = item
                    pending[eid] = key
                    self.owned[key] = eid
                return self._route(item, key, eid, state)

    def bind(self, key, session, level='native'):
        with self.lock:
            self._active()
            _check(type(key) is str and key in self.owned and type(session) is str and
                   SESSION.fullmatch(session) and level in LEVELS)
            eid = self.owned[key]
            with self._index() as data:
                _check(data['pending'].get(eid) == key)
                item = data['routes'][key]
                _check(not item['session'] or (item['session'], item['level']) == (session, level),
                       '已有固定会话，不能重新分配。')
                _check(not any(k != key and r['session'] == session for k,r in data['routes'].items()),
                       '此会话已用于另一个目标。')
                item.update(session=session, level=level)
                return self._route(item, key, eid, 'resume')

    def _finish(self, eid, *, recovered=False):
        with self._index() as data:
            if eid in data['done']:
                return dict(event=eid, state='duplicate')
            key = data['pending'].get(eid)
            _check(key and (recovered or (self.owned.get(key) == eid and data['routes'][key]['session'])))
            data['done'][eid] = data['pending'].pop(eid)
            self.owned.pop(key, None)
            return dict(event=eid, state='confirmed')

    def finish(self, event_id):
        """Call only after confirmation. Do not save the reply or retry a write."""
        with self.lock:
            self._active()
            return self._finish(event_id)

    def resume(self, topic='', audience='private', enabled=False, limit=3):
        if enabled is True and audience == 'private':
            _check(self.connect()['state'] == 'active')
        return _companion('memory120').resume(self.client, topic=topic, audience=audience,
                                               enabled=enabled, limit=limit)

    def step(self, adapter, *, fixed=None):
        """Synthetic native turns only. No production fallback to a test reply."""
        _check(self.isolated or (adapter is None and fixed is None), '仅可在本版隔离验证目录使用原生演练。')
        return _companion('receiver120').Receiver(self, adapter, fixed=fixed).step()

    def plan(self):
        """Return configuration to the local operator only. Never edit a harness profile."""
        _check(self.connect()['state'] == 'active')
        cmd = self.root/'core/app/runtime/python.exe'
        script = HERE/'bay18.py'
        _check(cmd.resolve(strict=True) == cmd and script.resolve(strict=True) == script)
        args = ['-IBu', '-X', 'utf8', str(script), '--root', str(self.root), '--home', str(self.home),
                '--profile', self.profile, '--expect-account', self.account, '--workspace', str(self.parent),
                '--wake-host', self.host, '--workspace-mode', 'observe']
        if self.formal:
            args.append('--formal')
        result = dict(protocol=PROTOCOL, account=self.account, host=self.host, workspace=self.workspace,
                      command=str(cmd), args=args, mode='observe')
        if self.host == 'codex':
            result['mcp_servers'] = {'bay_workspace_'+self.identity[:16]: dict(command=str(cmd), args=args)}
        else:
            result['plugin'] = dict(root=str(self.root), home=str(self.home), profile=self.profile,
                                    account=self.account, formal=self.formal, enabled=True,
                                    workspace=str(self.parent), workspaceMode='observe')
        return result


class WorkspaceListener:
    """Lives and stops with the opted-in local plugin. EOF releases all listeners."""
    def __init__(self, ws, mode='observe', period=4.0, *, fixed=None, on_confirmed=None):
        # Process-local, trusted *test* fixtures only. Neither CLI configuration
        # nor incoming messages can supply a callback or name a function.
        _check(mode == 'native' and ws.isolated or fixed is on_confirmed is None)
        _check(fixed is None or callable(fixed))
        _check(on_confirmed is None or callable(on_confirmed))
        self.fixed, self.on_confirmed = fixed, on_confirmed
        _check(mode == 'observe' or mode == 'native' and ws.isolated,
               '已安装客户端仅支持工作区状态观察。')
        self.ws, self.mode, self.period = ws, mode, period
        self.report = dict(state='starting', mode=mode, host=ws.host)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name='workspace120-'+ws.host)

    def start(self):
        self.thread.start()
        return self

    def close(self):
        self.stop.set()
        self.thread.join(180)
        if self.thread.is_alive():
            raise TimeoutError('workspace listener shutdown')

    def _run(self):
        ws, delay, adapter = self.ws, self.period, None
        with ExitStack() as stack:
            stack.callback(ws.close)
            while not self.stop.is_set():
                info = dict(mode=self.mode, host=ws.host)
                try:
                    status = ws.connect()
                    state = status['state']
                    info.update(state=state, account=status['account'], reconnects=ws.reconnects)
                    if state == 'active':
                        info['bound'] = True
                        if 'wake_next' not in ws.tools:
                            info['receiver'] = 'unavailable'
                        elif self.mode == 'observe':
                            observed = ws.client.invoke('wake_next', dict(host=ws.host, observe=True))
                            _check(observed.get('state') != 'ready')
                            info.update(receiver=observed['state'], pending=observed.get('pending'))
                        elif not self.stop.is_set():
                            if adapter is None:
                                # Lab adapters are not imported by shipped/observation clients.
                                cls = 'Codex120' if ws.host == 'codex' else 'Dsh120'
                                module = importlib.import_module('adapters.'+ws.host+'120')
                                adapter = stack.enter_context(getattr(module, cls)(ws.workspace, ws.account))
                            result = ws.step(adapter, fixed=self.fixed)
                            info['receiver'] = result['state']
                            if (result['state'] == 'confirmed' and self.on_confirmed
                                    and not self.stop.is_set()):
                                # Exactly the newly confirmed receipt. No prompt, arguments,
                                # sender-provided commands or recovered effects are replayed.
                                self.on_confirmed(dict(result))
                    self.report = info
                    if state == 'revoked' or ws.account and state in ('cancelled', 'expired', 'rejected'):
                        break
                    delay = min(25, delay*1.6) if state == 'disconnected' else self.period
                except Exception as exc:
                    # Never return host text, paths, prompts, stack traces or raw credentials.
                    self.report = dict(state='blocked', host=ws.host, mode=self.mode, error=type(exc).__name__)
                    delay = min(25, delay*1.6)
                self.stop.wait(delay)


def invoke(ws, request, valid):
    """A trusted plugin can drive an approved terminal and its own validated claim."""
    _check(type(request) is dict and set(request) == {'name','arguments'})
    name, args = request['name'], request['arguments']
    _check(type(name) is str and type(args) is dict)
    if name == 'workspace_connect' and not args:
        return ws.connect()
    if name == 'workspace_reserve' and set(args) == {'event'}:
        from desktop.wake120 import validate
        event = args['event']
        validate(ws.client, event)
        return ws.reserve(event)
    if name == 'workspace_bind' and set(args) in ({'key','session'},{'key','session','level'}):
        return ws.bind(**args)
    if name == 'workspace_finish' and set(args) == {'id'}:
        _check(ws._receipt(args['id']))
        return ws.finish(args['id'])
    _check(valid(request))
    if name == 'wake_next':
        _check(args.get('host') == ws.host)
    return ws.client.invoke(name, args)


def main():
    parser = argparse.ArgumentParser(description='本机受信任插件接入，不能暴露给群、项目或未授权助手。')
    for name in ('root','home','workspace'):
        parser.add_argument('--'+name, required=True, type=Path)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--host', required=True, choices=HOSTS)
    parser.add_argument('--account')
    parser.add_argument('--formal', action='store_true')
    parser.add_argument('--plan', action='store_true', help='核验本人、初始化工作区并输出接线配置，不覆盖宿主项目。')
    args = parser.parse_args()
    with Workspace(args.root, args.home, args.profile, args.host, args.workspace,
                   formal=args.formal, account=args.account) as ws:
        if args.plan:
            print(json.dumps(ws.plan(), ensure_ascii=False, indent=2))
            return
        from desktop.contract18 import install
        import member_stdio as m
        _check(m.SERVER['version'] == VERSION)
        install(m)
        for line in iter(lambda:sys.stdin.buffer.readline(65537), b''):
            if len(line)>65536 or not line.endswith(b'\n'):
                break
            try:
                value = invoke(ws, json.loads(line.decode('utf8')), m.valid)
                result = dict(ok=True, value=value)
            except ws.failure as exc:
                result = dict(ok=False, status=exc.status)
            except (KeyError, ValueError, TypeError):
                result = dict(ok=False, status=400)
            except Exception:
                result = dict(ok=False, status=503)
            print(json.dumps(result, ensure_ascii=False, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.exit('Workspace unavailable. Check the approved local account and workspace.')
