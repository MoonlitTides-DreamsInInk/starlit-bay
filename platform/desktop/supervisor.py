"""One first-party slot. The data service and desktop stay up while this process restarts."""
import threading,time
from .catalog import ARCHIVE,ROOM
from .foundation import n
from .outbox import DeliveryError,require

class Supervisor:
    def __init__(self,base,folder):
        self.base,self.folder=base,folder
        self.lock=threading.RLock()
        self.stop_event=threading.Event()
        self.status='uninstalled'
        self.image=None
        self.wanted='uninstalled'
        self.revision=None
        self.worker=None
        self.last_restart=None
        self.generation=0
        from . import parts140
        self.parts={mid:parts140.Part(self,mid) for mid in parts140.IDS}
        self.features=frozenset()
        self.start_job=None
        self.watcher=None
        self.on_online=lambda:None
        self.scope_changed=lambda:None

    @property
    def online(self):
        return self.status=='enabled' and self.worker is not None and self.worker.alive

    def available(self, mid):
        return self.online and mid in self.features

    def invalidate(self):
        self.generation+=1
        self.status='disabled'
        if self.worker:self.worker.stop()
        self.worker=None

    def boot(self,first):
        # If a payload is absent or invalid the workbench can still start and exit.
        try:
            row=self.base.registration(ROOM)
            if self.image is None:self.status=self.wanted
            elif self.wanted!='enabled':self.status='disabled'
            elif not row and not getattr(self.base,'locked14',False):self.control('enable')
            elif not row or row['status']!='enabled' or row['manifest']!=ARCHIVE:self.status='failed'
            else:self.control('restart')
        except Exception:self.status='failed'
        self.watcher=threading.Thread(target=self._watch,daemon=True,name='module-watch')
        self.watcher.start()

    def _watch(self):
        while not self.stop_event.wait(.25):
            if self.status=='enabled' and not self.online:
                self.lost(self.worker)

    def lost(self,worker):
        with self.lock:
            if worker is not self.worker or self.status!='enabled' or self.stop_event.is_set():return
            if self.last_restart is not None and time.monotonic()-self.last_restart<30:
                self.status='failed'
                return
            self.last_restart=time.monotonic()
            self._schedule('recovering')

    def _schedule(self,stage):
        self.generation+=1
        self.status=stage
        self.start_job=threading.Thread(target=self._start,args=(self.generation,stage),daemon=True,
                                        name='module-start')
        self.start_job.start()

    def control(self,action):
        require(action in ('disable','restart','enable'))
        with self.lock:
            require(not self.stop_event.is_set(),409,'工作台正在退出。')
            require(self.status not in ('starting','recovering','stopping'),409,'操作进行中，请稍候。')
            if action=='disable':
                self.status='stopping'
                self.generation+=1
                try:
                    row=self.base.disable(ROOM)
                    if self.worker:self.worker.stop()
                    self.worker=None
                    self.status='disabled' if row else 'uninstalled'
                    self.revision=None
                    self.scope_changed()
                except Exception:
                    self.status='failed'
                    raise DeliveryError(503,'停用未确认，请核对底座登记。') from None
                return
            require(self.image and self.wanted=='enabled',409,'请先安装并启用档案室。')
            if action=='enable' and self.online:return
            if action=='restart':
                row=self.base.registration(ROOM)
                require(row and row['status']=='enabled' and row['manifest']==ARCHIVE,409,
                        '请先启用已安装的档案室。')
            else:
                row=self.base.install(ARCHIVE)
            self.revision=row['revision']
            self.last_restart=None
            self._schedule('starting')

    def _start(self,generation,stage):
        child=None
        try:
            if stage=='recovering' and self.stop_event.wait(1.2):return
            from .worker import Worker,Rejected
            with self.lock:
                if self.stop_event.is_set() or generation!=self.generation:return
                if self.worker:self.worker.stop()
                # Approvals and renames publish a new labels mapping while the worker stays up.
                lookup=(lambda alias: self.base.labels.get(alias)) if self.base.formal else None
                child=Worker(self.base.members, label_for=lookup, package=self.image.frame)
                self.worker=child
            child.start(timeout=10)
            # Synthetic samples are seeded only while starting a new archive.
            marker=self.folder/'archive-seeded.v1'
            seeded=getattr(self.base,'formal',False) or marker.is_file()
            for alias in tuple(self.base.labels):
                if self.stop_event.is_set():return
                # Registered assistants open their own archive lazily through a scoped lease.
                if alias.startswith('hx'):continue
                try:
                    self.base.member(alias)
                    health=child.request(alias,'health',{},timeout=9)
                    if not health.get('ok'):raise ValueError()
                    if not seeded and health['writable'] and len(self.features)==2:
                        # Do not invalidate a simultaneous module registration between read and commit.
                        with self.base.module_write:
                            child.request(alias,'seed',{},timeout=90)
                except (Rejected,n.Refusal) as e:
                    if e.status not in (401,403,404):raise
            row=self.base.registration(ROOM)
            if (not row or row['manifest']!=ARCHIVE or row['status']!='enabled' or
                    row['revision']!=self.revision or not child.alive):raise ValueError()
            with self.lock:
                if self.stop_event.is_set() or generation!=self.generation:return
                if not seeded and len(self.features)==2:n.put(marker,b'archive-room/v1')
                self.status='enabled'
        except Exception:
            if child:child.stop()
            with self.lock:
                if generation==self.generation:self.status='failed'
            return
        self.on_online()

    def invoke(self,alias,channel,payload,timeout=15):
        child=self.worker
        generation=self.generation
        require(self.online,503,'档案室暂不可用。工作台仍在运行。')
        from .worker import Rejected,WorkerDown
        try:
            result=child.request(alias,channel,payload,timeout=timeout)
        except Rejected as e:
            # A pending call can see the revoked registration while the operator switches modules.
            require(generation==self.generation and self.online,503,'模块已切换，请重新核对。')
            raise DeliveryError(e.status,str(e)) from None
        except WorkerDown:
            if not child.alive:self.lost(child)
            raise DeliveryError(503,'档案室没有按时响应，请用原操作号核对。') from None
        require(generation==self.generation and self.online,503,'模块已切换，请重新核对。')
        return result

    def close(self):
        self.stop_event.set()
        with self.lock:
            self.generation+=1
            self.status='stopping'
            if self.worker:self.worker.stop()
        for thread in (self.watcher,self.start_job):
            if thread and thread is not threading.current_thread():thread.join(timeout=12)
        if self.worker:self.worker.stop()
