"""Member-private versioned files. There are no project rooms in the core."""
import re
import os
import time
from hashlib import sha256
from registry import Denied,Conflict,need,fresh,fields,uid,is_id,text,hashof,guard
from storage import node, Locked
from vault import CHUNK,FILE_LIMIT,SPACE_LIMIT,SITE_LIMIT,stream_hash,digest

PRIVATE='mine'
EXPIRY=900
PAGE=20
TEXT_LIMIT=4*CHUNK
UNSAFE_TEXT=re.compile(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]')


def excerpt(body,needle):
    """Literal, case-insensitive match while retaining the original spelling."""
    folded=body.casefold()
    pos=folded.find(needle)
    if pos<0:return None
    if len(folded)!=len(body):
        # Some letters expand when casefolded. Locate their original offsets
        # without constructing a per-character index of the entire document.
        for start in range(0,len(body),4096):
            block=body[start:start+4096]
            length=len(block.casefold())
            if pos<length:
                for i,ch in enumerate(block):
                    pos-=len(ch.casefold())
                    if pos<0:
                        pos=start+i
                        break
                break
            pos-=length
    left=max(0,min(pos-38,len(body)-178))
    right=left+178
    text=' '.join(body[left:right].splitlines()).replace('\t',' ')
    return ('…' if left else '')+text+('…' if right<len(body) else '')


def validate_files(d):
    allowed=set()
    if d['owner']:allowed.add(d['owner']['library'])
    allowed.update(m['private'] for m in d['members'].values())
    guard(len(allowed)==len(d['permits'])+len(d['members'])+int(bool(d['owner'])))
    guard(set(d['catalog'])<=allowed)
    for info in d['catalog'].values():
        digest(info['tip'])
        guard(info['count']>0 and 0<=info['bytes']<=SPACE_LIMIT)
    guard(sum(v['bytes'] for v in d['catalog'].values())<=SITE_LIMIT)
    for did,scopes in d['file_grants'].items():
        for room,a in scopes.items():
            guard(is_id(a['id']) and a['mode'] in ('read','write') and
                  a['bound']==binding(d,did,room,a['mode']))


def binding(d,did,room,mode):
    dev=d['devices'].get(did)
    need(dev and dev['state']=='bound' and dev['route']=='local')
    need(dev.get('channel')=='workbench' and room==PRIVATE)
    mid=dev['member']
    return [mid,d['members'][mid]['private']]

def reconcile_files(d):
    removed=False
    for did,scopes in list(d['file_grants'].items()):
        for room,a in list(scopes.items()):
            try:need(a['bound']==binding(d,did,room,a['mode']))
            except Denied:
                del scopes[room]
                removed=True
        if not scopes:del d['file_grants'][did]
    return removed


def grant(d,args):
    fields(args,'device','room','mode')
    did,room,mode=args['device'],args['room'],args['mode']
    need(is_id(did) and (room==PRIVATE or is_id(room)) and mode in ('read','write','off'))
    scopes=d['file_grants'].setdefault(did,{})
    prior=scopes.pop(room,None)
    fresh((prior or {}).get('mode','off')!=mode)
    if mode!='off':
        scopes[room]=dict(id=uid(),mode=mode,bound=binding(d,did,room,mode))
    return dict(device=did,room=room,mode=mode),bool(prior)


def available(d,g):
    if g.id=='owner':return [PRIVATE,*d['permits']]
    return list(d['file_grants'].get(g.id,{}))


def options(d,did):
    out=[]
    for room in [PRIVATE,*d['routes'][did]]:
        try:binding(d,did,room,'read')
        except Denied:continue
        try:
            binding(d,did,room,'write')
            write=True
        except Denied:write=False
        mode=d['file_grants'].get(did,{}).get(room,{}).get('mode','off')
        out.append(dict(room=room,mode=mode,write=write))
    return out


def filename(name):
    text(name,128)
    if (any(c in name for c in '\\/:*?"|') or name.endswith('.') or
        re.fullmatch(r'(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])',name.split('.')[0].strip(),re.I)):
        raise ValueError()
    return name


def integer(n,low,high):
    if type(n)!=int or not low<=n<=high:raise ValueError()
    return n


def card(item):
    return {k:item[k] for k in ('id','name','tags','folder','etag','trash','updated','current')} | dict(
        total=len(item['versions']),latest=item['versions'][item['current']])


def receipt(e):
    result=dict(op=e['op'],id=e['id'],etag=e['etag'],at=e['at'])
    if 'version' in e:result['version']=e['version']
    return result


class Archive:
    def __init__(self,portal):
        self.p=portal
        self.files=portal.store.files
        self.jobs={}

    def access(self,g,room):
        d=self.p.data
        need(not g.claim and d['owner'] and room==PRIVATE)
        if g.id=='owner':
            bound=d['owner']['admin']
            mode='write'
        else:
            bound=d['file_grants'].get(g.id,{}).get(room)
            need(bound and bound['bound']==binding(d,g.id,room,bound['mode']))
            mode=bound['mode']
        if room==PRIVATE:
            sid=d['owner']['library'] if g.id=='owner' else d['members'][g.actor]['private']
            name='我的档案'
        stamp=self.p.store.sign('file-scope',[sid,room,g.actor,g.id,bound])
        return dict(room=room,name=name,space=sid,stamp=stamp,write=mode=='write')

    def drop(self,k):
        job=self.jobs.pop(k)
        path=self.files.temp(k)
        if os.path.lexists(path):
            node(path)
            path.unlink()

    def sweep(self):
        for k,job in list(self.jobs.items()):
            g=job['g']
            try:
                need(job['until']>self.p.clock() and any(t is g for t in self.p.sessions.values()))
                need(self.access(g,job['scope']['room'])==job['scope'])
            except Denied:self.drop(k)

    def key(self,g,key):
        need(is_id(key))
        return hashof([g.id,g.actor,key])

    def target(self,b,d):
        rid=d['id']
        need(is_id(rid) and rid in b.items)
        item=b.items[rid]
        fresh(item['etag']==d['base'])
        return item

    def meta(self,b,d):
        name=filename(d['name'])
        folder=d['folder']
        need(folder=='' or (is_id(folder) and folder in b.folders))
        tags=d['tags']
        if type(tags)!=list or len(tags)>12:raise ValueError()
        tags=[text(t,24) for t in tags]
        if len(set(tags))!=len(tags):raise ValueError()
        return dict(name=name,folder=folder,tags=tags)

    def usage(self,sid,skip=''):
        cat=self.p.data['catalog']
        pending=[(j['scope']['space'],j['data']['bytes']) for k,j in self.jobs.items() if k!=skip]
        return dict(used=cat.get(sid,{}).get('bytes',0),limit=SPACE_LIMIT,
                    pending=sum(n for space,n in pending if space==sid),
                    siteUsed=sum(v['bytes'] for v in cat.values()),siteLimit=SITE_LIMIT,
                    sitePending=sum(n for _,n in pending))

    def capacity(self,sid,size,skip=''):
        u=self.usage(sid,skip)
        allowed=(u['used']+u['pending']+size<=u['limit'] and
                 u['siteUsed']+u['sitePending']+size<=u['siteLimit'])
        if self.p.data['usage']!='local':fresh(allowed)
        return allowed

    def event(self,g,a,key,d,op,rid):
        return dict(op=op,id=rid,space=a['space'],actor=g.actor,device=g.id,stamp=a['stamp'],
                    request=key,requestHash=hashof(d),base=d.get('base',''),etag=uid(),at=int(time.time()))

    def prior(self,b,key,d,a,lookup=False):
        e=b.receipts.get(key)
        if e:
            need(e['stamp']==a['stamp'])
            if not lookup:fresh(e['requestHash']==hashof(d))
            return receipt(e)

    def begin(self,g,a,b,d,key):
        fields(d,'room','stamp','key','id','base','name','folder','tags','note','bytes','sha')
        prior=self.prior(b,key,d,a)
        if prior:return dict(committed=prior)
        size=integer(d['bytes'],0,FILE_LIMIT)
        if type(d['sha'])!=str or (d['sha'] and not re.fullmatch('[a-f0-9]{64}',d['sha'])):raise ValueError()
        text(d['note'],240,False)
        self.meta(b,d)
        if d['id']=='':
            if d['base']!='':raise ValueError()
        else:fresh(not self.target(b,d)['trash'])
        for k,j in self.jobs.items():
            if j['key']==key and j['scope']['space']==a['space']:
                fresh(j['g'] is g and j['data']==d)
                return dict(upload=k,offset=j['offset'],chunk=CHUNK)
        fresh(len(self.jobs)<32 and sum(j['g'] is g for j in self.jobs.values())<4)
        if not self.capacity(a['space'],size):return 422,{}
        k=uid()
        path=self.files.temp(k)
        os.close(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
        self.jobs[k]=dict(g=g,scope=a,key=key,data=d,offset=0,stored=0,identity=node(path),
                          sha=sha256(),until=self.p.clock()+EXPIRY)
        return dict(upload=k,offset=0,chunk=CHUNK)

    def job(self,g,k):
        need(is_id(k))
        j=self.jobs.get(k)
        need(j and j['g'] is g and self.access(g,j['scope']['room'])==j['scope'])
        path=self.files.temp(k)
        guard(node(path)==j['identity'] and path.stat().st_size==j['stored'])
        return j,path

    def chunk(self,g,k,offset,raw):
        self.sweep()
        j,path=self.job(g,k)
        fresh(offset==j['offset'] and 0<len(raw)<=CHUNK and offset+len(raw)<=j['data']['bytes'])
        block=self.files.upload_block(k,offset,raw)
        with path.open('ab') as f:
            guard(f.write(block)==len(block))
        j['stored']+=len(block)
        j['offset']+=len(raw)
        j['sha'].update(raw)
        j['until']=self.p.clock()+EXPIRY
        return dict(offset=j['offset'])

    def finish(self,g,a,b,d,key):
        fields(d,'room','stamp','key','upload')
        need(is_id(d['upload']))
        prior=b.receipts.get(key)
        if prior:
            need(prior['stamp']==a['stamp'])
            fresh(prior.get('upload')==d['upload'] and 'version' in prior)
            return receipt(prior)
        k=d['upload']
        j,path=self.job(g,k)
        need(j['scope']==a and j['key']==key)
        x=j['data']
        fresh(j['offset']==x['bytes'])
        if x['id']:
            try:fresh(not self.target(b,x)['trash'])
            except Conflict:
                self.drop(k)
                raise
        if not self.capacity(a['space'],x['bytes'],k):return 422,{}
        sha=j['sha'].hexdigest()
        if x['sha'] and x['sha']!=sha:
            self.drop(k)
            raise Conflict()
        guard(self.files.uploaded_hash(path)==sha,'分块暂存读回异常')
        e=self.event(g,a,key,x,'revise' if x['id'] else 'create',x['id'] or uid())
        v=dict(id=uid(),sha=sha,bytes=x['bytes'],name=x['name'],note=x['note'],at=e['at'])
        e.update(**self.meta(b,x),version=v,upload=k)
        self.files.record(self.p,e,path)
        self.drop(k)
        return receipt(e)

    def mutate(self,g,a,b,d,key,op):
        prior=self.prior(b,key,d,a)
        if prior:return prior
        keys=['room','stamp','key']
        if op=='folder':
            fields(d,*keys,'name')
            name=filename(d['name'])
            fresh(name.casefold() not in {v.casefold() for v in b.folders.values()})
            e=self.event(g,a,key,d,op,uid())
            e.update(name=name)
        else:
            fields(d,*keys,'id','base',*(['folder','tags','name'] if op=='edit' else []))
            item=self.target(b,d)
            fresh(item['trash']==(op=='restore'))
            e=self.event(g,a,key,d,op,item['id'])
            if op=='edit':e.update(self.meta(b,d))
        self.files.record(self.p,e)
        return receipt(e)

    def listing(self,b,d):
        fields(d,'room','stamp','folder','q','trash','page')
        folder=d['folder']
        need(folder in ('','*') or (is_id(folder) and folder in b.folders))
        if type(d['trash'])!=bool:raise ValueError()
        q=text(d['q'],100,False).casefold()
        rows=[v for v in b.items.values() if v['trash']==d['trash'] and (folder=='*' or folder==v['folder'])
              and any(q in t.casefold() for t in [v['name'],v['id'],*v['tags'],v['versions'][v['current']]['note']])]
        rows.sort(key=lambda v:-v['order'])
        start=integer(d['page'],0,10**7)*PAGE
        return dict(items=[card(x) for x in rows[start:start+PAGE]],folders=b.folders,total=len(rows),
                    used=b.head['bytes'],limit=SPACE_LIMIT,size=PAGE,revision=b.head['tip'])

    def content(self,a,b,d):
        """One bounded page of the current, non-recycled objects in a single space."""
        fields(d,'room','stamp','q','offset','revision')
        need(self.p.identity and self.p.data['usage']=='local')
        query=text(d['q'],100)
        offset=integer(d['offset'],0,10**7)
        revision=self.p.store.sign('content46',[a['stamp'],b.head['tip'],query])
        fresh((offset==0 and d['revision']=='') or d['revision']==revision)
        # Metadata is already in memory. Do not walk folders, follow paths, index
        # the body, expand archives, or accept an arbitrary content identifier.
        rows=sorted((x for x in b.items.values() if not x['trash']),key=lambda x:-x['order'])
        fresh(offset<=len(rows))
        deadline=time.monotonic()+0.40
        results=[]
        scanned=oversize=binary=used=0
        needle=query.casefold()
        while offset+scanned<len(rows) and scanned<24 and len(results)<10:
            if scanned and time.monotonic()>=deadline:break
            item=rows[offset+scanned]
            version=item['versions'][item['current']]
            size=version['bytes']
            if size>TEXT_LIMIT:
                scanned+=1
                oversize+=1
                continue
            if used+size>2*TEXT_LIMIT:break
            scanned+=1
            used+=size
            raw=self.files.part(version,0,size)
            try:body=raw.decode('utf-8-sig')
            except UnicodeDecodeError:
                binary+=1
                continue
            if UNSAFE_TEXT.search(body):
                binary+=1
                continue
            fragment=excerpt(body,needle)
            if fragment is not None:results.append(dict(card(item),snippet=fragment))
        following=offset+scanned
        return dict(items=results,revision=revision,next=following if following<len(rows) else None,
                    scanned=scanned,skipped=oversize+binary,oversize=oversize,binary=binary,bytes=used,
                    total=len(rows),limit=TEXT_LIMIT)

    def checked_version(self,g,a,b,d,op):
        """Verify the selected immutable version, never a caller-provided path or hash."""
        need(self.p.identity and self.p.data['usage']=='local')
        if op=='recover':
            fields(d,'room','stamp','id','version','key','base')
            need(a['write'])
            key=self.key(g,d['key'])
            prior=self.prior(b,key,d,a)
            if prior:return prior
            item=self.target(b,d)
        else:
            fields(d,'room','stamp','id','version')
            need(is_id(d['id']) and d['id'] in b.items)
            item=b.items[d['id']]
        vid=d['version']
        need(not item['trash'] and is_id(vid) and vid in item['versions'])
        v=item['versions'][vid]
        size,sha=v['bytes'],v['sha']
        if op=='recover':
            fresh(vid!=item['current'])
            if not self.capacity(a['space'],size):return 422,{}
        for repo in (self.files.objects,self.files.mirror):
            repo.verify(sha,size)
        if op=='verify':
            return dict(id=item['id'],version=vid,bytes=size,sha=sha,primary=True,backup=True)
        # A recovery is an append, preserving intervening revisions, the current name
        # and the folder. Vault.record deduplicates existing authenticated objects.
        e=self.event(g,a,key,d,'revise',item['id'])
        version=dict(id=uid(),sha=sha,bytes=size,name=item['name'],note='恢复自版本 '+vid,at=e['at'])
        e.update(name=item['name'],tags=item['tags'],folder=item['folder'],version=version)
        self.files.record(self.p,e,self.files.objects)
        return receipt(e)

    def route(self,g,op,d):
        self.sweep()
        need(not g.claim)
        if op=='spaces':
            fields(d)
            return dict(spaces=[self.access(g,k) for k in available(self.p.data,g)],maxFile=FILE_LIMIT)
        if op=='abort':
            fields(d,'upload')
            self.job(g,d['upload'])
            self.drop(d['upload'])
            return {}
        a=self.access(g,d.get('room'))
        need(a['stamp']==d.get('stamp'))
        b=self.files.book(a['space'])
        if op=='list':
            result=self.listing(b,d)
            if g.id=='owner' and self.p.data['usage']=='local':
                result['capacity']=self.usage(a['space'])
            return result
        if op=='content46':return self.content(a,b,d)
        if op in ('verify','recover'):return self.checked_version(g,a,b,d,op)
        if op in ('history','read','cite'):
            rid=d.get('id')
            need(is_id(rid) and rid in b.items)
            item=b.items[rid]
            need(not item['trash'])
            if op=='history':
                fields(d,'room','stamp','id','page')
                offset=integer(d['page'],0,10**7)*PAGE
                versions=list(reversed(item['versions'].values()))
                return dict(item=card(item),versions=versions[offset:offset+PAGE],size=PAGE)
            fields(d,'room','stamp','id','version','offset','length')
            vid=d['version']
            need(is_id(vid) and vid in item['versions'])
            v=item['versions'][vid]
            offset=integer(d['offset'],0,v['bytes'])
            length=integer(d['length'],1,CHUNK if op=='read' else 2048)
            raw=self.files.part(v,offset,length)
            if op=='read':return raw
            if len(raw)!=length:raise ValueError()
            return dict(space=a['space'],id=rid,version=vid,sha=v['sha'],start=offset,end=offset+length,
                        encoding='utf-8',text=raw.decode('utf8'),digest=sha256(raw).hexdigest())
        key=self.key(g,d.get('key'))
        if op=='receipt':
            fields(d,'room','stamp','key')
            result=self.prior(b,key,d,a,True)
            need(result)
            return result
        need(a['write'])
        if op=='begin':return self.begin(g,a,b,d,key)
        if op=='finish':return self.finish(g,a,b,d,key)
        need(op in ('folder','edit','recycle','restore'))
        return self.mutate(g,a,b,d,key,op)
