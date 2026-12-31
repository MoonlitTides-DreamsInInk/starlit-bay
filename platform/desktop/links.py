"""Explicit synthetic MCP pairing, with an optional revocable current-user binding."""
import math,re,secrets,threading,time
from .catalog import ROOM,ROOT
from .errors import require,DeliveryError
from .foundation import n
from .link_local import DURATION,Local,proof,active,persistent
from .members import Lease,ACTORS,TALK,WORK

MODES=('read','talk','work')
WAIT=120
ACTIVE=600
# A stdio parent may terminate its child without giving it a chance to send close.
LIVENESS=18

class Links:
    def __init__(self,server):
        self.server=server
        self.bus=server.bus
        self.lock=threading.RLock()
        self.sessions={}
        self.clock=time.monotonic
        self.wall=time.time
        self.local=Local(self.bus.base._folder)
        for a in ACTORS:
            try:self._restore(a)
            except Exception:pass  # An unreadable file cannot authorize or block short pairing.

    def _available(self,a):
        sources=[]
        for mid in (TALK,WORK):
            slot=self.bus.suite.slots.get(mid)
            if slot and slot.status=='enabled':
                try:slot.bound(a)
                except DeliveryError:continue
                sources.append(mid)
        return sources

    def _new(self,a,rule,ttl):
        mode=rule['mode']
        scopes=set(rule['sources'])
        if mode=='personal' and rule.get('auto14') and not scopes:
            mode='read'
        require(mode in MODES and scopes<={TALK,WORK} and
                (mode!='talk' or scopes=={TALK}) and (mode!='work' or WORK in scopes),
                409,'请先启用所选应用并核对访问权限。')
        writable=scopes.copy() if mode!='read' else set()
        if rule['memory']:scopes.add(ROOM)
        if rule['memory_write']:writable.add(ROOM)
        require(scopes,409,'请先启用所选应用并核对访问权限。')
        lease=Lease(self.bus,a,scopes,bool(writable),ttl,writable)
        required={TALK:'talk_send',WORK:'work_submit',ROOM:'archive_write'}
        if any(required[mid] not in lease.tools for mid in writable):
            lease.close()
            raise DeliveryError(403,'当前成员缺少此项写入权限。')
        return lease

    def _tools(self,lease):
        tools=['link_status',*lease.tools,'bay_help']
        if self.server.notices and {TALK,WORK}.intersection(lease.parts):tools.append('notice_status')
        return tools

    def _signature(self,lease):
        # A worker generation is process-local. Device, permission stamp, registry
        # revision, namespaces and the exact approved tool set survive restarts.
        state=self.bus.base.member(lease.alias).call('/state')
        bindings={}
        for mid,port in lease.parts.items():
            b=port.binding
            bindings[mid]=b if mid==ROOM else (*b[:5],b[-1])
        # The guide has no business access and wasn't part of older grants.
        business=sorted(k for k in self._tools(lease) if k!='bay_help')
        return n.hashof([lease.alias,state['member'],state['device'],bindings,business])

    def _restore(self,a):
        row=self.local.read(a)
        if not row:return
        if not active(row,self.wall()):
            self.local.forget(row)
            return
        x=dict(state='saved',channel=row['channel'],rule=row['rule'],record=row,calls=0,
               deadline=self.clock()+row['approved']+DURATION-self.wall())
        self.sessions[a]=x
        try:
            self._reopen(a,x).close()
            x['record']=self.local.move(row,self.server.server_port)
        except Exception:
            self.sessions.pop(a,None)
            raise

    def _remaining(self,x):
        start=x['record']['approved'] if x.get('record') else 0
        if not start:return 0
        elapsed=self.wall()-start
        if elapsed<0:return 0
        if persistent(x['record']):return math.inf
        return max(0,min(x['deadline']-self.clock(),DURATION-elapsed))

    def _end(self,a,keep=False,closing=False):
        x=self.sessions.pop(a,None)
        if not x:return
        lease=x.pop('lease',None)
        if lease:lease.close()
        for active in x.get('inflight',()):active.close()
        row=x.get('record')
        if not row:return
        try:
            if keep and self._remaining(x)>0:
                row=self.local.move(row,0 if closing else self.server.server_port)
                if not closing:
                    self.sessions[a]=dict(state='saved',channel=x['channel'],rule=x['rule'],
                                          record=row,calls=0,deadline=x['deadline'])
            else:self.local.forget(row)
        except Exception:
            raise DeliveryError(503,'本机绑定记录无法核对，连接已停用，请保留原目录。') from None

    def close(self):
        with self.lock:
            for a in list(self.sessions):
                try:self._end(a,keep=True,closing=True)
                except DeliveryError:pass

    def _check(self):
        require(not self.server.done.is_set(),403)
        for a,x in tuple(self.sessions.items()):
            if x.get('record') and x['record']['approved'] and not self._remaining(x):
                self._end(a)
            elif x['state']!='saved' and self.clock()>=min(x['end'],x.get('seen_until',x['end'])):
                self._end(a,keep=True)

    def presence(self):
        with self.lock:
            if self.server.done.is_set():return {a:'offline' for a in ACTORS}
            self._check()
            return {a:'online' if self.sessions.get(a,{}).get('state')=='online' else 'offline' for a in ACTORS}

    def _live(self,a,x):
        try:
            x['lease'].call('member_me',{})
            row=x.get('record')
            if row:
                require(self.local.valid(row),403)
                require(self._signature(x['lease'])==row['signature'],403)
        except Exception:
            self._end(a)
            raise DeliveryError(403,'本次连接已失效，请重新核对。') from None

    def _reopen(self,a,x):
        # Always use the original sources and tools, even if more are available now.
        lease=None
        try:
            row=x['record']
            ttl=min(ACTIVE,self._remaining(x))
            require(ttl>0 and self.local.valid(row),403)
            rule=x['rule']
            if 'daily' in rule:
                from .daily_protocol12 import workspace
                require(workspace(rule['daily'])[1]==rule['folder_id'],403)
            lease=self._new(a,rule,ttl)
            if rule.get('auto14'):
                from .auto14 import capabilities
                require(capabilities(self,lease,rule)==rule['tools'],403)
            require(self._signature(lease)==row['signature'] and not self.server.done.is_set(),403)
            return lease
        except Exception:
            if lease:lease.close()
            self._end(a)
            raise DeliveryError(403,'已记住的身份或权限已变化，请重新配对。') from None

    def _view(self,a):
        x=self.sessions.get(a,{})
        k=x.get('channel','')
        remembered=bool(x.get('record'))
        state=x.get('state','idle')
        rule=x['rule'] if x else dict(mode='read',memory=False,memory_write=False,sources=self._available(a))
        if 'daily' in rule:
            from .daily_link12 import preview
            return preview(self,a,x)
        location=['--home',str(self.local.home)] if remembered else ['--port',str(self.server.server_port)]
        return dict(state=state,alias=a,label=self.bus.base.labels[a],channel=k,**rule,
                    remember=remembered,remember_seconds=math.ceil(self._remaining(x)),
                    code=x['code'] if state=='pending' else '',
                    seconds=max(0,math.ceil(x.get('end',0)-self.clock())),calls=x.get('calls',0),
                    command=str(ROOT/'core/app/runtime/python.exe') if k else '',
                    args=['-IBu','-X','utf8',str(ROOT/'assistant09.py'),*location,'--channel',k] if k else [])

    def _start(self,a,body):
        require(a not in self.sessions,409,'此成员已有申请或绑定，请先核对。')
        mode,memory=body['mode'],body['memory']
        write,remember=body.get('memory_write',False),body.get('remember',False)
        require(type(mode) is str and mode in MODES and all(type(v) is bool for v in (memory,write,remember))
                and (not write or memory))
        rule=dict(mode=mode,memory=memory,memory_write=write,
                  sources=[TALK] if mode=='talk' else self._available(a))
        lease=self._new(a,rule,WAIT)
        channel=secrets.token_hex(16)
        row=None
        if remember:
            try:
                row=dict(alias=a,channel=channel,key=secrets.token_hex(32),port=self.server.server_port,
                         rule=rule,signature=self._signature(lease),approved=0)
                self.local.save(row)
            except Exception:
                lease.close()
                raise DeliveryError(503,'本机绑定未能保存，请核对目录或改用临时接入。') from None
        self.sessions[a]=dict(state='waiting',channel=channel,rule=rule,lease=lease,record=row,
                              claim=None,code='',calls=0,end=self.clock()+WAIT)

    def _approve(self,a,x,code):
        require(x['state']=='pending' and x['code']==code,409,'请比对当前核对码。')
        self._live(a,x)
        lease=self._new(a,x['rule'],ACTIVE)
        try:
            require(self.clock()<min(x['end'],x['seen_until']) and not self.server.done.is_set()
                    and self._tools(lease)==self._tools(x['lease'])
                    and all(part.binding==lease.parts[mid].binding for mid,part in x['lease'].parts.items()),
                    409,'授权或申请已过期。')
            if x['record']:
                require(self._signature(lease)==x['record']['signature'],403)
                row=dict(x['record'],approved=self.wall())
                self.local.save(row,x['record'])
                x.update(record=row,deadline=self.clock()+DURATION)
        except Exception:
            lease.close()
            self._end(a)
            raise
        x['lease'].close()
        x.update(lease=lease,state='online',end=self.clock()+ACTIVE)

    def page(self,a,body):
        require(a in ACTORS,403,'此成员没有可接入的助手。')
        action=body.get('action')
        if a=='xi':
            require(not self.bus.base.formal and (action in ('status','revoke','approve','stop') or
                    (action=='start' and body.get('mode')=='talk' and body.get('memory') is False) or
                    (action=='auto14' and body.get('mode')=='personal' and
                     type(body.get('memory_write')) is bool and body.get('persistent') is False)),
                    403,'助手丙可选择单独接入交流，关闭私人记忆。原潮汐演练仍仅使用原有授权。')
        extras={'start':{'mode','memory'},'daily':{'work','memory_write','confirm'},'status':set(),'approve':{'channel','code'},
                'auto14':{'work','confirm','memory_write','mode','persistent'},
                'stop':{'channel'},'revoke':{'channel'}}
        require(type(action) is str and action in extras)
        keys={'op','action'}|extras[action]
        require(keys<=body.keys()<=keys|({'memory_write','remember'} if action=='start' else set()))
        with self.lock:
            self._check()
            x=self.sessions.get(a)
            if action=='start':self._start(a,body)
            elif action in ('daily','auto14'):
                from .daily_link12 import bind
                bind(self,a,body)
            elif action in ('approve','stop','revoke'):
                require(x and x['channel']==body['channel'],409,'本次申请已经结束。')
                if action=='approve':self._approve(a,x,body['code'])
                else:
                    bound=bool(x['record'] and x['record']['approved'])
                    require((action=='revoke')==bound,409,'请核对当前连接和绑定状态。')
                    self._end(a)
            elif x:
                try:
                    if x['state']=='saved':self._reopen(a,x).close()
                    else:self._live(a,x)
                except DeliveryError as error:
                    if error.status!=403:raise
            return self._view(a)

    def _request(self,a,x,claim,nonce):
        require(x['state'] in ('waiting','saved'),403,'该连接已有申请或已结束。')
        if x['record']:
            require(nonce and secrets.compare_digest(claim,proof(x['record']['key'],nonce)),403)
        else:require(nonce is None,403)
        if x['state']=='saved':
            lease=self._reopen(a,x)
            x.update(state='online',lease=lease,claim=claim,code='',
                     end=self.clock()+min(ACTIVE,self._remaining(x)))
        else:
            self._live(a,x)
            x.update(state='pending',claim=claim,code=secrets.token_hex(4).upper())

    def _startup(self,claim,body):
        # A read-only snapshot must coexist with the MCP client. Never take over
        # its connection, change its lifetime, approve a pairing or deliver work.
        require(set(body)=={'action','channel','at','nonce'}
                and type(body['channel']) is str and re.fullmatch('[0-9a-f]{32}',body['channel'])
                and type(body['nonce']) is str and re.fullmatch('[0-9a-f]{32}',body['nonce'])
                and type(body['at']) is int and abs(self.wall()-body['at'])<=30,403)
        with self.lock:
            self._check()
            a=next((a for a,x in self.sessions.items() if x['channel']==body['channel']),None)
            require(a,403)
            x=self.sessions[a]
            record=x.get('record')
            require(record and record['approved'] and x['rule']['memory'] and 'daily' not in x['rule']
                    and x['state'] in ('online','saved') and self._remaining(x)>0,403)
            expected=proof(record['key'],'start11/'+body['channel']+'/'+str(body['at'])+'/'+body['nonce'])
            require(secrets.compare_digest(claim,expected),403)
            seen={k:v for k,v in x.get('startup_nonces',{}).items() if v>=self.wall()-30}
            require(claim not in seen and len(seen)<128,403)
            seen[claim]=body['at']
            x['startup_nonces']=seen
            # Same entitlement checks as a normal reconnection, even while offline.
            temp=self._reopen(a,x)
        try:
            result=temp.call('memory_resume',{})
            with self.lock:
                self._check()
                require(self.sessions.get(a) is x and x.get('record') is record
                        and self.local.valid(record) and self._signature(temp)==record['signature'],403)
                temp.guard()
                x['calls']+=1
                return result
        finally:
            temp.close()

    def connect(self,claim,body):
        require(type(claim) is str and re.fullmatch('[a-f0-9]{64}',claim),403)
        action=body.get('action')
        if action=='resident_xi':
            require(self.server.resident and not self.server.formal,403)
            return self.server.resident.connect(claim,body)
        if action=='daily12':
            from .daily_link12 import dispatch
            return dispatch(self,claim,body)
        if action=='startup11':return self._startup(claim,body)
        require(action in ('request','status','call','close','pulse','renew'))
        keys={'action','channel'}
        if action=='call':keys.update(('name','arguments'))
        if action=='renew' or (action=='request' and 'nonce' in body):
            keys.add('nonce')
            require(type(body.get('nonce')) is str and re.fullmatch('[a-f0-9]{32}',body['nonce']))
        require(set(body)==keys and type(body['channel']) is str and re.fullmatch('[a-f0-9]{32}',body['channel']))
        with self.lock:
            self._check()
            a=next((a for a,x in self.sessions.items() if x['channel']==body['channel']),None)
            require(a,403,'连接不可用。')
            x=self.sessions[a]
            require('daily' not in x['rule'],403,'请使用日常续接入口。')
            if action=='request':self._request(a,x,claim,body.get('nonce'))
            require(x.get('claim') and secrets.compare_digest(claim,x['claim']),403,'连接不可用。')
            if action=='close':
                self._end(a,keep=True)
                return dict(closed=True)
            x['seen_until']=self.clock()+LIVENESS
            if action=='pulse':
                if not x['record']:return dict(alive=True)
                self._live(a,x)
                return dict(alive=True,renew=x['state']=='online' and x['end']-self.clock()<60
                            and self._remaining(x)>60)
            if action=='renew':
                require(x['state']=='online' and x['record'] and x['end']-self.clock()<60,403)
                self._live(a,x)
                lease=self._reopen(a,x)
                if self.bus.inbox:self.bus.inbox.renew_presence(x['lease'],lease)
                x['lease'].close()
                x.update(lease=lease,claim=proof(x['record']['key'],body['nonce']),
                         end=self.clock()+min(ACTIVE,self._remaining(x)))
                return dict(renewed=True)
            tools=self._tools(x['lease'])
            if action in ('status','request'):
                if action=='status':self._live(a,x)
                view=self._view(a)
                response=dict(tools=tools,code=x['code'],**{k:view[k] for k in ('state','alias','label','seconds')})
                if x['state']=='online':
                    from .auto14 import welcome
                    response['onboarding']=welcome(tools,x['lease'])
                return response
            require(x['state']=='online',403,'请先在书桌核对本次申请。')
            name,args=body['name'],body['arguments']
            require(type(name) is str and name in tools and name!='link_status' and type(args) is dict,403)
            self._live(a,x)
            lease=x['lease']
        # Do not hold the pairing lock over a business request. Disconnect can revoke in flight.
        if name=='bay_help':
            from .auto14 import help_page
            result=help_page(tools,args,lease)
        elif name=='notice_status':
            require(not args)
            result=self.server.notices.preview(a,x['rule']['sources'])
        else:
            result=lease.call(name,args)
            if name=='member_me':
                from .auto14 import welcome
                result.update(tools=tools,onboarding=welcome(tools,lease))
                if 'resume_work' in tools:
                    try:result['resume']=self.bus.inbox.resume(lease)
                    except Exception:result['resume']={'unavailable':True}
                elif 'memory_resume' in tools:
                    result['resume']=dict(alias=a,personal=lease.call('memory_resume',{}))
        with self.lock:
            self._check()
            require(self.sessions.get(a) is x,403,'连接已结束，请按原号核对。')
            lease.guard()
            x['calls']+=1
            return result
