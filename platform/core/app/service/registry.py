"""Single gate for owner, member, device and file operations."""
import hmac
import os
import secrets
import threading
import time
from pathlib import Path

from storage import Store, Locked, guard, put, read, hashof, blob, decode
from projects import empty,validate,uid,is_id,need,fresh,Denied,Conflict,COLORS,ROUTES
from access import Grant
from protocol import Protocol

FORM='ldc.apply.03'
TTL=24*3600
MCP_SECONDS=30*60
def fields(d,*names):
    if type(d)!=dict or set(d)!=set(names):raise ValueError('fields')

def text(x,limit=24,required=True):
    if (type(x)!=str or x!=x.strip() or (required and not x) or len(x)>limit or
        any(ord(c)<32 or 127<=ord(c)<160 or c in '<>\u2028\u2029' or
            '\u202a'<=c<='\u202e' or '\u2066'<=c<='\u2069' for c in x)):
        raise ValueError('text')
    return x

def profile(p):
    fields(p,'name','alias','bio','color')
    text(p['name'])
    text(p['alias'],16,False)
    text(p['bio'],120,False)
    need(p['color'] in COLORS)
    return p


class Registered(Store):
    """A path-bound instance marker stays outside the data directory."""
    def __init__(self,home,create=False,backup_dir=None,*,access=None,demo=False):
        from storage import LAB
        guard(not demo and access is not LAB)
        self.usage='local'
        path=Path(home).absolute()
        self.marker=path.with_name('.'+path.name+'.ldc06-instance')
        self.confirmed=False
        self.claim_seal=''
        if create:
            guard(not os.path.lexists(self.marker),'已有认领登记，请核对原目录')
        else:guard(os.path.lexists(self.marker),'缺少独立实例登记，保持关闭')
        super().__init__(home,create,backup_dir,access=access)
        try:
            if create:
                d=empty()
                d["usage"]=self.usage
                validate(d)
                self.initialize(d)
                put(self.marker,self.pack('instance',self.mark()))
            else:
                record=self.unpack('instance',read(self.marker))
                self.claim_seal=record['claim']
                self.usage=record['usage']
                guard(self.usage=='local')
                guard(bool(self.claim_seal)==(self.head['seq']>0),'认领登记与控制记录不一致，禁止再次认领')
            self.confirmed=True
            self.fence_check()
        except BaseException:
            self.close()
            raise

    def mark(self):
        return dict(site=self.head['site'],target=self.target,claim=self.claim_seal,usage=self.usage)

    def confirm_owner(self,d):
        guard(d['usage']==self.usage,'实例类型与独立登记不符')
        if self.ring:
            from identity06 import validate_identity
            validate_identity(d)
        expected=self.sign('owner',d['owner']) if d['owner'] else ''
        guard(self.claim_seal==expected,'负责人和独立登记不一致')
        return d

    def start(self):
        current=self.confirm_owner(self.read(self.head['active']))
        if self.ring:
            if self.ring.rescue:guard(current['owner'],'空库不能重置负责人')
            else:guard(not current['security']['locked'],'恢复尚未完成，请继续本机恢复')
        return super().start()

    def rebuild(self,batch):
        return self.confirm_owner(super().rebuild(batch))

    def commit(self,new,kind,restrict=False):
        if kind=='claim':
            # Reserve once before any acknowledgement. A torn reservation cannot reopen claim.
            self.ready()
            guard(not self.claim_seal and self.head['seq']==0 and new['owner'])
            self.claim_seal=self.sign('owner',new['owner'])
            put(self.marker,self.pack('instance',self.mark()),replace=True)
        self.confirm_owner(new)
        super().commit(new,kind,restrict)

    def fence_check(self):
        super().fence_check()
        if self.confirmed:guard(self.unpack('instance',read(self.marker))==self.mark(),'实例登记不符')


class Portal:
    """One gate orders reads, receipts, restrict operations, backups and handoffs."""
    def __init__(self,home,create=False,backup_dir=None,*,access=None):
        self.lock=threading.RLock()
        self.store=Registered(home,create,backup_dir,access=access)
        try:
            self.data=self.store.start()
            validate(self.data)
        except BaseException:
            self.store.close()
            raise
        self.sessions={}
        self.codes={}
        self.frozen=False
        self.secret=secrets.token_bytes(32)
        self.protocol=Protocol(self)
        self.clock=time.monotonic
        from archive import Archive
        self.archive=Archive(self)
        guard(self.store.ring is not None)
        self.identity=None
        if self.store.ring:
            from identity06 import Identity
            self.identity=Identity(self)
            if self.identity.rescue:
                try:self.identity.recover()
                except BaseException:
                    self.store.close()
                    raise

    def __enter__(self):return self
    def __exit__(self,*args):self.close()

    def close(self):
        with self.lock:
            try:
                self.clear()
                if not self.frozen:self.store.stop()
            finally:
                self.store.close()
                self.frozen=True

    def clear(self):
        self.codes.clear()
        if self.identity:self.identity.reset()
        self.sessions.clear()
        self.archive.sweep()
        self.protocol.sweep()

    def ready(self):
        if self.frozen:raise Locked()
        try:self.store.ready()
        except Exception:
            self.frozen=True
            self.clear()
            raise

    def persist(self,d,kind,restrict=False):
        try:
            from archive import reconcile_files
            restrict=reconcile_files(d) or restrict
            validate(d)
            self.store.commit(d,kind,restrict)
            self.data=d
            self.archive.sweep()
        except Exception:
            self.frozen=True
            self.clear()
            raise

    def copy(self):return decode(blob(self.data))

    def sweep(self):
        now=self.clock()
        if self.identity:self.identity.sweep(now)
        self.codes={k:t for k,t in self.codes.items() if t[1]>now}
        self.sessions={k:g for k,g in self.sessions.items() if g.until>now and g.last+840>now
                       and (g.id=='owner' or self.data['devices'].get(g.id,{}).get('state')=='bound')}
        self.archive.sweep()
        return {g.id for g in self.sessions.values()}

    def issue(self,device='owner'):
        with self.lock:
            self.ready()
            if device!='owner':need(self.data['devices'].get(device,{}).get('state') in ('waiting','bound'))
            self.sweep()
            if self.identity:
                need(self.identity.allowed_pair(device))
                self.identity.pending.pop(device,None)
            self.codes={k:t for k,t in self.codes.items() if t[0]!=device}
            code=uid()
            self.codes[hashof(code)]=(device,self.clock()+90, bool(self.data['owner']))
            return code

    def _session(self,did,actor,*,mcp_work=False):
        dev=self.data['devices'].get(did,{})
        assistant=dev.get('channel')=='mcp'
        if assistant:need(dev.get('principal')=='agent' and dev.get('route')=='local')
        need(assistant or not mcp_work)
        if self.identity:
            need(self.identity.mode()=='login')
            fresh(len(self.sessions)<128 or any(s.id==did for s in self.sessions.values()))
            self.sessions={k:s for k,s in self.sessions.items() if s.id!=did}
            self.protocol.sweep()
            self.archive.sweep()
        token=secrets.token_hex(32)
        now=self.clock()
        g=Grant(did,actor,{},'read',now+(MCP_SECONDS if assistant else 3600),last=now)
        if assistant:
            # Monotonic expiry is enforced by sweep. Wall time is for owner display only.
            g.mcp_work=mcp_work
            g.mcp_end=int(time.time())+MCP_SECONDS
        g.claim=actor=='owner' and not self.data['owner']
        if self.identity:
            g.credential=self.identity.s['bindings'][did]['id']
            g.seen=set()
        self.sessions[hashof(token)]=g
        return {'token':token,'kind':'claim' if g.claim else 'owner' if did=='owner' else 'client'}

    def auth(self,token,proof=None):
        self.sweep()
        g=self.sessions.get(hashof(token))
        if not g or (g.claim and self.data['owner']):raise PermissionError()
        if self.identity and not proof:raise PermissionError()
        if getattr(g,'remembered',False) and time.time()>=g.remember_until:
            self.sessions.pop(hashof(token),None)
            raise PermissionError()
        if not self.identity or self.identity.verify_request(g,token,*proof):g.last=self.clock()
        return g

    def envelope(self,d,key):
        rec=d['invitations'][key]
        base=dict(format=FORM,site=self.store.head['site'],invitation=key,until=rec['until'])
        return dict(**base,proof=self.store.sign('invite',base))

    def invitation(self,card,d):
        fields(card,'format','site','invitation','until','proof')
        key=card['invitation']
        need(is_id(key) and key in d['invitations'])
        need(hmac.compare_digest(blob(card),blob(self.envelope(d,key))))
        rec=d['invitations'][key]
        fresh(rec['stage']=='issued' and time.time()<rec['until'])
        return rec

    def apply(self,form,source,preview=False):
        fields(form,'card','profile')
        d=self.copy()
        rec=self.invitation(form['card'],d)
        p=profile(form['profile'])
        if preview:return dict(profile=p,invitation=form['card']['invitation'])
        rec.update(stage='pending',profile=p,source=source)
        self.persist(d,'application')
        return dict(submitted=True)

    def backup(self):
        with self.lock:
            self.ready()
            try:return self.store.backup()
            except Exception:
                self.frozen=True
                raise

    def state(self,g):
        d=self.data
        if g.claim:
            return dict(kind='claim',seq=self.store.head['seq'],site=self.store.head['site'][:10])
        if g.id!='owner':return self.client(g)
        self.sweep()
        invites=[]
        for k,v in d['invitations'].items():
            i=dict(id=k,**{field:value for field,value in v.items() if field!='lookup'})
            if i['stage'] in ('pending','issued','rejected','withdrawn') and i['until']<=time.time():i['stage']='expired'
            if i['stage']=='issued':i['card']=self.envelope(d,k)
            invites.append(i)
        members=[dict(id=k,**v) for k,v in d['members'].items()]
        devices=[dict(id=k,**v,online=any(x.id==k for x in self.sessions.values()),
                      scopes={pid:s['level'] for pid,s in d['routes'][k].items()}) for k,v in d['devices'].items()]
        return dict(kind='owner',owner=d['owner']['name'],seq=self.store.head['seq'],
            security=self.identity.owner_view() if self.identity else None,
            assistant_sessions={s.id:dict(work=s.mcp_work,end=s.mcp_end)
                                for s in self.sessions.values() if hasattr(s,'mcp_end')},
            storage=self.store.info(),invitations=invites,members=members,devices=devices,
            projects=[],samples={},site=self.store.head['site'][:10])

    def action(self,g,req):
        fields(req,'key','seq','op','args')
        key,op,a=req['key'],req['op'],req['args']
        need(g.id=='owner' and is_id(key) and type(op)==str and type(req['seq'])==int and type(a)==dict)
        need(g.claim==(op=='claim'))
        prior=self.data['receipts']
        if key in prior:
            r=prior[key]
            fresh(r and not r.get('device') and r['hash']==hashof(req))
            return dict(r['result'],duplicate=True)
        fresh(req['seq']==self.store.head['seq'])
        d=self.copy()
        result,restrict=self.mutate(d,key,op,a)
        d['receipts'][key]=dict(op=op,hash=hashof(req),result=result)
        self.persist(d,op,restrict)
        if op=='replace_lookup':
            self.identity.failures.pop('admission/'+a['invitation'],None)
            self.identity.sweep(self.clock())
        if op=='claim':
            g.claim=False
            self.sessions={k:s for k,s in self.sessions.items() if s is g}
            self.codes.clear()
        if op=='revoke':
            did=a['device']
            self.codes={k:v for k,v in self.codes.items() if v[0]!=did}
            self.protocol.sweep()
        if op=='device':
            result=dict(result,code=self.issue(result['id']))
        return result

    def mutate(self,d,key,op,a):
        out={}
        restrict=False
        if op=='claim':
            fields(a,'name')
            fresh(d['owner'] is None)
            d['owner']=dict(name=text(a['name']),id=uid(),admin=uid(),library=uid(),root=uid(),request=key)
            out={'id':d['owner']['id']}
        elif op=='invite':
            fields(a)
            fresh(len(d['invitations'])<256)
            k=uid()
            d['invitations'][k]=dict(stage='issued',until=int(time.time())+TTL,profile=None,member='',source='')
            out={'id':k}
        elif op=='replace_lookup' and self.identity:
            import admission
            out,restrict=admission.replace_lookup(self.identity,d,a)
        elif op in ('approve','cancel','reject') and d['invitations'].get(a.get('invitation'),{}).get('source')=='self':
            import admission
            out,restrict=admission.review(d,op,a)
        elif op in ('approve','cancel'):
            fields(a,'invitation')
            k=a['invitation']
            need(is_id(k) and k in d['invitations'])
            i=d['invitations'][k]
            fresh(i['stage'] in ('issued','pending'))
            if op=='approve':
                fresh(i['stage']=='pending' and i['until']>time.time())
                mid=uid()
                i.update(stage='accepted',member=mid)
                d['members'][mid]=dict(**i['profile'],private=uid(),invitation=k)
                out={'id':mid}
            else:
                i.update(stage='closed',profile=None)
                restrict=True
        elif op=='device':
            fields(a,'member','label','route',*(['principal','channel'] if self.identity else []))
            mid=a['member']
            need(is_id(mid) and mid in d['members'] and a['route'] in ROUTES)
            need(not d['members'][mid].get('disabled'))
            if d['usage']=='local':need(a['route']=='local')
            fresh(sum(x['state']!='revoked' for x in d['devices'].values())<128)
            did=uid()
            d['devices'][did]=dict(label=text(a['label']),route=a['route'],member=mid,state='waiting')
            if self.identity:
                from identity06 import identity_type
                need(a['channel'] in ('workbench','mcp'))
                if a['channel']=='mcp':need(a['principal']=='agent' and a['route']=='local')
                d['devices'][did].update(principal=a['principal'],channel=a['channel'])
                identity_type(d,mid,a['principal'])
            d['routes'][did]={}
            out={'id':did}
        elif op=='approveDevice' and self.identity:
            out=self.identity.approve(d,a)
        elif op=='revoke':
            fields(a,'device')
            did=a['device']
            need(is_id(did) and did in d['devices'])
            dev=d['devices'][did]
            fresh(dev['state']!='revoked')
            dev['state']='revoked'
            if self.identity:
                from identity06 import trace
                link=d['security']['bindings'].pop(did,{})
                trace(d,'revoke',did,link.get('fingerprint',''))
            d['routes'][did]={}
            restrict=True
        elif op=='fileGrant':
            from archive import grant
            out,restrict=grant(d,a)
        elif op=='module':
            from extension import change
            return change(d,a)
        else:raise ValueError('unknown action')
        return out,restrict
    def client(self,g):
        return dict(kind='client',device=g.id,member=g.actor,route='local',projects=[])
    def call(self,g,name,args):
        need(g.id!='owner' and name in g.tools() and type(args)==dict)
        dev=self.data['devices'][g.id]
        if name=='whoami':
            need(not args)
            return dict(connection=g.id,member=g.actor,route=dev['route'],tools=list(g.tools()),
                        expires_in=max(0,int(g.until-self.clock())))
        raise Denied()
