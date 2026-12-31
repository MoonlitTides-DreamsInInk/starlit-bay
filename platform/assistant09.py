"""本机合成成员的 stdio 入口。可临时配对或使用桌面明确批准的本机绑定。"""
import http.client
from pathlib import Path
import re
import secrets
import threading
import sys

# -I 不把脚本目录加入路径。只加载同版 stdio 协议和本机封装工具。
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import member_stdio as member
    from desktop.link_local import Local, proof
finally:
    sys.path.pop(0)


class Endpoint(member.Endpoint):
    """公开连接号与核对码均不能代替私有凭据。仅在只读核对阶段重新连接。"""

    def __init__(self, port, channel, home=None):
        if ((home is None and (type(port) is not int or not 1024 <= port <= 65535))
                or (home is not None and port is not None) or type(channel) is not str
                or not re.fullmatch('[0-9a-f]{32}', channel)):
            raise member.Failed(400, '请核对连接参数。')
        try:
            self.local = Local(home) if home is not None else None
        except Exception:
            raise member.Failed(400, '请核对本机体验目录。') from None
        self.port = port
        self.channel = channel
        self._grant = '' if self.local else secrets.token_hex(32)
        self._lock = threading.RLock()
        self._route = None
        self._requested = False
        self._identity = None

    def _refresh(self, previous_key=None):
        if not self.local:
            return False
        try:
            route = self.local.route(self.channel)
        except Exception:
            raise member.Failed(403, '无法核对本机绑定，请在工作台检查。') from None
        if not route or (self._route and any(route[k] != self._route[k]
                                             for k in ('alias', 'signature', 'channel'))):
            raise member.Failed(403, '本机绑定已结束或变更，请重新配对。')
        if not 1024 <= route['port'] <= 65535:
            raise member.Failed(503, '请先打开本机工作台。')
        if previous_key == route['key']:
            raise member.Failed(403, '此连接已被占用或授权已失效。')
        if self._route and route['key'] == self._route['key']:
            return False
        nonce = secrets.token_hex(16)
        self.port = route['port']
        self._grant = proof(route['key'], nonce)
        try:
            self._status('request', nonce=nonce, expected=route['alias'])
        except member.Failed as exc:
            # This request itself may have retired a stale process. Only use
            # another proof if the workbench has just rotated the local key.
            if exc.status == 403 and previous_key is None:
                return self._refresh(route['key'])
            raise
        self._route = route
        return True

    def _post(self, action, **fields):
        if not self._grant:
            raise member.Failed(403, '本次连接已结束。')
        data = member.encode(dict(channel=self.channel, action=action, **fields)).encode('utf8')
        if len(data) > member.MAX_LINE:
            raise member.Failed(413, '请求超出大小限制。')
        # Resuming can revalidate several historical versions and their original receipts.
        long_read = fields.get('name') in ('member_me','resume_work','memory_resume','memory_scan','memory_propose')
        connection = http.client.HTTPConnection('127.0.0.1', self.port,
                                                timeout=2 if action in ('close','pulse') else 32 if long_read else 15)
        try:
            connection.request('POST', '/connect', data,
                               {'Content-Type': 'application/json', 'X-LDC-Claim': self._grant})
            return self._reply(connection.getresponse(), fields.get('name'))
        except TimeoutError:
            raise member.Failed(504, '本机连接超时。请用原请求号核对结果。') from None
        except (OSError, http.client.HTTPException):
            raise member.Failed(503, '本机连接已断开。请用原请求号核对结果。') from None
        except (ValueError, RecursionError):
            raise member.Failed(502, '本机服务未返回有效结果。') from None
        finally:
            connection.close()

    def _status(self, action='status', expected=None, **fields):
        if action == 'status' and self._identity is None:
            raise member.Failed(403, '本次连接尚未建立。')
        if action == 'status':
            self._refresh()
        try:
            row = self._post(action, **fields)
        except member.Failed as exc:
            # The old lease may just have expired after sleep. Only retry status.
            if action != 'status' or exc.status != 403 or not self._refresh():
                raise
            row = self._post(action)
        if (row.keys() - {'onboarding'} != {'state', 'alias', 'label', 'code', 'seconds', 'tools'}
                or 'onboarding' in row and (row['state'] != 'online' or type(row['onboarding']) is not dict)
                or row['state'] not in ('pending', 'online') or row['alias'] not in member.MEMBERS
                or type(row['label']) is not str or not row['label'].strip()
                or len(row['label']) > 128 or not row['label'].isprintable()
                or type(row['code']) is not str or not (re.fullmatch('[0-9A-F]{8}', row['code'])
                    or self.local and row['state'] == 'online' and row['code'] == '')
                or type(row['seconds']) is not int or row['seconds'] < 0
                or type(row['tools']) is not list or 'link_status' not in row['tools']
                or not all(type(n) is str and n in member.SCHEMAS for n in row['tools'])
                or len(set(row['tools'])) != len(row['tools'])):
            raise member.Failed(502, '连接状态无效。')
        identity = row['alias'], row['code']
        if action == 'request':
            if (not self.local and row['state'] != 'pending') or (self.local and row['alias'] != expected):
                raise member.Failed(502, '请在工作台重新核对连接。')
            self._identity = identity
            self._allowed = frozenset(row['tools'])
        elif identity != self._identity:
            raise member.Failed(403, '连接身份已变化。请在工作台重新核对。')
        elif not self._allowed.issuperset(row['tools']):
            raise member.Failed(403, '连接权限已变化。请在工作台重新核对。')
        return row

    def request(self):
        if self._requested:
            raise member.Failed(409, '本进程已申请过连接。')
        self._requested = True
        if self.local:
            self._refresh()
        else:
            self._status('request')

    def listing(self):
        with self._lock:
            return self._status()['tools']

    def invoke(self, name, args):
        with self._lock:
            return self._invoke(name, args)

    def _invoke(self, name, args):
        if not member.valid(dict(name=name, arguments=args)):
            raise member.Failed(400, '请核对工具名称及参数。')
        # 目录可在核对前展示，调用时重新核对。宿主仍需在执行处检查现权。
        row = self._status()
        tools = row.pop('tools')
        if name == 'link_status':
            if row['state'] == 'online':
                row['code'] = ''
            return row
        if row['state'] != 'online':
            raise member.Failed(403, '请先用 link_status 核对连接码并在工作台确认。')
        if name not in tools:
            raise member.Failed(403, '本次连接没有这项授权。')
        result = self._post('call', name=name, arguments=args)
        if name == 'member_me' and (result.get('alias') != row['alias']
                                    or not set(result['tools']).issubset(tools)):
            raise member.Failed(502, '成员信息与本次连接不一致。')
        return result

    def _pulse(self):
        self._refresh()
        pulse = self._post('pulse')
        if self.local and pulse == {'alive': True, 'renew': True}:
            nonce = secrets.token_hex(16)
            if self._post('renew', nonce=nonce) != {'renewed': True}:
                raise member.Failed(502, '本机连接续期结果无效。')
            self._grant = proof(self._route['key'], nonce)
        elif pulse != ({'alive': True, 'renew': False} if self.local else {'alive': True}):
            raise member.Failed(502, '本机连接状态无效。')

    def keepalive(self, stopped):
        # No business reads, no retry of writes and no extension of the approved time.
        while not stopped.wait(4):
            if not self._lock.acquire(blocking=False):
                # A slow source check must not time out the lease. Do not refresh,
                # rotate credentials or re-run a pending business call on this path.
                try:
                    self._post('pulse')
                except member.Failed:
                    pass
                continue
            try:
                if stopped.is_set():
                    return
                self._pulse()
            except member.Failed as exc:
                if exc.status == 403:
                    return
            finally:
                self._lock.release()

    def close(self):
        with self._lock:
            try:
                if self._requested and self._grant:
                    result = self._post('close')
                    if result.keys() != {'closed'} or result['closed'] is not True:
                        raise member.Failed(502, '未能核对连接关闭结果。')
            except member.Failed as exc:
                if not self.local or exc.status not in (403, 503, 504):
                    raise
            finally:
                self._identity = self._route = None
                self._grant = ''


def main(opts):
    try:
        if (len(opts) != 4 or opts[0] not in ('--port', '--home') or opts[2] != '--channel'
                or (opts[0] == '--port' and not re.fullmatch('[1-9][0-9]{3,4}', opts[1]))):
            raise member.Failed(400, '请核对连接参数。')
        endpoint = Endpoint(int(opts[1]), opts[3]) if opts[0] == '--port' else Endpoint(None, opts[3], opts[1])
        stopped = threading.Event()
        try:
            endpoint.request()
            threading.Thread(target=endpoint.keepalive, args=(stopped,), daemon=True).start()
            member.NOTE += ' 核准后请查看 member_me 的入驻提示，使用 bay_help 查询已授权功能的手册和示例。'
            member.Server(endpoint).run()
        finally:
            stopped.set()
            endpoint.close()
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        # 命令行、异常消息、服务回包和调用正文均不进诊断。
        status = exc.status if isinstance(exc, member.Failed) else 500
        print(type(exc).__name__, status, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
