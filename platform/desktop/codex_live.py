"""In-process desktop import and optional session-scoped follow. No file-system crawler."""
from collections import Counter,defaultdict
from datetime import datetime
import ctypes
import hmac
import os
from pathlib import Path
import secrets
import time

from .codex_index import inventory,regular
from .codex_source import require,Blocked,digest,packed,MAX_PART
from .codex_labels import selected_names,FORMAT
from .codex_import import OneShot
from .dialog_tree import checked_range,local_day

def stamp(row):
    st = row[0].stat()
    require(st.st_nlink == 1, 'unsafe_file')
    return row, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def workspace(value):
    require(type(value) is str and 2<len(value)<=1024 and os.name=='nt','invalid_root')
    p=Path(value)
    require(p.is_absolute() and len(p.drive)==2 and p.drive[1]==':' and p!=Path(p.anchor)
            and '..' not in p.parts and not any(':' in s or s.endswith((' ','.')) for s in p.parts[1:]),
            'invalid_root')
    require(ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(p.anchor))==3,'invalid_root')
    for node in (*reversed(p.parents),p):
        require(regular(node,True),'invalid_root')
    require(p.resolve(strict=True)==p,'invalid_root')
    return p

def ref(sid):
    return digest(['codex/1',sid])

def additions(request,raw):
    """An existing committed line is only compared, never written in place."""
    source,parent=raw[0]['source'],raw[0]['parent']
    old=request('outline',dict(source=source,parent=parent))
    prior=old['parts']
    if not prior:return raw,0
    lines=[line for b in raw for line in b['lines']]
    pos=0
    for i,(length,seal,total) in enumerate(prior,1):
        require(total==max(i,prior[0][2]),'prefix_changed')
        part=[dict(text=r['text'],when=r['when'],who=old['who'][r['role']]) for r in lines[pos:pos+length]]
        require(digest(part)==seal,'prefix_changed')
        pos+=length
    if len(prior)<prior[0][2]:
        require(len(raw)==prior[0][2] and all(request('check',b)['state']=='existing'
                for b in raw[:len(prior)]),'prefix_changed')
        return raw[len(prior):],len(prior)
    if len(lines)==pos:return [],len(prior)
    result=[]
    block=[]
    size=0
    def append():
        number=len(prior)+len(result)+1
        require(number<=99999,'review_large_thread')
        result.append(dict(source=source,parent=parent,number=number,total=number,lines=block,
                           batch=digest(['codex/append/1',source,number,block])))
    for line in lines[pos:]:
        n=len(packed(line))+64
        if len(block)==400 or size+n>MAX_PART:
            append()
            block=[]
            size=0
        block.append(line)
        size+=n
    if block:append()
    return result,len(prior)

class LiveSelection:
    def __init__(self,home,store,project,active,notify,cancel,*,adapter=None,guard=None):
        self.adapter=adapter
        self.guard=guard
        self.ref=adapter.ref if adapter else ref
        self.home,self.store,self.project=home,store,workspace(project)
        self.active=active
        self.notify,self.cancel=notify,cancel
        self.groups={}
        self.selection={}
        self.seals={}
        self.following=False
        self.names_only=False
        self.ticket=None
        self.last_names={}
        self.snapshot={}
        self.pool=None

    def check(self):
        if self.guard:self.guard()
        require(not self.cancel.is_set(),'cancelled')

    def report(self,stage,done,total):
        self.check()
        self.notify(dict(stage=stage,done=done,total=total))

    def index(self):
        self.check()
        workspace(str(self.project))
        if self.adapter:return self.adapter.index(self.project,self.check)
        _,rows=inventory(self.home,str(self.project),self.active,store=self.store)
        return {i:r for i,r in rows.items() if not r[1] and (not r[3] or not rows[r[3]][1])}

    def names(self,parents):
        if self.adapter:return self.adapter.names(parents)
        result={}
        pairs=list(parents.items())
        for first in range(0,len(pairs),500):
            self.check()
            subset=dict(pairs[first:first+500])
            for parent in list(subset.values()):
                if parent:subset[parent]=''
            result.update(selected_names(self.home,str(self.project),subset,self.active,optional=True)['names'])
        return result

    def catalog(self):
        rows=self.index()
        related=defaultdict(list)
        for sid,row in rows.items():
            if row[3]:related[row[3]].append(sid)
        self.groups={}
        self.snapshot={}
        labels=self.names({i:r[3] for i,r in rows.items()})
        recent=0
        result=[]
        for sid,row in rows.items():
            self.check()
            if row[3]:continue
            ids=(sid,*sorted(related[sid]))
            snaps={i:stamp(rows[i]) for i in ids}
            newest=max(s[-1] for s in snaps.values())/1e9
            if time.time()-newest<900:
                recent+=1
                continue
            key=secrets.token_hex(12)
            self.groups[key]=ids
            self.snapshot.update(snaps)
            result.append(dict(ref=key,title=labels.get(self.ref(sid),''),sides=len(ids)-1,
                     branches=[labels.get(self.ref(i),'')[:80] for i in ids[1:9]],
                     date=datetime.fromtimestamp(newest).strftime('%Y-%m-%d %H:%M')))
        require(len(result)<=3000,'review_large_workspace')
        result.sort(key=lambda r:r['date'],reverse=True)
        return dict(rows=result,recent=recent)

    def stable(self,parents,snapshot):
        rows=self.index()
        require(all(i in rows and rows[i][3]==p and snapshot[i]==stamp(rows[i])
                for i,p in parents.items()),'changed_file')
        return rows

    def extract(self,request,rows,parents,stage,*,allow_held=False,by_day=None):
        job=self.adapter or OneShot(request,self.home,str(self.project),self.active,parents,store=self.store)
        family={}
        valid={}
        rejected=Counter()
        counts=Counter()
        self.report(stage,0,len(parents))
        for j,i in enumerate(sorted(parents,key=lambda sid:(parents[sid] or sid,bool(parents[sid]),sid)),1):
            self.check()
            row=rows[i]
            try:
                if row[3] and row[3] not in valid:raise Blocked('parent')
                parts,messages=job._extract(i,row,family,self.check)
                extra,existing=additions(request,parts)
                for b in extra:
                    self.check()
                    require(request('check',b)['state']=='new','changed_file')
                valid[i]=(digest(parts),digest(extra),len(extra))
                stats=dict(messages=messages,existing=existing,new=len(extra),
                           added=sum(len(b['lines']) for b in extra),sides=int(bool(row[3])))
                counts.update(stats)
                if by_day is not None:
                    by_day[i]=({local_day(line['when']) for part in parts for line in part['lines']}-{''},stats)
            except Blocked as e:
                if not allow_held or str(e) in ('changed_file','cancelled','untrusted_path','locked','grant','module','changed_scope'):raise
                rejected[str(e) if str(e) in ('parent','prefix_changed','sensitive_manual_review') else 'unsupported']+=1
            self.report(stage,j,len(parents))
        return valid,counts,rejected

    def preview(self,request,groups,sides,names_only):
        self.ticket=None
        self.pool=None
        by_day={}
        require(type(sides) is bool and type(names_only) is bool and type(groups) is list and groups
                and all(isinstance(k,str) and k in self.groups for k in groups)
                and len(set(groups))==len(groups),'bad_selection')
        ids=[i for k in groups for i in (self.groups[k] if sides else self.groups[k][:1])]
        require(0<len(ids)<=1024,'bad_selection')
        parents={i:self.snapshot[i][0][3] for i in ids}
        rows=self.stable(parents,self.snapshot)
        if names_only:
            valid={}
            counts=Counter()
            held=Counter()
            present=request('anchors',dict(refs=[self.ref(i) for i in ids]))['present']
            for i in ids:
                if self.ref(i) in present and (not parents[i] or self.ref(parents[i]) in present):
                    valid[i]=None
                    counts['sides']+=int(bool(parents[i]))
                else:held['missing']+=1
        else:
            valid,counts,held=self.extract(request,rows,parents,'preview',allow_held=True,by_day=by_day)
        self.stable(parents,self.snapshot)
        self.selection={i:parents[i] for i in valid}
        self.names_only=names_only
        self.seals=valid
        self.last_names=self.names(self.selection)
        if not names_only and valid:
            # No bodies or per-line text retained for calendar filtering.
            self.pool=(self.selection,valid,self.last_names,by_day,held)
        return self.summary(counts,held)

    def summary(self,counts,held):
        valid=self.selection
        token=secrets.token_hex(16) if valid else ''
        self.ticket=(token,time.monotonic())
        return dict(sessions=len(valid),sides=counts['sides'],messages=counts['messages'],new=counts['new'],
            added=counts['added'],existing=counts['existing'],held=sum(held.values()),reasons=dict(held),
            names=len(self.last_names),ticket=token,
            days=sorted({day for dates,_ in self.pool[3].values() for day in dates}) if self.pool else [])

    def refine(self,token,span):
        # Changing the selection always invalidates the previous confirmation.
        pending,self.ticket=self.ticket,None
        require(self.pool and pending and pending[0] and type(token) is str
                and hmac.compare_digest(token,pending[0]) and time.monotonic()-pending[1]<=600,'expired')
        selection,seals,names,by_day,held=self.pool
        if span!=[]:
            start,end=checked_range(span)
            direct={i for i,(days,_) in by_day.items() if any(start<=d<=end for d in days)}
            require(direct,'bad_selection')
            chosen=direct|{selection[i] for i in direct if selection[i]}
        else:
            chosen=set(selection)
        self.selection={i:selection[i] for i in chosen}
        self.seals={i:seals[i] for i in chosen}
        self.last_names={self.ref(i):names[self.ref(i)] for i in chosen if self.ref(i) in names}
        counts=Counter()
        for i in chosen:counts.update(by_day[i][1])
        result=self.summary(counts,held)
        self.ticket=(self.ticket[0],pending[1])
        result['parents']=len(chosen-direct) if span else 0
        return result

    def publish(self,request,parents,rows,seals):
        worker=self.adapter or OneShot(request,self.home,str(self.project),self.active,parents,store=self.store)
        family={}
        written=0
        total=sum(v[2] for v in seals.values())
        self.report('write',0,total)
        for i in sorted(parents,key=lambda k:(parents[k] or k,bool(parents[k]),k)):
            self.check()
            blocks,_=worker._extract(i,rows[i],family,self.check)
            extra,_=additions(request,blocks)
            require(seals[i]==(digest(blocks),digest(extra),len(extra)),'changed_file')
            for part in extra:
                self.check()
                receipt=request('commit',part)
                require(receipt.get('state')=='created' and receipt.get('id'),'receipt_uncertain')
                written+=1
                self.report('write',written,total)
        require(written==total,'receipt_uncertain')
        return written

    def rename(self,request,labels):
        self.check()
        if not labels:return 0
        r=request('names_sync',dict(format=FORMAT,names=labels))
        require(r.get('matched')==len(labels) and r['state'] in ('existing','created'),'receipt_uncertain')
        return r.get('added',0)

    def commit(self,request,token,follow):
        pending,self.ticket=self.ticket,None
        require(pending and pending[0] and type(token) is str and hmac.compare_digest(pending[0],token)
                and type(follow) is bool and time.monotonic()-pending[1]<=600,'expired')
        rows=self.stable(self.selection,self.snapshot)
        require(self.names(self.selection)==self.last_names,'changed_file')
        written=0
        if not self.names_only:
            check,_,_=self.extract(request,rows,self.selection,'verify')
            require(check==self.seals,'changed_file')
            self.stable(self.selection,self.snapshot)
            written=self.publish(request,self.selection,rows,check)
        renamed=self.rename(request,self.last_names)
        self.following=follow
        self.pool=None
        self.groups.clear()
        self.snapshot={i:self.snapshot[i] for i in self.selection}
        return dict(written=written,renamed=renamed,watching=len(self.selection) if follow else 0)

    def tick(self,request):
        require(self.following and self.selection,'inactive')
        rows=self.index()
        require(all(i in rows and rows[i][3]==p for i,p in self.selection.items()),'changed_scope')
        require(all(row[0]==rows[i] and row[1:3]==stamp(rows[i])[1:3]
                    for i,row in self.snapshot.items()),'changed_scope')
        named=self.names(self.selection)
        changed={k:v for k,v in named.items() if self.last_names.get(k)!=v}
        renamed=self.rename(request,changed)
        self.last_names.update(changed)
        if self.names_only:return dict(written=0,renamed=renamed)
        snapshot={i:stamp(rows[i]) for i in self.selection}
        roots={p or i for i,p in self.selection.items() if snapshot[i]!=self.snapshot[i]}
        stable={root for root in roots if all(time.time()-snapshot[i][-1]/1e9>=8
                 for i,p in self.selection.items() if (p or i)==root)}
        if not stable:return dict(written=0,renamed=renamed)
        # A long-running turn must not block independent sessions. Only skip
        # incomplete tails before the first write. Never retry an uncertain save.
        groups=defaultdict(dict)
        for i,p in self.selection.items():
            if (p or i) in stable:groups[p or i][i]=p
        ready={}
        proofs={}
        for picked in groups.values():
            try:
                checks,_,_=self.extract(request,rows,picked,'verify')
            except Blocked as exc:
                if str(exc) in ('incomplete_tail','pending_turn'):continue
                raise
            ready.update(picked)
            proofs.update(checks)
        written=0
        if ready:
            self.stable(ready,snapshot)
            written=self.publish(request,ready,rows,proofs)
            self.snapshot.update({i:snapshot[i] for i in ready})
        return dict(written=written,renamed=renamed)
