"""First-party communication and work slots. No client-selected path, identity or backend."""
import hashlib, json, os, secrets, subprocess, sys, threading, time
from .catalog import ROOT, ROOM, SIDES
from .foundation import n,dpapi
from .recovery13 import before_commit
from .errors import require,DeliveryError
from .outbox import eligible
from .work_schema110 import check_task_commit

EX='exchange'
TEAM='collaboration'

class Slot:
    """A failed or missing payload never replaces a known copy with new samples."""
    def __init__(self,bus,folder,mid):
        self.bus,self.mid=bus,mid
        self.lock=threading.RLock()
        self.root=folder
        self.path=folder/(mid+'.wrapped')
        self.site=bus.base.members['star'].site
        self.entropy=n.blob(['suite-1',self.site,str(folder),mid])
        self.status='uninstalled'
        self.image=None
        self.wanted='uninstalled'
        self.revision=None
        self.generation=0
        self.counts={}
        self.summaries={}
        self.changed={a:0 for a in bus.base.labels}
        self.seal=None
        self.identity=None
        self.pages=None
        if mid==EX:
            from .exchange20 import Pages
            self.pages=Pages(folder,self.site)

    def _run(self,state,action='_init',alias=None,args=None,write=False):
        require(self.image is not None,409,'请先安装模块。')
        env={k:v for k,v in os.environ.items() if k.upper() in ('WINDIR','SYSTEMROOT','TEMP','TMP')}
        formal=getattr(self.bus.base,'formal',False)
        raw=n.blob(dict(action=action,alias=alias,args=args,write=write,state=state,formal=formal,roster=self.bus.base.labels,
                        labels=self.bus.base.labels if formal and self.mid==EX and action in ('list','room','contacts','profile','observe') else None))
        proc=subprocess.run([sys.executable,'-IBu','-X','utf8',str(ROOT/'desktop/payload110.py'),self.mid],
                            cwd=ROOT,env=env,input=self.image.frame+raw,capture_output=True,timeout=12,
                            creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode or len(proc.stdout)>18*1024*1024:raise ValueError()
        result=json.loads(proc.stdout)
        if 'error' in result:raise DeliveryError(result['status'],result['error'])
        # Exchange writes return only the changes. A growing transcript
        # must never be sent back as one size-limited worker response.
        if 'exchange_delta' in result:
            delta=result.pop('exchange_delta')
            records=state['messages']
            if action=='send':
                records=records+delta
            elif action=='seen':
                changed=set(delta)
                records=[dict(m,read_by=[*m['read_by'],alias]) if m['id'] in changed else m for m in records]
            else:
                state=delta
            result['state']=dict(state,messages=records)
        return result

    def _load(self):
        if n.node(self.root,True)!=self.identity:raise ValueError()
        encrypted=n.read(self.path)
        current=hashlib.sha256(encrypted).digest()
        if self.seal is not None and current!=self.seal:raise ValueError()
        data=n.decode(dpapi(encrypted,self.entropy,True))
        if not isinstance(data,dict):raise ValueError()
        self.seal=current
        return self.pages.unpack(data) if self.pages else data

    def _save(self,state,new=False):
        if n.node(self.root,True)!=self.identity:raise ValueError()
        old=self.pages.previous if self.pages else set()
        data=n.blob(self.pages.prepare(state) if self.pages else state)
        require(self.pages or len(data)<=16*1024*1024,413,'这个模块已达 16 MB 容量，未继续写入。')
        encrypted=dpapi(data,self.entropy)
        temp=self.root/('.'+self.mid+'-'+secrets.token_hex(12))
        if n.node(self.root,True)!=self.identity:raise ValueError()
        try:
            n.put(temp,encrypted)
            before_commit(self.root)
            if new:os.rename(temp,self.path)
            else:
                self._load()
                os.replace(temp,self.path)
            self.seal=hashlib.sha256(encrypted).digest()
            if self._load()!=state:raise ValueError()
            if self.pages:self.pages.discard(old)
        finally:
            if os.path.lexists(temp):
                n.node(temp)
                temp.unlink()

    def boot(self,first):
        try:
            if self.image is None:return
            entry=self.bus.base.registration(self.mid)
            if self.wanted!='enabled':self.status='disabled'
            elif not entry and not getattr(self.bus.base,'locked14',False):
                # The owner already confirmed this bundle. A first install may
                # have stopped after saving the initial slot but before registering.
                # control loads the existing sealed slot and never overwrites it.
                self.control('enable')
            elif not entry or entry['status']!='enabled':self.status='failed'
            else:self.control('restart')
        except Exception:self.status='failed'

    def control(self,action):
        require(action in ('enable','disable','restart'))
        with self.lock:
            try:
                if action=='disable':
                    # Do not strand an initialized but unregistered storage file.
                    # A fresh, complete registration must first be reconciled.
                    if os.path.lexists(self.path) and self.bus.base.registration(self.mid) is None:
                        self.identity=n.node(self.root,True)
                        self._run(self._load())
                        self.bus.base.install(SIDES[self.mid])
                    row=self.bus.base.disable(self.mid)
                    self.status='disabled' if row else 'uninstalled'
                    self.revision=None
                    self.counts.clear()
                    self.summaries.clear()
                    self.generation+=1
                    return
                require(self.image and self.wanted=='enabled',409,'请先安装并启用模块。')
                manifest=SIDES[self.mid]
                old=self.bus.base.registration(self.mid)
                if action=='restart':require(old and old['status']=='enabled',409,'请先启用模块。')
                self.status='starting'
                self.identity=n.node(self.root,True)
                new=not os.path.lexists(self.path)
                if new and (old is not None or self.seal is not None):raise ValueError()
                reply=self._run(None if new else self._load())
                if new:self._save(reply['state'],True)
                row=self.bus.base.install(manifest)
                self.revision=row['revision']
                self.generation+=1
                self.counts=reply['counts']
                self.summaries=reply.get('summaries',{})
                self.status='enabled'
            except Exception as error:
                self.status='failed'
                if isinstance(error,DeliveryError):raise
                raise DeliveryError(503,'该模块暂时无法核验，已保留原数据。') from None

    def bound(self,alias):
        require(self.status=='enabled',503,'该模块未启用或已中断，请返回模块面板核对。')
        try:
            c=self.bus.base.member(alias)
            context=c.call('/modules/context',dict(id=self.mid,revision=self.revision,api=1))
            space=next((s for s in c.call('/files/spaces')['spaces'] if s['room']=='mine'),None)
            require(space and context['private_access'] in ('read','write'),403,'当前成员不可用。')
            return (c.site,context['member'],context['namespace'],self.revision,space['stamp'],
                    self.generation,bool(space['write'] and context['private_access']=='write'))
        except n.Refusal:raise DeliveryError(403,'授权已变化，请重新核对。') from None

    def execute(self,alias,action,args,lease=None):
        with self.lock:
            binding=self.bound(alias)
            require(lease is None or binding==lease,403,'本次连接已结束。')
            if action=='summary':
                require(not args)
                return dict(self.summaries.get(alias,dict(count=self.counts.get(alias,0))))
            try:
                state=self._load()
                reply=self._run(state,action,alias,args,False if action=='_wake19' else binding[-1])
                require(self.bound(alias)==binding,403,'授权已变化。')
                if 'state' in reply and reply['state']!=state:
                    require(binding[-1],403)
                    if self.mid==TEAM:
                        check_task_commit(state,reply['state'],alias,action,args,reply['value']['id'])
                    if self.mid==TEAM and getattr(self.bus.base,'formal',False):
                        # Only new assignments need a current grant. Historical
                        # projects and already committed receipts stay readable.
                        targets=list(args['members']) if action=='project' else []
                        targets.extend(args[k] for k in ('assignee','reviewer','helper') if k in args)
                        if targets:
                            people=self.bus.base.accounts.data['people']
                            require(all(a=='star' or (a in people and not people[a]['frozen'] and
                                        TEAM in people[a]['scopes']) for a in targets),
                                    403,'所选成员尚未获准参与协作，请核对账号与设备。')
                    self._save(reply['state'])
                    self.counts=reply['counts']
                    self.summaries=reply.get('summaries',{})
                    for who in set(reply.get('notify',[])):
                        if who in self.changed:self.changed[who]+=1
                return reply['value']
            except DeliveryError:raise
            except Exception:
                self.status='failed'
                raise DeliveryError(503,'此模块响应中断。可以回到书桌单独重启并按原号检查。') from None

class MemberPort:
    """Host-only, actor-bound adapter for explicit local work. No background schedule."""
    def __init__(self,slot,alias,seconds):
        require(0<seconds<=600 and alias in slot.bus.base.labels,403)
        self.slot,self.alias=slot,alias
        self.binding=slot.bound(alias)
        self.until=time.monotonic()+seconds

    def close(self):
        self.until=0

    def call(self,action,args):
        require(time.monotonic()<self.until,403,'本次连接已结束。')
        require(type(action)==str and not action.startswith('_') and type(args)==dict)
        require(not {'source_id','source','alias','actor','caller','device'}&args.keys(),403)
        return self.slot.execute(self.alias,action,args,self.binding)


class Suite:
    def __init__(self,bus,folder):
        self.bus=bus
        self.slots={mid:Slot(bus,folder,mid) for mid in SIDES}

    def boot(self,first):
        for slot in self.slots.values():slot.boot(first)

    def port(self,alias,mid,seconds=600):
        require(mid in self.slots,404)
        return MemberPort(self.slots[mid],alias,seconds)

    def catalog(self,view):
        for item in view['modules']:
            slot=self.slots.get(item['id'])
            if slot:
                item.update(status=slot.status,version=slot.image.version if slot.image else '')
        return view

    def status(self,alias,mid):
        require(type(mid)==str and mid in self.slots)
        with self.slots[mid].lock:
            self.slots[mid].bound(alias)
            return dict(alias=alias,labels=self.bus.base.labels,activity=self.slots[mid].changed[alias],available={
                ROOM:self.bus.supervisor.available(ROOM),'memory':self.bus.supervisor.available('memory'),**{key:item.status=='enabled' for key,item in self.slots.items()}})

    def archive(self,alias,mid,args):
        require(set(args)=={'key','kind','id','title','text'})
        note=dict(request_id=args['key'],kind=args['kind'],title=args['title'],text=args['text'],
                  topic='交流' if mid==EX else '协作')
        require(eligible(note),400,'请填写独立的笔记或待办。')
        slot=self.slots[mid]
        with slot.lock:
            item=slot.execute(alias,'read',dict(id=args['id']))
            require(mid==EX or item['status']=='done',409,'任务办结后才能归档。')
            port=self.bus.bind(alias,mid)
            try:
                result=port.call(dict(api=1,target=ROOM,method='archive_write',arguments=note))
                if result.get('id'):
                    return dict(id=result['id'],confirmed=True)
                return dict(confirmed=False,state=result.get('state','pending'))
            finally:port.close()

    def call(self,alias,body):
        require(set(body)=={'op','module','action','args'})
        mid,action,args=body['module'],body['action'],body['args']
        require(type(mid)==str and mid in self.slots and type(action)==str and not action.startswith('_'))
        require(type(args)==dict and not {'alias','actor','device','caller','source'} & args.keys(),403)
        require(len(n.blob(args))<65536,413)
        if action=='handoff':return self.archive(alias,mid,args)
        if 'source_id' in args:
            require(mid==TEAM and action=='create')
            args=args.copy()
            with self.slots[EX].lock:
                self.slots[EX].execute(alias,'read',dict(id=args.pop('source_id')))
                args['source']=EX
                return self.slots[TEAM].execute(alias,action,args)
        if mid==TEAM and action=='origin':
            require(set(args)=={'id'})
            self.slots[TEAM].bound(alias)
            item=self.slots[EX].execute(alias,'read',args)
            return {k:item[k] for k in ('id','sender','text','at')}
        return self.slots[mid].execute(alias,action,args)
