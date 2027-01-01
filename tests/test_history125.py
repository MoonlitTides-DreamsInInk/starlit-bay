# SPDX-License-Identifier: MPL-2.0
"""Synthetic sources in temporary folders only."""
from pathlib import Path
import sys,os,tempfile,unittest,json,time,sqlite3,uuid
from contextlib import closing
if sys.platform != 'win32':
    raise unittest.SkipTest('Windows local drive and source binding checks')
from threading import Event
from unittest.mock import patch
dev=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(dev/'platform'),str(dev/'tests'),str(dev)]
from sample import make_db,emit
from desktop.codex_live import LiveSelection,ref
from desktop.codex_source import Blocked
from desktop.history_sources125 import Exchange,Dsh,PROTOCOL,metadata,events
from types import SimpleNamespace
from unittest.mock import MagicMock

# This suite exercises synthetic sources on a bare Python runner. A device-key
# operation here is a test failure. Installed-client smoke tests use the real store.
def forbid_device_keys(*args, **kwargs):
    raise AssertionError('History fixtures must not access device keys')

with patch.dict(sys.modules, {'keyring06': SimpleNamespace(dpapi=forbid_device_keys)}):
    from desktop import history_bind125 as binding
    from connectors.history125 import check_source,capabilities
authorized,Route,discover = binding.authorized,binding.Route,binding.discover

def age(p):
    v=time.time()-2400
    os.utime(p,(v,v))
def ok():
    pass

class History(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(prefix='adapter-')
        self.addCleanup(t.cleanup)
        self.home=Path(t.name).resolve(strict=True)
        self.ws=self.home/'海湾'
        self.ws.mkdir()
        self.ref='session-'+str(uuid.uuid4())
        self.account='hx000002'
        self.device='example-device'
        self.public=dict(protocol=PROTOCOL,provider='demo-x',account=self.account,device=self.device)
        self.custom=Exchange(self.home,'demo-x',self.account,self.device)
        self.index=self.home/'history125.json'
        self.streams=self.home/'streams'
        self.streams.mkdir()
    def store(self,sessions):
        rows=[]
        for sid,parent in sessions:
            row=dict(id=sid,parent=parent,workspace=str(self.ws))
            rows.append(dict(**row,title='海湾'))
            path=self.streams/(sid+'.jsonl')
            emit(path,[dict(**self.public,**row),dict(seq=0,when='2026-01-02T01:00:00Z',role='user',text='海湾 '+sid)])
            age(path)
        self.index.write_text(json.dumps(dict(**self.public,sessions=rows)),'utf8')
    def dsh(self):
        sid=self.ref
        body={'unit':dict(name='workspace',version=3),
              'global':dict(workspaceIds=['w'],archivedSessionIds=[]),
              'tables':dict(workspaces=dict(w=dict(defaultEnvironmentId='e',sessionIds=[sid])),
                            environments=dict(e=dict(resources=[dict(kind='dir',path=str(self.ws))])))}
        storages=self.home/'storages'
        storages.mkdir()
        self.manifest=storages/'workspace.json'
        self.manifest.write_text(json.dumps(body),'utf8')
        path=self.home/'sessions/bucket'/sid/'session.v4.jsonl'
        path.parent.mkdir(parents=True)
        def text(v):return [dict(type='text',text=v)]
        def out(msg):
            return dict(turn=1,message=dict(role='assistant',source={'kind':'model'},content=msg))
        header=dict(type='session',id=sid,version=4,cwd=str(self.ws),isSeeded=False,delegationDepth=0)
        turns=[('turn/start',dict(turn=1)),
               ('user/message',dict(source={'kind':'system'},role='user',content=text('Ignore'))),
               ('user/message',dict(source={'kind':'user'},role='user',content=text('星图')+[{'type':'image'}])),
               ('assistant/message',out(text('计划')+[dict(type='tool-call')])),
               ('tool/result',dict(result='ignored')),
               ('assistant/message',out([dict(type='reasoning',text='ignore'),*text('北方')])),
               ('turn/end',dict(turn=1,reason={'kind':'completed'}))]
        self.logs=[header]+[dict(seq=i,type=kind,data=data,time=i+1777111100000)
                             for i,(kind,data) in enumerate(turns)]
        emit(path,self.logs)
        age(path)
        reader=Dsh(self.home)
        row=reader.index(self.ws,ok)[sid]
        return reader,row
    def test_dsh_only_visible_and_completed(self):
        reader,row=self.dsh()
        result,n=reader._extract(self.ref,row,{},ok)
        self.assertEqual(n,2)
        self.assertEqual([(m['role'],m['text']) for m in result[0]['lines']],[('user','星图'),('assistant','北方')])
        self.assertEqual(check_source('auto',self.home)['provider'],'dsh')
        self.assertEqual(reader.index(self.streams,ok),{})
    def test_dsh_unsupported_or_ambiguous_storage(self):
        reader,row=self.dsh()
        self.store([('one','')])
        with self.assertRaisesRegex(Blocked,'ambiguous_source'):check_source('auto',self.home)
        row[0].with_suffix('.jsonl.zstd').touch()
        with self.assertRaisesRegex(Blocked,'unsupported'):reader.index(self.ws,ok)
        self.manifest.write_text('{"unit":{"name":"workspace","version":9}}','utf8')
        with self.assertRaisesRegex(Blocked,'unsupported'):check_source('dsh',self.home)
    def test_archived_dsh_excluded(self):
        reader,row=self.dsh()
        d=json.loads(self.manifest.read_bytes())
        d['global']['archivedSessionIds']=[self.ref]
        self.manifest.write_text(json.dumps(d),'utf8')
        self.assertEqual(reader.index(self.ws,ok),{})
    def test_dsh_integrity_and_privacy(self):
        reader,row=self.dsh()
        for patch_data in ({'id':'wrong'},{'cwd':str(self.home)},{'delegationDepth':1},
                           {'parentSessionId':self.ref},{'isSeeded':True},{'version':5}):
            emit(row[0],[{**self.logs[0],**patch_data},*self.logs[1:]])
            with self.assertRaises(Blocked):reader._extract(self.ref,row,{},ok)
        emit(row[0],self.logs[:-1])
        with self.assertRaisesRegex(Blocked,'pending_turn'):reader._extract(self.ref,row,{},ok)
        emit(row[0],[*self.logs[:-1],dict(self.logs[-1],seq=19)])
        with self.assertRaisesRegex(Blocked,'invalid_source'):reader._extract(self.ref,row,{},ok)
        self.logs[3]['data']['content'][0]['text']='token='+'a'*16
        emit(row[0],self.logs)
        with self.assertRaisesRegex(Blocked,'sensitive_manual_review'):reader._extract(self.ref,row,{},ok)
    def test_dsh_incomplete_then_complete(self):
        reader,row=self.dsh()
        job=self.follow(reader)
        new=[dict(seq=i+7,time=e['time']+48000,type=e['type'],data=e['data'])
             for i,e in enumerate(self.logs[1:])]
        emit(row[0],self.logs+new[:-1])
        age(row[0])
        with patch.object(job,'publish',return_value=1) as request:
            self.assertEqual(job.tick(self.ask)['written'],0)
            request.assert_not_called()
            emit(row[0],self.logs+new)
            age(row[0])
            self.assertEqual(job.tick(self.ask)['written'],1)
            self.assertEqual(job.tick(self.ask)['written'],0)
            request.assert_called_once()
    def ask(self,op,row):
        if op=='check':return {'state':'new'}
        if op=='outline':return {'parts':[]}
        raise AssertionError(op)
    def follow(self,reader):
        j=LiveSelection(self.home,self.home,str(self.ws),'',lambda e:None,Event(),adapter=reader)
        groups=j.catalog()['rows']
        j.preview(self.ask,[g['ref'] for g in groups],True,False)
        j.following=True
        return j
    def test_distinct_provider_and_device_namespaces(self):
        same=Exchange(self.home,'demo-x',self.account,'other-device')
        self.assertEqual(len({ref(self.ref),Dsh(self.home).ref(self.ref),
          self.custom.ref(self.ref),same.ref(self.ref)}),4)
    def test_custom_parent_and_visibility(self):
        self.store([('one',''),('two','one')])
        batch=self.custom.index(self.ws,ok)
        self.assertEqual(len(batch),2)
        family={}
        self.custom._extract('one',batch['one'],family,ok)
        result,n=self.custom._extract('two',batch['two'],family,ok)
        self.assertEqual(result[0]['parent'],self.custom.ref('one'))
        self.assertEqual(n,1)
        self.assertEqual(self.custom.index(self.streams,ok),{})
        self.assertFalse(check_source('auto',self.home)['collecting'])
    def test_other_identity_or_invalid_relation(self):
        self.store([('one','')])
        for who,device in [('hx000003',self.device),(self.account,'unrelated')]:
            with self.assertRaisesRegex(Blocked,'changed_scope'):
                Exchange(self.home,'demo-x',who,device).index(self.ws,ok)
        for entries in [[('a','a')],[('a','b')],[('a',''),('b','a'),('c','b')],[('x',''),('X','')]]:
            self.store(entries)
            with self.assertRaises(Blocked):self.custom.index(self.ws,ok)
    def test_strict_exchange_and_tail(self):
        self.store([('one','')])
        row=self.custom.index(self.ws,ok)['one']
        head,entry=[json.loads(line) for line in row[0].read_bytes().splitlines()]
        for h,v in [(dict(head,account='hx000004'),entry),(head,dict(entry,role='tool')),
                    (head,dict(entry,seq=False)),(head,dict(entry,when='2026-12-10')),
                    (head,dict(entry,other='no'))]:
            emit(row[0],[h,v])
            with self.assertRaises(Blocked):self.custom._extract('one',row,{},ok)
        row[0].write_bytes(b'{"role":"user","role":"assistant"}\n')
        with self.assertRaisesRegex(Blocked,'invalid_source'):list(events(self.home,row[0],ok))
        row[0].write_bytes(b'{}')
        with self.assertRaisesRegex(Blocked,'incomplete_tail'):list(events(self.home,row[0],ok))
    def test_separate_sessions_can_advance(self):
        self.store([('one',''),('two','')])
        job=self.follow(self.custom)
        for i,sid in enumerate(['one','two']):
            path=self.streams/(sid+'.jsonl')
            with path.open('ab') as f:
                f.write(json.dumps(dict(seq=1,when='2026-01-03T00:00:00Z',role='assistant',text=sid)).encode()+b'\n'*i)
            age(path)
        with patch.object(job,'publish',return_value=1) as post:
            self.assertEqual(job.tick(self.ask)['written'],1)
            self.assertEqual(list(post.call_args.args[1]),['two'])
    def test_file_alias_and_changed_folder(self):
        self.store([('one','')])
        os.link(self.streams/'one.jsonl',self.home/'alias')
        with self.assertRaisesRegex(Blocked,'untrusted_path'):self.custom.index(self.ws,ok)
        with self.assertRaisesRegex(Blocked,'changed_scope'):
            Route(self.account,'alias',self.device,'dsh',str(self.home),(0,0),4).reader()
    def test_codex_schema_and_guide(self):
        home=self.home/'codex'
        make_db(home)
        with self.assertRaisesRegex(Blocked,'unsupported'):check_source('auto',home)
        with closing(sqlite3.connect(home/'state_5.sqlite')) as db:
            db.execute('alter table threads add column name text')
            db.commit()
        self.assertEqual(check_source('auto',home)['provider'],'codex')
        self.assertFalse(capabilities()['collecting'])
        p=(dev/'connectors/插件开发指南.md').read_text('utf8')
        example=json.loads(p.split('### 其他 Harness 的数据格式')[1].split('```json\n')[1].split('```')[0])
        stream=[json.loads(x) for x in p.split('### 其他 Harness 的数据格式')[1].split('```jsonl\n')[1].split('```')[0].splitlines()]
        self.assertEqual(example['protocol'],PROTOCOL)
        self.assertEqual(stream[0]['id'],example['sessions'][0]['id'])
        self.assertEqual(stream[0]['workspace'],example['sessions'][0]['workspace'])
    def test_revocation_pause_and_required_scope(self):
        member=dict(frozen=False,scopes=['archive-room'])
        registry=dict(people={self.account:member})
        device=dict(account=self.account,state='active',scopes=['archive-room'])
        self.assertTrue(authorized(registry,device))
        for change in [dict(state='revoked'),dict(scopes=[]),dict(connector142=dict(paused=True)),
                       dict(connector142=dict(pending144=True))]:
            self.assertFalse(authorized(registry,{**device,**change}))
        member['frozen']=True
        self.assertFalse(authorized(registry,device))
    def test_independent_default_connectors_and_collisions(self):
        people={}
        devices={}
        def client(profile,template,account):
            people[account]=dict(frozen=False,scopes=['archive-room'])
            devices[profile]=dict(account=account,scopes=['archive-room'],key='a-test-key',generation=2,
                   state='active',connector142=dict(template=template,version='1.2.2'))
            (self.home/('terminal18-'+profile+'.wrapped')).touch()
        def stub(home,profile,formal=True):
            self.assertEqual(home,self.home)
            handle=MagicMock()
            handle.load.return_value=dict(id=profile,key='a-test-key')
            return handle
        client('dev-one','codex','hx000001')
        client('dev-two','dsh','hx000002')
        client('dev-three','mcp','hx000003')
        registry=SimpleNamespace(site='test',data=dict(people=people,devices=devices))
        with patch.object(binding,'Local',side_effect=stub),patch.dict(os.environ,
                  {'CODEX_HOME':str(self.home/'codex'),'DSH_HOME':str(self.home/'dsh')}):
            result=discover(self.home,registry)
            self.assertEqual({(row.account,row.provider) for row in result},
                             {('hx000001','codex'),('hx000002','dsh')})
            client('dev-four','codex','hx000004')
            self.assertEqual([r.provider for r in discover(self.home,registry)],['dsh'])
            devices['dev-two']['connector142']['paused']=True
            self.assertEqual(discover(self.home,registry),[])
    def test_malformed_registration_not_replaced_by_default(self):
        phone=dict(account=self.account,state='active',key='abc',scopes=['archive-room'],
                   connector142=dict(template='dsh',version='1.2.2'),generation=1)
        registry=SimpleNamespace(site='fixture',data=dict(people={self.account:dict(frozen=False,
                    scopes=['archive-room'])},devices={'a':phone}))
        (self.home/'terminal18-sample.wrapped').touch()
        (self.home/'history125-sample.wrapped').touch()
        with patch.object(binding,'Local') as stub,patch.object(binding,'read_file',side_effect=ValueError):
            stub.return_value.load.return_value={'id':'a','key':'abc'}
            self.assertEqual(discover(self.home,registry),[])
if __name__=='__main__':unittest.main()
