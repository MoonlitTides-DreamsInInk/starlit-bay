"""An explicitly bounded two-endpoint synthetic relay. Never addressed by session name."""
from __future__ import annotations
import os,subprocess,secrets,time,threading
from pathlib import Path
from contextlib import ExitStack
from .catalog import ROOT
from .errors import require
from adapters.port16 import LIVE,LocalRecord,safe,digest,packet,checked,alias
from adapters.bridge16 import prepare
from adapters.codex16 import connect

class Waiting(Exception):pass

class Link:
    def __init__(self,home):
        safe(home)
        self.home=home
        self.control=LocalRecord(home,'allow16')
        self.offer=LocalRecord(home,'to-xi16')
        self.result=LocalRecord(home,'from-xi16')
        self.ping=LocalRecord(home,'xi16-ready')
    def ready(self,tag):
        try:
            p=self.ping.load()
            return bool(p and p['tag']==tag and 0<=time.time()-p['at']<11)
        except Exception:return False
    def grant(self):
        gate=self.control.load()
        require(gate and gate.get('xi'),403,'尚未开启助手丙的联调入口。')
        return gate
    def ask(self,x,event=None,stop=lambda:False):
        gate=self.grant()
        tag=gate['tag']
        def answer():
            previous=self.result.load()
            if previous and previous.get('tag')==tag and previous.get('ack',{}).get('id')==x['id']:
                r=previous['ack']
                require(checked(x,r) and previous['digest']==digest(x),409,'消息和原回执不一致。')
                if r['status']=='offline':return None
                require(r['status']=='stored',409,'助手丙端回执未确认。')
                return previous
        old=answer()
        if old:return old
        if stop() or not self.ready(tag):raise Waiting('等待 DSH 接入，消息已保留')
        data=dict(tag=tag,public=x,event=event,nonce=secrets.token_hex(16),at=time.time())
        self.offer.save(data)
        try:
            end=time.monotonic()+10
            while time.monotonic()<end and not stop():
                response=answer()
                if response:return response
                time.sleep(.12)
        finally:
            if self.offer.load()==data:self.offer.save({})
        raise Waiting('等待 DSH 回执，原消息已保留')

class Port:
    native=True
    def __init__(self,relay,who):
        self.relay=relay
        self.who=who
        self.source='Codex · 本机规则' if who=='ink' else 'DSH · 本机规则'
    def bind(self,rid,old):
        return digest([self.relay.tag,self.who,rid])[:32]
    def deliver(self,session,e):
        require(e['to']==self.who and session==self.bind(e['room'],''),409)
        return self.relay.deliver(e),True
    recover=deliver

def running():
    try:
        program=Path(os.environ['SystemRoot'])/'System32/tasklist.exe'
        out=subprocess.run([str(program),'/fi','imagename eq ChatGPT.exe','/nh','/fo','csv'],
                stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW,timeout=4)
        return b'"chatgpt.exe"' in out.stdout.lower()
    except Exception:return False

class Relay:
    def __init__(self,desk,home,client=connect,present=None):
        self.desk=desk
        self.home=home
        self.link=Link(home)
        gate=self.link.grant()
        require(gate['both'] and gate['limit']==2 and home!=LIVE,403)
        self.tag=gate['tag']
        self.state=LocalRecord(home,'relay16')
        self.out=self.state.load() or dict(tag=self.tag,rooms={},done={},partial=None)
        require(self.out['tag']==self.tag,409)
        self.client=client
        self.present=present or (running if home==LIVE else lambda:True)
        self.last_live=0
        self.online=False
        self.owner=ExitStack()
        self.ink=None
        self.issue=''
        self.halted=False
        self.shutdown=threading.Event()
        self.probe=threading.Thread(target=self.probe_loop,daemon=True)
        self.probe.start()
    def probe_loop(self):
        while not self.desk.s.done.is_set() and not self.halted:
            self.online=self.present()
            self.last_live=time.monotonic()
            if self.shutdown.wait(4):return
    def gate(self):
        g=self.link.grant()
        require(g['both'] and g['tag']==self.tag and g['limit']==2,403,'这次联调已关闭。')
        return g
    def may_start(self,kind):
        g=self.gate()
        require(kind not in ('xi','ink') or len(g['rooms'])<2,409,'已用完两个联调项目，请继续原项目。')
    def status(self):
        try:g=self.gate()
        except Exception:return dict(ink=False,xi=False,remaining=0,revoked=True)
        return dict(ink=self.online,xi=self.link.ready(self.tag),remaining=max(0,2-len(g['rooms'])),revoked=False)
    def stop(self):
        return self.desk.s.done.is_set() or self.desk.data['paused'] or self.halted
    def guard(self):
        if self.stop():raise Waiting('已暂停，消息已保留')
        g=self.gate()
        if not self.online:raise Waiting('等待 Codex 打开，消息已保留')
        return g
    def reset(self):
        self.owner.close()
        self.owner=ExitStack()
        self.ink=None
    def close(self):
        self.halted=True
        self.shutdown.set()
        self.reset()
        self.probe.join(5)
    def note(self,rid,who,token):
        slots=self.out['rooms'].setdefault(rid,{})
        require(not slots.get(who) or slots[who]==token,409,'会话已变化，已停止投递。')
        require(not any(rid!=k and v.get(who)==token for k,v in self.out['rooms'].items()),409,'项目会话重复。')
        slots[who]=token
    def deliver(self,e):
        gate=self.guard()
        rid=e['room']
        if rid!='daily' and rid not in gate['rooms']:
            require(len(gate['rooms'])<2,409)
            gate['rooms'].append(rid)
            self.link.control.save(gate)
        x,r=prepare(e)
        key=x['id']
        saved=self.out['done'].get(key)
        if saved:
            require(saved==digest(e),409)
            return r
        part=self.out['partial']
        if not part:
            self.out['partial']=part=dict(id=key,digest=digest(e),ink=False,xi=False)
            self.state.save(self.out)
        require(part['id']==key and part['digest']==digest(e),409,'原事件待核对。')
        # Actor first. Only a confirmed copy on BOTH sides may advance the workflow.
        for who in (e['to'],'xi' if e['to']=='ink' else 'ink'):
            if part[who]:continue
            self.guard()
            if who=='xi':
                self.desk.phase='正在送达助手丙的 DSH 专属面板'
                remote=self.link.ask(x,e,self.stop)
                if e['to']=='xi':
                    require(remote['reply']==r,409)
                    r=remote['reply']
                v=remote['ack']
            else:
                self.desk.phase='正在送达助手甲的 Codex 专属会话'
                try:
                    if not self.ink:self.ink=self.owner.enter_context(self.client(self.home))
                    self.guard()
                    v=self.ink.send(x)
                except Waiting:raise
                except Exception as ex:
                    self.issue=getattr(self.ink,'stage','startup')+' '+type(ex).__name__
                    self.reset()
                    raise
            if checked(x,v) and v['status']=='offline':
                self.reset()
                raise Waiting('专属会话暂忙，稍后继续。')
            require(checked(x,v) and v['status']=='stored',409,'原会话或回执未确认。')
            self.note(rid,who,v['session'])
            part[who]=True
            self.state.save(self.out)
        self.out['done'][key]=digest(e)
        self.out['partial']=None
        self.state.save(self.out)
        # Leave the session available to the desktop after a completed round.
        if e['kind'] in ('check','settle') or r.get('action') in ('decline','dispute'):
            self.reset()
        return r
    def cancel(self):
        self.out['partial']=None
        self.state.save(self.out)
