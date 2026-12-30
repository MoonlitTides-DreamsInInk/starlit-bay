"""One explicit two-person exercise. No wakeups, model prompts, user data or credential files."""
import os,re,secrets,threading
from contextlib import contextmanager,ExitStack
from copy import deepcopy
from .catalog import ROOT,SIDES
from .foundation import n,dpapi
from .errors import require,DeliveryError
from .members import ACTORS
from .crew_client import Client

BUNDLE=('member_stdio.py','modules/crew_actor.py','modules/crew08.py','modules/recall08.py')
ACTIVE=('running','pausing')
def valid_id(value):
    return type(value) is str and bool(re.fullmatch('[a-f0-9]{32}',value))

class Paused(Exception):
    pass

class Crew:
    def __init__(self,server):
        self.server=server
        self.bus=server.bus
        self.lock=threading.RLock()
        self.stop=threading.Event()
        self.worker=None
        self.checking=False
        self.broken=False
        self.connected={}
        self.checked=set()
        self.verified=set()
        self.root=self.bus.base._folder
        self.path=self.root/'crew08.wrapped'
        self.identity=n.node(self.root,True)
        self.scope=n.blob(['local-crew-v1',str(self.root),self.bus.base.members['ink'].site])
        self.job=None
        self.used={}
        if os.path.lexists(self.path):
            try:
                record=n.decode(dpapi(n.read(self.path),self.scope,True))
                self.used=record['used']
                self.job=record['job']
                require(self.job['id'] in self.used)
                if self.job['state'] in ACTIVE:
                    self.job.update(state='paused',label='上次已中断，继续后按原号核对。')
                # Only retain a verified flag for the current process.
            except Exception:
                self.broken=True
                self.job=None

    def _save(self):
        if self.broken:raise DeliveryError(409,'请保留本机协作记录。')
        tmp=self.root/('.crew-'+secrets.token_hex(10))
        try:
            if n.node(self.root,True)!=self.identity:raise ValueError()
            clear=n.blob(dict(used=self.used,job=self.job))
            n.put(tmp,dpapi(clear,self.scope))
            if os.path.lexists(self.path):n.node(self.path)
            os.replace(tmp,self.path)
            if dpapi(n.read(self.path),self.scope,True)!=clear:raise ValueError()
        except Exception:
            self.broken=True
            raise DeliveryError(503,'进度没有确认，请保留体验目录。') from None
        finally:
            if os.path.lexists(tmp):
                n.node(tmp)
                tmp.unlink()

    def _ready(self):
        return (not self.broken and not self.server.done.is_set() and self.bus.supervisor.online and
                all(self.bus.suite.slots[k].status=='enabled' for k in SIDES) and
                all((ROOT/f).is_file() and (ROOT/f).resolve()==ROOT/f for f in BUNDLE))

    def _status(self):
        job=self.job
        return dict(available=self._ready(),actors=[
            dict(alias=a,label=self.bus.base.labels[a],checked=a in self.checked,
                 connected=a in self.connected,memory=a in self.verified) for a in ACTORS],
            run=deepcopy({k:job[k] for k in ('id','numbers','state','phase','label','events','result','error')})
                if job else None)

    def _running(self):
        if self.server.done.is_set() or self.stop.is_set():raise Paused()

    @contextmanager
    def _participant(self,actor,mode):
        self._running()
        client=Client(self.server,actor,mode)
        try:
            with self.lock:
                self._running()
                self.connected[actor]=client
            client.launch()
            self._running()
            yield client
        finally:
            client.close()
            with self.lock:self.connected.pop(actor,None)

    def _both(self):
        for actor in ACTORS:
            with self._participant(actor,'check'):
                with self.lock:self.checked.add(actor)

    def _event(self,actor,phase,label):
        with self.lock:
            item=dict(alias=actor,phase=phase,label=label)
            self.job.update(phase=phase,label=label)
            if item not in self.job['events']:self.job['events'].append(item)
            self._save()

    def _collaborate(self):
        finished={}
        idle=0
        with ExitStack() as stack:
            pair={actor:stack.enter_context(self._participant(actor,'step')) for actor in ACTORS}
            for i in range(44):
                self._running()
                actor=ACTORS[i%2]
                step=pair[actor].send(self.job)
                phase=step['phase']
                if step['done']:
                    finished[actor]=(step['project'],step['tasks'],step['result'])
                    if len(finished)==2:
                        project,tasks,result=finished['ink']
                        require(finished['ink']==finished['yue'] and valid_id(project)
                                and len(tasks)==len(set(tasks))==2 and all(map(valid_id,tasks))
                                and type(result)==str and 0<len(result)<100,409)
                        with self.lock:
                            self.job.update(project=project,tasks=tasks,summary=result)
                            self._event('host','verified','双方已完成独立复验')
                        return
                elif phase!='wait':
                    self._event(actor,phase,step['label'])
                idle=idle+1 if phase=='wait' else 0
                require(idle<6,409,'没有可继续的步骤。')
        raise DeliveryError(409,'本轮已到达步骤上限。')

    def _remember(self):
        # Each statement is a separate, reconstructible operation, including after a lost reply.
        for actor in ACTORS:
            self._running()
            if actor not in self.job['receipts']:
                with self._participant(actor,'remember') as client:
                    result=client.send(self.job)
                    require(result.get('verified') and result['alias']==actor and valid_id(result['id']),409)
                    with self.lock:
                        self.job['receipts'][actor]=result['id']
                        self._event(actor,'record','已核对本人笔记与写入回执')
        require(len(set(self.job['receipts'].values()))==2,409)
        self._resume_both()

    def _resume_both(self):
        for actor in ACTORS:
            self._running()
            with self._participant(actor,'resume') as client:
                # No document IDs or prior responses are supplied to this new read-only process.
                result=client.send(self.job)
                require(result.get('verified') and result['alias']==actor and
                        self.job['receipts'].get(actor)==result['id'],409)
                with self.lock:
                    self.verified.add(actor)
                    if self.job['state']!='done':
                        self._event(actor,'recall','新进程已读回本人笔记')

    def _work(self):
        state,error='done',''
        try:
            self._both()
            if not self.job['project']:self._collaborate()
            self._remember()
            self._running()
        except Exception as e:
            if self.stop.is_set() or self.server.done.is_set() or isinstance(e,Paused):
                state='paused'
            else:
                state='failed'
                status=getattr(e,'status',503)
                error={403:'连接或权限已变化，核对后可继续。',404:'本人的来源或回执不可用。',
                       409:'业务记录或回执未核对通过，请检查已有任务和笔记。',
                       413:'合成体验容量不足。'}.get(status,'服务未确认这一步，恢复后将按原号核对。')
        finally:
            with self.lock:
                if self.stop.is_set():state='paused'
                job=self.job
                job.update(state=state,error=error)
                if state=='done':
                    job.update(result=job['summary'],phase='done',label='已交叉复验，两份个人记忆均已读回')
                elif state=='paused':
                    job.update(label='已保留进度，继续时核对已做的步骤。',error='')
                else:job.update(label='协作暂时中断')
                self.worker=None
                try:self._save()
                except DeliveryError:
                    job.update(state='failed',label='进度未能保存',error='请保留原体验目录。',result='')

    def _pause(self,cut):
        if self.worker or self.checking:
            self.stop.set()
            if self.worker:self.job.update(state='pausing',label='正在结束当前步骤')
        if cut:
            for client in self.connected.values():client.revoke()
            self.checked.clear()

    def _start(self):
        self.stop.clear()
        self.checked.clear()
        self.verified.clear()
        self.job.update(state='running',label='正在确认两名合成成员的连接',error='')
        self._save()
        self.worker=threading.Thread(target=self._work,name='crew-run',daemon=True)
        self.worker.start()

    def handle(self,alias,body):
        require(alias=='ink',403,'请使用本机演练发起人窗口。')
        action=body.get('action')
        require(action in ('start','check','pause','resume','status','disconnect'))
        fields={'op','action'}
        if action=='start':fields.update(('numbers','key'))
        require(set(body)==fields)
        if action not in ('disconnect','pause'):
            self.bus.check(alias,action in ('start','resume'))
        with self.lock:
            if action=='status':return self._status()
            if action in ('pause','disconnect'):
                self._pause(action=='disconnect')
                return self._status()
            require(self._ready(),409,'请先核对三个模块和演练目录。')
            if action=='start':
                rid,nums=body['key'],body['numbers']
                require(valid_id(rid) and type(nums) is list and len(nums)==3 and
                        all(type(n) is int and 1<=n<=999 for n in nums))
                if rid in self.used:
                    require(self.job and self.job['id']==rid and self.used[rid]==nums,409,'原号和记录不一致。')
                    return self._status()
            require(not self.checking and self.worker is None,409,'另一个窗口正在操作。')
            if action=='start':
                require(not self.job or self.job['state']=='done',409,'请先继续上次的协作。')
                self.used[rid]=nums.copy()
                self.job=dict(id=rid,numbers=nums.copy(),phase='init',events=[],result='',
                              project='',tasks=[],receipts={},summary='')
                self._start()
                return self._status()
            if action=='resume':
                require(self.job and self.job['state'] in ('paused','failed'),409,'没有未完成的演练。')
                self._start()
                return self._status()
            self.checking=True
            self.stop.clear()
            self.checked.clear()
            self.verified.clear()
        try:
            self._both()
            if self.job and self.job['state']=='done':self._resume_both()
        except Exception:
            raise DeliveryError(409,'本次连接或原笔记未核对通过。') from None
        finally:
            with self.lock:self.checking=False
        with self.lock:return self._status()

    def close(self):
        with self.lock:
            current=self.worker
            self._pause(True)
        if current:current.join(timeout=55)
