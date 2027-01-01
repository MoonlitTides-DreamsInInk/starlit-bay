# SPDX-License-Identifier: MPL-2.0
"""Data-only checks for the in-service owner import."""
from pathlib import Path
import sys,os,tempfile,unittest
if sys.platform != 'win32':
    raise unittest.SkipTest('Windows local drive and source binding checks')
from threading import Event
from unittest.mock import patch

dev=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(dev/'platform'),str(dev/'tests'),str(dev)]
from desktop.codex_live import additions,LiveSelection,Blocked,digest,ref
from desktop.codex_source import parts
from desktop.codex_labels import selected_names
from sample import BASE,make_db,add
from contextlib import closing
import sqlite3

class Live(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory(prefix='selection-')
        self.addCleanup(td.cleanup)
        self.home=Path(td.name).resolve(strict=True)/'profiles'
        make_db(self.home)
        self.human={'user':'合成甲','assistant':'合成乙'}
        self.lines=[dict(text='海岸观测'+str(n),role='user' if n%2==0 else 'assistant',
                       when='2026-11-10T18:00:00.000000Z') for n in range(900)]
    def seal(self,lines,total):
        return len(lines),digest([dict(text=l['text'],who=self.human[l['role']],when=l['when']) for l in lines]),total
    def changed(self,parts):
        def req(method,data):
            if method=='check':
                return dict(state='existing')
            self.assertEqual(method,'outline')
            return dict(parts=parts,who=self.human)
        return req
    def raw(self,lines):
        return [dict(source=digest(['a']),parent='',number=i+1,total=(len(lines)+399)//400,
                     lines=lines[j:j+400]) for i,j in enumerate(range(0,len(lines),400))]
    def test_append_is_independent_of_first_cut_and_retry(self):
        prior=[self.seal(self.lines[:400],2),self.seal(self.lines[400:476],2)]
        extra,n=additions(self.changed(prior),self.raw(self.lines))
        self.assertEqual((n,len(extra)),(2,2))
        self.assertEqual([(p['number'],p['total'],len(p['lines'])) for p in extra],[(3,3,400),(4,4,24)])
        self.assertEqual(extra[0]['lines']+extra[1]['lines'],self.lines[476:])
        prior.extend(self.seal(p['lines'],p['total']) for p in extra)
        self.assertEqual(additions(self.changed(prior),self.raw(self.lines)),([],4))
    def test_history_never_overwritten(self):
        prior=[self.seal(self.lines[:230],1)]
        edited=[*self.lines]
        edited[0]=dict(edited[0],text='被修改')
        for sample in [edited,self.lines[:180]]:
            with self.assertRaisesRegex(Blocked,'prefix_changed'):
                additions(self.changed(prior),self.raw(sample))
    def test_incomplete_upload_needs_same_boundaries(self):
        existing=[self.seal(self.lines[:400],3)]
        remaining,n=additions(self.changed(existing),self.raw(self.lines))
        self.assertEqual((n,len(remaining)),(1,2))
        with self.assertRaisesRegex(Blocked,'prefix_changed'):
            additions(self.changed(existing),self.raw(self.lines[:799]))
    def test_cancellation_within_single_log(self):
        sid,file=add(self.home)
        calls=[]
        def cancel():
            calls.append(1)
            if len(calls)==2:raise Blocked('cancelled')
        with self.assertRaisesRegex(Blocked,'cancelled'):
            parts(self.home,sid,(file,False,'vscode',''),BASE,checkpoint=cancel)
        self.assertEqual(len(calls),2)
    def test_approved_interactive_origins_only(self):
        with closing(sqlite3.connect(self.home/'state_5.sqlite')) as c:
            c.execute('ALTER TABLE threads ADD COLUMN name text')
            c.commit()
        ids={}
        for kind in ['vscode','cli','appserver','app_server','desktop']:
            sid,_=add(self.home,None,source=kind,name='潮汐'+kind)
            ids[sid]=''
        labels=selected_names(self.home,BASE,ids,'',optional=True)
        self.assertEqual(set(labels['names']),{ref(i) for i in ids})
        with self.assertRaises(Blocked):selected_names(self.home,BASE,ids,'')
        sid,_=add(self.home,None,source='automation',name='私密')
        with self.assertRaises(Blocked):selected_names(self.home,BASE,{sid:''},'',optional=True)
    def test_invalid_or_unstable_roots(self):
        for value in [r'.\temp','X:\\',r'\\example\share\folder',r'X:\folder\..\other','odd:stream']:
            with self.assertRaisesRegex(Blocked,'invalid_root'):
                LiveSelection(self.home,self.home,value,'',lambda event:None,Event())
if __name__=='__main__':unittest.main()
