# SPDX-License-Identifier: MPL-2.0
"""Synthetic old archives, using no real profile, secrets or stored transcripts."""
from pathlib import Path
import sys,unittest,tempfile,sqlite3,hashlib
dev=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(dev/'platform'),str(dev/'tests'),str(dev)]
from desktop.dialog_tree import DialogTree
from desktop.codex_labels import selected_names,valid_names,FORMAT
from desktop.codex_source import digest,Blocked
from desktop.errors import DeliveryError
from sample import add, make_db, BASE


def fixture():
    rows={}
    docs={}
    def put(thread,parent,total,title):
        h=digest(['t',thread])
        n=(total+399)//400
        for i in range(n):
            count=min(total-400*i,400)
            key=digest([thread,i])[:32]
            lines=[dict(who='合成甲',when='2026-12-12T01:02:03.000000Z',
                        text='灯塔-%d-%d'%(thread,400*i+k+1)) for k in range(count)]
            rows[key]=dict(id=key,version=digest([key])[:32],at=10+thread,status='live',snippet=lines[0]['text'],
                           authors=['甲'],title='Codex · 2027 · %d/%d'%(i+1,n),dialogName=title,
                           dialogEnd=lines[-1]['when'],dialogLength=len(lines),
                           codex=dict(thread=h,parent=digest(['t',parent]) if parent else '',part=i+1,total=n))
            docs[key]=dict(lines=lines)
    for i in range(1,10):put(i,None,400*13+111 if i==1 else 150,'合成项目 '+str(i))
    for i in range(10,29):put(i,1 if i<=15 else 2,37 if i==10 else 26,'侧聊同名')
    return rows,docs


class TreeCase(unittest.TestCase):
    def setUp(self):
        self.rows,self.docs=fixture()
        self.tree=DialogTree(self.rows)
        self.read=lambda row:self.docs[row['id']]
        self.empty=lambda row,d:[]
        self.head,self.second=list(self.rows.values())[:2]

    def test_same_size_as_import(self):
        self.assertEqual((len(self.rows),sum(r['dialogLength'] for r in self.rows.values())),(41,7016))
        roots=self.tree.listing('',lambda row:self.fail('no body needed'))
        self.assertEqual(len(roots),9)
        self.assertEqual(sorted(len(r['sides']) for r in roots if r.get('sides')),[6,13])
        self.assertEqual({r['id'] for g in roots for r in g.get('sides',[])},set(self.tree.parents))
        self.assertEqual(len(self.tree.listing('同名',self.read)),19)
        self.assertEqual(len(self.tree.listing('合成项目 1',self.read)),1)
        self.assertNotIn('thread',str(roots))

    def test_citation_and_search(self):
        found,=self.tree.listing('灯塔-1-401',self.read)[:1]
        self.assertEqual(found['id'],self.head['id'])
        self.assertEqual(found['index'],400)
        pos=self.tree.locate(dict(id=self.second['id'],index=0))
        self.assertEqual(pos['id'],self.head['id'])
        self.assertEqual(pos['index'],400)
        result=self.tree.page(self.head,396,self.read,lambda r,d:[dict(index=0,id='memo')])
        self.assertEqual(result['total'],5311)
        self.assertEqual(result['items'][4]['text'],'灯塔-1-401')
        self.assertEqual(result['related'],[dict(index=400,id='memo')])
        self.assertEqual(result['next'],408)
        self.assertEqual(len(self.tree.touched),2)
        match,=self.tree.listing('灯塔-12-17',self.read)
        self.assertEqual(match['parentTitle'],'合成项目 1')
        self.assertEqual(match['index'],16)

    def test_read_page_by_page(self):
        offset=0
        all_lines=[]
        while offset is not None:
            p=self.tree.page(self.head,offset,self.read,self.empty)
            all_lines.extend(x['text'] for x in p['items'])
            offset=p['next']
        self.assertEqual(all_lines,['灯塔-1-%d'%i for i in range(1,5312)])
        with self.assertRaises(DeliveryError):self.tree.page(self.head,5311,self.read,self.empty)

    def test_gap_and_non_codex(self):
        del self.rows[self.second['id']]
        self.rows['legacy']=dict(id='legacy',title='普通对话',snippet='正常',authors=[],at=12345,version='v')
        tree=DialogTree(self.rows)
        self.assertNotIn(self.head['id'],tree.position)
        self.assertIsNone(tree.locate(dict(id=self.head['id'],index=4)))
        self.assertEqual(tree.page(self.head,396,self.read,self.empty)['total'],400)
        self.assertIn('普通对话',[r['title'] for r in tree.listing('',self.read)])
        self.assertFalse(any(r.get('parentTitle')=='合成项目 1' for r in tree.listing('',self.read)))
        self.assertTrue(any(r.get('incomplete') for r in tree.listing('',self.read)))

    def test_names_only(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td).resolve(strict=True)/'fake'
            make_db(home)
            a,_=add(home,None)
            b,_=add(home,None,attached_thread_parent_id=a)
            other,_=add(home,None)
            with sqlite3.connect(home/'state_5.sqlite') as c:
                c.execute('alter table threads add column name text')
                c.execute('alter table threads add column title text')
                c.execute("update threads set title='never select this'")
                c.executemany("update threads set name=? where id=?",[('主对话',a),('侧聊',b),('忽略',other)])
            c.close()
            data=selected_names(home,BASE,{a:'',b:a},'active')
            self.assertTrue(valid_names(data))
            self.assertEqual(set(data['names'].values()),{'主对话','侧聊'})
            for p,x in [({a:'',b:''},'active'),({b:a},'active'),({a:''},a)]:
                with self.assertRaises(Blocked):selected_names(home,BASE,p,x)
            with sqlite3.connect(home/'state_5.sqlite') as c:c.execute('update threads set name=NULL where id=?',(b,))
            c.close()
            with self.assertRaises(Blocked):selected_names(home,BASE,{a:'',b:a},'active')
            for name in ('','\u202eabc','甲\n乙','A'*241,'token=123456789'):
                self.assertFalse(valid_names(dict(format=FORMAT,names={digest([1]):name})))

if __name__=='__main__':unittest.main()
