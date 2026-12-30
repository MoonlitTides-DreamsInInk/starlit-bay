"""Rule preview, disposable native clients and the opt-in synthetic desktop pair."""
from copy import deepcopy
import os,re,secrets,threading,time
from .catalog import ROOT
from .relay16 import Waiting,Relay,Port,LIVE
from .errors import require
from .link_local import node,blob,dpapi,decode,put,read
from modules.native_flow15 import packet,run,Apply,validate,fixed

def shape(x):return type(x) is str and re.fullmatch('[0-9a-f]{32}',x)
DONE={'done','hold','deferred','cancelled'}
class Preview:
    native=False
    source='本机规则'
    def bind(self,room,session):return session or 'demo-'+secrets.token_hex(9)
    def deliver(self,session,event):return fixed(event),False
    def recover(self,session,event):return fixed(event),False

class NativeDesk:
    def __init__(self,server):
        self.s=server
        self.home=server.bus.base._folder
        require(not server.formal and self.home.resolve()==self.home and
                (self.home==ROOT/'体验数据' or ROOT/'checks' in self.home.parents),403)
        self.relay=None
        self.desktop=(self.home==ROOT/'体验数据' and ((LIVE/'allow16.wrapped').exists() or (self.home/'harness16.wrapped').exists()))
        self.path=self.home/('harness16.wrapped' if self.desktop else 'harness15.wrapped')
        self.node=node(self.home,True)
        self.tag=blob(['bay-native-15',self.node,str(self.home),server.bus.base.members['ink'].site])
        self.cv=threading.Condition()
        self.data=dict(paused=False,rooms={},active=None,history=[],keys=[],pending=None,answer=None,count=0)
        if os.path.lexists(self.path):
            self.data=decode(dpapi(read(self.path),self.tag,True))
        self.pair={'ink':Preview(),'xi':Preview()}
        self.channel='preview'
        self.error=''
        self.phase=''
        self.processing=False
        if self.desktop:self.attach_desktop(LIVE)
        self.worker=threading.Thread(target=self.loop,name='native-15',daemon=True)
        self.worker.start()

    def save(self,new):
        require(self.node==node(self.home,True),409)
        raw=blob(new)
        put(self.path,dpapi(raw,self.tag),replace=os.path.lexists(self.path))
        require(dpapi(read(self.path),self.tag,True)==raw,409)
        self.data=new
        self.cv.notify_all()

    def attach(self,tag,ink,xi):
        """Selected by the isolated host only. The browser cannot supply an endpoint or choose an identity."""
        with self.cv:
            require(ROOT/'checks' in self.home.parents and shape(tag) and not self.processing,403)
            require(not self.data['active'] or self.data['active']['channel']==tag,409)
            self.pair=dict(ink=ink,xi=xi)
            self.channel=tag
            self.cv.notify_all()

    def attach_desktop(self,home,**opts):
        with self.cv:
            require(not self.relay and not self.processing and
                    (self.desktop and home==LIVE and not opts or ROOT/'checks' in home.parents and ROOT/'checks' in self.home.parents),403)
            relay=Relay(self,home,**opts)
            if self.data['active'] and self.data['active']['channel']!=relay.tag:
                relay.close()
                require(False,409,'原来的连接待恢复。')
            self.relay=relay
            self.channel=relay.tag
            self.pair={a:Port(relay,a) for a in ('ink','xi')}
            self.cv.notify_all()

    def view(self):
        d=self.data
        def show(r):
            room=d['rooms'].get(r['room'],{})
            return dict(id=r['id'],room=r['room'],title=room.get('title','正在建立会话'),daily=r['daily'],
                      lead=r['lead'],step=r['step'],events=deepcopy(r['events']),outcome=r['outcome'],
                      counter=r['counter'],task=r['task'],total=r['total'],last=room.get('last',''),
                      canContinue=r['channel']==self.channel and r['step']=='done' and not r['daily'],
                      handles={a:b[-6:] for a,b in room.get('maps',{}).items()})
        active=d['active']
        return dict(paused=d['paused'],count=d['count'],phase=self.phase,error=self.error,
                    transport='desktop16' if self.relay else 'preview' if self.channel=='preview' else 'isolated',
                    relay=self.relay.status() if self.relay else None,
                    sides={a:dict(native=p.native,name=p.source) for a,p in self.pair.items()},
                    current=show(active) if active else None,uncertain=bool(d['pending'] and not d['answer']),
                    history=[show(r) for r in reversed(d['history'][-20:])])

    def page(self,alias,body):
        require(alias=='ink' and not self.s.formal,403)
        op=body.get('action')
        require(op in ('status','start','pause','resume','cancel'))
        require(set(body)==({'op','action','kind','room','key'} if op=='start' else
                            {'op','action','id'} if op=='cancel' else {'op','action'}))
        with self.cv:
            if op=='status':return self.view()
            d=deepcopy(self.data)
            r=d['active']
            if op=='start':
                tag,kind,rid=body['key'],body['kind'],body['room']
                require(shape(tag) and kind in ('daily','ink','xi','more') and type(rid) is str)
                for old in d['keys']:
                    if tag==old[0]:
                        require(old==[tag,kind,rid],409,'同一操作号不可改派。')
                        return self.view()
                require(not d['paused'] and not self.processing and not r and not self.error,409,'请先等当前活动结束。')
                if self.relay:self.relay.may_start(kind)
                room=d['rooms'].get('daily' if kind=='daily' else rid)
                if kind=='more':
                    require(shape(rid) and room and room['channel']==self.channel and
                       any(h['room']==rid and h['step']=='done' for h in d['history']),409,'请在原环境选择已完成的项目。')
                else:require(not rid)
                if room:require(room['channel']==self.channel,409)
                d['active']=dict(run(kind,room),channel=self.channel)
                d['keys']=(d['keys']+[[tag,kind,rid]])[-256:]
            elif op=='cancel':
                require(r and r['id']==body['id'] and not self.processing,409,'请等在途的回复结束后再停止。')
                if self.relay:self.relay.cancel()
                r.update(step='cancelled',outcome='已停止接续，已写入的记录保留。')
                self.finish(d)
                self.error=''
            else:
                d['paused']=op=='pause'
                if not d['paused']:self.error=''
            self.save(d)
            return self.view()

    def finish(self,d):
        d['history']=(d['history']+[d['active']])[-64:]
        d.update(active=None,pending=None,answer=None)
        self.phase=''

    def guard(self):
        require(not self.s.done.is_set() and not self.data['paused'],409)

    def local_step(self):
        """Durably record the per-member decision before any replayable business write."""
        d=deepcopy(self.data)
        r=d['active']
        side=Apply(self.s.bus,self.guard)
        try:
            if not r['room']:
                room=side.create_room(r)
                room['channel']=self.channel
                r['room']=room['id']
                d['rooms'][room['id']]=room
            else:
                room=d['rooms'][r['room']]
                a=d['answer']
                require(packet(room,r)['id']==d['pending']['id'],409)
                side.enact(room,r,a['reply'],a['tracking'])
                d['count']+=1
                d.update(answer=None,pending=None)
                if r['step'] in DONE:self.finish(d)
            self.save(d)
        finally:side.close()

    def dispatch(self,port,e,session,repeat):
        a,rid=e['to'],e['room']
        actual=port.bind(rid,session)
        require(type(actual) is str and 0<len(actual)<200 and (not session or actual==session),409)
        with self.cv:
            d=deepcopy(self.data)
            room=d['rooms'][rid]
            require(not any(actual==v for k,r in d['rooms'].items() for b,v in r['maps'].items()
                            if (k,b)!=(rid,a)),409)
            room['maps'][a]=actual
            if self.s.done.is_set() or d['paused']:
                self.save(d)
                return
            dirty=not repeat or d['pending']!=e or session!=actual
            d['pending']=e
            self.phase='核对上次回执' if repeat else '已交给'+port.source+'，等待回复'
            if dirty:self.save(d)
        fn=port.recover if repeat else port.deliver
        reply,verified=fn(actual,deepcopy(e))
        validate(e,reply)
        require(verified is True or not port.native,409)
        with self.cv:
            d=deepcopy(self.data)
            require(d['pending']==e and not d['answer'],409)
            d['answer']=dict(reply=reply,tracking=dict(source=port.source,native=port.native,
                                                        verified=verified is True))
            self.phase='已收到回复，等待写入'
            self.save(d)

    def loop(self):
        while True:
            with self.cv:
                if self.s.done.is_set():return
                d=self.data
                r=d['active']
                if not r or self.error or d['paused'] or r['channel']!=self.channel:
                    if r and r['channel']!=self.channel:self.phase='等待原会话接回'
                    self.cv.wait(1)
                    continue
                self.processing=True
                external=bool(r['room'] and not d['answer'])
                if external:
                    room=d['rooms'][r['room']]
                    e=packet(room,r)
                    a=e['to']
                    port=self.pair[a]
                    session=room['maps'].get(a,'')
                    repeat=bool(d['pending'])
                    self.phase='核对会话'
            wait=.09
            try:
                if external:self.dispatch(port,e,session,repeat)
                else:
                    with self.cv:
                        if not self.data['paused'] and not self.s.done.is_set():self.local_step()
            except Waiting as ex:
                with self.cv:self.phase=str(ex)
                wait=1.0
            except Exception as ex:
                with self.cv:
                    self.error=('上一轮未能确认，继续只查原回执，不重复发送。' if
                                self.data['pending'] and not self.data['answer'] else
                                '当前步骤未确认，请核对连接和模块后继续。')
                    self.phase=''
                    import traceback
                    trace=traceback.extract_tb(ex.__traceback__)
                    self.issue=type(ex).__name__+' '+','.join(os.path.basename(item.filename)+'@'+str(item.lineno) for item in trace[-5:])
            finally:
                with self.cv:
                    self.processing=False
                    self.cv.notify_all()
                    self.cv.wait(wait)
    def close(self):
        with self.cv:self.cv.notify_all()
        self.worker.join(150)
        if self.relay:self.relay.close()
