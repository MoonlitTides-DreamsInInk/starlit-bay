"""Owner-selected local sources. Only static readers run in the host."""
from pathlib import Path
from datetime import datetime,timezone
from contextlib import contextmanager,ExitStack
import os,json,re,io
from .codex_live import workspace
from .codex_index import regular,norm
from .codex_source import require,Blocked,safe_body,timestamp,digest,chunks
from .codex_labels import valid_name

PROTOCOL='bay.history/1'
SESSION=re.compile(r'session-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}').fullmatch
NAME=re.compile('[a-z][a-z0-9-]{1,31}').fullmatch
TOKEN=re.compile('[A-Za-z0-9_-]{1,96}').fullmatch

def unique(fields):
    item=dict(fields)
    require(len(item)==len(fields),'invalid_source')
    return item

def secure(root,path,folder=False):
    require(path.is_relative_to(root) and '..' not in path.parts and workspace(str(root))==root,'untrusted_path')
    for sub in path.relative_to(root).parts:
        root=root/sub
        require(regular(root,root!=path or folder),'untrusted_path')
    require(path.resolve(strict=True)==path and (folder or path.stat().st_nlink==1),'untrusted_path')
    return path

@contextmanager
def handle(home,path):
    secure(home,path)
    st=path.stat()
    with path.open('rb') as f:
        require(os.path.samestat(st,os.fstat(f.fileno())),'changed_file')
        yield f
    final=secure(home,path).stat()
    require(os.path.samestat(st,final) and (st.st_size,st.st_mtime_ns)==(final.st_size,final.st_mtime_ns),'changed_file')

def metadata(root,path):
    with handle(root,path) as f:
        raw=f.read(8*1024**2+1)
        require(len(raw)<=8*1024**2,'review_large_workspace')
        return json.loads(raw,object_pairs_hook=unique)

def events(home,path,check):
    with handle(home,path) as f,ExitStack() as stack:
        stream=f
        if path.suffix=='.zstd':
            from .codex_zstd import ZstdRaw
            stream=stack.enter_context(io.BufferedReader(ZstdRaw(f)))
        total=0
        for i in range(1000001):
            check()
            raw=stream.readline(16*1024**2+1)
            if not raw:break
            total+=len(raw)
            require(i<1000000 and len(raw)<=16*1024**2 and total<=256*1024**2,'review_large_thread')
            require(raw.endswith(b'\n'),'incomplete_tail')
            obj=json.loads(raw,object_pairs_hook=unique)
            require(type(obj) is dict,'invalid_source')
            yield obj

class Source:
    def __init__(self,home):
        self.home=workspace(str(home))
        self.labels={}
    def ref(self,sid):
        return digest([self.namespace,sid])
    def names(self,parents):
        return {self.ref(i):self.labels[i] for i in parents if valid_name(self.labels.get(i))}
    def _extract(self,sid,row,family,checkpoint):
        path,_,_,parent=row
        try:
            result=[]
            marks=set()
            if parent:require(family.get('sid')==parent,'parent')
            for role,when,body in self.read(sid,parent,events(self.home,path,checkpoint)):
                require(role in ('user','assistant'),'invalid_source')
                text=safe_body(body,role)
                if not text:continue
                item=role,timestamp(when),text
                if parent and digest(item) in family['marks']:continue
                if not parent:marks.add(digest(item))
                require(len(result)<250000,'review_large_thread')
                result.append(item)
            if not parent:family.update(sid=sid,marks=marks)
            return chunks(result,sid,parent,checkpoint,namespace=self.namespace)
        except (OSError,ValueError,TypeError,OverflowError,KeyError,AttributeError,RecursionError) as exc:
            raise Blocked('invalid_source') from None

def iso(t):
    require(type(t) is int and 0<t<253402300799000,'invalid_source')
    return datetime.fromtimestamp(t/1000,timezone.utc).isoformat(timespec='milliseconds')

def body(parts):
    if type(parts) is str:return parts
    require(type(parts) is list,'invalid_source')
    return '\n'.join(p['text'] for p in parts if type(p) is dict and p.get('type')=='text')

class Dsh(Source):
    namespace='dsh/1'
    def index(self,root,check):
        self.root=root
        self.labels={}
        data=metadata(self.home,self.home/'storages/workspace.json')
        require(data['unit']==dict(name='workspace',version=3),'unsupported')
        group=data['global']
        tables=data['tables']
        rows={}
        ids=set()
        for key in group['workspaceIds']:
            entry=tables['workspaces'][key]
            env=tables['environments'].get(entry.get('defaultEnvironmentId'),{})
            roots=[p['path'] for p in env.get('resources',[]) if p.get('kind')=='dir']
            if len(roots)!=1 or norm(roots[0])!=norm(str(root)):continue
            for sid in entry['sessionIds']:
                require(SESSION(sid) and sid not in ids,'invalid_source')
                if sid not in group.get('archivedSessionIds',()):ids.add(sid)
        require(len(ids)<=3000,'review_large_workspace')
        if not ids:return rows
        buckets=secure(self.home,self.home/'sessions',True)
        wanted={}
        # List directory names only. The workspace table and journal must agree.
        for bucket in buckets.iterdir():
            check()
            if not regular(bucket,True):continue
            secure(self.home,bucket,True)
            for directory in bucket.iterdir():
                sid=directory.name
                if sid not in ids:continue
                secure(self.home,directory,True)
                paths=[directory/f for f in ('session.v4.jsonl','session.v4.jsonl.zstd') if os.path.lexists(directory/f)]
                require(len(paths)==1 and sid not in wanted,'unsupported')
                wanted[sid]=secure(self.home,paths[0])
        require(ids==set(wanted),'changed_file')
        for sid,path in wanted.items():
            check()
            # The DSH projection is for display only, never for extracting messages.
            cache=self.home/'storages/session_projcache/sessions'/(sid+'.json')
            if os.path.lexists(cache):
                record=metadata(self.home,cache)['record']
                info=record['identity']
                if info.get('isSeeded') or info.get('inheritedEventCount'):continue
                require(info['formatVersion']==4 and norm(info['cwd'])==norm(str(root)),'changed_scope')
                title=record['rows'].get('title',{}).get('val')
                if valid_name(title):self.labels[sid]=title
            rows[sid]=(path,False,'dsh','')
        return rows

    def read(self,sid,parent,stream):
        header=next(stream,None)
        require(header and header.get('type')=='session' and header.get('id')==sid and header.get('version')==4
                and norm(header['cwd'])==norm(str(self.root)) and header.get('isSeeded') is False
                and header.get('delegationDepth')==0 and not any(header.get(k) for k in
                ('parentId','parentSessionId','forkedFrom','subagent','parent','inheritedEventCount')),'invalid_source')
        turn=None
        for seq,e in enumerate(stream):
            require(type(e['seq']) is int and e['seq']==seq,'invalid_source')
            kind=e['type']
            require(kind not in ('session','session/rewind','session/truncate','turn/rollback','turn/aborted'),
                    'branch_needs_review')
            if kind not in ('turn/start','turn/end','user/message','assistant/message'):continue
            d=e['data']
            if kind=='turn/start':
                require(turn is None and type(d['turn']) is int,'incomplete_turn')
                turn=d['turn']
                users=[]
                last=None
            elif kind=='user/message':
                if d.get('role')!='user' or d.get('source',{}).get('kind')!='user':continue
                require(turn is not None,'incomplete_turn')
                txt=body(d['content'])
                if txt.strip():users.append(('user',iso(e['time']),txt))
            elif kind=='assistant/message':
                require(turn is not None and d['turn']==turn,'incomplete_turn')
                m=d['message']
                last=None
                if m.get('role')!='assistant' or m.get('source',{}).get('kind')!='model':continue
                if isinstance(m['content'],list) and any(b.get('type') in ('tool-call','tool_use','tool_call') for b in m['content']):continue
                text=body(m['content'])
                if text.strip():last=('assistant',iso(e['time']),text)
            else:
                require(turn is not None and turn==d['turn'] and d['reason']['kind']=='completed','incomplete_turn')
                if users:
                    yield from users
                    if last:yield last
                turn=None
        require(turn is None,'pending_turn')

class Exchange(Source):
    """Opt-in connector-provided index and visible-only streams. No executable plug-ins."""
    def __init__(self,home,provider,account,device):
        super().__init__(home)
        require(NAME(provider) and provider not in ('dsh','codex','mcp','auto'),'unsupported')
        self.identity=dict(protocol=PROTOCOL,provider=provider,account=account,device=device)
        self.namespace=PROTOCOL+'/'+provider+'/'+device
    def index(self,root,check):
        self.root=root
        self.labels={}
        data=metadata(self.home,self.home/'history125.json')
        require(set(data)==set(self.identity)|{'sessions'} and all(data[k]==v for k,v in self.identity.items())
                and type(data['sessions']) is list and len(data['sessions'])<=3000,'changed_scope')
        rows={}
        seen=set()
        for s in data['sessions']:
            check()
            require(set(s)=={'id','parent','workspace','title'} and TOKEN(s['id'])
                    and (s['parent']=='' or TOKEN(s['parent'])),'invalid_source')
            sid=s['id']
            require(sid.lower() not in seen and not Path(sid).is_reserved(),'invalid_source')
            seen.add(sid.lower())
            if norm(s['workspace'])!=norm(str(root)):continue
            rows[sid]=(secure(self.home,self.home/'streams'/(sid+'.jsonl')),False,'exchange',s['parent'])
            if valid_name(s['title']):self.labels[sid]=s['title']
        for row in rows.values():
            if row[3]:require(row[3] in rows and not rows[row[3]][3],'parent')
        return rows
    def read(self,sid,parent,stream):
        header=next(stream,None)
        require(header==dict(self.identity,id=sid,parent=parent,workspace=str(self.root)),'changed_scope')
        for seq,e in enumerate(stream):
            require(set(e)=={'seq','when','role','text'} and type(e['seq']) is int and e['seq']==seq,'invalid_source')
            yield e['role'],e['when'],e['text']
