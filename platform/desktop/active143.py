"""Private stdio handoff. The host opens the native session. No provider or model here."""
# SPDX-License-Identifier: MPL-2.0
from __future__ import annotations
from hashlib import sha256
import json,queue,sys,threading,time
from desktop.catalog import ROOT
from desktop.connector142 import Runtime, bundle, reg, _login, join
from desktop.errors import require,DeliveryError
from desktop.wake120 import validate, route_digest
from clients17.workspace120 import Workspace,SESSION

PROTOCOL='bay.receive/1'
LIMIT=16384


class Bridge:
    """Bound to a single account/device. No command dispatch from message text."""
    def __init__(self,client,host):
        require(host in ('codex','dsh') and client.expected,403)
        self.c,self.host=client,host
        self.runtime=Runtime(client,host)
        self.ws=None
        self.boot=''
        self.identity=None

    def attach(self):
        c=self.c
        status=self.runtime.ready()
        if not status or not status['reception']['allowed']:return False
        require(status['version']==reg.LATEST,409)
        r=c.route()
        row=_login(c)
        identity=(r['site'],row['id'],row['account'],row['generation'])
        if self.identity is not None:require(identity==self.identity,403)
        if self.boot!=r['boot']:
            parts=bundle(c,row,self.host,reg.LATEST)
            w=Workspace(ROOT,c.home,c.profile,self.host,join.folders(c.home),
                        account=c.expected,formal=not c.synthetic)
            # Only mount the already prepared workspace. Do not accept an initial
            # invitation, change receipt preferences, or use a second device.
            w.client=c
            w._mount(r['site'],c.expected)
            require(parts['workspace']==w.workspace and r==c.route(),409)
            w.state='active'
            w.tools=tuple(row['tools'])
            require('wake_receipt' in w.tools,403)
            w.boot=r['boot']
            w._recover()
            self.ws=w
            self.identity=identity
            self.boot=w.boot
        require(c.invoke('native143_attach',dict(version=reg.LATEST,template=self.host))=={'ok':True},403)
        return True

    def guard(self,e):
        require(self.c.route()['boot']==self.boot and self.attach(),403)
        validate(self.c,e)

    def reserve(self,event):
        w=self.ws
        route=w.reserve(event)
        if route['state']=='held':
            # The service can issue the same id again only after an owner resolves
            # an interrupted claim. Reuse the exact mapping, never reassign.
            with w._index() as data:
                k,eid=route['key'],event['id']
                require(data['pending'].get(eid)==k and eid not in data['done'],409)
                item=data['routes'][k]
                require(item['room']==route['room'],409)
                w.owned[k]=eid
                route=w._route(item,k,eid,'resume' if item['session'] else 'new')
        require(route['state'] in ('new','resume') and route['account']==self.c.expected and
                route['event']==event['id'] and route['host']==self.host,409)
        return route

    def step(self,channel):
        if not self.attach():return dict(state='disabled')
        e=self.c.invoke('wake_next',dict(host=self.host,routed=True))
        if e['state']!='ready':
            if e['state']=='recovered':self.ws._recover()
            return {k:e[k] for k in ('state','retryAfter') if k in e}
        eid=e['id']
        deadline=time.monotonic()+145
        try:
            self.guard(e)
            route=self.reserve(e)
            def keep():
                require(time.monotonic()<deadline and self.c.route()['boot']==self.boot and self.attach(),409)
                require(self.c.invoke('wake_status',{})['mode']=='online',409)
            opened=channel.ask(dict(op='open',route=dict(route,room_title=e['room_title'])),deadline,keep)
            require(set(opened)=={'op','id','session'} and opened['op']=='bound' and opened['id']==eid
                    and type(opened['session']) is str and SESSION.fullmatch(opened['session']),409)
            self.guard(e)
            route=self.ws.bind(route['key'],opened['session'],'native')
            require(route['event']==eid and route['session']==opened['session'],409)
            self.guard(e)
            # Session scope and the entire payload must be acknowledged separately.
            result=channel.ask(dict(op='deliver',route=route,event=e),deadline,keep)
            required={'op','id','session','promptHash','routeHash','decision'}
            require(result.get('op')=='outcome' and result.get('id')==eid and
                    result.get('session')==route['session'] and result.get('routeHash')==route_digest(e) and
                    result.get('promptHash')==sha256(e['prompt'].encode('utf8')).hexdigest(),409)
            if result.get('decision')=='silent':
                require(set(result)==required,409)
                text,handoff='',False
            else:
                require(result.get('decision')=='reply' and set(result)==required|{'text','handoff'},409)
                text,handoff=result['text'],result['handoff']
                require(type(text) is str and text.strip() and len(text)<=500 and type(handoff) is bool and
                        (not handoff or (e['kind']=='dm' and e['sender'].startswith('hx'))),409)
            require(time.monotonic()<deadline,409)
            self.guard(e)
            receipt=self.c.invoke('wake_confirm',dict(id=eid,text=text,handoff=handoff))
            require(receipt.get('confirmed') is True and receipt.get('event')==eid and
                    receipt.get('sent') is bool(text),409)
            self.ws.finish(eid)
            return dict(state='confirmed',event=eid,sent=receipt['sent'],ref=receipt['ref'])
        except Exception:
            # An ambiguous outcome is never sent twice, even when stdout closes.
            try:
                receipt=self.c.invoke('wake_receipt',dict(id=eid))
                if receipt.get('confirmed') is True and receipt.get('event')==eid:
                    self.ws._recover()
                    return dict(state='recovered',event=eid,sent=receipt['sent'])
                if receipt.get('working'):self.c.invoke('wake_fail',dict(id=eid))
            except Exception:pass
            return dict(state='held',event=eid)


def decode(raw):
    def unique(pairs):
        require(len(pairs)==len(dict(pairs)),400)
        return dict(pairs)
    value=json.loads(raw.decode('utf8'),object_pairs_hook=unique)
    require(type(value) is dict,400)
    return value


class Channel:
    def __init__(self):
        self.inbox=queue.Queue(2)
        self.ended=threading.Event()
        threading.Thread(target=self.read,daemon=True).start()

    def read(self):
        try:
            while True:
                line=sys.stdin.buffer.raw.readline(LIMIT+1)
                if not line or len(line)>LIMIT or not line.endswith(b'\n'):break
                item=decode(line)
                if item=={'op':'close'}:break
                self.inbox.put_nowait(item)
        except Exception:pass
        finally:self.ended.set()

    def send(self,x):
        if self.ended.is_set():raise EOFError()
        raw=json.dumps(x,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode('ascii')
        sys.stdout.buffer.write(raw+b'\n')
        sys.stdout.buffer.flush()

    def wait(self,deadline,keep=None):
        pulse=time.monotonic()+6
        while not self.ended.is_set():
            t=time.monotonic()
            require(t<deadline,409)
            if t>=pulse and keep:
                keep()
                pulse=t+6
            try:return self.inbox.get(timeout=.2)
            except queue.Empty:pass
        raise EOFError()

    def ask(self,x,deadline,keep):
        self.send(x)
        return self.wait(deadline,keep)


def serve(client,host):
    channel=Channel()
    req=channel.wait(time.monotonic()+12)
    require(req.get('mode') in ('listen','once') and
            req==dict(op='start',protocol=PROTOCOL,host=host,account=client.expected,mode=req['mode']),403)
    b=Bridge(client,host)
    last=None
    while not channel.ended.is_set():
        try:result=b.step(channel)
        except DeliveryError as ex:
            result=dict(state={503:'offline',409:'conflict',403:'disabled'}.get(ex.status,'blocked'))
        except (ValueError,OSError):result=dict(state='blocked')
        state=result['state']
        once=req['mode']=='once'
        if channel.ended.is_set():return
        if once or result!=last or state in ('confirmed','recovered'):
            channel.send(dict(op='result',**result))
        if once or state in ('held','disabled','blocked','conflict'):break
        last=result
        channel.ended.wait(.35 if state in ('confirmed','recovered') else 2.5)
