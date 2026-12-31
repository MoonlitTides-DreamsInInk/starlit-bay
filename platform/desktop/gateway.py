"""Loopback view of an already bound desktop. Never imports a payload module."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from contextlib import contextmanager
import json,sys,os,threading,secrets,time,subprocess
from .catalog import ROOT,ROOM,WEB,BASE_WEB,SIDES,HUB_WEB
from .foundation import n
from .members import MemberConnections
from . import installed110, first130
from .outbox import DeliveryError,require
LIMIT=1048576

class Handle(BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass
    def setup(self):
        super().setup()
        self.connection.settimeout(6)
    def send(self,status,value,kind='application/json; charset=utf-8'):
        raw = value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        try:self.wfile.write(raw)
        except (ConnectionError,TimeoutError):pass
    def do_GET(self):
        if self.server.locked14 or self.headers.get_all('Host')!=[self.server.address] or not self.path.startswith('/'):
            return self.send(404,{})
        name=self.path[1:]
        if not name:
            name='index.html' if self.server.bus.supervisor.online else 'base/index.html'
        if name in SIDES:name='hub.html'
        if name in ('desktop/crew.js','desktop/crew.css') and self.server.crew is None:
            return self.send(404,{})
        if name in ('desktop/inbox.js','desktop/inbox.css') and self.server.bus.inbox is None:
            return self.send(404,{})
        if name in ('desktop/link.js','desktop/link.css') and self.server.links is None:
            return self.send(404,{})
        if name in ('desktop/notices.js','desktop/notices.css') and self.server.notices is None:
            return self.send(404,{})
        kind=BASE_WEB.get(name) or WEB.get(name) or HUB_WEB.get(name)
        if not kind:return self.send(404,{})
        try:
            if name in installed110.WEB_OWNERS:
                content=installed110.asset(self.server.bus,name)
                if content is None:raise OSError()
            else:
                path=ROOT/'web'/name
                if path.resolve()!=path:raise OSError()
                content=n.read(path)
                if name=='base/lang130.js':
                    content=first130.bootstrap(self.server,content)
            if name=='hub.html' and self.path!='/exchange':
                content=content.replace(b'<link rel="stylesheet" href="/social17.css"><script defer src="/social17.js"></script>',b'')
        except Exception:
            if self.path=='/' and name=='index.html':
                content=n.read(ROOT/'web/base/index.html')
            else:return self.send(404,{})
        if kind=='text/html':
            if name=='index.html':
                service=self.server.bus.supervisor
                archive=service.available(ROOM)
                memory=service.available('memory')
                flags=f'<html data-archive="{int(archive)}" data-memory="{int(memory)}" '
                content=content.replace(b'<html ',flags.encode('ascii'),1)
                for asset, present in (('folders',archive), ('organize11',archive), ('memory',memory)):
                    if not present:
                        for tag in ('<link rel="stylesheet" href="/'+asset+'.css">',
                                    '<script defer src="/'+asset+'.js"></script>'):
                            content=content.replace(tag.encode('ascii'),b'')
            content=first130.shell(self.server,content)
        if self.server.formal and kind=='text/html':
            content=content.replace(b'<html ',b'<html data-edition="candidate" ',1)
            content=content.replace(b'<link rel="stylesheet" href="/desktop/crew.css"><script defer src="/desktop/crew.js"></script>',b'')
            content=content.replace(b'<link rel="stylesheet" href="/desktop/link.css"><script defer src="/desktop/link.js"></script>',b'')
        self.send(200,content,kind+('; charset=utf-8' if kind.startswith('text/') else ''))

    def do_POST(self):
        s=self.server
        account=self.path=='/account18'
        is_member=self.path=='/member'
        joining=account or self.path=='/connect'
        is_agent=self.path in ('/agent','/member','/connect','/account18')
        mode='X-LDC-Claim' if joining else 'X-LDC-Member' if is_member else 'X-Archive-Agent' if is_agent else 'X-Archive'
        if (self.path not in ('/api','/agent','/member','/connect','/account18') or self.headers.get_all('Host')!=[s.address] or
            self.headers.get_all('Origin',[])!=([] if is_agent else [s.origin]) or
            self.headers.get_all('Content-Type')!=['application/json'] or
            self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1 or
            len(self.headers.get_all(mode,[]))!=1):
            return self.send(403,dict(error='仅限本机授权会话。'))
        if s.locked14 and not joining:
            return self.send(403,dict(error='请先在本机解锁管理界面。'))
        token=self.headers[mode]
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=(128*1024 if is_agent else 6*LIMIT):return self.send(413,dict(error='提交的文字太长。'))
            body=json.loads(self.rfile.read(size).decode())
            require(type(body)==dict)
            if size>2*LIMIT and body.get('op')!='transit':return self.send(413,dict(error='提交的文字太长。'))
            require(not s.done.is_set(),503 if joining and body.get('action')=='resident_xi' else 403,'工作台已关闭。')
            if account:
                require(s.bay18 is not None,403)
                value=s.bay18.request(token,body)
            elif joining:
                require(s.links is not None,403)
                value=s.links.connect(token,body)
            elif is_member:
                value=s.members.call(token,body)
            elif is_agent:
                require(set(body)=={'name','arguments'})
                with s.gate:
                    grant=s.agents.get(token)
                    require(grant and grant[1]>time.monotonic(),403,'本次助手连接已结束。')
                value=grant[0].call(dict(api=1,target=ROOM,method=body['name'],arguments=body['arguments']))
            else:
                with s.desktop14(token) as alias:
                    value=s.page(alias,body)
                    return self.send(200,value)
            self.send(200,value)
        except DeliveryError as ex:
            self.send(ex.status,dict(error=str(ex),fallback=ex.status==503 and not s.bus.supervisor.online))
        except n.Refusal as ex:self.send(ex.status if ex.status in (401,403,404,409,422) else 400,dict(error=str(ex)))
        except (KeyError,ValueError,TypeError,UnicodeError,RecursionError):self.send(400,dict(error='内容或格式不符合要求。'))
        except Exception:self.send(503,dict(error='操作未确认，请按原号核对。'))

class LocalServer(ThreadingHTTPServer):
    # Browser windows burst-load local assets alongside two resident clients.
    request_queue_size=64
    allow_reuse_address=False
    daemon_threads=False
    def handle_error(self,*_): pass

    @contextmanager
    def desktop14(self,token):
        with self.admission:
            alias=self.windows.get(token)
            require(not self.locked14 and alias is not None,403,'请从桌面入口重新打开。')
            self.pending14+=1
        try:
            yield alias
        finally:
            with self.admission:
                self.pending14-=1
                self.admission.notify_all()

    def _issue14(self):
        from .bay_roster import MEMBERS
        aliases=('star',) if self.formal else MEMBERS
        self.handles={alias:secrets.token_hex(32) for alias in aliases}
        self.windows={token:alias for alias,token in self.handles.items()}
        self.secret=self.handles['star' if self.formal or self.bus.base._folder==ROOT/'体验数据' else 'ink']
        self.url=self.origin+'/#'+self.secret
        self.locked14=False

    def lock14(self):
        # Quiesce the old management windows before dropping owner access. The
        # separate /connect path continues checking its own signed member grants.
        with self.admission:
            require(self.formal and not self.done.is_set(),403)
            self.locked14=True
            self.windows.clear()
            self.handles.clear()
            self.secret=self.url=''
            self.admission.wait_for(lambda: not self.pending14)
            for token in tuple(self.agents):self.revoke_agent(token)
            self.members.close()

    def unlock14(self):
        with self.admission:
            require(self.formal and self.locked14 and not self.done.is_set()
                    and getattr(self.bus.base,'_session_password',None) is not None,403)
            self._issue14()

    def page(self,alias,body):
        require(not self.locked14,403,'管理界面已锁定。')
        op=body.get('op')
        require(type(op)==str)
        bus=self.bus
        if self.formal:
            require(alias=='star' and op not in ('switch','suite_switch','base_switch','crew','history11'),
                    403,'单机版只使用当前登录的本人身份，未开放演示或导入。')
        if op in ('first130','example130'):
            require(alias=='star',403)
            with self.first_lock:
                if op=='first130':
                    return first130.page(self,alias,body)
                require(not self.formal,403)
                from . import example130
                return example130.page(self,alias,body)
        if op=='member_memory120':
            from .member_memory120 import page
            return page(self,alias,body)
        if op=='lookup120':
            require(self.bay18 is not None and alias=='star' and set(body)=={'op','name','args'}
                    and type(body['args']) is dict,403)
            from .lookup120 import owner
            with self.bay18.lock:
                return owner(self.bay18,alias,body['name'],body['args'])
        if op=='accounts18':
            require(self.bay18 is not None and (not self.formal or alias=="star"),403)
            return self.bay18.page(alias,body)
        if op=='exit':
            require(set(body)=={'op'})
            self.done.set()
            return dict(stopping=True)
        if op=='bay_help':
            require(set(body)<={'op','section','name','query','version'})
            from .help14 import desktop_guide
            return desktop_guide(self,alias,**{k:v for k,v in body.items() if k!='op'})
        if op=='manual104':
            from .help14 import desktop_tools
            tools=desktop_tools(self,alias) if body.get('action')=='seen' else ()
            return bus.manuals.page(alias,body,tools)
        if op=='desktop_modules':
            require(set(body)=={'op'})
            view=bus.snapshot(alias)
            view.update(labels=bus.base.labels,alias=alias)
            if not view['active']:
                view.update(alerts=bus.transit.alerts(alias))
            return view
        if op=='member_inbox':
            require(self.bus.inbox is not None,409,'收件箱未安装。')
            return self.bus.inbox.page(alias,body)
        if op=='link':
            require(self.links is not None,409,'本机接入未启用。')
            require(not self.formal,403)
            return self.links.page(alias,body)
        if op=='notices':
            require(self.notices is not None,409,'消息中心未启用。')
            return self.notices.handle(alias,body)
        if op=='harness15':
            require(self.harness is not None and not self.formal,409,'双端协作暂不可用。')
            return self.harness.page(alias,body)
        if op=='resident_xi':
            require(self.resident is not None and not self.formal,409,'常驻协作暂不可用。')
            return self.resident.page(alias,body)
        if op=='crew':
            require(self.crew is not None,409,'当前副本未安装助手扩展。')
            return self.crew.handle(alias,body)
        if op=='onboard121':
            from .join121 import page
            with self.first_lock:
                return page(self,alias,body)
        if op=='clients17':
            from .clients17 import deliver
            bus.transit._access(alias)
            return deliver(bus.base._folder,body)
        if op=='suite':return bus.suite.call(alias,body)
        if op=='suite_badges':
            require(set(body)=={'op'})
            counts={}
            for mid,slot in bus.suite.slots.items():
                try:counts[mid]=slot.execute(alias,'summary',{})['count']
                except DeliveryError:pass
            return dict(counts=counts)
        if op=='suite_status':
            require(set(body)=={'op','module'})
            view=bus.suite.status(alias,body['module'])
            if body['module']=='exchange':
                if bus.inbox:view['presence']=bus.inbox.presence()
                if alias=='star':view['projectActivity']=bus.suite.slots['collaboration'].changed[alias]
            if self.formal:
                view.update(formal=True,synthetic=False)
                if body['module']=='collaboration':
                    people=self.bay18.people
                    view['labels']={a:label for a,label in bus.base.labels.items() if a=='star' or
                                    'collaboration' in people.get(a,{}).get('scopes',[])}
            return view
        if op=='suite_switch':
            require(set(body)=={'op','target'} and type(body['target'])==str and body['target'] in self.handles)
            bus.transit._access(body['target'])
            return dict(ticket=self.handles[body['target']])
        if op=='base_switch':
            require(set(body)=={'op','target'} and type(body['target']) is str and body['target'] in self.handles)
            require(not bus.supervisor.online,409,'请在当前书桌中切换合成成员。')
            # This selector and all its identities exist only in the local synthetic host.
            bus.transit._access(body['target'])
            return dict(ticket=self.handles[body['target']])
        if op=='transit':
            result=bus.transit.handle(alias,body)
            if body.get('action') not in ('list','read'):
                bus.changes[alias]+=1
            return result
        if op=='module_control':
            require(set(body)=={'op','id','action'} and type(body['id'])==str)
            installed110.control(bus,alias,body['id'],body['action'])
            return bus.snapshot(alias)
        # A transition invalidates pending module reads, never the desktop session.
        generation=bus.supervisor.generation
        try:
            value=self.archive_page(alias,op,body)
        except (DeliveryError,n.Refusal):
            require(generation==bus.supervisor.generation and bus.supervisor.online,503,'模块已切换，请重新核对。')
            raise
        require(generation==bus.supervisor.generation and bus.supervisor.online,503,'模块已切换，请重新核对。')
        return value

    def archive_page(self,alias,op,body):
        bus=self.bus
        if op=='switch':
            target=body.get('target')
            require(type(target)==str and target in self.handles and set(body)=={'op','target'})
            bus.check(target)
            return dict(ticket=self.handles[target])
        require(op!='brief11',403,'请从本人续接入口读取。')
        if op in ('history11','curate11'):
            with bus.serial:
                writing=body.get('action') in ('import','stage')
                binding=bus.check(alias,writing)[0]
                try:
                    result=bus.supervisor.invoke(alias,'desk',body,timeout=45 if writing else 15)
                    require(binding==bus.check(alias,writing)[0],403,'当前身份或授权已变化。')
                    return result
                finally:
                    # A batch can partially commit before an interrupted reply.
                    if writing:
                        bus.changes[alias]+=1
                        if op=='history11' and alias!='star':
                            if not hasattr(bus,'_source_editions120'):
                                bus._source_editions120={}
                            bus._source_editions120[alias]=n.code()
                            bus.changes['star']+=1
        if op=='memory':
            return bus.memory_page(alias,body)
        if op in ('alive','space'):
            require(bus.supervisor.online,503,'底座仍在运行，正在重新核对档案室。')
            binding,write=bus.check(alias)
            if bus.memory:bus.memory.changed(alias)
            return dict(formal=self.formal,synthetic=not self.formal,writable=write,stamp=n.hashof(binding),alias=alias,labels=bus.base.labels,generation=bus.supervisor.generation,changes=bus.changes[alias],
                        activity=[slot.changed[alias] for slot in bus.suite.slots.values()],
                        alerts=bus.transit.alerts(alias,checked=True))
        if op=='assistant_preview':
            require(bus.supervisor.available('memory'),409,'请先启用记忆库。')
            require(set(body)=={'op'})
            return self.preview(alias)
        if op=='read':
            doc=bus.supervisor.invoke(alias,'desk',body)
            if doc.get('kind')=='资料':
                with bus.serial:
                    try:bus._continuity().describe(alias,doc)
                    except DeliveryError:doc['attachment_unavailable']=True
                    bus.check(alias)
            return doc
        if op in ('create','edit','pause','restore','confirm','finish','undo','relink',
                  'folder_create','folder_move','folder_assign','folder_delete','folder_rename','profile_save','organizer11'):
            with bus.serial:
                result=bus.supervisor.invoke(alias,'desk',body,timeout=45 if op in ('create','edit') else 15)
                if op in ('pause','restore'):
                    # Invalidate already-open source previews on the next desk refresh.
                    if not hasattr(bus,'_source_editions120'):
                        bus._source_editions120={}
                    bus._source_editions120[alias]=n.code()
                    if alias!='star':bus.changes['star']+=1
                bus.changes[alias]+=1
                return result
        return bus.supervisor.invoke(alias,'desk',body)

    def issue_agent(self,alias,*,ttl=600):
        require(0<ttl<=600 and alias in self.handles,403)
        port=self.bus.bind(alias,'assistant')
        with self.gate:
            require(not self.done.is_set(),403)
            now=time.monotonic()
            for token,(existing,end) in tuple(self.agents.items()):
                if now>=end:self.revoke_agent(token)
            require(len(self.agents)<32,409,'助手连接已满。')
            token=secrets.token_hex(32)
            self.agents[token]=(port,now+ttl)
            return {'ARCHIVE_LAB_TOKEN':token,'ARCHIVE_LAB_PORT':str(self.server_port)}

    def revoke_agent(self,token):
        with self.gate:
            grant=self.agents.pop(token,None)
            if grant:grant[0].close()

    def preview(self,alias):
        env=self.issue_agent(alias,ttl=40)
        try:
            env.update({k:v for k,v in os.environ.items() if k.upper() in ('WINDIR','SYSTEMROOT','TEMP','TMP')})
            child=subprocess.run([sys.executable,'-IBu','-X','utf8',str(ROOT/'agent_stdio.py'),'--resume'],
                                 cwd=ROOT,env=env,stdin=subprocess.DEVNULL,capture_output=True,
                                 timeout=32,creationflags=subprocess.CREATE_NO_WINDOW)
            require(not child.returncode,503,'助手未能续接，请核对模块和当前授权。')
            result=json.loads(child.stdout.decode('utf8'))
            self.bus.check(alias)
            return result
        finally:self.revoke_agent(env['ARCHIVE_LAB_TOKEN'])

@contextmanager
def serve(bus,locked=False):
    with LocalServer(('127.0.0.1',0),Handle) as s:
        s.address='127.0.0.1:'+str(s.server_port)
        s.origin='http://'+s.address
        s.bus=bus
        s.formal=getattr(bus.base,'formal',False)
        require(not locked or s.formal,403)
        s.gate=threading.RLock()
        s.first_lock=threading.RLock()
        s.admission=threading.Condition(s.gate)
        s.pending14=0
        s.locked14=locked
        s.handles,s.windows,s.agents={},{},{}
        s.secret=s.url=''
        if not locked:s._issue14()
        s.done=threading.Event()
        s.notices=None
        try:
            if (ROOT/'desktop/notices.py').is_file():
                from .notices import Notices
                s.notices=Notices(bus)
        except (ImportError, SyntaxError, OSError, RuntimeError, ValueError):
            s.notices=None
        s.members=MemberConnections(s)
        bus.inbox=None
        try:
            if (ROOT/'desktop/inbox.py').is_file():
                from .inbox import Inbox
                bus.inbox=Inbox(s)
        except (ImportError,SyntaxError,OSError,RuntimeError):
            bus.inbox=None
        s.links=None
        try:
            entries=('assistant09.py','member_stdio.py','desktop/link_local.py','desktop/links.py','web/desktop/link.js','web/desktop/link.css')
            if not s.formal and all((ROOT/i).is_file() and (ROOT/i).resolve()==ROOT/i for i in entries):
                from .links import Links
                s.links=Links(s)
        except (ImportError,SyntaxError,OSError,RuntimeError):
            s.links=None
        s.bay18=None
        from .accounts18 import Accounts
        s.bay18=Accounts(s)
        s.crew=None
        # A missing or damaged optional runner must not block the three independent modules.
        try:
            files=('member_stdio.py','desktop/crew.py','desktop/crew_client.py',
                   'modules/crew_actor.py','modules/crew08.py','modules/recall08.py',
                   'web/desktop/crew.js','web/desktop/crew.css')
            if not s.formal and all((ROOT/f).is_file() and (ROOT/f).resolve()==ROOT/f for f in files):
                from .crew import Crew
                s.crew=Crew(s)
        except (ImportError, SyntaxError, OSError, RuntimeError):
            s.crew=None
        s.harness=None
        if not s.formal:
            try:
                from .native15 import NativeDesk
                s.harness=NativeDesk(s)
            except Exception:
                # A damaged optional component cannot take down archive, chat, or projects.
                s.harness=None
        s.resident=None
        if not s.formal and s.links:
            try:
                from .resident_xi import Resident
                s.resident=Resident(s)
            except Exception:
                # The optional pilot must never prevent the other modules from opening.
                s.resident=None
        worker=threading.Thread(target=s.serve_forever,args=(.12,),daemon=True)
        worker.start()
        cleanup=None
        if s.bay18 and s.bay18.demo:
            from .temps19 import watch
            cleanup=watch(s.done)
            s.bay18.demo.restore()
        try:yield s
        finally:
            s.done.set()
            if s.bay18:s.bay18.close()
            if cleanup:cleanup.join(8)
            if s.harness:s.harness.close()
            if s.resident:s.resident.close()
            if s.links:s.links.close()
            s.members.close()
            if s.crew:s.crew.close()
            with s.gate:
                s.windows.clear()
                for token in tuple(s.agents):s.revoke_agent(token)
            s.shutdown()
            worker.join()
