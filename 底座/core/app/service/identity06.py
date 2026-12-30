"""Local device proofs, stable owner/member identities and bounded, single-use enrollment."""
from hashlib import sha256
import time
import secrets
import hmac
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec,utils
from cryptography.exceptions import InvalidSignature
from registry import fields,text,need,fresh,uid,is_id,hashof,blob,guard
from keyring06 import verifier,matches,b64,un64

TYPES=('human','agent')


def authorize(ok):
    if not ok:raise PermissionError()


def point(public):
    raw=un64(public)
    if len(raw)!=65 or raw[0]!=4:raise ValueError('bad key')
    return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),raw)


def finger(public):
    return sha256(un64(public)).hexdigest()


def combined(public,app,channel):
    return sha256(un64(public)+un64(app)+channel.encode('ascii')).hexdigest()


def unused(s,public,app):
    marks={finger(public),finger(app)}
    return len(marks)==2 and not any(marks.intersection(e.get('keys',())) for e in s['events'])


def verify(public,sig,message):
    try:
        raw=un64(sig)
        authorize(len(raw)==64)
        der=utils.encode_dss_signature(int.from_bytes(raw[:32],'big'),int.from_bytes(raw[32:],'big'))
        point(public).verify(der,message,ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature,ValueError,TypeError):raise PermissionError() from None


def trace(d,op,did,fp='',keys=()):
    s=d['security']
    s['epoch']+=1
    s['events'].append(dict(event=op,device=did,at=int(time.time()),fingerprint=fp,keys=list(keys)))


def validate_identity(d):
    s=d['security']
    accounts,links=s['accounts'],s['bindings']
    guard(type(s['locked'])==bool and s['epoch']==len(s['events']))
    if not d['owner']:
        guard(not any(s.values()))
        return
    guard(('owner' in accounts)==(not s['locked']))
    for actor,a in accounts.items():
        guard(actor=='owner' or actor in d['members'])
        guard(a['id']==(d['owner']['id'] if actor=='owner' else actor) and a['type'] in TYPES)
        pw=a['password']
        guard(pw['kdf']=='argon2id-64m-3-1' and len(un64(pw['salt']))==16 and len(un64(pw['value']))==32)
    expected={did for did,v in d['devices'].items() if v['state']=='bound'}
    if not s['locked']:expected.add('owner')
    else:guard(not expected)
    guard(set(links)==expected)
    for did,b in links.items():
        actor='owner' if did=='owner' else d['devices'][did]['member']
        guard(actor==b['actor'] and actor in accounts and is_id(b['id']))
        guard(b['channel']==('workbench' if did=='owner' else d['devices'][did]['channel']))
        guard(b['fingerprint']==combined(b['public'],b['app'],b['channel']))
        point(b['app'])
        point(b['public'])
    booked=[e['fingerprint'] for e in s['events'] if e['event'] in ('enroll','claim','rebind')]
    guard(len(set(booked))==len(booked) and all(b['fingerprint'] in booked for b in links.values()))
    all_keys=[mark for e in s['events'] for mark in e['keys']]
    guard(len(all_keys)==len(set(all_keys))==2*len(booked))
    for did,b in links.items():
        guard(any(e['device']==did and e['fingerprint']==b['fingerprint'] and
                  e['keys']==[finger(b['public']),finger(b['app'])] for e in s['events']))
    for v in d['devices'].values():
        guard(v['principal'] in TYPES and v['channel'] in ('workbench','mcp'))
        if v['state']!='revoked' and v['member'] in accounts:
            guard(accounts[v['member']]['type']==v['principal'])


def identity_type(d,actor,value):
    need(value in TYPES)
    a=d['security']['accounts'].get(actor)
    fresh(not a or a['type']==value)
    fresh(all(v['principal']==value for v in d['devices'].values()
              if v['member']==actor and v['state']!='revoked'))


REMEMBER_SECONDS = 30 * 24 * 3600


def requires_step(path, body):
    if path=='/action':return True
    return path in ('/import','/renew','/files/restore','/files/recycle','/files/recover')


class Identity:
    def __init__(self,p):
        self.p=p
        self.rescue=p.store.ring.rescue
        self.pending={}
        self.challenges={}
        self.lookup_resets={}
        self.failures={}

    @property
    def s(self):return self.p.data['security']

    def mode(self):
        if self.rescue:return 'recover' if self.s['locked'] else 'done'
        return 'login' if self.p.data['owner'] else 'claim'

    def reset(self):
        self.pending.clear()
        self.challenges.clear()
        self.lookup_resets.clear()

    def sweep(self,now):
        self.challenges={k:c for k,c in self.challenges.items() if c['ttl']>now}
        self.lookup_resets={k:r for k,r in self.lookup_resets.items() if r['ttl']>now and
                            self.p.data['invitations'].get(r['invitation'],{}).get('revision')==r['revision']}
        self.pending={k:v for k,v in self.pending.items() if v['ttl']>now and
                      self.p.data['devices'].get(k,{}).get('state')=='waiting'}
        self.failures={k:v for k,v in self.failures.items() if v[1]>now}

    def allowed_pair(self,did):
        if did=='owner':return self.mode() in ('claim','recover')
        return self.mode()=='login' and self.p.data['devices'].get(did,{}).get('state')=='waiting'

    def info(self):
        return dict(site=self.p.store.head['site'],mode=self.mode())

    def public(self,path,d):
        self.p.sweep()
        if path=='/auth/info':
            fields(d)
            return self.info()
        if path=='/auth/admission':
            authorize(self.mode()=='login')
            import admission
            return admission.request(self,d)
        if path=='/auth/challenge':return self.challenge(d)
        if path=='/auth/prove':return self.prove(d)
        raise PermissionError()

    def challenge(self,d):
        fields(d,'op','code','public','app','channel')
        p=self.p
        op,code,public=d['op'],d['code'],d['public']
        point(public)
        app,channel=d['app'],d['channel']
        point(app)
        authorize(channel in ('workbench','mcp'))
        fresh(len(self.challenges)<128)
        if op=='pair':
            pair=p.codes.get(hashof(code))
            authorize(is_id(code) and pair and self.allowed_pair(pair[0]))
            did=pair[0]
            authorize(channel==('workbench' if did=='owner' else p.data['devices'][did]['channel']))
            authorize(unused(self.s,public,app))
            link=hashof(code)
        else:
            authorize(code=='' and self.mode()=='login' and
                      (op=='login' or (op=='mcp_work' and channel=='mcp') or
                       (op=='resume' and channel=='workbench' and p.data['usage']=='local')))
            did=next((k for k,b in self.s['bindings'].items() if b['public']==public and b['app']==app and b['channel']==channel),None)
            authorize(did)
            link=self.s['bindings'][did]['id']
        if channel=='mcp':
            dev=p.data['devices'].get(did,{})
            authorize(dev.get('principal')=='agent' and dev.get('route')=='local')
        k=uid()
        msg=blob(['ldc06/proof',p.store.head['site'],p.store.head['generation'],k,op,did,link,combined(public,app,channel),channel])
        self.challenges[k]=dict(did=did,public=public,app=app,channel=channel,op=op,link=link,msg=msg,ttl=p.clock()+60)
        return dict(id=k,message=b64(msg))

    def check_password(self,actor,value):
        rec=self.s['accounts'][actor]
        now=self.p.clock()
        n,until=self.failures.get(actor,(0,now+60))
        authorize(n<5)
        try:ok=matches(value,rec['password'])
        except ValueError:ok=False
        if not ok:
            self.failures[actor]=(n+1,until)
            raise PermissionError()
        self.failures.pop(actor,None)

    def prove(self,d):
        fields(d,'id','signature','appSignature','password','name')
        p=self.p
        authorize(is_id(d['id']))
        c=self.challenges.pop(d['id'],None)
        authorize(c)
        public,did=c['public'],c['did']
        verify(public,d['signature'],c['msg'])
        verify(c['app'],d['appSignature'],c['msg'])
        if c['op'] in ('login','mcp_work','resume'):
            b=self.s['bindings'].get(did)
            authorize(self.mode()=='login' and b and b['id']==c['link'] and b['public']==public)
            if c['op'] in ('login','mcp_work'):
                self.check_password(b['actor'],d['password'])
                # Only the mode in the verified, single-use challenge can permit writes.
                return p._session(did,b['actor'],mcp_work=(c['op']=='mcp_work'))
            # A remembered sign-in never enters password authentication. It must
            # prove possession of both current keys and the separate site token.
            record=p.store.head.get('remember') or {}
            self.verify_ticket(b, record, d['password'])
            result=p._session(did,b['actor'])
            g=p.sessions[hashof(result['token'])]
            g.remembered=True
            g.remember_until=record['until']
            return result
        pair=p.codes.get(c['link'])
        authorize(pair and pair[0]==did and self.allowed_pair(did))
        fp=combined(public,c['app'],c['channel'])
        authorize(unused(self.s,public,c['app']))
        actor='owner' if did=='owner' else p.data['devices'][did]['member']
        reg=self.s['accounts'].get(actor)
        if reg:self.check_password(actor,d['password'])
        secret=reg['password'] if reg else verifier(d['password'])
        link=dict(id=uid(),public=public,app=c['app'],channel=c['channel'],fingerprint=fp,actor=actor,at=int(time.time()))
        if did!='owner':
            p.codes.pop(c['link'])
            self.pending[did]=dict(ttl=p.clock()+300,link=link,secret=secret)
            return dict(kind='pending',fingerprint=fp)
        data=p.copy()
        s=data['security']
        if self.rescue:
            op='rebind'
            s['locked']=False
        else:
            op='claim'
            k=uid()
            out,_=p.mutate(data,k,op,dict(name=text(d['name'])))
            data['receipts'][k]=dict(op=op,hash=hashof([k,fp]),result=out)
        s['accounts']['owner']=dict(id=data['owner']['id'],type='human',password=secret)
        s['bindings']['owner']=link
        trace(data,op,did,fp,[finger(public),finger(c['app'])])
        p.persist(data,op,self.rescue)
        p.clear()
        if self.rescue:return dict(kind='recovered')
        return p._session('owner','owner')

    def eligible(self,b):
        authorize(self.mode()=='login' and self.p.data['usage']=='local'
                  and not self.s['locked'] and b['channel']=='workbench'
                  and self.s['accounts'][b['actor']]['type']=='human')

    def ticket_hash(self,b,until,secret):
        h=self.p.store.head
        # No password, reusable bearer or separate password verifier in the head.
        return hashof(['ldc120/remember',h['site'],h['keys'][-1],h['wraps'],
                       b['id'],b['actor'],b['fingerprint'],self.s['accounts'][b['actor']]['password'],
                       until,secret])

    def verify_ticket(self,b,record,secret):
        self.eligible(b)
        now=int(time.time())
        until=record.get('until')
        authorize(type(until) is int and now < until <= now+REMEMBER_SECONDS
                  and record.get('binding')==b['id'] and type(secret) is str and len(secret)==64
                  and hmac.compare_digest(record['digest'],self.ticket_hash(b,until,secret)))

    def forget(self,g):
        record=self.p.store.head.get('remember')
        if record and record['binding']==g.credential:
            self.p.store.transition(dict(remember=None))

    def step(self,g,value):
        if not isinstance(value,str) or not 15<=len(value)<=128:return False
        try:self.check_password(g.actor,value)
        except PermissionError:return False
        return True

    def approve(self,d,a):
        fields(a,'device','id')
        did=a['device']
        need(is_id(did))
        row=self.pending.get(did)
        fresh(row and row['ttl']>self.p.clock() and row['link']['id']==a['id'])
        dev=d['devices'][did]
        link=row['link']
        actor=link['actor']
        s=d['security']
        fresh(dev['state']=='waiting' and dev['member']==actor)
        fresh(unused(s,link['public'],link['app']))
        acc=s['accounts'].setdefault(actor,dict(id=actor,type=dev['principal'],password=row['secret']))
        fresh(acc['password']==row['secret'] and acc['type']==dev['principal'])
        dev['state']='bound'
        s['bindings'][did]=link
        trace(d,'enroll',did,link['fingerprint'],[finger(link['public']),finger(link['app'])])
        # Other pending devices must re-prove the newly registered account password.
        self.pending={k:v for k,v in self.pending.items() if v['link']['actor']!=actor}
        return dict(id=did)

    def owner_view(self):
        p=self.p
        h=p.store.head
        account=self.s['accounts'].get('owner')
        binding=self.s['bindings'].get('owner')
        authorize(account and account['type']=='human' and account['id']==p.data['owner']['id']
                  and binding and binding['actor']=='owner' and binding['channel']=='workbench' and not self.s['locked'])
        return dict(administrator=dict(role='super_admin',scope='ldc',singleton=True,deviceBound=True),
                    epoch=self.s['epoch'],wrappers=h['wraps'],version=len(h['keys']),key=h['keys'][-1],
            rotations=h['rotations'][-8:],events=self.s['events'][-8:],
            fingerprints={did:b['fingerprint'] for did,b in self.s['bindings'].items()},
            pending=[dict(device=k,id=v['link']['id'],fingerprint=v['link']['fingerprint'],
                         remaining=max(0,int(v['ttl']-p.clock()))) for k,v in self.pending.items()])

    def verify_request(self,g,token,headers,path,raw):
        def one(name):
            values=headers.get_all(name,[])
            authorize(len(values)<=1)
            return values[0] if values else ''
        nonce=one('X-LDC-Nonce')
        authorize(is_id(nonce) and nonce not in g.seen and len(g.seen)<16384)
        binding=self.s['bindings'].get(g.id)
        authorize(binding and g.credential==binding['id'] and g.actor==binding['actor'])
        mcp={k.lower():one(k) for k in headers if k.lower().startswith('mcp-')}
        msg=blob(['ldc06/request',token,nonce,path,sha256(raw).hexdigest(),one('X-Upload'),one('X-Offset'),mcp])
        verify(binding['public'],one('X-LDC-Signature'),msg)
        verify(binding['app'],one('X-LDC-App-Signature'),msg)
        g.seen.add(nonce)
        if binding['channel']=='mcp':need(path in ('/mcp','/logout','/security/password'))
        else:need(path!='/mcp')
        return path not in ('/state','/files/list','/files/status')

    def change(self,g,path,d):
        p=self.p
        h=p.store.head
        if path=='/security/forget':
            fields(d)
            self.forget(g)
            return dict(forgotten=True)
        if path in ('/security/remember','/security/verify'):
            fields(d,'password')
            if not self.step(g,d['password']):return (403,{})
            if path=='/security/verify':return dict(verified=True)
            b=self.s['bindings'][g.id]
            self.eligible(b)
            authorize(not getattr(g,'remembered',False))
            secret=secrets.token_hex(32)
            until=int(time.time())+REMEMBER_SECONDS
            p.store.transition(dict(remember=dict(binding=b['id'],until=until,
                                    digest=self.ticket_hash(b,until,secret))))
            g.remembered=True
            g.remember_until=until
            return dict(until=until,secret=secret)
        if path=='/security/rotate':
            need(g.id=='owner')
            fields(d,'key','seq','password','version')
            need(is_id(d['key']) and type(d['version'])==int)
            fresh(d['version']==len(h['keys']) and d['key'] not in h['rotations'])
        elif path=='/security/password':
            fields(d,'password','replacement')
            fresh(d['replacement']!=d['password'])
        else:raise PermissionError()
        if path=='/security/rotate':fresh(type(d['seq'])==int and d['seq']==h['seq'])
        self.check_password(g.actor,d['password'])
        if path=='/security/password':
            data=p.copy()
            data['security']['accounts'][g.actor]['password']=verifier(d['replacement'])
            trace(data,'password',g.id)
            p.persist(data,'password',True)
            result=dict(changed=True)
        else:
            result=dict(batch=p.store.rotate(d['key']),version=len(p.store.head['keys']))
        p.clear()
        return result

    def recover(self):
        p=self.p
        guard(self.rescue and p.data['owner'])
        if self.s['locked']:return
        data=p.copy()
        for did,v in data['devices'].items():
            if v['state']!='revoked':p.mutate(data,uid(),'revoke',dict(device=did))
        for v in data['invitations'].values():
            if v['stage'] in ('issued','pending','withdrawn','rejected'):
                v.update(stage='closed',profile=None)
                if v.get('source')=='self':
                    v.update(revision=v['revision']+1,title='',reason='')
        s=data['security']
        link=s['bindings'].pop('owner')
        s['accounts'].pop('owner')
        s['locked']=True
        trace(data,'recover','owner',link['fingerprint'])
        p.persist(data,'recover',True)
        p.clear()
