"""Base-owned transit service. No archive imports and no client-chosen sender or source."""
from pathlib import Path
import threading,time,re
from .foundation import n
from .outbox import DeliveryError,require,eligible,operation
from .staging import Staging

FORMATS={'.txt','.md','.json','.csv','.png','.jpg','.jpeg','.webp','.pdf','.docx','.xlsx'}
MANAGE={'ack','extend','remove','retry'}

class Transit:
    def __init__(self,bus,folder):
        self.bus=bus
        self.store=None
        self.clock=time.time
        self.stop=threading.Event()
        try:self.store=Staging(folder,bus.base.members['star'].site)
        except Exception:pass
        self.maintenance=threading.Thread(target=self._run,daemon=True,name='transit-maintenance')

    def _run(self):
        while not self.stop.wait(60):
            try:
                if self.store:self.store.sweep()
                if self.bus.queue:self.bus.queue.sweep()
            except Exception:pass
            # Never wake a deliberately stopped module; changes are checked per item.
            if self.bus.supervisor.available('memory'):
                try:self.bus.replay()
                except Exception:pass

    def _access(self,alias,write=False):
        """A signed-in member needs the corresponding private scope, even on the empty base."""
        try:
            member=self.bus.base.member(alias)
            row=next((s for s in member.call('/files/spaces')['spaces'] if s['room']=='mine'),None)
            require(row and (not write or row['write']),403,'请核对当前成员的私人空间读写权限。')
            return dict(site=member.site,member=member.call('/state')['member'],stamp=row['stamp'])
        except n.Refusal:raise DeliveryError(403,'当前成员或设备无权访问暂存区。') from None

    def connect(self,alias,source):
        # The host, not a WebView or a message, supplies both identities.
        from .bus import EXCHANGE
        require(source=='exchange',403,'来源未接入。')
        base=self.bus.base
        slot=self.bus.suite.slots[source]
        require(slot.status=='enabled',403,'交流未启用。')
        generation=slot.generation
        row=base.registration(source)
        require(row and row['manifest']==EXCHANGE and row['status']=='enabled',403,'交流未启用。')
        grant=self._access(alias)
        def check(write):
            require(slot.status=='enabled' and generation==slot.generation,403,'交流已切换。')
            require(self._access(alias,write)==grant,403,'原授权已变化。')
            try:
                ctx=base.member(alias).call('/modules/context',dict(id=source,api=1,revision=row['revision']))
                require(ctx['member']==grant['member'] and ctx['private_access'] in ('read','write')
                        and (not write or ctx['private_access']=='write'),403,'当前模块权限不足。')
            except n.Refusal:raise DeliveryError(403,'交流授权已变化。') from None
        check(False)
        def request(action,**params):
            require(action in ('put','read','list','ack','extend','remove'),403)
            if action=='put':
                require(type(params.get('args')) is dict and params['args'].get('kind')=='message',403)
            write=action not in ('list','read')
            check(write)
            result=self.handle(alias,dict(op='transit',action=action,**params),source)
            check(write)
            return result
        return request

    def _view(self,key,row,details=False):
        args=row['args']
        data=dict(id=key,source=row['caller'],owner=row['alias'],kind='archive',note_kind=args['kind'],
                  title=args['title'],important=True,state=row['state'],size=len(args['text'].encode('utf8')),
                  created=row['at']//1000000000,expires=self.bus.queue.deadline(row))
        if details:data['text']=args['text']
        return data

    def alerts(self,alias,*,checked=False):
        # A count only. Never include a subject or recipient in the desktop heartbeat.
        if not self.store:return 0
        count=sum(1 for item in self.store.list(alias) if item['state']=='expired'
                  or (item['kind']=='message' and item.get('recipient')==alias))
        if self.bus.queue:count+=self.bus.queue.counts(alias)[1]
        if count and not checked:
            try:self._access(alias)
            except DeliveryError:return 0
        return count

    def _list(self,alias,source):
        store,q=self.store,self.bus.queue
        items=store.list(alias,source) if store else []
        if q and source is None:
            q.sweep()
            items.extend(self._view(k,r) for k,r in q.rows(alias))
        return dict(alias=alias,labels=self.bus.base.labels,items=sorted(items,key=lambda v:(-v['created'],v['id'])),
                    used=sum(v['size'] for v in items),
                    pending=sum(v['state']=='pending' for v in items),held=sum(v['state']=='held' for v in items),
                    expires=sum(0<v['expires']<=self.clock() for v in items),online=self.bus.supervisor.available('memory'),
                    hasMemory=self.bus.supervisor.available('memory'),hasArchive=self.bus.supervisor.available('archive-room'),
                    damaged=bool(not store or store.damaged or not q or q.damaged) if source is None else not bool(store))

    def _deliver(self,key,row):
        bus=self.bus
        if row['state']=='held' or not bus.supervisor.available('memory'):return self._view(key,row)
        try:
            result=bus._commit(key,row)
            return dict(id=key,state='delivered',archive_id=result['id'])
        except DeliveryError as ex:
            if ex.status!=503:bus.queue.hold(key)
            current=bus.queue.get(row['alias'],key)
            if current:return self._view(key,current)
            raise

    def _archive(self,alias,identity,args):
        require(not args.keys()-{'title','text','kind','important','note_kind','request_id'})
        require(type(args.get('important',True)) is bool)
        data=dict(request_id=args.get('request_id'),kind=args.get('note_kind'),title=args.get('title'),
                  text=args.get('text'),topic='暂存转入')
        require(eligible(data),400,'仅支持标题 90 字、正文 4000 字以内的笔记和待办。')
        bus=self.bus
        q=bus.queue
        require(q is not None,503,'待归档区暂不可用。')
        key=q.lookup(alias,'desk',data['request_id'])
        receipt=q.receipt(key,data)
        if receipt:return dict(id=key,state='delivered',archive_id=receipt['id'])
        old=q.get(alias,key)
        if old:
            require(old['args']==data,409,'同一操作号不能更换内容。')
            return self._view(key,old)
        paused='memory' not in bus.supervisor.features or bus.supervisor.revision is None or bus.supervisor.status in ('disabled','uninstalled','unavailable','stopping')
        binding=identity if paused else bus.from_caller(alias,'desk',True)
        key,row=q.put(alias,'desk',binding,data,held=paused)
        return self._deliver(key,row)

    def _retry(self,alias,key,row):
        bus=self.bus
        require(bus.supervisor.available('memory'),409,'请先启用或重启记忆库。')
        binding=bus.from_caller(alias,row['caller'],True)
        # A fresh confirmation is allowed only under the same original owner and source.
        updated=bus.queue.rebind(key,binding)
        return self._deliver(key,updated)

    def handle(self,alias,body,source=None):
        require(type(body)==dict and body.get('op')=='transit' and type(body.get('action'))==str)
        action=body['action']
        expected={'op','action'}
        if action=='put':expected.add('args')
        elif action=='read':expected.add('id')
        elif action=='revise':expected.update(('id','args','rev'))
        elif action in MANAGE:
            expected.update(('id','confirm'))
            require(body.get('confirm') is True,400,'请确认后再操作。')
        else:require(action in ('list','sweep'))
        require(set(body)==expected)
        key=body.get('id')
        if 'id' in expected:require(type(key) is str and re.fullmatch('[0-9a-f]{64}',key),404)
        identity=self._access(alias,action not in ('list','read'))
        store,q=self.store,self.bus.queue
        if action=='list':return self._list(alias,source)
        if action=='sweep':
            require(store is not None,503,'暂存区无法核验。')
            return dict(removed=store.sweep(alias))
        if action=='put':
            args=body['args']
            require(type(args) is dict)
            caller=source or 'desk'
            seq=args.get('request_id')
            operation(caller,seq)
            if args.get('kind')=='file':
                name=args.get('filename')
                require(type(name) is str and Path(name).suffix.lower() in FORMATS,400,'暂不支持该文件格式。')
            with self.bus.serial:
                if args.get('kind')=='archive':
                    require(source is None,403)
                    require(store is not None and not store.seen(alias,caller,seq),409,'同号请求已存在。')
                    return self._archive(alias,identity,args)
                if q and source is None:
                    ref=q.lookup(alias,caller,seq)
                    require(not q.known(ref),409,'操作号已用于归档。')
                require(store is not None,503,'暂存区无法核验。')
                return store.put(alias,caller,args)
        with self.bus.serial:
            row=q.get(alias,key) if q and source is None else None
            if row:
                if action=='read':return self._view(key,row,True)
                if action=='remove':
                    q.done(key)
                    return dict(id=key,state='removed')
                if action=='retry':return self._retry(alias,key,row)
                raise DeliveryError(409,'该操作不适用于待归档内容。')
            require(store is not None,503,'暂存区无法核验。')
            if action=='revise':
                args=body['args']
                require(type(args) is dict)
                seq=args.get('request_id')
                operation(source or 'desk',seq)
                if q and source is None:
                    require(not q.known(q.lookup(alias,'desk',seq)),409,'修订号已用于归档。')
                return store.revise(alias,key,body['rev'],args,source)
            require(action!='retry',404,'待归档内容已处理或不可见。')
            return getattr(store,action)(alias,key,source)
