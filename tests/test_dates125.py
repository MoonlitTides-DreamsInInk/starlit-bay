# SPDX-License-Identifier: MPL-2.0
"""Synthetic calendar boundary, authority and paging checks. No live profile."""
import sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
import unittest

dev=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(dev/'platform'),str(dev/'tests'),str(dev)]
from desktop.dialog_tree import DialogTree,local_day,day_offsets,checked_range
from desktop.errors import DeliveryError
from desktop.member_memory120 import _View
from test_dialog_tree import fixture

class Calendar(unittest.TestCase):
    def test_local_boundaries_and_no_invented_days(self):
        before=datetime(2026,12,31,23,59,59).astimezone()
        after=before+timedelta(seconds=1)
        iso=lambda t:t.astimezone(timezone.utc).isoformat()
        lines=[dict(when=x) for x in ('14:40','',iso(before),iso(after),iso(after),'2027-02-29')]
        self.assertEqual(day_offsets(lines),{'2026-12-31':2,'2027-01-01':3})
        self.assertEqual(local_day('2028-02-29T08:00:00'),'2028-02-29')
        self.assertEqual(local_day('2026-02-29'),'')
        self.assertEqual(local_day(None),'')
    def test_checked_dates(self):
        self.assertEqual(checked_range(['2028-02-29']*2),('2028-02-29',)*2)
        for v in ([],False,None,'bad',['2026-01-01'],[1,2],['2026-01-01','2025-12-31'],
                  ['2026-02-29']*2,['2028-02-03T22:00']*2):
            with self.assertRaises(DeliveryError):checked_range(v)
    def tree(self):
        rows,docs=fixture()
        first,second,*rest=rows.values()
        for row in rows.values():
            lines=docs[row['id']]['lines']
            for x in lines:x['when']='2026-12-01T10:30:00'
            if row==second:
                for x in lines[17:]:x['when']='2026-12-06T10:30:00'
            if row['dialogName']=='侧聊同名' and lines[0]['text']=='灯塔-10-1':
                lines[0]['when']='2026-12-18T10:30:00'
            row['dayFirst']=day_offsets(lines)
        return DialogTree(rows),first,lambda row:docs[row['id']]
    def test_long_conversation_local_to_global(self):
        tree,first,read=self.tree()
        self.assertEqual(tree.days(first['id']),{'2026-12-01':0,'2026-12-06':417})
        hit,=tree.listing('',read,('2026-12-06',)*2)
        self.assertEqual((hit['index'],hit['preview']),(417,'灯塔-1-418'))
        page=tree.page(first,hit['index']//12*12,read,lambda *_:[])
        self.assertEqual(page['items'][9]['text'],hit['preview'])
        self.assertEqual((page['total'],page['next']),(5311,420))
        self.assertEqual(page['items'][8]['when'][:10],'2026-12-01')
    def test_gap_not_interpolated(self):
        tree,first,read=self.tree()
        self.assertFalse(tree.listing('',lambda _:self.fail('unrelated read'),('2026-12-02','2026-12-05')))
        self.assertFalse(tree.listing('灯塔-1-1',read,('2026-12-06',)*2))
        item,=tree.listing('合成项目 1',read,('2026-12-06',)*2)
        self.assertEqual(item['index'],417)
    def test_branch_only(self):
        tree,first,read=self.tree()
        item,=tree.listing('',read,('2026-12-18',)*2)
        self.assertEqual(item['parentTitle'],'合成项目 1')
        self.assertEqual(item['preview'],'灯塔-10-1')
        self.assertNotIn('2026-12-18',tree.days(first['id']))
    def test_delegated_calendar_has_no_ungranted_marks(self):
        v=object.__new__(_View)
        v.actor='observer';v.target='hx000001';v.lease=None
        v.calendar=True;v.span=('2026-01-01','2026-01-03');v.threaded=False
        rows={k:dict(id=k,version='v2',title=k,authors=['甲'],at=0,snippet='可见',
               dayFirst={'2026-01-0'+str(i+1):0}) for i,k in enumerate(['one','other','stale'])}
        v._originals=lambda:rows
        v.book=SimpleNamespace(data={'dialogs':[dict(viewer=v.actor,account=v.target,id=k,version=ver)
            for k,ver in [('one','v2'),('stale','v1')]]})
        def read(row):
            self.assertEqual(row['id'],'one')
            return {'lines':[{'text':'可见','who':'甲','when':'2026-01-01'}]}
        v._conversation=read
        result=v.dialogs({})
        self.assertEqual(result['days'],['2026-01-01'])
        self.assertEqual(result['total'],1)
        v.book.data['dialogs']=[]
        self.assertEqual(v.dialogs({})['days'],[])
if __name__=='__main__':unittest.main()
