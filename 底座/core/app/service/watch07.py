"""Request accounting, non-blocking sampling and verified graceful drain."""
import shutil
import threading
import time

SAMPLE=30
STALE=90
SLOTS=24
SOFT=1024*1024*1024
FLOOR=128*1024*1024

def capacity(folder):
    try:n=shutil.disk_usage(folder).free
    except OSError:return 'unknown'
    return 'full' if n<FLOOR else 'low' if n<SOFT else 'ok'

class Gauge:
    def __init__(self):
        self.bad=self.good=0
        self.alarm=False
        self.raw='unknown'
        self.at=None
        self.stamp=0
        self.sample=0

    def record(self,raw,now):
        if self.at is not None and now-self.at<SAMPLE:return
        if self.at is None or now-self.at>STALE:
            self.bad=self.good=0
        self.at=now
        self.stamp=int(time.time())
        self.raw=raw
        self.sample+=1
        self.bad=self.bad+1 if raw=='low' else 0
        self.good=self.good+1 if raw=='ok' else 0
        if raw=='full' or self.bad>=2:self.alarm=True
        if self.good>=2:self.alarm=False

    def status(self,now):
        if self.at is None or now-self.at>STALE:return 'stale'
        if self.raw in ('unknown','full'):return self.raw
        if self.alarm:return 'checking' if self.good else 'alert'
        return 'watch' if self.bad else 'ok'

class Monitor:
    def __init__(self,folder):
        self.folder=folder
        self.born=time.monotonic()
        self.last=None
        self.loop=self.born
        self.capacity=Gauge()
        self.counts=dict(served=0,refused=0,errors=0,overflow=0)
        self.active=0
        self.cv=threading.Condition()
        self.draining=threading.Event()
        self.peak=0

    def tick(self):
        self.loop=time.monotonic()

    def begin(self):
        with self.cv:
            if self.draining.is_set() or self.active>=SLOTS:
                self.counts['overflow']+=1
                return False
            self.active+=1
            return True

    def end(self):
        with self.cv:
            self.active-=1
            self.cv.notify_all()

    def reply(self,code):
        with self.cv:
            self.counts['errors' if code>=500 else 'refused' if code>=400 else 'served']+=1

    def pulse(self,p,peak):
        if time.monotonic()-self.loop>15:raise TimeoutError()
        if not p.lock.acquire(timeout=.3):return 'busy'
        try:
            p.ready()
            now=time.monotonic()
            self.last=now
            self.peak=peak
            self.capacity.record(capacity(self.folder),now)
            if self.capacity.raw=='full':return 'full'
            return self.capacity.status(now)
        finally:p.lock.release()

    def view(self,store):
        now=time.monotonic()
        with self.cv:
            age=int(now-self.last) if self.last is not None else None
            info=store.info()
            # Only report the actual checked base at boot, or a later read-back snapshot.
            base=self.base if info['count']==self.initial_count else info['last']
            checked=store.head['backups'][base]
            return dict(self.counts,uptime=int(now-self.born),age=age,capacity=self.capacity.status(now),
                        alert=self.capacity.alarm,sample=self.capacity.sample,at=self.capacity.stamp,
                        requests=max(0,self.active-1),limit=SLOTS,peak=self.peak,port=self.port,
                        memory=self.memory,remaining=info['seq']-checked['seq'],
                        base=checked['number'],fallback=base!=info['last'],
                        status='unknown' if age is None or age>STALE else 'ready')

    def drain(self,server,thread,timeout=18):
        self.draining.set()
        server.shutdown()
        thread.join(2)
        with self.cv:
            settled=self.cv.wait_for(lambda:self.active==0,timeout)
        if not settled or thread.is_alive() or server.p.frozen:
            # Do not mark an unconfirmed write end clean. Let process teardown close it.
            return False
        server.server_close()
        return True
