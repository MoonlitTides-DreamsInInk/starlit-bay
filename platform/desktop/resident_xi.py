"""Resident inbox for this synthetic pilot. No OS startup entries or DSH profile access."""
from copy import deepcopy
import os, re, secrets, threading, time
from .errors import DeliveryError,require
from .catalog import ROOT
from .link_local import dpapi,blob,node,put,read,decode,DURATION
from .daily_protocol12 import signature,workspace
from .foundation import n
from modules.tide_flow import make,Turn,valid,KINDS

HEX=re.compile('[0-9a-f]{32}')
def checkid(v):return type(v) is str and HEX.fullmatch(v)

class Resident:
    def __init__(self,server):
        self.s=server
        self.home=server.bus.base._folder
        require(not server.formal and server.links and self.home.resolve()==self.home and
                (self.home==ROOT/'体验数据' or ROOT/'checks' in self.home.parents),403)
        self.identity=node(self.home,True)
        self.path=self.home/'tide15.wrapped'
        self.context=blob(['tide-v1',str(self.home),self.identity,server.bus.base.members['xi'].site])
        self.cv=threading.Condition()
        self.peer=None
        self.last=0
        self.error=''
        self.seen={}
        self.data=dict(mode='idle',pin='',end=0,current=None,queue=[],completed=[],acks=[],requests=[],wakes=0)
        if os.path.lexists(self.path):
            self.data=decode(dpapi(read(self.path),self.context,True))
            require(self.data['mode'] in ('running','paused','revoked','idle'),409)
        self.worker=threading.Thread(target=self.run,daemon=True,name='bay-ink-events')
        self.worker.start()

    def commit(self,row):
        require(node(self.home,True)==self.identity,409)
        encoded=blob(row)
        put(self.path,dpapi(encoded,self.context),replace=os.path.lexists(self.path))
        require(dpapi(read(self.path),self.context,True)==encoded,409)
        self.data=row
        self.cv.notify_all()

    def auth(self,initial=False):
        """The separate listener may never outlive or switch its Xi enrollment."""
        links=self.s.links
        with links.lock:
            links._check()
            x=links.sessions.get('xi')
            require(x and x['state']=='saved' and x.get('record') and links.local.valid(x['record']),403)
            rule=x['rule']
            require(rule.get('auto14') and rule['mode']=='personal' and not rule['persistent'] and
                    not rule['sources'] and links._remaining(x)>0,403)
            row=x['record']
            if not initial:
                require(self.data['pin']==n.hashof([row['channel'],row['signature'],row['approved']]) and
                        self.data['end']>time.time(),403)
            return row

    def guard(self):
        require(not self.s.done.is_set() and self.data['mode']=='running',403)
        self.auth()

    def enable(self,initial):
        """Invoked only by the local pilot owner. No public enrollment endpoint."""
        with self.cv:
            require(self.data['mode']=='idle' and all(k in KINDS for k in initial),409)
            row=self.auth(True)
            require(workspace(row['rule']['daily'])[1]==row['rule']['folder_id'],403)
            self.commit(dict(self.data,mode='running',end=int(row['approved']+DURATION),
                             pin=n.hashof([row['channel'],row['signature'],row['approved']]),
                             queue=[make(k) for k in initial]))

    def run(self):
        with self.cv:
            while not self.s.done.is_set():
                d=self.data
                j=d['current']
                if d['mode']!='running' or self.error or (not j and not d['queue']) or (j and j['wake'] and not j['reply']):
                    self.cv.wait(1.0)
                    continue
                try:
                    self.guard()
                    if not j:
                        self.commit(dict(d,current=d['queue'][0],queue=d['queue'][1:]))
                        continue
                    copy=deepcopy(j)
                    Turn(self.s.bus,copy,self.guard).run()
                    self.guard()
                    if copy['stage'] in ('done','hold','deferred'):
                        # Keep a short control history. The project and messages live in their own modules.
                        self.commit(dict(d,completed=(d['completed']+[copy])[-20:],current=None))
                    else:
                        self.commit(dict(d,current=copy))
                except Exception as exc:
                    if self.s.done.is_set():break
                    self.error='授权或模块不可用' if getattr(exc,'status',0)==403 else '本轮未确认，请核对服务后继续'
                    self.cv.notify_all()
                self.cv.wait(.03)

    def view(self):
        d=self.data
        mode=d['mode']
        if mode in ('running','paused'):
            try:self.auth()
            except Exception:mode='expired'
        def summary(j):
            return {k:j[k] for k in ('id','kind','title','stage','side','counter','redo','total','events','project','task','summary') if k in j}
        return dict(mode=mode,end=d['end'],error=self.error,
                    peer=bool(self.peer and time.monotonic()-self.last<24 and mode in ('paused','running')),
                    count=d['wakes'],ink=self.worker.is_alive(),waiting=len(d['queue']),
                    current=summary(d['current']) if d['current'] else None,
                    recent=[summary(x) for x in reversed(d['completed'][-6:])])

    def page(self,alias,body):
        require(alias=='ink' and not self.s.formal,403)
        action=body.get('action')
        require(action in ('status','pause','resume','revoke','add'))
        require(set(body)==({'op','action','kind','key'} if action=='add' else {'op','action'}))
        with self.cv:
            d=self.data
            if action=='status':return self.view()
            require(d['mode'] in ('running','paused'),409,'已停用或未授权。')
            if action=='revoke':
                self.commit(dict(d,mode='revoked',pin='',queue=[],current=None))
                self.peer=None
                self.error=''
            else:
                self.auth()
                if action=='add':
                    k=body['key']
                    require(checkid(k) and type(body['kind']) is str and body['kind'] in KINDS)
                    if k not in d['requests']:
                        require(not self.error and d['mode']=='running' and len(d['queue'])<5,409,'已暂停或等待中的任务过多。')
                        self.commit(dict(d,queue=d['queue']+[make(body['kind'])],requests=(d['requests']+[k])[-128:]))
                else:
                    self.commit(dict(d,mode='running' if action=='resume' else 'paused'))
                    self.error=''
            return self.view()

    def connect(self,claim,body):
        require(set(body)=={'action','nonce','at','channel','client','reply'} and
                type(body['at']) is int and abs(body['at']-time.time())<=30 and
                all(checkid(body[k]) for k in ('client','channel','nonce')) and
                (body['reply'] is None or type(body['reply']) is dict),403)
        with self.cv:
            require(not self.s.done.is_set(),503)
            require(self.data['mode'] not in ('idle','revoked'),410)
            row=self.auth()
            require(row['channel']==body['channel'] and secrets.compare_digest(claim,signature(row,body)),403)
            require(workspace(row['rule']['daily'])[1]==row['rule']['folder_id'],403)
            self.seen={k:v for k,v in self.seen.items() if v>=time.time()-30}
            require(claim not in self.seen and len(self.seen)<256,403)
            self.seen[claim]=body['at']
            now=time.monotonic()
            require(not self.peer or self.peer==body['client'] or now-self.last>18,409,'另一份监听正在运行。')
            if self.peer is None and self.home==ROOT/'体验数据':
                # A local one-shot acceptance witness. No peer handle, message or chat metadata.
                flag=ROOT/'checks'/'resident-reopen.once'
                try:
                    if flag.is_file() and read(flag)==b'armed' and 0<=time.time()-flag.stat().st_mtime<300:
                        put(ROOT/'checks'/'resident-reopened.json',blob(dict(
                            connected=True,mode=self.data['mode'],wakes=self.data['wakes'],
                            jobs=len(self.data['completed']),queued=len(self.data['queue']),
                            pending=self.data['current'] is not None)))
                        flag.unlink()
                except OSError:pass
                except Exception:pass
            self.peer=body['client']
            self.last=now
            answer=body['reply']
            if answer is not None and self.data['mode']=='paused':
                # The user paused while the peer was deciding. Keep the original event
                # pending and the authenticated listener alive until resume.
                result=dict(state='paused')
            elif answer is not None:
                self.guard()
                d=self.data
                j=d['current']
                digest=n.hashof(answer)
                if digest not in d['acks']:
                    require(not self.error and j and j['wake'] and not j['reply'] and valid(j['wake'],answer),409)
                    self.commit(dict(d,current=dict(j,reply=answer),wakes=d['wakes']+1,acks=(d['acks']+[digest])[-96:]))
                result=dict(state='committed')
            else:
                while True:
                    require(not self.s.done.is_set(),503)
                    require(self.data['mode']!='revoked',410)
                    require(self.peer==body['client'],409)
                    self.auth()
                    d=self.data
                    j=d['current']
                    if d['mode']=='running' and not self.error and j and j['wake'] and not j['reply']:
                        result=dict(state='ready',event=j['wake'])
                        break
                    left=10-(time.monotonic()-now)
                    if left<=0:
                        result=dict(state='idle' if d['mode']=='running' else 'paused')
                        break
                    self.cv.wait(left)
            self.last=time.monotonic()
            envelope=dict(nonce=body['nonce'],value=result)
            return dict(**envelope,proof=signature(row,envelope))

    def close(self):
        with self.cv:self.cv.notify_all()
        self.worker.join(12)
