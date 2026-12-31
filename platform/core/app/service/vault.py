"""M01. Each SQLite checkpoint pins a per-space chain of immutable filing records.
Only server-issued hex identifiers name files. The backup copy precedes acknowledgement.
"""
from pathlib import Path
from hashlib import sha256
import os
import re
from storage import node,guard,sync_dir,read,blob,decode,code,identifier,Locked

CHUNK=1024*1024
FILE_LIMIT=1024*CHUNK
SPACE_LIMIT=8*FILE_LIMIT
SITE_LIMIT=32*FILE_LIMIT
GENESIS={'tip':'','count':0,'bytes':0}


def root_path(value):
    path=Path(value).absolute()
    guard(path.name not in ('','.','..') and '..' not in path.parts,'请用明确的本机目录')
    for parent in reversed(path.parents):node(parent,True)
    return path.parent.resolve(strict=True)/path.name


def digest(s):
    guard(isinstance(s,str) and re.fullmatch('[a-f0-9]{64}',s))
    return s


def stream_hash(path):
    sha=sha256()
    with path.open('rb') as f:
        while block:=f.read(CHUNK):sha.update(block)
    return sha.hexdigest()


def fingerprint(path):
    pair=node(path)
    st=path.stat()
    return pair,st.st_size,st.st_mtime_ns,st.st_ctime_ns


def check_file(path,mark,size):
    before=fingerprint(path)
    guard(before[1]==size and stream_hash(path)==mark and before==fingerprint(path),'原件读回不符')
    return before


class Objects:
    def __init__(self,path,make=False):
        self.path=path
        if make:
            path.mkdir(mode=0o700)
            sync_dir(path.parent)
        self.identity=node(path,True)

    def at(self,mark):
        guard(node(self.path,True)==self.identity,'对象目录已变更')
        return self.path/digest(mark)

    def metadata(self,mark):return read(self.at(mark))

    def verify(self,mark,size):check_file(self.at(mark),mark,size)

    def publish(self,src,mark,size):
        dst=self.at(mark)
        if not os.path.lexists(dst):
            # A crash may leave an unreferenced staging file, never a partial live object.
            temp=self.path/('.part-'+code())
            with os.fdopen(os.open(temp,os.O_WRONLY|os.O_EXCL|os.O_CREAT|getattr(os,'O_BINARY',0),0o600),'wb') as out:
                if type(src)==bytes:out.write(src)
                else:
                    node(src)
                    with src.open('rb') as f:
                        while block:=f.read(CHUNK):out.write(block)
                out.flush()
                os.fsync(out.fileno())
            check_file(temp,mark,size)
            guard(not os.path.lexists(self.at(mark)))
            os.rename(temp,dst)
            sync_dir(self.path)
        check_file(dst,mark,size)


class Index:
    """Rebuildable projection. Entries and request keys are local to one space."""
    def __init__(self):
        self.folders={}
        self.items={}
        self.receipts={}
        self.head=GENESIS

    def apply(self,event,mark):
        guard(event['prev']==self.head['tip'] and event['n']==self.head['count']+1)
        key=event['request']
        guard(key not in self.receipts)
        rid=identifier(event['id'])
        op=event['op']
        prior=self.items.get(rid)
        total=self.head['bytes']
        if op=='folder':
            guard(not prior and rid not in self.folders)
            self.folders[rid]=event['name']
        else:
            guard(rid not in self.folders and (prior or op=='create'))
            guard((prior or {}).get('etag','')==event['base'])
            if op in ('create','revise'):
                guard((op=='create')==(prior is None))
                guard(not prior or not prior['trash'])
                v=event['version']
                identifier(v['id'])
                digest(v['sha'])
                guard(0<=v['bytes']<=FILE_LIMIT)
                total+=v['bytes']
                if not prior:
                    prior=self.items[rid]=dict(id=rid,versions={},trash=False)
                guard(v['id'] not in prior['versions'])
                prior['versions'][v['id']]=v
                prior['current']=v['id']
            if op in ('create','revise','edit'):
                guard(not prior['trash'] and (not event['folder'] or event['folder'] in self.folders))
                prior.update({k:event[k] for k in ('name','folder','tags')})
            else:
                guard((op=='recycle' and not prior['trash']) or (op=='restore' and prior['trash']))
                prior['trash']=op=='recycle'
            prior.update(etag=event['etag'],updated=event['at'],order=event['n'])
        self.receipts[key]=event
        self.head=dict(count=event['n'],tip=mark,bytes=total)


class Vault:
    def __init__(self,store,create):
        self.store=store
        self.mirror=Objects(store.archive/'objects',create)
        self.books={}
        self.verified={}

    def primary(self,ref,make=False):
        node(self.store.live,True)
        return Objects(self.store.live/(identifier(ref)+'.objects'),make)

    def make(self,ref):
        self.primary(ref,True)

    def scan(self,state,objects,target=None):
        seen={}
        books={}
        for sid,head in state['catalog'].items():
            identifier(sid)
            mark=head['tip']
            events=[]
            while mark:
                guard(len(events)<head['count'],'档案记录数不符')
                raw=objects.metadata(mark)
                guard(sha256(raw).hexdigest()==mark,'目录摘要不符')
                event=decode(raw)
                guard(event['space']==sid and event['site']==self.store.head['site'])
                if target:target.publish(raw,mark,len(raw))
                if 'version' in event:
                    v=event['version']
                    sha,size=v['sha'],v['bytes']
                    if sha not in seen:
                        objects.verify(sha,size)
                        if target:self.restore_object(objects,target,sha,size)
                        seen[sha]=size
                    guard(seen[sha]==size)
                events.append((event,mark))
                mark=event['prev']
            index=books[sid]=Index()
            for event,mark in reversed(events):index.apply(event,mark)
            guard(index.head==head,'档案登记缺口')
        return books

    def restore_object(self,objects,target,sha,size):
        target.publish(objects.at(sha),sha,size)

    def upload_block(self,k,offset,raw):return raw

    def uploaded_hash(self,path):return stream_hash(path)

    def audit(self,state,ref=None):
        guard(state.get('version')=='ldc-core-152.2' and 'hub' not in state)
        self.scan(state,self.primary(ref) if ref else self.mirror)

    def restore(self,ref,state):
        guard(state.get('version')=='ldc-core-152.2' and 'hub' not in state)
        new=self.primary(ref,True)
        self.scan(state,self.mirror,new)
        self.scan(state,new)

    def open(self,ref,state):
        guard(state.get('version')=='ldc-core-152.2' and 'hub' not in state)
        self.objects=self.primary(ref)
        self.books=self.scan(state,self.objects)
        self.audit(state)
        self.scratch=self.store.live/'incoming'
        if not os.path.lexists(self.scratch):self.scratch.mkdir(mode=0o700)
        self.scratch_id=node(self.scratch,True)
        for f in self.scratch.iterdir():
            if re.fullmatch('[0-9a-f]{32}[.]part',f.name):
                node(f)
                f.unlink()

    def temp(self,k):
        guard(node(self.scratch,True)==self.scratch_id)
        return self.scratch/(identifier(k)+'.part')

    def book(self,sid):
        b=self.books.get(sid)
        if b is None:b=self.books[sid]=Index()
        guard(self.store.data['catalog'].get(sid,GENESIS)==b.head)
        return b

    def record(self,portal,event,path=None):
        sid=event['space']
        index=self.book(sid)
        total=index.head['bytes']
        event.update(n=index.head['count']+1,prev=index.head['tip'],site=self.store.head['site'])
        if path is not None:
            v=event['version']
            total+=v['bytes']
            self.objects.publish(path,v['sha'],v['bytes'])
            self.mirror.publish(path,v['sha'],v['bytes'])
        raw=blob(event)
        mark=sha256(raw).hexdigest()
        for repo in (self.objects,self.mirror):repo.publish(raw,mark,len(raw))
        self.store.fault('objects_ready')
        d=portal.copy()
        d['catalog'][sid]=dict(count=event['n'],tip=mark,bytes=total)
        portal.persist(d,'archive.'+event['op'],event['op']=='recycle')
        index.apply(event,mark)
        guard(index.head==d['catalog'][sid])

    def part(self,v,offset,length):
        path=self.objects.at(v['sha'])
        mark=fingerprint(path)
        if offset==0 or self.verified.get(v['sha'])!=mark:
            self.verified[v['sha']]=check_file(path,v['sha'],v['bytes'])
        with path.open('rb') as f:
            f.seek(offset)
            block=f.read(length)
        guard(len(block)==min(length,v['bytes']-offset) and mark==fingerprint(path),'读取期间原件改变')
        return block
