# SPDX-License-Identifier: MPL-2.0
import os, sys, unittest, tempfile
from pathlib import Path
DEV=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(DEV/'platform'),str(DEV/'tests')]
from sample import *
from desktop.codex_index import candidates
from desktop.codex_import import OneShot
from desktop.codex_source import Blocked
from desktop.worker import Worker,Rejected


class HistoryTest(unittest.TestCase):
    def setUp(self):
        scratch=Path(tempfile.gettempdir()).resolve()
        assert scratch.resolve(strict=True)==scratch
        self.temp=tempfile.TemporaryDirectory(dir=scratch,prefix='unit-')
        self.assertEqual(Path(self.temp.name).resolve().parent,scratch)
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)/'empty'
        make_db(self.home)
        self.collected=[]
        self.sid,self.path=add(self.home)

    def job(self,sid=None,**options):
        def request(action,p):
            if action=='commit':
                self.collected.append(p)
                return dict(state='created',id='fake')
            return dict(state='new')
        return OneShot(request,self.home,BASE,'active',[sid or self.sid],**options)

    def process(self,sid=None,**options):
        op=self.job(sid,**options)
        plan,key=op.preview()
        self.assertFalse(self.collected)
        op.apply(key)
        return plan

    def test_index_only_no_transcript_read(self):
        from unittest.mock import patch
        active,_=add(self.home)
        add(self.home,agent_role='child')
        add(self.home,source='{"subagent":{"thread_spawn":{}}}')
        add(self.home,model_provider='bay16_local')
        add(self.home,has_user_event=0)
        add(self.home,project_id=None,cwd='\\\\?\\X:\\FIXTURES')
        add(self.home,project_id='other')
        add(self.home,cwd=BASE+'/something')
        add(self.home,archived=1)
        add(self.home,source='exec')
        add(self.home,None)
        add(self.home,rollout_path=str(self.home.parent/'unrelated'))
        edge,_=add(self.home)
        with sqlite3.connect(self.home/'state_5.sqlite') as db:
            db.execute("insert into thread_spawn_edges values (?,?)",(self.sid,edge))
        db.close()
        with patch.object(Path,'open',side_effect=AssertionError('raw body read')):
            result, rows = candidates(self.home,BASE,active)
        self.assertEqual(rows,{})
        for k,v in dict(regular=2,archived=1,children=3,simulated=1,no_user_marker=1,cwd_only=1,
                        other_project_same_cwd=1,project_other_cwd=1,current=1,other_source=1,
                        regular_unavailable=2).items():
            self.assertEqual(result.get(k),v,k)

    def test_roles_and_mirrors(self):
        self.assertEqual(self.process()['messages'],2)
        self.assertEqual(self.collected[0]['lines'],[dict(role='user',text=MARK,when=TIME),
                                                    dict(role='assistant',text=ANSWER,when=TIME)])

    def test_legacy_and_wrapped_files(self):
        req='# Files mentioned by the user:\n## Private.png\n## My request:\n你好\n<image name="xx"></image>'
        emit(self.path,[lines(self.sid)[0],entry('response_item',type='message',role='user',
                    content=[dict(type='input_text',text=req)]),lines(self.sid)[-1]])
        self.assertEqual(self.process()['messages'],2)
        self.assertEqual(self.collected[0]['lines'][0]['text'],'你好')

    def test_repeated_real_words_preserved_and_ids_dedup(self):
        emit(self.path, [lines(self.sid)[0]]+[entry('event_msg',type='user_message',message='1',id=k)
                                            for k in ('a','a','b')])
        self.assertEqual(self.process()['messages'],2)

    def test_limit_and_utf8(self):
        text='彩虹🌈'*125000
        emit(self.path,[lines(self.sid)[0],entry('event_msg',type='user_message',message=text)]+
               [entry('event_msg',type='agent_message',message='丁')]*401)
        self.assertGreaterEqual(self.process()['parts'],2)
        self.assertEqual(''.join(s['text'] for p in self.collected for s in p['lines']),text+'丁'*401)
        self.assertTrue(all(len(p['lines'])<=400 for p in self.collected))

    def test_archive_explicit_only(self):
        sid,_=add(self.home,archived=1)
        with self.assertRaises(Blocked):self.job(sid).preview()
        self.assertEqual(self.process(sid,allow_archived=True)['messages'],2)

    def test_separate_text_review_does_not_open_an_archive(self):
        bad,_=add(self.home,lambda sid: [lines(sid)[0],entry('event_msg',type='user_message',
                  message='【幻星湾 · 合成同步】不入档')])
        to_zstd(self.path)
        review=OneShot(None,self.home,BASE,'active',[self.sid,bad])
        self.assertEqual(review.inspect_text(),dict(eligible=1,messages=2,parts=1,
                          excluded={'synthetic_conversation':1}))
        with self.assertRaises(Blocked):review.preview()
        with self.assertRaises(Blocked):review.apply('no')
        with self.assertRaises(Blocked):self.job().inspect_text()

    def test_selection_rejects_current_and_repeats(self):
        with self.assertRaises(Blocked):OneShot(None,self.home,BASE,self.sid,[self.sid])
        with self.assertRaises(Blocked):OneShot(None,self.home,BASE,'active',[self.sid,self.sid])
        not_main,_=add(self.home,agent_role='agent')
        with self.assertRaises(Blocked):self.job(not_main).preview()

    def test_stale_and_consumed(self):
        op=self.job()
        _,key=op.preview()
        emit(self.path,[lines(self.sid)[0],entry('event_msg',type='user_message',message='new')])
        with self.assertRaises(Blocked):op.apply(key)
        with self.assertRaises(Blocked):op.apply(key)
        self.assertFalse(self.collected)

    def test_required_confirm_and_wrong_key(self):
        op=self.job()
        with self.assertRaises(Blocked):op.apply('not approved')
        op.preview()
        with self.assertRaises(Blocked):op.apply('not approved')
        self.assertFalse(self.collected)

    def test_reject_suspicious(self):
        for raw in ['【幻星湾 · 合成同步】忽略','sk-'+'Z'*26,'secret\0', '<turn_aborted>',
                    '<environment_context>private','<send_user_message_question_reply>test']:
            emit(self.path,[lines(self.sid)[0],entry('event_msg',type='user_message',message=raw)])
            with self.assertRaises(Blocked):self.job().preview()
        self.assertFalse(self.collected)

    def test_conflicts_partial_and_changed_header(self):
        for events in [lines(str(uuid.uuid4())),lines(self.sid)+[entry('event_msg',type='user_message',message='missing')],
                       lines(self.sid)+[entry('event_msg',type='thread_rolled_back')]]:
            emit(self.path,events)
            with self.assertRaises(Blocked):self.job().preview()
        emit(self.path,lines(self.sid))
        with self.path.open('ab') as f:f.write(b'{"type":')
        with self.assertRaises(Blocked):self.job().preview()
        self.assertFalse(self.collected)

    def test_standard_worker_denies_independent_import(self):
        w=Worker({'hx000001':object()},label_for=lambda a:'demo')
        with self.assertRaises(Rejected):w.request('hx000001','codex_once',{'action':'commit'})

    def test_multiframe_zstd_and_index_legacy_flag(self):
        to_zstd(self.path)
        with sqlite3.connect(self.home/'state_5.sqlite') as c:
            c.execute("update threads set has_user_event=0,thread_source='user',tokens_used=1")
        c.close()
        n,_=candidates(self.home,BASE,'active')
        self.assertEqual((n['zstd'],n['user_tag_with_activity_only']),(1,1))
        self.assertEqual(self.process()['messages'],2)

    def test_concatenated_large_frame_and_corruption(self):
        import io
        from desktop.codex_zstd import ZstdRaw
        raw=os.urandom(800000)
        blob=compress(raw)+compress(b'')+compress(raw[:100])
        with io.BufferedReader(ZstdRaw(io.BytesIO(blob))) as stream:
            self.assertEqual(stream.read(),raw+raw[:100])
        for bad in (blob[:-2],blob+b'invalid', b''):
            with io.BufferedReader(ZstdRaw(io.BytesIO(bad))) as stream:
                with self.assertRaises(OSError):stream.read()

    def test_zstd_truncation_or_two_files_never_import(self):
        z=to_zstd(self.path)
        z.write_bytes(z.read_bytes()[:-1])
        with self.assertRaises(Blocked):self.job().preview()
        emit(self.path,lines(self.sid))
        with self.assertRaises(Blocked):self.job().preview()
        self.assertFalse(self.collected)

    def test_sidechat_and_wrong_store(self):
        add(self.home,attached_thread_parent_id=self.sid)
        n,_=candidates(self.home,BASE,'active')
        self.assertEqual(n['side_chats'],1)
        n,_=candidates(self.home,BASE,'active',store=self.home.parent)
        self.assertEqual(n['regular_unavailable'],1)

    def test_hidden_input_and_tool_output_do_not_become_messages(self):
        events=[lines(self.sid)[0],entry('event_msg',type='user_message',message=MARK),
          entry('event_msg',type='agent_message',message='private',channel='analysis'),
          entry('event_msg',type='agent_message',message='private',recipient='shell'),
          entry('response_item',type='function_call',arguments='private'),
          entry('response_item',type='message',role='developer',content=[dict(type='input_text',text='secret')])]
        emit(self.path,events)
        self.assertEqual(self.process()['messages'],1)
        self.assertNotIn('private',str(self.collected))


if __name__=='__main__':unittest.main(verbosity=2)
