"""M10. Optional workstation inbox for synthetic local members, never a business writer."""
from copy import deepcopy
import hashlib,os,re,secrets,threading,time
from . import notice_engine as engine
from .catalog import ROOM, SIDES
from .errors import require, DeliveryError
from .foundation import n, dpapi
from .recovery13 import before_commit

GROUPS={'exchange':('direct','group'),
        'collaboration':('assigned','discussion','submitted','returned','approved'),
        ROOM:('memo',),'transit':('mail',)}
TYPES=[x for group in GROUPS.values() for x in group]
TTL=30*86400
PREVIEW_PAGES=8

def digest(value):
    return hashlib.sha256(n.blob(value)).hexdigest()

def default():
    return dict(enabled=False,categories=TYPES.copy(),popup=False,quiet=False,start='22:00',end='08:00')

def settings(body):
    require(type(body)==dict and set(body)==set(default()))
    require(all(type(body[k])==bool for k in ('enabled','popup','quiet')))
    require(all(type(body[k])==str and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5][0-9]',body[k],re.ASCII)
                for k in ('start','end')))
    items=body['categories']
    require(type(items)==list and len(items)<=len(TYPES) and all(type(k)==str and k in TYPES for k in items)
            and len(set(items))==len(items) and (items or not body['enabled']))
    return dict(body,categories=[k for k in TYPES if k in items])

def silent(prefs,now):
    if not prefs['popup']:return True
    if not prefs['quiet']:return False
    a,b=prefs['start'],prefs['end']
    hour=time.strftime('%H:%M',time.localtime(now))
    return (a<=hour<b) if a<b else (hour>=a or hour<b)

def scopes(row):
    return [s for part in row['parts'].values() for s in part.get('domains',{}).values()]

def selected(prefs,mid):
    if not prefs['enabled']:return []
    return [k for k in GROUPS[mid] if k in prefs['categories']]

def fresh(rev=0):
    return dict(revision=rev,prefs=default(),parts={},last=0,who='',diag={})

def visible(part):
    """Only badges the user can see are eligible for dismissal."""
    if part.get('state')=='current':
        for key,s in part['domains'].items():
            if not s['paused'] and s['pending']:yield key,s

def snapshots(row):
    """Bind each clear to the displayed changes. Poll times and stats are intentionally excluded."""
    result={}
    for mid,part in row['parts'].items():
        marks=sorted((key,s.get('change',s['cursor']),sorted(s['pending'].items()))
                     for key,s in visible(part))
        if marks:
            result[mid]=digest([row['who'],row['revision'],mid,part['binding'],marks])
    if result:result['all']=digest(['all',sorted(result.items())])
    return result

class Notices:
    """The per-device ledger only contains opaque positions, permissions and refresh signals."""
    def __init__(self,bus):
        self.bus=bus
        self.folder=bus.base._folder
        self.identity=n.node(self.folder,True)
        self.tag=n.blob(['desktop-notice-v1',str(self.folder),bus.base.members['star'].site])
        self.clock=time.time
        self.lock=threading.RLock()
        self.budget={}
        self.files={a:self.folder/('notice-'+a+'.wrapped') for a in bus.base.labels}
        self.rows={}
        self.seals={}
        self.blocked=set()
        # At most one compact continuation per member and granted side module.
        self._previews={}

    def _load(self,a):
        require(a not in self.blocked,503,'此成员的通知进度无法核对，其他应用可继续使用。')
        try:
            if n.node(self.folder,True)!=self.identity:raise ValueError()
            require(a in self.bus.base.labels,403)
            self.files.setdefault(a,self.folder/('notice-'+a+'.wrapped'))
            file=self.files.setdefault(a,self.folder/('notice-'+a+'.wrapped'))
            if a in self.rows:
                if self.seals[a] is None:
                    if os.path.lexists(file):raise ValueError()
                elif hashlib.sha256(n.read(file)).digest()!=self.seals[a]:raise ValueError()
            elif not os.path.lexists(file):
                self.rows[a]=fresh()
                self.seals[a]=None
            else:
                data=n.read(file)
                row=n.decode(dpapi(data,self.tag+a.encode('ascii'),True))
                if set(row)!=set(fresh()) or settings(row['prefs'])!=row['prefs']:raise ValueError()
                for s in scopes(row):s['intents']={}
                self.rows[a]=row
                self.seals[a]=hashlib.sha256(data).digest()
            return deepcopy(self.rows[a])
        except Exception:
            self.blocked.add(a)
            raise DeliveryError(503,'通知记录无法核对，保留原文件。其他模块仍可使用。') from None

    def _save(self,a,row):
        if row==self.rows[a]:return
        path=self.files[a]
        temp=self.folder/('.notice-'+secrets.token_hex(12))
        try:
            self._load(a)
            clear=n.blob(row)
            if len(clear)>16*1024*1024:raise ValueError()
            data=dpapi(clear,self.tag+a.encode('ascii'))
            n.put(temp,data)
            before_commit(self.folder)
            if self.seals[a] is None:os.rename(temp,path)
            else:os.replace(temp,path)
            if n.read(path)!=data:raise ValueError()
            self.seals[a]=hashlib.sha256(data).digest()
            previous=self.rows[a]
            # Rebase on a new desktop position or dismissal, not a clear in another module.
            for mid in SIDES:
                if (a,mid) in self._previews and (previous['revision']!=row['revision']
                        or previous['who']!=row['who'] or previous['parts'].get(mid)!=row['parts'].get(mid)):
                    self._previews.pop((a,mid))
            self.rows[a]=row
        except Exception:
            self.blocked.add(a)
            raise DeliveryError(503,'通知进度保存未确认，未发出提醒。') from None
        finally:
            if os.path.lexists(temp):
                n.node(temp)
                temp.unlink()

    def _identity(self,a):
        try:
            c=self.bus.base.member(a)
            state=c.call('/state')
            my=next((s for s in c.call('/files/spaces')['spaces'] if s['room']=='mine'),None)
            require(my,403,'当前成员不可用。')
            return digest([c.site,state['member'],state['device'],my['stamp'],'notices'])
        except n.Refusal:
            raise DeliveryError(403,'请重新核对当前成员。') from None

    def _binding(self,a,mid):
        if mid in SIDES:
            slot=self.bus.suite.slots[mid]
            with slot.lock:
                if slot.status in ('disabled','uninstalled'):raise DeliveryError(403,'请先启用该应用。')
                info=slot.bound(a)
                # The volatile worker generation can change across clean restarts.
                return digest([mid,*info[:5],info[-1]])
        if mid==ROOM:
            if self.bus.supervisor.status in ('disabled','uninstalled','unavailable'):
                raise DeliveryError(403,'请先启用档案室。')
            require(self.bus.supervisor.online,503,'档案室暂时不可用。')
            return digest([mid,self.bus.check(a)[0]])
        require(self.bus.transit.store is not None,503,'暂存区暂不可用。')
        return digest([mid,self.bus.transit._access(a)])

    def _side(self,a,mid,action,args):
        slot=self.bus.suite.slots[mid]
        with slot.lock:
            grant=slot.bound(a)
            # Read-only operation in the same first-party worker, no new business write path.
            result=slot._run(slot._load(),action,a,args,False)
            require(grant==slot.bound(a),403,'授权已变化。')
        require(type(result) is dict and set(result)=={'value'},409)
        return result['value']

    def _inventory(self,a,mid,before=None):
        # Return fingerprints and a transient, newest-first lookup. Persist no document or mail IDs.
        if mid==ROOM:
            with self.bus.serial:
                room=self.bus._continuity()
                items=room._list(a,False)
                own={digest([k,v['version'],v.get('rev')]):dict(id=k) for k,v in items['marks'].items()}
                times={digest([v['id'],v['rev']]):v['at'] for v in items['shared']}
                shared={k:dict(shared=True) for k in times}
                # Each source list is newest first. Compare their clocks only for a mixed delta.
                if before is not None:
                    personal=next((v['id'] for k,v in own.items() if k not in before),None)
                    brief=next((at for k,at in times.items() if k not in before),None)
                    if personal and brief is not None and brief>room._inventory(a)[personal]['at']:
                        return sorted(own)+sorted(shared),shared|own
            return sorted(own)+sorted(shared),own|shared
        store=self.bus.transit.store
        require(store and not store.damaged,503,'暂存区有待核对项目。')
        mail={digest(v['id']):dict(id=v['id']) for v in store.list(a)
              if v['kind']=='message' and v.get('recipient')==a and v['state']=='pending'}
        return sorted(mail),mail

    def _pages(self,a,mid,categories,part):
        baseline=not part.get('established')
        old=part['domains']
        if mid in SIDES:
            args=dict(mode='baseline' if baseline else 'resume',categories=categories,
                      cursors={} if baseline else {k:s['cursor'] for k,s in old.items()})
            result=self._side(a,mid,'_notice',args)
            require(set(result)=={'pages'},409)
            return result['pages']
        # Mutable inventories use a single change hint. No archive or mail contents leave their owner.
        before=part.get('inventory',[])
        keys,lookup=self._inventory(a,mid,None if baseline else set(before))
        name=digest([a,mid,part['binding']])[:32]
        cursor=digest([name,keys])
        events=[]
        if not baseline and keys!=before:
            # A withdrawal or an acknowledgement must not create a new reminder.
            added=set(keys).difference(before)
            if added or part.get('locator') not in lookup:
                part['locator']=next((k for k in lookup if k in added),None)
                signal='changed' if added else 'unavailable'
                events.append(dict(category=categories[0],signal=signal,
                                   event_id=digest([name,before,cursor,signal])[:32]))
        part['inventory']=keys
        return {name:dict(events=events,more=False,reset=False,cursor=cursor)}

    def _target(self,a,row,mid):
        """Resolve the pending change on demand. Clients never supply a record or event ID."""
        part=row['parts'].get(mid,{})
        pending=[s for _,s in visible(part)]
        if not pending:return None
        require(self._binding(a,mid)==part['binding'],403,'授权已变化。')
        if mid in SIDES:
            ids=[s.get('latest') for s in pending]
            if not all(ids):return None
            item=self._side(a,mid,'_notice_target',dict(categories=selected(row['prefs'],mid),event_ids=ids))
        else:
            _,lookup=self._inventory(a,mid)
            item=lookup.get(part.get('locator'))
        require(self._binding(a,mid)==part['binding'],403,'授权已变化。')
        if item is None:return None
        if mid==ROOM and item=={'shared':True}:return dict(shared=True)
        pattern='[0-9a-f]{64}' if mid=='transit' else '[0-9a-f]{32}'
        require(type(item) is dict and set(item)=={'id'} and type(item['id']) is str
                and re.fullmatch(pattern,item['id']),409,'请回来源重新核对。')
        return dict(id=item['id'])

    def _record_error(self,row,mid,now,error):
        part=row['parts'].setdefault(mid,{})
        status=getattr(error,'status',None)
        if status in (401,403,404):
            row['parts'][mid]=dict(state='denied')
            return
        kind='timeout' if isinstance(error,TimeoutError) else 'offline' if status==503 else 'invalid'
        engine.record_failure(row['diag'],now,kind)
        failures=part.get('failures',0)+1
        part.update(state='offline',failures=failures,next=now+engine.backoff(failures))
        for s in part.get('domains',{}).values():s['intents']={}

    def _advance(self,a,row,mid,now,pull):
        cats=selected(row['prefs'],mid)
        if not cats:
            row['parts'].pop(mid,None)
            return
        old=row['parts'].get(mid,{})
        try:
            binding=self._binding(a,mid)
            changed=old.get('binding')!=binding
            part=dict(binding=binding,domains={},state='resync',updated=0) if changed else deepcopy(old)
            if not pull or (not changed and part.get('next',0)>now):
                row['parts'][mid]=part
                return
            # Each active chat or project gets one page before any one receives another.
            pages=self._pages(a,mid,cats,part)
            if type(pages)!=dict or len(pages)>1024:raise ValueError()
            domains={}
            reset=changed and bool(old)
            for key,page in pages.items():
                if not re.fullmatch('[0-9a-f]{32}',key):raise ValueError()
                if not part.get('established') and (page['events'] or page['more']):raise ValueError()
                s=part['domains'].get(key,{})
                if not s.get('paused'):
                    if engine.ingest(s,page,cats,now):
                        # Even another event of the same category in this second invalidates a clear.
                        s['change']=secrets.token_hex(16)
                    reset=reset or s['reset']
                domains[key]=s
            require(self._binding(a,mid)==binding,403,'本次连接已变化。')
            paused=any(s['paused'] for s in domains.values())
            part.update(domains=domains,established=True,updated=now,next=0,failures=0,
                        state='paused' if paused else 'resync' if reset else 'current')
            row['parts'][mid]=part
        except Exception as error:
            self._record_error(row,mid,now,error)

    def _result(self,row,pop,now):
        sources=[]
        for mid in GROUPS:
            part=row['parts'].get(mid,{})
            state=part.get('state','off')
            pending=set()
            for _,s in visible(part):pending.update(s['pending'])
            sources.append(dict(module=mid,state=state,pending=sorted(pending),
                                updated=int(part.get('updated',0))))
        counts=engine.stats([row['diag'],*scopes(row)],now)
        return dict(prefs=deepcopy(row['prefs']),revision=row['revision'],sources=sources,
                    stats={k:counts[k] for k in ('merged','failures')},pop=pop)

    def _preview_part(self,a,row,mid,now):
        """Scan a bounded number of pages, retaining only an in-memory tail for long queues."""
        resumed=self._previews.pop((a,mid),None)
        if resumed and mid in row['parts']:row['parts'][mid]=resumed
        for _ in range(PREVIEW_PAGES):
            self._advance(a,row,mid,now,True)
            part=row['parts'].get(mid,{})
            if part.get('state')!='current':return False
            more=any(s['more'] for s in part['domains'].values())
            if not more:break
        if more or resumed:
            # Keep accumulated categories even after reaching the tail. No business contents,
            # event history, popup requests, or desktop diagnostics belong to this continuation.
            domains={k:dict(cursor=s['cursor'],pending=s['pending'].copy(),paused=False,stalls=s['stalls'])
                     for k,s in part['domains'].items()}
            self._previews[a,mid]=dict(binding=part['binding'],established=True,state='current',domains=domains)
        return more

    def preview(self,a,modules):
        """Independent read. Never advance, dismiss or consume the desktop member's popup."""
        modules=tuple(modules)
        require(a in self.files and all(mid in SIDES for mid in modules) and len(set(modules))==len(modules),403)
        with self.lock:
            now=self.clock()
            who=self._identity(a)
            row=self._load(a)
            if row['who']!=who or now-row['last']>=TTL:row=fresh()
            more={mid:self._preview_part(a,row,mid,now) for mid in modules}
            states=[dict(v,more=more[v['module']]) for v in self._result(row,False,now)['sources']
                    if v['module'] in more]
            counts={mid:self.bus.suite.slots[mid].execute(a,'summary',{})['count'] for mid in modules}
            require(who==self._identity(a),403)
            return dict(subscribed=row['prefs']['enabled'],sources=states,unread=counts.get('exchange'),
                        todo=counts.get('collaboration'))

    def handle(self,a,body):
        action=body.get('action')
        extra={'status':set(),'refresh':{'foreground'},'save':{'prefs','revision'},
               'open':{'module'},'clear':{'module','revision','snapshot'},'reset':{'revision'}}
        require(type(action) is str and action in extra and set(body)=={'op','action'}|extra[action])
        require(a in self.files,403)
        if action=='refresh':require(type(body['foreground']) is bool)
        if action=='clear':require(type(body['snapshot']) is str and re.fullmatch('[0-9a-f]{64}',body['snapshot']))
        if action in ('open','clear'):
            target=body['module']
            require(type(target)==str and (target in GROUPS or action=='clear' and target=='all'))
        with self.lock:
            now=self.clock()
            row=self._load(a)
            try:who=self._identity(a)
            except DeliveryError:
                if row['who']:self._save(a,fresh(row['revision']+1))
                raise
            if row['who'] and (who!=row['who'] or now-row['last']>=TTL):
                row=fresh(row['revision']+1)
                self._save(a,row)
            if 'revision' in body:
                require(type(body['revision'])==int and row['revision']==body['revision'],409,
                        '另一窗口已更改订阅，请刷新后再操作。')
            if action=='reset':
                row=fresh(row['revision']+1)
            if action=='save':
                prefs=settings(body['prefs'])
                for mid in GROUPS:
                    if selected(row['prefs'],mid)!=selected(prefs,mid):
                        row['parts'].pop(mid,None)
                row.update(prefs=prefs,revision=row['revision']+1,who=who,last=now)
            if action=='open':self._binding(a,target)
            pop=False
            destination=None
            if row['prefs']['enabled']:
                # No subscriptions are consumed by a service timer. Only an explicit client can pull.
                pull=action in ('refresh','save')
                for mid in GROUPS:self._advance(a,row,mid,now,pull)
                if pull:
                    row['last']=now
                    for mid,part in list(row['parts'].items()):
                        if part.get('state') not in ('current','resync','paused'):continue
                        try:require(self._binding(a,mid)==part['binding'],403)
                        except Exception as error:self._record_error(row,mid,now,error)
                    budget=deepcopy(self.budget)
                    pop=engine.pulse(scopes(row),budget,now,silent(row['prefs'],now),
                                     action=='refresh' and body['foreground'])
                if action=='open':destination=self._target(a,row,target)
                if self._identity(a)!=who:
                    self._save(a,fresh(row['revision']+1))
                    raise DeliveryError(403,'成员授权已变化。')
            if action=='clear':
                require(snapshots(row).get(target)==body['snapshot'],409,'提醒已变化，未清除。请刷新后重新核对。')
                for mid,part in row['parts'].items():
                    if target in ('all',mid):
                        for _,s in visible(part):
                            engine.dismiss(s)
                            part.pop('locator',None)
            self._save(a,row)
            if row['prefs']['enabled'] and pull:self.budget=budget
            result=dict(self._result(row,pop,now),snapshots=snapshots(row))
            if action=='open':result['target']=destination
            return result
