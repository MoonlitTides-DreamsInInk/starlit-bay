# SPDX-License-Identifier: MPL-2.0
import sys, tempfile, unittest
from pathlib import Path
DEV=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(DEV/'platform'),str(DEV/'tests')]
from sample import *
from desktop.codex_index import candidates,inventory
from desktop.codex_import import OneShot,Blocked
from desktop.codex_groups import ordered_dialogs


class Sides(unittest.TestCase):
    def setUp(self):
        scratch=Path(tempfile.gettempdir()).resolve()
        assert scratch.resolve(strict=True)==scratch
        self.tmp=tempfile.TemporaryDirectory(dir=scratch,prefix='tree-')
        self.assertEqual(Path(self.tmp.name).resolve().parent,scratch)
        self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)/'sample'
        make_db(self.home)
        self.main,_=add(self.home)
        self.other,_=add(self.home)
        self.side,self.file=add(self.home,self.reply,attached_thread_parent_id=self.main)

    def reply(self,sid):
        events=lines(sid)
        events[0]['payload']['attached_thread_parent_id']=self.main
        events+=[entry('event_msg',type='user_message',message='海浪'),
                 entry('response_item',type='message',role='user',content=[dict(type='input_text',text='海浪')])]
        return events

    def test_side_id_never_selects_parent_implicitly(self):
        with self.assertRaises(Blocked):OneShot(None,self.home,BASE,'active',[self.side]).inspect_text()
        with self.assertRaises(Blocked):OneShot(None,self.home,BASE,'active',[self.side,self.other]).inspect_text()

    def test_current_and_orphan_excluded(self):
        orphan,_=add(self.home,attached_thread_parent_id=str(uuid.uuid4()))
        counts,r=inventory(self.home,BASE,self.main)
        self.assertEqual(set(r),{self.other})
        self.assertEqual((counts['side_of_current'],counts['side_unresolved']),(1,1))

    def test_tampered_header_rejected(self):
        events=self.reply(self.side)
        events[0]['payload']['attached_thread_parent_id']=self.other
        emit(self.file,events)
        out=OneShot(None,self.home,BASE,'active',[self.side,self.main]).inspect_text()
        self.assertEqual(out['excluded'],{'session_mismatch':1})

    def test_no_duplicate_parent_replay(self):
        out=OneShot(None,self.home,BASE,'active',[self.side,self.main]).inspect_text()
        self.assertEqual((out['eligible'],out['messages']),(2,3))

    def test_reparenting_between_preview_and_write_blocked(self):
        job=OneShot(lambda a,p:dict(state='new'),self.home,BASE,'active',[self.main,self.side,self.other])
        _,token=job.preview()
        with sqlite3.connect(self.home/'state_5.sqlite') as db:
            db.execute("update threads set attached_thread_parent_id=? where id=?",(self.other,self.side))
        db.close()
        with self.assertRaises(Blocked):job.apply(token)

    def test_only_authorized_anchor_is_visible(self):
        def row(i,k,p,n,at):
            return dict(id=i,at=at,title='same',codex=dict(thread=k,parent=p,part=n,total=2))
        root=row('A','root','',1,1)
        r2=row('B','root','',2,2)
        sub=row('C','side','root',1,9)
        sub2=row('D','side','root',2,10)
        separate=row('E','other','',1,5)
        rows=[sub2,sub,separate,r2,root]
        clean=[dict(id=x['id'],title=x['title'],at=x['at']) for x in rows]
        visible={x['id']:x for x in rows}
        items=ordered_dialogs(clean,visible)
        self.assertEqual(''.join(i['id'] for i in items),'EABCD')
        self.assertEqual(items[1]['sideCount'],1)
        self.assertEqual([i['parentId'] for i in items[3:]],['A','A'])
        self.assertNotIn('codex',str(items))
        self.assertEqual(ordered_dialogs(clean[:2],{i['id']:i for i in rows[:2]})[0]['title'],'same')
        self.assertNotIn('sideCount',ordered_dialogs(clean[-1:],{'A':root})[0])
        self.assertEqual(ordered_dialogs(clean[:1],visible)[0]['parentId'],'A')


if __name__=='__main__':unittest.main()
