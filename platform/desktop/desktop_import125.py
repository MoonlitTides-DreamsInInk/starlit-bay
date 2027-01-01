"""Private, foreground-owner pipe. No network route and no general-purpose file reader."""
from contextlib import contextmanager,closing
import hmac
import json
import os
import secrets
import queue
import threading
import time
from .codex_live import LiveSelection
from .codex_source import Blocked,require
from .history_bind125 import discover,authorized
from .device18 import ACCOUNT
from .device18 import Local
from .worker import Worker
from .installed110 import _image

def read_command(fd):
    def read_exact(n):
        data=bytearray()
        while len(data)<n:
            part=os.read(fd,n-len(data))
            if not part:raise EOFError()
            data.extend(part)
        return data
    n=int.from_bytes(read_exact(4),'little')
    require(1<=n<=65536,'input')
    return json.loads(read_exact(n))

class Channel:
    # The web UI may invite the owner to open the form. Only the native form
    # on the authenticated stdin channel can submit a choice or start a job.
    def __init__(self,server,home,emit,route,token):
        self.route,self.token=route,token
        self.account=route.account
        self.server,self.home,self.emit=server,home,emit
        self.job=None
        self.auto=False
        self.worker=None
        self.commands=queue.Queue(maxsize=3)
        self.cancel=threading.Event()
        self.end=threading.Event()
        self.next_tick=0
        self.last=0
        self.binding=None

    def send(self,event,**fields):
        if not self.end.is_set():
            if not self.emit('IMPORT125 '+json.dumps(dict(event=event,route=self.token,auto=self.auto,**fields),
                    ensure_ascii=True,separators=(',',':'))):
                self.end.set()
                self.cancel.set()

    def progress(self,report):
        if self.auto:return
        now=time.monotonic()
        if report['done'] in (0,report['total']) or now-self.last>.12:
            self.send('progress',**report)
            self.last=now

    def allowed(self,bound):
        b=self.server.bus
        base=b.base
        require(not self.cancel.is_set() and not self.end.is_set(),'cancelled')
        require(self.server.formal and not self.server.locked14 and not base.locked14 and
                base._session_password is not None and not self.server.done.is_set(),'locked')
        a=base.accounts.data
        person=a['people'].get(self.account)
        device=a['devices'].get(bound['id'])
        require(person and device and self.route.device==bound['id'] and
                self.route.generation==device['generation'] and authorized(a,device) and
                person['account']==device['account']==self.account
                and hmac.compare_digest(device['key'],bound['key']) and device['state']=='active'
                and not person['frozen'] and all('archive-room' in p['scopes'] for p in (device,person)),
                'grant')
        require('archive-room' in b.supervisor.features,'module')
        require(self.binding==(base.accounts.site,bound['id'],b.supervisor.generation),'changed_scope')

    @contextmanager
    def request(self,start=False):
        b=self.server.bus
        base=b.base
        with closing(Local(self.home,self.route.profile,formal=True,expected=self.account)) as client:
            bound=client.load(base.accounts.site)
        require(bound,'grant')
        require(self.route in discover(self.home,base.accounts),'changed_scope')
        if start:self.binding=(base.accounts.site,bound['id'],b.supervisor.generation)
        self.allowed(bound)
        if not start and self.job:
            require(self.source==self.route.reader()[:2],'changed_scope')
        self.current=bound
        worker=None
        def call(action,part):
            nonlocal worker
            self.allowed(bound)
            if worker is None:
                with b.manuals.lock:
                    entry=b.manuals._read()['modules'].get('archive-room')
                    require(entry and entry['status']=='enabled','module')
                    image=_image(entry)
                require(image is not None,'module')
                worker=Worker({self.account:base.member(self.account)},label_for=base.labels.get,
                        package=b'SB14\x01'+image.frame,import_for=self.account,owner_session=True)
                worker.start(timeout=30)
            with b.serial:
                self.allowed(bound)
                b.check(self.account,True)
                answer=worker.request(self.account,'codex_once',
                    dict(action=action,human=base.labels['star'],part=part,provider=self.route.caption),timeout=90)
                if action in ('commit','names_sync'):
                    b.changes[self.account]=b.changes.get(self.account,0)+1
                return answer
        try:yield call
        finally:
            self.current=None
            if worker:worker.stop()

    def perform(self,msg):
        action=msg.get('op')
        if action=='stop':
            self.job=None
            self.auto=False
            self.cancel.clear()
            self.send('stopped')
            return
        if action=='poll' and self.auto:
            with self.request() as ask:
                result=self.job.tick(ask)
                if result['written'] or result['renamed']:self.send('update',**result)
            self.next_tick=time.monotonic()+15
            return
        require(not self.auto,'active')
        if action=='catalog' and set(msg)=={'op','folder'}:
            self.job=None
            with self.request(True):
                home,store,adapter=self.route.reader()
                self.job=LiveSelection(home,store,msg['folder'],os.environ.get('CODEX_THREAD_ID',''),
                                       self.progress,self.cancel,adapter=adapter,
                                       guard=lambda:self.allowed(self.current))
                self.source=(home,store)
                result=self.job.catalog()
                self.send('catalog',**result,member=self.server.bus.base.labels[self.account])
            return
        require(self.job is not None,'expired')
        with self.request() as ask:
            if action=='preview' and set(msg)=={'op','groups','sides','namesOnly'}:
                result=self.job.preview(ask,msg['groups'],msg['sides'],msg['namesOnly'])
                self.send('preview',**result)
            elif action=='refine' and set(msg)=={'op','ticket','days'}:
                self.send('preview',**self.job.refine(msg['ticket'],msg['days']))
            elif action=='commit' and set(msg)=={'op','ticket','follow'}:
                result=self.job.commit(ask,msg['ticket'],msg['follow'])
                self.auto=self.job.following
                self.next_tick=time.monotonic()+15
                if not self.auto:self.job=None
                self.send('done',**result)
            else:raise Blocked('bad_step')

    def run(self):
        while not self.end.is_set():
            try:msg=self.commands.get(timeout=.25)
            except queue.Empty:
                if not self.auto or time.monotonic()<self.next_tick:continue
                msg={'op':'poll'}
            if self.end.is_set():break
            try:
                self.perform(msg)
            except Exception as e:
                self.job=None
                self.auto=False
                reasons=('unsupported','untrusted_path','invalid_root','changed_file','expired','changed_scope','prefix_changed','cancelled',
                         'locked','grant','module','bad_selection','review_large_workspace','sensitive_manual_review')
                if not self.cancel.is_set():
                    self.send('error',reason=str(e) if isinstance(e,Blocked) and str(e) in reasons else 'review')

    def post(self,msg):
        require(isinstance(msg,dict) and msg.get('op') in ('catalog','preview','refine','commit','stop'),'command')
        if msg['op']=='stop':self.cancel.set()
        if self.worker is None:
            self.worker=threading.Thread(target=self.run,name='native-import',daemon=True)
            self.worker.start()
        self.commands.put_nowait(msg)

    def close(self):
        self.cancel.set()
        self.end.set()
        if self.worker:self.worker.join()
        self.auto=False
        self.job=None

class Controller:
    # The browser can ask to open the picker for a member. Routes and job tickets
    # exist only in the authenticated desktop pipe, expiring when it locks.
    def __init__(self,server,home,emit):
        self.server,self.home,self.emit=server,home,emit
        self.channels={}
        self.lock=threading.Lock()

    def output(self,line):
        with self.lock:return self.emit(line)

    def choices(self,account):
        b=self.server.bus
        base=b.base
        require(self.server.formal and not self.server.locked14 and not base.locked14 and
                base._session_password is not None and not self.server.done.is_set(),'locked')
        require(account=='' or (type(account) is str and ACCOUNT.fullmatch(account)),'grant')
        found=discover(self.home,base.accounts)
        options=[]
        for route in found:
            if account and route.account!=account:continue
            channel=next((c for c in self.channels.values() if c.route==route),None)
            if not channel:
                token=secrets.token_hex(16)
                channel=Channel(self.server,self.home,self.output,route,token)
                self.channels[token]=channel
            device=base.accounts.data['devices'].get(route.device)
            if not device:continue
            options.append(dict(key=channel.token,account=route.account,member=base.labels[route.account],
                provider=route.caption,device=device['device'],following=channel.auto))
        options.sort(key=lambda row:(row['account'],row['provider'],row['device']))
        self.output('IMPORT125 '+json.dumps(dict(event='sources',options=options,account=account),
                                  ensure_ascii=True,separators=(',',':')))

    def post(self,msg):
        if type(msg) is not dict:return
        if set(msg)=={'op','account'} and msg['op']=='sources':
            try:self.choices(msg['account'])
            except Exception:self.output('IMPORT125 '+json.dumps(dict(event='sources',options=[],reason='grant')))
            return
        target=msg.get('route')
        channel=self.channels.get(target) if type(target) is str else None
        if channel is None:
            self.output('IMPORT125 '+json.dumps(dict(event='error',reason='grant')))
            return
        try:channel.post({k:v for k,v in msg.items() if k!='route'})
        except Exception:
            channel.cancel.set()
            channel.send('error',reason='bad_selection')

    def close(self):
        for channel in self.channels.values():channel.cancel.set()
        for channel in self.channels.values():channel.close()
        self.channels.clear()
