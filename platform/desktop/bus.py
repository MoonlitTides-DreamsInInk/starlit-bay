"""Host-bound, versioned first-party ports. No direct file paths or raw core calls in the interface."""
import json, threading
from .catalog import ARCHIVE, ROOM, ROOT, SIDES, view
from .suite import Suite
from .foundation import n
from .outbox import Outbox, DeliveryError, eligible, require, operation
from .supervisor import Supervisor
from .transit import Transit

READ=frozenset(('archive_me','archive_current','archive_search','archive_recall','archive_read','archive_context'))
ALL=READ|{'archive_write','archive_receipt'}
EXCHANGE=SIDES['exchange']
SOURCES={'assistant':ALL, 'synthetic-publisher':ALL, 'synthetic-reader':READ,
         **{mid:frozenset({'archive_write','archive_receipt'}) for mid in SIDES}}

class Port:
    def __init__(self,bus,alias,caller,binding):
        self._bus=bus
        self.alias=alias
        self.caller=caller
        self.binding=binding
        self._revoked=False

    def close(self):
        self._revoked=True

    def call(self,request):
        require(not self._revoked,403,'访问已结束。')
        require(type(request)==dict and set(request)=={'api','target','method','arguments'})
        require(type(request['api'])==int and request['api']==1,409,'不支持该接口版本。')
        require(request['target']==ROOM,404,'目标模块未安装。')
        method=request['method']
        require(type(method)==str and method in SOURCES[self.caller],403,'未授权此项操作。')
        args=request['arguments']
        require(type(args)==dict and not {'member','alias','scope','caller','device'}&set(args))
        # Copy only JSON values, separating deferred deliveries from mutable caller data.
        try:
            raw=json.dumps(args,ensure_ascii=False,allow_nan=False).encode('utf8')
            require(len(raw)<65536,413,'请求超过接口上限。')
            args=json.loads(raw)
        except (TypeError,ValueError,RecursionError):raise DeliveryError(400,'无效请求。') from None
        return self._bus.dispatch(self,method,args)

class Bus:
    def __init__(self,base,folder):
        self.base=base
        self.supervisor=Supervisor(base,folder)
        self.supervisor.on_online=self.replay
        self.supervisor.scope_changed=self._retire
        self.serial=threading.RLock()
        self.changes={alias:0 for alias in base.labels}
        try:self.queue=Outbox(folder,base.members['star'].site)
        except Exception:self.queue=None
        from .manual104 import Manuals
        self.manuals=Manuals(self,folder)
        self.install_warning=''
        self.transit=Transit(self,folder)
        self.memory=None
        self.suite=Suite(self,folder)

    def _continuity(self):
        # Loaded only for the installed first-party room. The empty base has no such dependency.
        require(self.supervisor.online,503,'请先启用档案室。')
        if self.memory is None:
            try:
                from modules.continuity import Continuity
                self.memory=Continuity(self)
            except Exception:
                raise DeliveryError(503,'记忆标记无法核验，原档案仍可单独使用。') from None
        return self.memory

    def memory_page(self,alias,body):
        with self.serial:
            if body.get('action') in ('attach','attachment'):
                require(self.supervisor.available(ROOM),409,'请先启用档案室。')
            else:
                require(self.supervisor.available('memory'), 409, '请先启用记忆库。')
            return self._continuity().handle(alias,body)

    def start(self,first):
        from . import installed110
        if first and not getattr(self.base,'formal',False):
            from .member_memory120 import initialize
            self.fresh_public140=True
            initialize(self)
        if not getattr(self.base,'formal',False) or first:
            from .first130 import defaults
            try:
                defaults(self)
            except DeliveryError:
                self.install_warning='初始模块未就绪，请核对原版模块包及模块管理。'
        installed110.load(self)
        if not first and not getattr(self.base,'formal',False) and (self.supervisor.folder/'archive-seeded.v1').is_file():
            # The archive's health check can overlap reopening the other modules.
            # Hold replay until both side modules have verified their local state.
            with self.serial:
                self.supervisor.boot(False)
                self.suite.boot(False)
        else:
            # Complete registration before any sample writes on a new installation.
            self.suite.boot(first)
            self.supervisor.boot(first)
        self.transit.maintenance.start()
        return self

    def close(self):
        self.transit.stop.set()
        self.supervisor.close()
        if self.transit.maintenance.is_alive():self.transit.maintenance.join(timeout=18)

    def check(self,alias,write=False):
        require(alias in self.base.members,403)
        s=self.supervisor
        require(s.revision is not None and s.status not in ('disabled','uninstalled','unavailable','stopping'),
                503,'档案室没有启用。')
        try:
            c=self.base.member(alias)
            context=c.call('/modules/context',dict(id=ROOM,revision=s.revision,api=1))
            space=next((x for x in c.call('/files/spaces')['spaces'] if x['room']=='mine'),None)
            require(space and context['private_access'] in ('write','read'),403,'私人空间已不可读。')
            writable=bool(space['write'] and context['private_access']=='write')
            require(not write or writable,403,'当前私人空间不可写。')
            return dict(site=c.site,member=context['member'],namespace=context['namespace'],
                        revision=s.revision,stamp=space['stamp']),writable
        except n.Refusal as e:raise DeliveryError(e.status,'本次身份或授权已变化。') from None

    def from_caller(self,alias,caller,write=False):
        binding,_=self.check(alias,write)
        if caller in SIDES:
            require(self.suite.slots[caller].status=='enabled',403,'来源模块未启用。')
            entry=self.base.registration(caller)
            require(entry and entry['status']=='enabled' and entry['manifest']==SIDES[caller],403,'来源模块未获准接入。')
            try:
                src=self.base.member(alias).call('/modules/context',
                    dict(id=caller,api=1,revision=entry['revision']))
            except n.Refusal:raise DeliveryError(403,'模块授权已经改变。') from None
            require(src['member']==binding['member'] and src['private_access'] in ('read','write')
                    and (not write or src['private_access']=='write'),403,'来源授权不可用。')
            binding.update(source_revision=entry['revision'],source_ns=src['namespace'])
        return binding

    def bind(self,alias,caller='assistant'):
        require(caller in SOURCES,403,'来源未接入。')
        # A test publisher has no entry point in a normal desktop copy.
        require(caller in ('assistant',*SIDES) or ROOT/'checks' in self.base._folder.parents,403,'仅用于隔离联调。')
        binding=self.from_caller(alias,caller)
        return Port(self,alias,caller,binding)

    def snapshot(self,alias):
        s=self.supervisor
        if s.status=='enabled' and not s.online:s.lost(s.worker)
        state=s.status
        if state=='stopping':state='recovering'
        if state=='enabled':
            row=self.base.registration(ROOM)
            if not row or row['status']!='enabled':state='disabled'
            elif row['manifest']!=ARCHIVE or row['revision']!=s.revision:state='failed'
        result=view(state,*(self.queue.counts(alias) if self.queue else (0,0)))
        for item in result['modules']:
            part=s.parts.get(item['id'])
            if part:
                item.update(status=state if part.wanted=='enabled' and part.image else part.status,
                            version=part.image.version if part.image else '')
        result.update(hasMemory=s.available('memory'),hasArchive=s.available(ROOM))
        if result['active'] and not result['hasArchive']:
            result['active']='memory'
        if self.install_warning:result['warning']=self.install_warning
        result['queueAvailable']=bool(self.queue and not self.queue.damaged)
        if getattr(self.base,'formal',False):
            result.update(synthetic=False,formal=True,alias=alias,labels=self.base.labels)
        return self.suite.catalog(result)

    def _retire(self):
        if self.queue:
            for key,_ in self.queue.pending():self.queue.hold(key)

    def _bound(self,port,write=False):
        binding=self.from_caller(port.alias,port.caller,write)
        require(not port._revoked and binding==port.binding,403,'本次绑定已改变，请重新连接。')
        return binding

    @staticmethod
    def _pending(args,state):
        return dict(request_id=args['request_id'],state=state,confirmed=False,confirmed_write=False)

    def _send(self,alias,caller,method,args):
        data=args.copy()
        if method in ('archive_write','archive_receipt'):
            data['request_id']=operation(caller,args.get('request_id'))
        result=self.supervisor.invoke(alias,'agent',dict(name=method,arguments=data))
        if 'request_id' in result:result['request_id']=args['request_id']
        return result

    def dispatch(self,port,method,args):
        write=method=='archive_write'
        if method in ('archive_current','archive_write','archive_receipt'):
            require('memory' in self.supervisor.features, 409, '请先启用记忆库。')
        if method=='archive_context':
            require(ROOM in self.supervisor.features, 409, '请先启用档案室。')
        if write and port.caller in SIDES:require(eligible(args),403,'仅可递交选定的笔记或待办。')
        binding=self._bound(port,write)
        if method in ('archive_current','archive_recall') and self.supervisor.available('memory'):
            with self.serial:
                generation=self.supervisor.generation
                result=self._send(port.alias,port.caller,method,args)
                extension=self._continuity()
                if method=='archive_current':
                    extension.resume(port.alias,args.get('topic'),result)
                else:
                    extension.recall(port.alias,result)
                self._bound(port)
                require(self.supervisor.online and generation==self.supervisor.generation,503,'模块已切换。')
                return result
        if method=='archive_receipt':
            require(set(args)=={'request_id'})
            operation(port.caller,args['request_id'])
            if self.queue:
                old=self.queue.find(port.alias,port.caller,args['request_id'])
                if old:return self._pending(args,old['state'])
        if not write:
            result=self._send(port.alias,port.caller,method,args)
            self._bound(port)
            return result
        if not eligible(args):
            # Source-linked suggestions must reach the review queue only once, never replay them.
            with self.serial:
                self._bound(port,True)
                result=self._send(port.alias,port.caller,method,args)
                self._bound(port,True)
                if not result.get('duplicate'):self.changes[port.alias]+=1
                return result
        operation(port.caller,args.get('request_id'))
        with self.serial:
            self._bound(port,True)
            require(self.queue is not None,503,'暂存区无法核验，未接受新请求。')
            ref=self.queue.lookup(port.alias,port.caller,args['request_id'])
            receipt=self.queue.receipt(ref,args)
            if receipt:return receipt
            prior=self.queue.find(port.alias,port.caller,args['request_id'])
            key,item=self.queue.put(port.alias,port.caller,binding,args)
            if item['state']=='held' or not self.supervisor.online:
                return self._pending(args,item['state'])
            try:
                result=self._commit(key,item)
                self._bound(port,True)
                return result
            except DeliveryError as e:
                if e.status==503:return self._pending(args,'pending')
                if prior:self.queue.hold(key)
                else:self.queue.done(key)
                raise

    def _commit(self,key,item):
        require(self.supervisor.available('memory'),503,'请先启用记忆库。')
        alias,caller,args=item['alias'],item['caller'],item['args']
        require(caller=='desk' or (caller in SOURCES and 'archive_write' in SOURCES[caller]),403)
        binding=self.from_caller(alias,caller,True)
        require(binding==item['binding'],403,'授权或模块代次已变化。')
        result=self._send(alias,caller,'archive_write',args)
        receipt=self._send(alias,caller,'archive_receipt',dict(request_id=args['request_id']))
        require(receipt['confirmed'] and receipt['id']==result['id'],503,'按号核对未确认。')
        self.queue.done(key,result['id'])
        self.changes[alias]+=1
        return result

    def replay(self):
        if not self.queue:return
        with self.serial:
            for key,item in self.queue.pending():
                if not self.supervisor.available('memory'):break
                if item['alias']=='star' and getattr(self.base,'locked14',False):continue
                try:self._commit(key,item)
                except DeliveryError as e:
                    if e.status==503:break
                    self.queue.hold(key)
                except Exception:break
