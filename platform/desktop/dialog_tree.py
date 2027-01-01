"""Desktop projection over *already authorized* transcript versions.

Only the original record/version/index triples are persistent. A visible page
may cross part boundaries. It never expands permission to another record.
"""
from collections import defaultdict
from datetime import datetime, date
import re

from .errors import require

_PAGE=12


def local_day(raw):
    """Calendar date on this computer. Never substitute the archive creation time."""
    if type(raw) is not str or not re.match(r'^\d{4}-\d\d-\d\d(?:[T ]|$)',raw):
        return ''
    try:
        instant=datetime.fromisoformat(raw)
        if instant.tzinfo is not None:
            instant=instant.astimezone()
        return instant.date().isoformat()
    except (ValueError,OverflowError,OSError):
        return ''


def day_offsets(lines):
    first={}
    for i,line in enumerate(lines):
        day=local_day(line.get('when'))
        if day:first.setdefault(day,i)
    return first


def checked_range(value):
    require(type(value) is list and len(value)==2)
    for d in value:
        require(type(d) is str and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',d))
        try:date.fromisoformat(d)
        except ValueError:require(False)
    require(value[0]<=value[1])
    return tuple(value)


def _title(row):
    return row.get('dialogName') or re.sub(r' · \d+/\d+$','',row['title'])


class DialogTree:
    def __init__(self,permitted):
        candidates=defaultdict(list)
        self.parts={}
        self.position={}
        self.parents={}
        self.partials=set()
        self.touched=[]
        for row in permitted.values():
            if row.get('codex'):
                candidates[row['codex']['thread']].append(row)
            else:
                self.parts[row['id']]=[row]
        roots={}
        sides={}
        for thread,seq in candidates.items():
            seq.sort(key=lambda r:r['codex']['part'])
            ref=seq[0]['codex']
            # An original snapshot has one common total. Later immutable
            # additions each close a new prefix without replacing that snapshot.
            if ref['total']>len(seq) or not all(
                       r['codex']['part']==i and r['codex']['total']==max(ref['total'],i)
                       and r['codex']['parent']==ref['parent'] and r['status']=='live'
                       and 1<=r['dialogLength']<=400 for i,r in enumerate(seq,1)):
                # Never concatenate across a gap, a paused record or an unconfirmed part.
                for row in seq:
                    self.parts[row['id']]=[row]
                    self.partials.add(row['id'])
                continue
            anchor=seq[0]['id']
            self.parts[anchor]=seq
            start=0
            for row in seq:
                self.position[row['id']]=(anchor,start)
                start+=row['dialogLength']
            if ref['parent']:
                sides[anchor]=ref['parent']
            else:
                roots[thread]=anchor
        self.parents={rid:roots[ref] for rid,ref in sides.items() if ref in roots}

    def locate(self,ref):
        """Leave the persisted citation untouched. Return a separate UI locator."""
        if ref['id'] not in self.position:return None
        anchor,base=self.position[ref['id']]
        row=self.parts[anchor][0]
        return dict(id=anchor,version=row['version'],index=base+ref['index'],title=_title(row))

    def days(self,rid):
        # Global indices include every earlier part. Do not interpolate gaps.
        first={}
        start=0
        for row in self.parts[rid]:
            for key,i in row.get('dayFirst',{}).items():
                first.setdefault(key,start+i)
            start+=row.get('dialogLength',0)
        return first

    def _result(self,rid,query,read,span=None):
        seq=self.parts[rid]
        head=seq[0]
        title=_title(head) if rid in self.position else head['title']
        item=dict(id=rid,version=head['version'],title=title,at=head['at'],speakers=head['authors'],
                  preview=head['snippet'],index=-1)
        if head.get('codex'):
            item.update(codex=True,incomplete=rid in self.partials,
                        lineCount=sum(r['dialogLength'] for r in seq),
                        lastAt=max(int(datetime.fromisoformat(r['dialogEnd']).timestamp()*1000) for r in seq))
        if rid in self.parents:
            item['parentTitle']=_title(self.parts[self.parents[rid]][0])
        title_match=not query or query in title.casefold()
        if not span and title_match:return item
        pos=0
        for row in seq:
            if span and not any(span[0]<=d<=span[1] for d in row.get('dayFirst',{})):
                pos+=row.get('dialogLength',0)
                continue
            for line in read(row)['lines']:
                day=local_day(line['when']) if span else ''
                if span and not span[0]<=day<=span[1]:
                    pos+=1
                    continue
                text=line['text']
                match=text.casefold().find(query)
                if title_match or match>=0 or query in line['who'].casefold():
                    start=max(0,match-25)
                    item.update(preview=('…' if start else '')+text[start:start+140],index=pos)
                    if span:item['hitDay']=day
                    return item
                pos+=1
        return None

    def listing(self,query,read,span=None):
        items={key:x for key in self.parts if (x:=self._result(key,query,read,span)) is not None}
        recent=lambda r:(r.get('hitDay',''),r.get('lastAt',r['at']),r['id'])
        if not query and not span:
            for side,root in self.parents.items():
                items[root].setdefault('sides',[]).append(items.pop(side))
            for item in items.values():
                if 'sides' in item:
                    item['sides'].sort(key=recent,reverse=True)
        # Search is flat so a child-only match is visible even with everything folded.
        return sorted(items.values(),key=recent,reverse=True)

    def page(self,row,offset,read,links):
        rid=row['id']
        require(rid in self.parts,409,'会话已变化，请刷新后重新查看。')
        seq=self.parts[rid]
        total=sum(r['dialogLength'] for r in seq)
        require(0<=offset<total,400,'原文位置已变化，请重新查找。')
        stop=min(total,offset+_PAGE)
        start=0
        rows=[]
        related=[]
        for part in seq:
            end=start+part['dialogLength']
            if offset<end and start<stop:
                doc=read(part)
                require(len(doc['lines'])==end-start,409,'原文位置已变化，请重新查找。')
                self.touched.append(dict(id=part['id'],version=part['version']))
                for i in range(max(start,offset),min(end,stop)):
                    line=doc['lines'][i-start]
                    rows.append(dict(index=i,who=line['who'],when=line['when'],text=line['text']))
                for link in links(part,doc):
                    index=link['index']+start
                    if offset<=index<stop:related.append(dict(link,index=index))
            start=end
            if start>=stop:break
        require(len(rows)==stop-offset,409,'会话内容需要刷新。')
        return dict(items=rows,total=total,next=stop if stop<total else None,related=related,
                    title=_title(row) if rid in self.position else row['title'],at=row['at'],
                    version=row['version'],codex=True,incomplete=rid in self.partials)
