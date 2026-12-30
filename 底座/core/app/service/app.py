"""Local loopback API only. No web UI, business routes, samples or capture."""
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import json
import threading
import sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from registry import Portal,fields,need,fresh,Denied,Conflict,is_id,hashof,blob,Locked
from storage import DEFAULT,pairs,LAB

class Server(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False
    def __init__(self,home,create=False,port=0,backup_dir=None,*,access=None,monitor=None):
        self.monitor=monitor
        self.policy=self.offline="default-src 'none'"
        if not access or access is LAB:raise PermissionError()
        super().__init__(('127.0.0.1',port),Handler)
        self.host='127.0.0.1:'+str(self.server_port)
        self.origin='http://'+self.host
        try:
            self.p=Portal(home,create,backup_dir,access=access)
        except BaseException:
            super().server_close()
            raise
    def server_bind(self):
        if self.monitor:
            import socket
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

    def service_actions(self):
        if self.monitor:self.monitor.tick()

    def process_request(self,request,client_address):
        if self.monitor and not self.monitor.begin():
            self.shutdown_request(request)
            return
        try:super().process_request(request,client_address)
        except BaseException:
            if self.monitor:self.monitor.end()
            raise

    def process_request_thread(self,*args):
        try:super().process_request_thread(*args)
        finally:
            if self.monitor:self.monitor.end()

    def server_close(self):
        try:self.p.close()
        finally:super().server_close()


class Handler(BaseHTTPRequestHandler):
    timeout=5
    server_version='LDC-07'
    sys_version=''
    def log_message(self,*a):pass
    def handle(self):
        # Dropped replies never replay a completed action.
        try:super().handle()
        except (ConnectionResetError,ConnectionAbortedError,BrokenPipeError):self.close_connection=True
    def send_error(self,code,*a,**kw):self.reply(code)
    def reply(self,code,result=None,extra=None):
        if self.server.monitor:self.server.monitor.reply(code)
        html=type(result)==bytes
        raw=result if html else (b'' if code in (202,204) else blob(result or {}))
        self.close_connection=True
        self.send_response(code)
        if html and self.path=='/files/read':
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Content-Disposition','attachment')
        else:self.send_header('Content-Type','text/html; charset=utf-8' if html else 'application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('Content-Security-Policy',self.server.offline if self.path=='/apply.html' else self.server.policy)
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers()
        if raw:self.wfile.write(raw)

    def valid(self):
        return (self.headers.get_all('Host')==[self.server.host] and
                not any(k.lower() in ('forwarded','content-encoding','transfer-encoding','expect')
                  or k.lower().startswith('x-forwarded-') for k in self.headers))
    def do_GET(self):
        return self.reply(404)

    def do_POST(self):
        s=self.server
        origins=self.headers.get_all('Origin',[])
        if not self.valid() or (origins!=[s.origin] and not (self.path=='/mcp' and not origins)):
            return self.reply(403)
        binary=self.path=='/files/chunk'
        if self.headers.get_all('Content-Type')!=['application/octet-stream' if binary else 'application/json']:return self.reply(415)
        sizes=self.headers.get_all('Content-Length',[])
        if len(sizes)!=1 or not sizes[0].isascii() or not sizes[0].isdigit() or len(sizes[0])>8:
            return self.reply(400)
        n=int(sizes[0])
        if not 1<=n<=(1048576 if binary else 262144 if self.path in ('/focus51','/mcp') else 16384):return self.reply(413)
        try:
            raw=self.rfile.read(n)
            if len(raw)!=n:raise ValueError()
            if binary:
                body=raw
            else:
                body=json.loads(raw.decode(),object_pairs_hook=pairs)
                if type(body)!=dict:raise ValueError()
                blob(body)
        except (Locked,ValueError,RecursionError,TimeoutError):return self.reply(400)
        p=s.p
        with p.lock:
            if s.monitor and s.monitor.draining.is_set():return self.reply(503)
            try:
                p.ready()
                outcome=self.route(p,body,raw)
            except PermissionError:return self.reply(401)
            except Denied:return self.reply(404)
            except Conflict:return self.reply(409)
            except (TypeError,ValueError,RecursionError):return self.reply(400)
            except Exception:
                p.frozen=True
                p.clear()
                return self.reply(503)
        if type(outcome)==tuple:return self.reply(*outcome)
        return self.reply(200,outcome)

    def route(self,p,d,raw):
        path=self.path
        auth=self.headers.get_all('Authorization',[])
        if p.identity:
            if path.startswith('/auth/'):
                if auth:raise PermissionError()
                return p.identity.public(path,d)
            if path=='/session' or p.identity.mode()!='login':raise PermissionError()
        if path in ('/session','/apply'):
            if auth:raise PermissionError()
            if path=='/session':
                fields(d,'code')
                try:return p.open(d['code'])
                except Denied:raise PermissionError() from None
            return p.apply(d,'online')
        if len(auth)!=1 or not auth[0].startswith('Bearer '):raise PermissionError()
        token=auth[0][7:]
        try:
            g=p.auth(token,(self.headers,path,raw))
        except PermissionError:
            # The tool has not been dispatched. An expired assistant session can
            # safely distinguish this refusal from a lost reply after a commit.
            if path=='/mcp':return (401,dict(stage='before_dispatch',code='unauthorized'))
            raise
        if p.identity and path.startswith('/security/'):return p.identity.change(g,path,d)
        if p.identity and getattr(g,'remembered',False):
            from identity06 import requires_step
            if requires_step(path,d) and not p.identity.step(g,d.pop('verify_password',None)):
                return (403,{})
        if path=='/files/chunk':
            up=self.headers.get_all('X-Upload',[])
            off=self.headers.get_all('X-Offset',[])
            if len(up)!=1 or len(off)!=1 or len(off[0])>12 or not off[0].isascii() or not off[0].isdigit():
                raise ValueError()
            return p.archive.chunk(g,up[0],int(off[0]),d)
        if path.startswith('/files/'):return p.archive.route(g,path[7:],d)
        if path in ('/logout','/disconnect'):
            fields(d)
            if path=='/logout' and p.identity:p.identity.forget(g)
            p.sessions.pop(hashof(token))
            p.archive.sweep()
            p.protocol.sweep()
            return {}
        if path in ('/modules/context','/modules/list'):
            from extension import view
            return view(p,g,path,d)
        if path=='/state':
            fields(d)
            state=p.state(g)
            state['usage']=p.data['usage']
            if self.server.monitor and state['kind']=='owner':
                state['runtime']=self.server.monitor.view(p.store)
                state['connectors']={x.id:x.calls for x in p.sessions.values() if x.id!='owner'
                                     and p.data['devices'][x.id].get('channel')=='mcp'}
            return state
        if path=='/mcp':
            need(g.id!='owner')
            headers={}
            for key in self.headers:
                if key.lower().startswith('mcp-'):
                    if len(self.headers.get_all(key))!=1:raise ValueError()
                    headers[key.lower()]=self.headers[key]
            status,msg,extra=p.protocol.dispatch(g,d,headers)
            if (status==200 and msg and 'result' in msg and 'resultType' in msg['result']
                    and d.get('method') in ('server/discover','tools/list')):
                msg['result'].update(ttlMs=0,cacheScope='private')
            return status,msg,extra
        if path=='/action':return p.action(g,d)
        need(g.id=='owner' and not g.claim)
        if path=='/query':
            fields(d,'key')
            k=d['key']
            need(is_id(k))
            r=p.data['receipts'].get(k)
            need(r and not r.get('device'))
            return dict(op=r['op'],key=k,result=r['result'])
        if path in ('/preview','/import'):
            return p.apply(d,'offline',preview=path=='/preview')
        if path=='/renew':
            fields(d,'device','seq')
            need(is_id(d['device']))
            fresh(type(d['seq'])==int and d['seq']==p.store.head['seq'])
            return dict(code=p.issue(d['device']))
        raise Denied()
