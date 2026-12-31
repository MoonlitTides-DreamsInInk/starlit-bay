"""One account and one approved client for the lifetime of a resident process."""
import threading,time,re
from desktop.device18 import Local,ROOT,installed
from desktop.errors import DeliveryError
from desktop.wake19 import AUTO_RECEIPT
from desktop.wake120 import bounded,validate
class Receipt:
    """An explicit local receipt. No tool, model or session receives the message."""
    def start(self):pass
    def close(self):pass
    def reply(self,event):return AUTO_RECEIPT

class Listener:
    def __init__(self,home,profile,account,host,period=2.5,notify=None,*,formal=False,mode=None):
        if host not in ('codex','dsh') or not re.fullmatch('hx[0-9]{6}',account):raise ValueError()
        if mode is None:mode='observe' if formal else 'native'
        if mode not in ('observe','receipt','native') or formal and mode=='native':raise ValueError()
        self.client=Local(home,profile,formal=formal,expected=account)
        if formal and mode!='observe' and (installed(ROOT) or ROOT/'checks' not in self.client.home.parents):
            raise ValueError('正式收件仅观察状态，不自动发送合成回执。')
        self.account=account
        self.host=host
        self.mode=mode
        self.pending=None
        if mode=='native':
            from adapters.hosts19 import Codex,Dsh
            self.engine=(Codex if host=='codex' else Dsh)()
        else:
            self.engine=Receipt()
        self.period=period
        self.notify=notify
        self.stop_event=threading.Event()
        self.ready=threading.Event()
        self.state='starting'
        self.verified=False
        self.error=''
        self.connection=None
        self.reconnects=0
        self.completed=0
        self.worker=None
        self.delivery=threading.Lock()

    def set_state(self,state):
        if self.state!=state:
            self.state=state
            if self.notify:self.notify(state)

    def step(self):
        # Re-read the endpoint after every restart. Never change profile or adopt a new account.
        status=self.client.invoke('account_status',{})
        if status.get('account')!=self.account or status.get('synthetic') is not self.client.synthetic:
            self.set_state('identity')
            self.stop_event.set()
            return
        if status['state']!='active':
            self.set_state(status['state'])
            self.verified=False
            if self.state not in ('frozen','pending'):self.stop_event.set()
            return
        if 'wake_next' not in status.get('tools',[]):
            self.verified=False
            self.set_state('waiting')
            return
        boot=self.client.route()['boot']
        if not self.verified or self.connection!=boot:
            me=self.client.invoke('member_me',{})
            if not (me.get('synthetic') is self.client.synthetic and me['alias']==self.account and 'wake_next' in me['tools']):
                self.set_state('identity')
                self.stop_event.set()
                return
            if self.connection and self.connection!=boot:self.reconnects+=1
            self.connection=boot
            self.verified=True
        if self.stop_event.is_set():return
        if self.mode=='observe':
            notice=self.client.invoke('wake_next',dict(host=self.host,observe=True))
            if notice.get('state')=='ready':
                raise DeliveryError(409,'收件端需要新版工作台。')
            self.pending=notice.get('pending')
            self.set_state(notice['state'])
            self.ready.set()
            return
        event=self.client.invoke('wake_next',dict(host=self.host))
        if event['state']!='ready':
            self.set_state(event['state'])
            self.ready.set()
            return
        self.set_state('working')
        self.ready.set()
        deadline=time.monotonic()+145
        with self.delivery:
            try:
                if self.stop_event.is_set():raise InterruptedError()
                validate(self.client,event)
                if self.mode=='native':
                    bounded(self.engine.start,deadline-time.monotonic())
                    # Account, sender, conversation and body can change on startup.
                    validate(self.client,event)
                if self.stop_event.is_set():raise InterruptedError()
                result=bounded(lambda:self.engine.reply(dict(event)),deadline-time.monotonic())
                if self.stop_event.is_set():raise InterruptedError()
                reply=self.client.invoke('wake_confirm',dict(id=event['id'],text=result))
                if not (reply['confirmed'] and reply['event']==event['id']):raise RuntimeError('receipt')
                self.completed+=1
                self.error=''
                self.set_state('confirmed')
            except Exception as exc:
                self.error=type(exc).__name__
                self.set_state('held')
                if isinstance(exc,TimeoutError):self.stop_event.set()
                try:self.client.invoke('wake_fail',dict(id=event['id']))
                except Exception:pass

    def run(self):
        delay=self.period
        try:
            while not self.stop_event.is_set():
                try:
                    self.step()
                    delay=.2 if self.state=='confirmed' else self.period
                except (OSError,ValueError,DeliveryError) as exc:
                    self.error=type(exc).__name__
                    self.pending=None
                    self.verified=False
                    self.set_state('disconnected')
                    delay=min(15,max(1,delay*1.6))
                if self.stop_event.wait(delay):break
        finally:
            self.client.close()
            try:self.engine.close()
            finally:
                if self.state not in ('identity','revoked'):self.set_state('stopped')
                self.ready.set()
    def start(self):
        if self.worker is not None:raise RuntimeError('one listener')
        self.worker=threading.Thread(target=self.run,name='bay19-'+self.host,daemon=True)
        self.worker.start()
        return self
    def stop(self):
        self.stop_event.set()
    def close(self):
        self.stop()
        if self.worker:
            self.worker.join(176)
            if self.worker.is_alive():raise TimeoutError('listener shutdown')
