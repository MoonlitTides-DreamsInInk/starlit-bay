"""Private, revocable leases for local synthetic member clients. No browser issuance."""
import os,re,secrets,threading,time
from .catalog import ROOM,ROOT
from .errors import require
from .foundation import n

TALK='exchange'
WORK='collaboration'
from .bay_roster import ASSISTANTS as ACTORS
READ={TALK:'talk_list talk_room talk_read talk_summary talk_receipt talk_contacts',
      WORK:'work_board work_summary work_read work_receipt work_thread',
      ROOM:'archive_current archive_recall archive_read archive_context archive_receipt'}
WRITE={TALK:'talk_send talk_seen talk_profile talk_preference talk_group',
       WORK:'work_project work_post work_create work_accept work_discuss work_submit work_return work_approve '
            'work_decline work_request_reassign work_reassign work_keep work_pause work_resume work_ask_help work_answer_help',
       ROOM:'archive_write'}
SCOPES=frozenset(READ)
TOOL={name:mid for group in (READ,WRITE) for mid,names in group.items() for name in names.split()}

def local_env():
    return {k:v for k,v in os.environ.items() if k.upper() in ('WINDIR','SYSTEMROOT','TEMP','TMP')}

class Lease:
    def __init__(self,bus,alias,scopes,write,ttl,writable_scopes=None):
        require(alias!='star' and alias in bus.base.members and type(write) is bool and 0<ttl<=600,403)
        require(scopes and set(scopes)<=SCOPES,403)
        allowed=set(scopes) if writable_scopes is None else set(writable_scopes)
        require(allowed<=set(scopes),403)
        self.alias=alias
        self.bus=bus
        self.parts={}
        self.tools=['member_me']
        self.until=time.monotonic()+ttl
        self.revoked=threading.Event()
        for mid in sorted(set(scopes)):
            if mid==ROOM:
                port=bus.bind(alias,'assistant')
                writable=bus.check(alias)[1]
            else:
                port=bus.suite.port(alias,mid,ttl)
                writable=port.binding[-1]
            self.parts[mid]=port
            self.tools.extend(READ[mid].split())
            if write and mid in allowed and writable:self.tools.extend(WRITE[mid].split())
        if ROOM in self.parts:
            memory=bus.supervisor.available('memory')
            archive=bus.supervisor.available(ROOM)
            if not archive:
                self.tools.remove('archive_context')
            if not memory:
                self.tools=[t for t in self.tools if t not in ('archive_current','archive_write','archive_receipt')]
            if memory and (ROOT/'desktop/continuation11.py').is_file():
                self.tools.append('memory_resume')
                if archive:
                    self.tools.append('memory_scan')
                    if 'archive_write' in self.tools:self.tools.append('memory_propose')
        has_source=bool({TALK,WORK}&self.parts.keys())
        if has_source and getattr(bus,'inbox',None):
            self.tools.extend(['member_inbox','resume_work'])
            if 'talk_send' in self.tools or 'work_submit' in self.tools:self.tools.append('member_status')
        if has_source and 'archive_write' in self.tools:
            if (ROOT/'desktop/work_memory.py').is_file():self.tools.append('remember_work')
        self.guard()

    def close(self):
        self.revoked.set()
        for part in self.parts.values():part.close()

    def guard(self):
        require(not self.revoked.is_set() and time.monotonic()<self.until,403,'本次助手连接已结束。')

    def call(self,name,args):
        self.guard()
        require(type(name) is str and name in self.tools,403,'助手未获得此项授权。')
        require(type(args) is dict and len(n.blob(args))<=65536)
        require(not {'alias','actor','member','caller','sender','device','target','module','scope','token'}&args.keys(),403)
        if name=='member_me':
            require(not args)
            for mid,port in self.parts.items():
                if mid==ROOM:self.bus._bound(port)
                else:require(port.slot.bound(self.alias)==port.binding,403,'授权已变化。')
            result=dict(alias=self.alias,label=self.bus.base.labels[self.alias],
                        synthetic=not getattr(self.bus.base,'formal',False),version='1.2.0',
                        tools=list(self.tools),expires_in=max(0,int(self.until-time.monotonic())))
        elif name in ('member_inbox','resume_work'):
            require(not args)
            result=self.bus.inbox.collect(self) if name=='member_inbox' else self.bus.inbox.resume(self)
        elif name=='member_status':
            result=self.bus.inbox.set_presence(self,args)
        elif name=='memory_resume':
            from .continuation11 import private
            result=private(self,args)
        elif name in ('memory_scan','memory_propose'):
            from .continuation11 import organize
            result=organize(self,args,name=='memory_propose')
        elif name=='remember_work':
            from .work_memory import remember
            result=remember(self,args)
        else:
            mid=TOOL[name]
            part=self.parts[mid]
            if mid==ROOM:
                # The archive worker validates the actual content against its own schema.
                require(name!='archive_write' or args.get('kind') in ('笔记','待办','约定','偏好'),403)
                result=part.call(dict(api=1,target=ROOM,method=name,arguments=args))
            else:
                result=part.call(name.split('_',1)[1],args)
                if name=='talk_contacts' and self.bus.inbox:
                    result['presence']=self.bus.inbox.presence()
        self.guard()
        return result

class MemberConnections:
    def __init__(self,server):
        self.server=server
        self.lock=threading.Lock()
        self._active={}

    def issue(self,alias,*,scopes=SCOPES,write=False,ttl=180,writable_scopes=None,restrict=None):
        # Only host code calls this. The browser and MCP tools cannot acquire another identity.
        lease=Lease(self.server.bus,alias,scopes,write,ttl,writable_scopes)
        if restrict is not None:  # The synthetic host may further narrow this one short lease.
            try:lease=restrict(lease)
            except Exception:
                lease.close()
                raise
        with self.lock:
            require(not self.server.done.is_set(),403)
            for token,old in tuple(self._active.items()):
                if time.monotonic()>=old.until:
                    self._active.pop(token).close()
            require(len(self._active)<16,409,'本机助手连接已满。')
            token=secrets.token_hex(32)
            self._active[token]=lease
            return dict(LDC_LAB_GRANT=token,LDC_LAB_PORT=str(self.server.server_port))

    def call(self,token,body):
        require(re.fullmatch('[a-f0-9]{64}',token or ''),403)
        with self.lock:lease=self._active.get(token)
        require(lease and not self.server.done.is_set(),403,'助手连接未授权或已结束。')
        require(set(body)=={'name','arguments'})
        return lease.call(body['name'],body['arguments'])

    def revoke(self,token):
        with self.lock:
            lease=self._active.pop(token,None)
            if lease:lease.close()

    def close(self):
        with self.lock:
            for lease in self._active.values():lease.close()
            self._active.clear()
