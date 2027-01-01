"""Independent account registry. Formal and demonstration stores use distinct local enrollments."""
import copy,hmac,os,secrets,threading,time
from .catalog import ROOM
from .wake19 import AUTO_RECEIPT,Wake,TOOLS as WAKE
from .device18 import (PRODUCT,ID,ACCOUNT,KEY,SCOPES,COLORS,MANAGE,Local,tag,read_file,write_file,
                       sign,fingerprint)
from .errors import require,DeliveryError
from .foundation import n,dpapi
from .recovery13 import before_commit
from .members import Lease,TALK,WORK,READ,WRITE
from .auto14 import welcome,help_page
from . import cap121, connector_registry142 as connectors

PENDING_TTL=24*3600
LEASE_SECONDS=300
PRESENCE=45


def now():return int(time.time())
def valid_text(v,limit,empty=False):
    require(type(v)==str and (empty or v.strip()) and v==v.strip() and len(v)<=limit and
            all(c.isprintable() and c not in '<>&"\'' for c in v),400,'请核对昵称、设备名和介绍的长度及字符。')
    return v

def public(d):
    return {k:d[k] for k in ('id','account','name','bio','color','device','mode','scopes','submitted','state','code','generation')}

def unpack(raw,site,sid):
    require(type(raw)==str and len(raw)<4096,400)
    try:data=dpapi(bytes.fromhex(raw),n.blob([PRODUCT,site,sid]),True)
    except Exception:raise DeliveryError(403,'此端无法核对。') from None
    require(len(data)==32,403)
    return data.hex()

def read_registry(home,site):
    data=read_file(home/'accounts18.wrapped',tag(home,'registry/'+site))
    n.require(data['site']==site and data['protocol']==PRODUCT and
              type(data['people']) is dict and type(data['devices']) is dict and
              type(data['next']) is int and 1<=data['next']<=1000000,'独立账号与本库不符。')
    for alias,row in data['people'].items():
        n.require(ACCOUNT.fullmatch(alias) and row['account']==alias and
                  0<int(alias[2:])<data['next'],'账号索引无效。')
    for sid,d in data['devices'].items():
        n.require(ID.fullmatch(sid) and d['id']==sid and
                  (d['state']!='active' or d['account'] in data['people'] and KEY.fullmatch(d['key'])),
                  '设备登记无效。')
    return data


def inactive_registry(raw):
    """A cold copy keeps membership and delivery history, never live client secrets."""
    data=copy.deepcopy(raw)
    data.pop('demo19',None)
    for d in data['devices'].values():
        if d['state']=='active':d['state']='revoked'
        elif d['state']=='pending':d['state']='cancelled'
        d.update(key='',code='')
    for row in data.get('wake19',{}).values():
        row.update(mode='offline',authorized=False,fresh=False)
        if row.get('flight'):row['flight']['until']=0
    if data!=raw:data['revision']+=1
    return data


class Registry:
    def __init__(self,base,first):
        self.base=base
        self.home=base._folder
        self.site=base._owner.site
        self.path=self.home/'accounts18.wrapped'
        self.entropy=tag(self.home,'registry/'+self.site)
        self.node=n.node(self.home,True)
        if first:
            self.data=dict(protocol=PRODUCT,site=self.site,next=1 if base.formal else 5,revision=0,people={},devices={})
            n.require(not os.path.lexists(self.path),'已有独立账号记录。')
            write_file(self.path,self.data,self.entropy)
        self.data=read_registry(self.home,self.site)
        self.seal=n.node(self.path)
        for a,row in self.data['people'].items():
            n.require(ACCOUNT.fullmatch(a),'账号索引无效。')
            base.add_account(a,row['name'])

    def save(self,new):
        require(n.node(self.home,True)==self.node and self.seal==n.node(self.path) and
                self.data==read_file(self.path,self.entropy),503,'账号登记发生变化，请停止并核对。')
        new['revision']=self.data['revision']+1
        before_commit(self.home)
        write_file(self.path,new,self.entropy)
        self.seal=n.node(self.path)
        self.data=new

class Accounts:
    def __init__(self,server):
        self.s=server
        self.bus=server.bus
        self.base=self.bus.base
        self.registry=self.base.accounts
        self.lock=threading.RLock()
        self.live={}
        self.leases={}
        self.versions={}
        self.taken={}
        self.seen={}
        self.trials={}
        self.probes121={}
        self.managed142={}
        self.receivers143={}
        self.diagnostics144={}
        self.test142={}
        self.wake=Wake(self)
        # The dual-host QA harness is not part of the public distribution.
        self.demo=None
        self.route=dict(site=self.registry.site,boot=n.code(),port=server.server_port,protocol=PRODUCT,
                        synthetic=not self.base.formal)
        write_file(self.registry.home/'service18.wrapped',self.route,tag(self.registry.home,'route'))

    @property
    def rows(self):return self.registry.data['devices']
    @property
    def people(self):return self.registry.data['people']

    def _drop(self,did):
        self.wake.dropped(did)
        connectors.drop(self,did)
        f=self.wake.get(self.rows.get(did,{}).get('account','')).get('flight')
        if f and f['device']==did:self.wake.instances.discard((did,f['instance']))
        self.live.pop(did,None)
        self.versions.pop(did,None)
        if did in self.leases:self.leases.pop(did).close()
        for k,v in tuple(self.taken.items()):
            if v[0]==did:self.taken.pop(k)

    def close(self):
        if self.demo:self.demo.close()
        with self.lock:
            for did in list(self.leases):self._drop(did)
            self.live.clear()
            path=self.registry.home/'service18.wrapped'
            if read_file(path,tag(self.registry.home,'route'))==self.route:path.unlink()

    def _active(self,did):
        d=self.rows.get(did)
        return bool(d and d['state']=='active' and not self.people[d['account']]['frozen'])

    def _online(self,did):
        return self._active(did) and any(t>time.monotonic() for t in self.live.get(did,{}).values())

    def presence(self):
        return {d['account']:'online' for did,d in self.rows.items() if self._online(did)}

    def describe(self,d):
        p=public(d)
        if 'client121' in d:p['client121']=d['client121']
        if p['state']=='pending' and now()-d['submitted']>=PENDING_TTL:p['state']='expired'
        member=self.people.get(d['account'])
        if member and p['state']=='active':
            p.update(name=member['name'],color=member['color'],bio=member['bio'])
            if member['frozen']:p['state']='frozen'
        p.update(online=self._online(d['id']),synthetic=not self.base.formal)
        return p

    def _apply(self,sid,info,key):
        require(set(info)-{'client121'}=={'mode','account','device','name','bio','color','scopes'})
        if 'client121' in info:
            require(info['mode']=='join')
            cap121.metadata(info['client121'])
        mode,alias=info['mode'],info['account']
        require(mode in ('join','add','recover') and type(alias)==str)
        valid_text(info['device'],32)
        require(type(info['scopes']) is list and 1<=len(info['scopes'])<=3 and
                all(type(x)==str and x in SCOPES for x in info['scopes']) and
                len(set(info['scopes']))==len(info['scopes']))
        if sid in self.rows:
            d=self.rows[sid]
            require(d['intent']==n.hashof(info) and hmac.compare_digest(key,d['key']),409)
            return self.describe(d)
        require(sum(1 for x in self.rows.values() if self.describe(x)['state']=='pending')<64,409,'待审清单已满。')
        d=info.copy()
        if mode=='join':
            require(not alias and info['color'] in COLORS)
            name=valid_text(info['name'],18)
            valid_text(info['bio'],96,True)
            used=[v['name'] for v in self.people.values()]+[x['name'] for x in self.rows.values()
                  if x['mode']=='join' and self.describe(x)['state']=='pending']
            require(name.casefold() not in {x.casefold() for x in used+list(self.base.labels.values())},409,'此名称已使用。请另选独立昵称，换端请选择已有账号。')
        else:
            require(ACCOUNT.fullmatch(alias) and alias in self.people,404,'请核对独立账号。')
            p=self.people[alias]
            require(not p['frozen'] and not info['name'] and not info['bio'] and info['color']=='ocean',403)
            require(set(info['scopes'])<=set(p['scopes']),403,'超出该账号获准的范围。')
            d.update(name=p['name'],bio='',color=p['color'])
        d.update(id=sid,submitted=now(),state='pending',key=key,generation=1,
                 code=fingerprint(self.registry.site,sid,key),intent=n.hashof(info))
        new=copy.deepcopy(self.registry.data)
        new['devices'][sid]=d
        self.registry.save(new)
        return self.describe(d)

    def _review(self,args,author=None):
        require(set(args)=={'id','accept','code'} and type(args['accept']) is bool)
        sid=args['id']
        require(type(sid)==str and sid in self.rows,404)
        d=self.rows[sid]
        require(self.describe(d)['state']=='pending',409,'申请已处理或过期，请刷新。')
        a=d['account']
        if author:
            require(d['mode']=='add' and a==author['account'] and set(d['scopes'])<=set(author['scopes']),403)
        else:require(d['mode'] in ('join','recover'),403,'新增设备由本人已登录的设备核准。')
        require(args['code']==d['code'],409,'核对码不一致。')
        new=copy.deepcopy(self.registry.data)
        item=new['devices'][sid]
        cancel=[]
        if not args['accept']:
            item.update(state='rejected')
        else:
            if d['mode']=='join':
                if not a:
                    require(new['next']<=999999,409,'成员编号已用完。')
                    a='hx%06d'%new['next']
                    new['next']+=1
                    item['account']=a
                    self.registry.save(new)
                    new=copy.deepcopy(self.registry.data)
                    item=new['devices'][sid]
                self.base.add_account(a,d['name'],True)
                new.setdefault('wake19',{})[a]=self.wake.initial()
                for slot in self.bus.suite.slots.values():
                    with slot.lock:
                        slot.changed.setdefault(a,0)
                        for old in slot.changed:slot.changed[old]+=1
                self.bus.changes.setdefault(a,0)
                new['people'][a]=dict(account=a,name=d['name'],color=d['color'],bio=d['bio'],
                     scopes=d['scopes'],created=now(),frozen=False)
            else:
                require(a in self.people and not self.people[a]['frozen'],403)
                if d['mode']=='recover':
                    for k,v in new['devices'].items():
                        if k!=sid and v['account']==a and v['state'] in ('pending','active'):
                            v['state']='revoked'
                            cancel.append(k)
            item['state']='active'
        self.registry.save(new)
        for other in cancel:self._drop(other)
        if (item['state']=='active' and d['mode']=='join' and TALK in d['scopes']
                and self.bus.suite.slots[TALK].status=='enabled'):
            try:
                self.bus.suite.slots[TALK].execute(a,'profile',dict(nickname=d['name'],color=d['color'],bio=d['bio']))
            except DeliveryError:
                return dict(**self.describe(item),profilePending=True)
        return self.describe(item)

    def _revoke(self,args,author=None):
        require(set(args)=={'id'} and type(args['id'])==str)
        sid=args['id']
        d=self.rows.get(sid)
        require(d and (not author or d['account']==author['account']),403)
        require(d['state']=='active',409,'此设备已下线。')
        new=copy.deepcopy(self.registry.data)
        new['devices'][sid]['state']='revoked'
        self.registry.save(new)
        self._drop(sid)
        return dict(revoked=True,id=sid)

    def _freeze(self,args):
        require(set(args)=={'account','frozen'} and type(args['frozen']) is bool)
        a=args['account']
        require(type(a)==str and a in self.people,404)
        new=copy.deepcopy(self.registry.data)
        new['people'][a]['frozen']=args['frozen']
        if args['frozen']:
            for d in new['devices'].values():
                if d['account']==a:
                    if d['state']=='pending':d['state']='cancelled'
                    self._drop(d['id'])
        self.registry.save(new)
        return dict(frozen=args['frozen'],account=a)

    def _lease(self,d):
        sid=d['id']
        lease=self.leases.get(sid)
        available={k for k in d['scopes'] if (self.bus.supervisor.online if k==ROOM else self.bus.suite.slots[k].status=='enabled')}
        require(available,503,'已授权的应用暂未启动。')
        version={k:self.bus.supervisor.generation if k==ROOM else self.bus.suite.slots[k].generation for k in available}
        if lease and self.versions.get(sid)==version and lease.until>time.monotonic()+10 and set(lease.parts)==available and not lease.revoked.is_set():
            return lease
        new=Lease(self.bus,d['account'],available,True,LEASE_SECONDS)
        if lease:
            if self.bus.inbox:self.bus.inbox.renew_presence(lease,new)
            lease.close()
        self.leases[sid]=new
        self.versions[sid]=version
        return new

    def _tools(self,lease):
        result=list(MANAGE)+list(WAKE)+list(cap121.TOOLS)+list(connectors.TOOLS)+['bay_help','bay_manual_seen']+lease.tools
        if ROOM in lease.parts and self.bus.supervisor.available('memory'):
            from .daily_memory12 import SCHEMAS
            result+=list(SCHEMAS)
        from .routes120 import available
        return list(dict.fromkeys(result+available(self,lease)))

    def _once(self,d,lease,instance,args,answer):
        require(set(args)==({'id','text'} if answer else {'id'}))
        m=lease.call('talk_read',{'id':args['id']})
        require(m['sender']!=lease.alias,409,'不自动答复自己。')
        key='reply18-'+m['id']
        proof=lease.call('talk_receipt',{'key':key})
        slot=(lease.alias,m['id'])
        if proof['confirmed']:
            self.taken.pop(slot,None)
            return dict(taken=False,answered=True,id=proof['id'])
        f=self.wake.get(lease.alias)['flight']
        if f and f['id']==m['id']:
            require(not answer,409,'此消息已由常驻客户端领取。')
            return dict(taken=False,answered=False)
        record=self.taken.get(slot)
        now_m=time.monotonic()
        mine=record and record[:2]==(d['id'],instance) and record[2]>now_m
        if not answer:
            if not mine and record and record[2]>now_m:return dict(taken=False,answered=False)
            self.taken[slot]=(d['id'],instance,now_m+90)
            return dict(taken=True,answered=False,seconds=90)
        require(mine,409,'请先由本窗口领取回复。')
        require(args['text']!=AUTO_RECEIPT,409,'固定签收须由常驻端核验原消息后提交。')
        result=lease.call('talk_send',dict(key=key,room=m['room'],reply_to=m['id'],text=args['text']))
        self.taken.pop(slot,None)
        return dict(taken=False,answered=True,id=result['id'])

    def _call(self,d,instance,name,args):
        require(type(args)==dict and type(name)==str)
        a=d['account']
        if name.startswith('receiver144_'):
            from . import reconcile144
            if name in reconcile144.TOOLS:
                return reconcile144.invoke(self.wake,d,instance,name,args)
        if name in connectors.INTERNAL or name in ('bay_connector_updates','bay_connector_seen'):
            return connectors.invoke(self,d,instance,name,args)
        if name=='bay_connector_manage':
            raise DeliveryError(409,'请使用带本机维护功能的客户端。')
        if name in cap121.TOOLS:
            require(not args)
            return cap121.guide() if name=='bay_connector_guide' else cap121.report(self,d)
        if name=='connector_begin121':return cap121.begin(self,d,instance,args)
        if name=='connector_finish121':return cap121.finish(self,d,instance,args)
        if name in WAKE:
            consume=(name=='wake_next' and args.get('observe') is not True) or name in ('wake_validate','wake_confirm')
            # Production and every managed 1.2 receiver need an explicit per-device grant.
            # Older isolated fixtures continue to exercise the independent protocol.
            if consume and (self.base.formal or connectors.eligible(d) or connectors.attached(self,d,instance)):
                require(connectors.active(self,d) and connectors.attached(self,d,instance),403,'本设备尚未开启主动收件。')
                if name=='wake_next':
                    require(args.get('host')==connectors.get(d)['template'] and args.get('routed') is True,403)
            return self.wake.invoke(d,instance,name,args)
        if name=='account_devices':
            require(not args)
            return dict(account=a,current=d['id'],devices=[self.describe(x) for x in self.rows.values()
                   if x['account']==a and (x['state']=='active' or x['mode']=='add' and self.describe(x)['state']=='pending')])
        if name=='account_revoke':return self._revoke(args,d)
        if name=='account_review':return self._review(args,d)
        lease=self._lease(d)
        if name in ('account_take','account_answer'):
            return self._once(d,lease,instance,args,name=='account_answer')
        # Direct sends cannot create an automatic receipt or suppress a later
        # delivery using the reserved reply key. Normal quotes retain their text.
        if name=='talk_send' and type(args.get('key')) is str:
            key=args['key']
            require(not (key.startswith('reply18-') and ID.fullmatch(key[8:])),409,'此操作号保留给本人收件回执。')
        if name=='work_post' and type(args.get('text')) is str:
            require(not args['text'].startswith('〔合成回执〕'),409,'此开头保留给收件回执。')
        from .routes120 import business
        handler=business(name)
        if handler is not None:
            return handler(self,lease,name,args,instance)
        tools=self._tools(lease)
        require(name in tools,403,'本客户端未获此权限。')
        if name=='bay_help':return help_page(tools,args,lease)
        if name=='bay_manual_seen':
            lease.call('member_me',{})
            return lease.bus.manuals.seen(lease.alias,tools,args)
        if name.startswith('memory_') and name not in lease.tools:
            from .daily_memory12 import call
            return call(lease,name,args)
        if name=='talk_profile':
            label=valid_text(args['nickname'],18)
            valid_text(args['bio'],96,True)
            require(not any(label.casefold()==v.casefold() and k!=a for k,v in self.base.labels.items()) and
                    not any(label.casefold()==x['name'].casefold() and x['mode']=='join' and
                    self.describe(x)['state']=='pending' for x in self.rows.values()),409,'请使用不同的昵称。')
        result=lease.call(name,args)
        if name=='talk_profile':
            new=copy.deepcopy(self.registry.data)
            new['people'][a].update(name=label,bio=args['bio'],color=args['color'])
            self.registry.save(new)
            self.base.labels={**self.base.labels,a:label}
        if name=='member_me':
            result.update(tools=tools,onboarding=welcome(tools,lease),account=a,device=d['device'],auto_login=True)
            result['connectorGuide']=cap121.guide()
            result['connectorUpdate']=connectors.summary(self,d)
            cap121.witness(self,d,instance)
        return result

    def request(self,signature,b):
        require(set(b)=={'site','boot','at','nonce','instance','id','action','params'} and
                b['site']==self.route['site'] and b['boot']==self.route['boot'] and
                type(b['at'])==int and abs(now()-b['at'])<=90 and type(b['params'])==dict and
                all(type(b[x])==str and ID.fullmatch(b[x]) for x in ('id','nonce','instance'))
                and type(signature)==str and KEY.fullmatch(signature),403)
        sid,op,p,instance=b['id'],b['action'],b['params'],b['instance']
        with self.lock:
            require(not self.s.done.is_set(),503)
            d=self.rows.get(sid)
            if op=='apply':
                require(set(p)=={'offer','data'} and type(p['data'])==dict,400)
                secret=unpack(p['offer'],self.registry.site,sid)
            else:
                require(d and d['key'],403,'本机登记已失效，请用新客户端发起找回。')
                secret=d['key']
            require(hmac.compare_digest(signature,sign(secret,b)),403,'当前凭证不能使用。')
            t=now()
            if len(self.seen)>500:self.seen={k:v for k,v in self.seen.items() if v>=t}
            require(b['nonce'] not in self.seen,409,'请求已经处理。')
            self.seen[b['nonce']]=b['at']+90
            if op=='apply':return self._apply(sid,p['data'],secret)
            if op=='close':
                self.wake.dropped(sid,instance)
                self.managed142.pop((sid,instance),None)
                if self.receivers143.get(sid,(None,))[0]==instance:
                    self.receivers143.pop(sid,None)
                    self.wake.instances.discard((sid,instance))
                live=self.live.get(sid,{})
                live.pop(instance,None)
                if not live:self._drop(sid)
                return dict(closed=True)
            if op=='call' and p==dict(name='account_cancel',arguments={}):
                require(d['state']=='pending',409,'已处理的申请不可撤回。')
                new=copy.deepcopy(self.registry.data)
                new['devices'][sid]['state']='cancelled'
                self.registry.save(new)
                return self.describe(self.rows[sid])
            if op=='status' and not self._active(sid):return self.describe(d)
            require(self._active(sid),403,'本机未获批准、已冻结或已下线。')
            live=self.live.setdefault(sid,{})
            for i,until in tuple(live.items()):
                if until<=time.monotonic():live.pop(i)
            live[instance]=time.monotonic()+PRESENCE
            if op=='status':
                value=self.describe(d)
                try:value['tools']=self._tools(self._lease(d))
                except DeliveryError:value['tools']=list(MANAGE)
                return value
            if op=='rotate':
                require(set(p)=={'offer'})
                key=unpack(p['offer'],self.registry.site,sid)
                require(key!=secret,409)
                new=copy.deepcopy(self.registry.data)
                new['devices'][sid].update(key=key,code=fingerprint(self.registry.site,sid,key),generation=d['generation']+1)
                self.registry.save(new)
                self._drop(sid)
                return self.describe(self.rows[sid])
            require(op=='call' and set(p)=={'name','arguments'})
            return self._call(d,instance,p['name'],p['arguments'])

    def page(self,alias,b):
        op=b.get('action')
        args=b.get('args',{})
        require(set(b)<={'op','action','args'} and type(args)==dict and type(op)==str)
        if self.base.formal:
            require(alias=='star' and not self.s.locked14 and not getattr(self.base,'locked14',False)
                    and not op.startswith('demo_') and op!='trial',403,'请用本人登录后的单机入口。')
        if op.startswith('demo_'):
            require(self.demo is not None,503,'单机正式版未附双端宿主演练器。')
            return self.demo.page(alias,op,args)
        if op=='trial':
            # A preset sample can use only its two *local fixtures*. No arbitrary device selector.
            require(alias in ('ink','xi','yue') and set(args)=={'slot','name','data'} and
                    args['slot'] in ('a','b') and args['name'] in MANAGE+('member_me','talk_contacts','talk_send','talk_profile'),403)
            slot='trial-'+alias+'-'+args['slot']
            with self.lock:
                if slot not in self.trials:self.trials[slot]=Local(self.registry.home,slot)
                end=self.trials[slot]
            return end.invoke(args['name'],args['data'])
        require(alias=='star',403,'仅平台所有者可审核入驻与找回。')
        with self.lock:
            if op.startswith('wake_'):return self.wake.owner(alias,op,args)
            if op=='connector142':return connectors.owner(self,args)
            if op=='review':return self._review(args)
            if op=='revoke':return self._revoke(args)
            if op=='freeze':return self._freeze(args)
            require(op in ('list','badge') and not args)
            pending=[self.describe(d) for d in self.rows.values() if d['mode'] in ('join','recover')
                       and self.describe(d)['state']=='pending']
            if op=='badge':return dict(count=len(pending),revision=self.registry.data['revision'])
            rows=[]
            for k,v in self.people.items():
                rows.append(dict(v,devices=[self.describe(d) for d in self.rows.values()
                            if d['account']==k and d['state']=='active']))
            for member in rows:
                for device in member['devices']:
                    d=self.rows[device['id']]
                    device['connector142']=connectors.summary(self,d)
                    if d.get('checked121'):device['diagnosis121']=cap121.report(self,d,owner=True)
            return dict(requests=sorted(pending,key=lambda d:d['submitted']),members=rows)
