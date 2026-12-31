"""Owner's opt-in two-client lab. No field accepts a path, user utterance or real identity."""
import copy,threading,re
from .device18 import Local
from .errors import require,DeliveryError
from .listener19 import Listener

LAB=(('codex','雾帆 · Codex','ocean'),('dsh','潮灯 · DSH','mint'))

class Demo:
    def __init__(self,ac):
        self.ac=ac
        self.lock=threading.Lock()
        self.ends={host:Local(ac.registry.home,'demo19-'+host) for host,_,_ in LAB}
        self.links={}
        self.error=False

    def records(self):
        items=[]
        for host,name,color in LAB:
            v=self.ends[host].load(self.ac.registry.site)
            d=self.ac.rows.get(v['id']) if v else None
            r=self.ac.describe(d) if d else {}
            items.append(dict(host=host,name=name,id=r.get('id',''),account=r.get('account',''),
                code=r.get('code','') if r.get('state')=='pending' else '',
                status=r.get('state','empty'),run=self.links[host].state if host in self.links else 'stopped'))
        return items

    def launch(self,first=False):
        with self.ac.lock:
            rows=self.records()
            ids=[r['id'] for r in rows]
            if first:
                require(all(r['status']=='active' for r in rows),409,'请先完成两端的入驻审核。')
                changed=copy.deepcopy(self.ac.registry.data)
                changed['demo19']=ids
                self.ac.registry.save(changed)
            elif self.ac.registry.data.get('demo19')!=ids:return
            for r in rows:
                host=r['host']
                if r['status'] not in ('active','frozen'):continue
                if first and self.ac.wake.get(r['account'])['since'] is None:
                    self.ac.wake.owner('star','wake_mode',dict(account=r['account'],mode='online'))
                if host in self.links and self.links[host].worker.is_alive():continue
                link=Listener(self.ac.registry.home,'demo19-'+host,r['account'],host)
                self.links[host]=link.start()
        self.error=False

    def restore(self):
        if self.ac.registry.data.get('demo19'):
            try:self.launch()
            except Exception:self.error=True

    def page(self,alias,action,args):
        require(alias=='star' and type(args)==dict and (not args or action=='demo_send'),403)
        with self.lock:
            require(not self.ac.s.done.is_set(),503)
            if action=='demo_prepare':
                for host,name,color in LAB:
                    end=self.ends[host]
                    state=end.invoke('account_status',{})['state']
                    if state in ('empty','rejected','cancelled','expired'):
                        end.invoke('account_apply',dict(name=name,mode='join',account='',device=host.upper()+' 合成演练端',
                            bio='仅供本版收件演练',scopes=['exchange','collaboration'],color=color))
            elif action=='demo_start':
                self.launch(True)
            elif action=='demo_stop':
                with self.ac.lock:
                    changed=copy.deepcopy(self.ac.registry.data)
                    changed.pop('demo19',None)
                    self.ac.registry.save(changed)
                self._stop()
                self.error=False
            elif action=='demo_send':
                require(set(args)=={'to','key'} and args['to'] in self.ends and type(args['key'])==str
                    and re.fullmatch('[a-f0-9]{32}',args['key']))
                with self.ac.lock:
                    rows=self.records()
                    require(all(r['status']=='active' for r in rows) and
                        [r['id'] for r in rows]==self.ac.registry.data.get('demo19'),409,'请先启动演练端。')
                    sender,receiver=rows if args['to']=='dsh' else rows[::-1]
                tx=self.ends[sender['host']]
                tx.invoke('talk_send',dict(room=receiver['account'],text='【合成演练】夜航巡灯，请确认收到。',key=args['key']))
            else:require(action=='demo_status')
            with self.ac.lock:
                status=self.ac.wake.owner(alias,'wake_list',{})
                status.update(masterEnabled=status.get('enabled',True),
                              actors=self.records(),enabled=bool(self.ac.registry.data.get('demo19')),
                              error=self.error)
                return status
    def _stop(self):
        for link in self.links.values():link.stop()
        for link in self.links.values():link.close()
        self.links.clear()
        for c in self.ends.values():
            if c.online:c.close()
    def close(self):
        with self.lock:self._stop()
