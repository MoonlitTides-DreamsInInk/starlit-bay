"""Aggregate live data under the current identity. No secondary inbox database."""
from collections import Counter
import threading,time
from .catalog import ROOM
from .errors import require,DeliveryError
from .members import TALK,WORK,ACTORS

NEXT={'assigned':'accept','active':'submit','returned':'revise','review':'review',
      'declined':'reassign','reassign_requested':'reassign','paused':'paused','help_requested':'help'}
PRIORITY=('help','revise','reassign','review','reply','accept','submit','unread','paused','waiting')


def tasks(board,alias):
    todo=set(board['todo'])
    projects={row['id']:row for row in board['projects']}
    for t in board['tasks']:
        if t['status']=='done':continue
        if t['id'] in todo:kind=NEXT[t['status']]
        elif alias in (t['assignee'],t['creator'],t['reviewer']):kind='waiting'
        else:continue
        last=t['history'][-1]
        yield dict(id=t['id'],module=WORK,kind=kind,at=t['updated'],rev=t['rev'],
                   title=t['title'],text=(last['text'] or t['text'])[:100],
                   status=t['status'],project=projects[t['project']]['title'])


class Inbox:
    def __init__(self,server):
        self.server=server
        self.bus=server.bus
        self.signals={}
        self.lock=threading.Lock()

    def set_presence(self,lease,args):
        require(set(args)=={'state'} and args['state'] in ('idle','busy','waiting'))
        # Scope is a currently online synthetic client. A closed session never stays busy.
        lease.call('member_me',{})
        with self.lock:self.signals[lease.alias]=(lease.revoked,args['state'])
        return dict(state=args['state'])

    def renew_presence(self,old,new):
        # Same live client, only the short grant changed. A reconnect gets no handoff.
        with self.lock:
            state=self.signals.get(old.alias)
            if old.alias==new.alias and state and state[0] is old.revoked:
                self.signals[old.alias]=(new.revoked,state[1])

    def presence(self):
        live=self.server.links.presence() if self.server.links else {}
        accounts=getattr(self.server,'bay18',None)
        if accounts:live.update(accounts.presence())
        with self.lock:
            result={}
            for alias in self.bus.base.labels:
                if alias=='star':continue
                if live.get(alias)!='online':
                    result[alias]='offline'
                    continue
                old=self.signals.get(alias)
                result[alias]=old[1] if old and not old[0].is_set() else 'online'
            return result

    def _collect(self,alias,lease=None):
        if lease:lease.guard()
        else:self.bus.transit._access(alias)
        items=[]
        modules={}
        unread=0
        stamps={}
        for mid,action in ((TALK,'inbox'),(WORK,'board')):
            if lease and mid not in lease.parts:continue
            slot=self.bus.suite.slots[mid]
            try:
                binding=lease.parts[mid].binding if lease else slot.bound(alias)
                data=slot.execute(alias,action,{},binding)
                if mid==TALK:
                    labels=self.bus.base.labels
                    group='全员交流' if getattr(self.bus.base,'formal',False) else '海湾小组'
                    chunk=[dict(row,module=TALK,title=group if row['room']=='all'
                               else row.get('group_name') or labels[row['room']],rev=1) for row in data['items']]
                    unread=data['unread']
                else:chunk=list(tasks(data,alias))
                items.extend(chunk)
                stamps[mid]=binding
                modules[mid]='ready'
            except (DeliveryError,KeyError,ValueError,TypeError,IndexError):
                modules[mid]='unavailable'
        for mid,binding in (() if lease else stamps.items()):
            try:require(self.bus.suite.slots[mid].bound(alias)==binding,403)
            except DeliveryError:
                modules[mid]='unavailable'
                items=[x for x in items if x['module']!=mid]
                if mid==TALK:unread=0
        if lease:lease.call('member_me',{})
        else:self.bus.transit._access(alias)
        items.sort(key=lambda x:(PRIORITY.index(x['kind']),-x['at'],x['id']))
        counts=Counter(x['kind'] for x in items)
        counts['unread']=unread
        extra={}
        if lease:
            from .auto14 import welcome
            extra['manual']=welcome(lease.tools,lease)
        return dict(alias=alias,items=items,counts=dict(counts),modules=modules,**extra,
                    presence=self.presence(),as_of=int(time.time()))

    def page(self,alias,body):
        require(set(body)=={'op'})
        return self._collect(alias)

    def collect(self,lease):
        return self._collect(lease.alias,lease)

    def resume(self,lease):
        # Use the actual latest task status on every read. Never auto-accept, read-mark or deliver.
        data=self.collect(lease)
        result={k:data[k] for k in ('alias','counts','modules','presence','as_of')}
        items=data['items']
        result.update(next=[x for x in items if x['kind'] not in ('waiting','paused')][:8],
                      waiting=[x for x in items if x['kind']=='waiting'][:4],
                      paused=[x for x in items if x['kind']=='paused'][:4],total=len(items))
        if ROOM in lease.parts:
            if 'memory_resume' in lease.tools:
                try:
                    result['personal']=lease.call('memory_resume',{})
                except DeliveryError:
                    result['personal']={'unavailable':True}
            try:
                from .work_memory import recent
                result['memory']=recent(lease)
            except Exception:
                result['memory']={'unavailable':True}
        lease.call('member_me',{})
        return result
