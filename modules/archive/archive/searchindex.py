"""Per-member, ephemeral Chinese substring index. Never shared or written to disk."""
import re, sqlite3, datetime
from bridge import check, Invalid

def fragments(query):
    """Use intact phrases first. Short overlapping fragments support casual Chinese questions."""
    phrase=query.strip().casefold()
    terms={phrase:100}
    pieces=re.split(r'上次|上回|之前|怎么|什么|哪里|一下|当时|我们|记得|提到|说过|还有|哪[些个]|是|的|了|吗|呢|[\W_]+',phrase)
    for s in pieces:
        if len(s)>=2: terms.setdefault(s,10+min(20,len(s)))
    for s in pieces:
        for size in (3,2):
            for i in range(len(s)-size+1):
                w=s[i:i+size]
                if re.search('[\u3400-\u9fff]',w):
                    terms.setdefault(w,4 if size==3 else 2)
                if len(terms)>=36:break
    return list(terms.items())[:36]

def day(value):
    return datetime.datetime.fromtimestamp(value/1000).date().isoformat()

def date_range(req):
    a,b=req.get('from',''),req.get('to','')
    try:
        for item in (a,b):
            check(isinstance(item,str) and (not item or datetime.date.fromisoformat(item).isoformat()==item),'请选择有效日期。')
        check(not a or not b or a<=b,'结束日期不能早于开始日期。')
    except ValueError: raise Invalid('请选择有效日期。') from None
    return a,b

class Index:
    def __init__(self):
        self.db=sqlite3.connect(':memory:',check_same_thread=False)
        self.db.execute('PRAGMA temp_store=MEMORY')
        self.db.execute("CREATE VIRTUAL TABLE ft USING fts5(id UNINDEXED, title, topic, body, tokenize='trigram case_sensitive 1')")
        self.rowids={}
        self.written=0

    def close(self):
        self.db.close()

    def drop(self,rid):
        if rid in self.rowids:
            self.db.execute('DELETE FROM ft WHERE rowid=?',(self.rowids.pop(rid),))

    def insert(self,rid,x):
        self.drop(rid)
        if x['kind']=='原话':
            body='\x1e'.join(l['who']+'\x1f'+l['text'] for l in x['lines'])
        else:
            body=x['text']
        data=(rid,x['title'].casefold(),(x['topic']+'\x1f'+x['kind']).casefold(), body.casefold())
        self.rowids[rid]=self.db.execute('INSERT INTO ft VALUES (?,?,?,?)',data).lastrowid
        self.written+=1

    def find(self,needle):
        # Quoted phrases are literal. A short term cannot have any trigrams.
        if len(needle)<3:
            return self.db.execute('SELECT id FROM ft WHERE instr(title,?1) OR instr(topic,?1) OR instr(body,?1)',(needle,))
        return self.db.execute('SELECT id FROM ft WHERE ft MATCH ?',('"'+needle.replace('"','""')+'"',))

    def search(self,ar,req):
        q=req.get('q','')
        check(type(q) is str and len(q)<=100 and all(c>=' ' for c in q),'请输入最多 100 个字符的关键词。')
        q=q.strip()
        recall=req['op']=='recall'
        check(not recall or q,'请提供需要回想的内容。')
        start,end=date_range(req)
        limit=req.get('limit',8 if recall else 100)
        offset=req.get('offset',0)
        check(type(limit) is int and 1<=limit<=200 and type(offset) is int and 0<=offset<=10**7,'请核对分页范围。')
        for k in ('kind','topic','folder','author','status'):
            check(isinstance(req.get(k,''),str))
        folder=req.get('folder')
        if folder:
            import folders
            tree=folders.snapshot(ar)
            assigned=tree['links']
            if folder!='unsorted':
                accepted=folders.descendants(tree,folder)
        def allowed(rid,x):
            status=ar._status(x)
            if status in ('hidden','paused') or (recall and status!='live'):return False
            if req.get('status') and req['status']!=status:return False
            if req.get('topic') and req['topic']!=x['topic']:return False
            if req.get('kind')=='记忆':
                if x['kind'] in ('资料','原话'):return False
            elif req.get('kind') and req['kind']!=x['kind']:return False
            if req.get('author') and req['author'] not in x['authors']:return False
            if folder and (rid in assigned if folder=='unsorted' else assigned.get(rid) not in accepted):return False
            if start or end:
                stamp=x.get('history_date') or day(x['at'])
                if (start and stamp<start) or (end and stamp>end):return False
            return True
        eligible={i for i,x in ar.current.items() if allowed(i,x)}
        score={}
        chosen={}
        if q:
            for term,weight in (fragments(q) if recall else [(q.casefold(),1)]):
                for (rid,) in self.find(term):
                    if rid not in eligible:continue
                    x=ar.current[rid]
                    # A speaker restriction applies to the matching turn, not just its conversation.
                    if req.get('author') and x['kind']=='原话':
                        if not any(l['who']==req['author'] and (term in l['text'].casefold() or term in l['who'].casefold())
                                   for l in ar._item(rid)['lines']):continue
                    score[rid]=score.get(rid,0)+weight*(2 if term in x['title'].casefold() else 1)
                    if rid not in chosen or len(term)>len(chosen[rid]):
                        chosen[rid]=term
        else:score=dict.fromkeys(eligible,1)
        ordered=sorted(score,key=lambda rid:(score[rid],ar.current[rid]['at'],rid),reverse=True)
        hits=[]
        for rid in ordered[offset:offset+limit]:
            row=ar._summary(rid,chosen.get(rid,''),req.get('author',''),bool(req.get('parts')))
            if row:
                if req.get('parts') and q:row['term']=chosen.get(rid,'')
                hits.append(row)
        return dict(items=hits,total=len(ordered),offset=offset,limit=limit,more=offset+limit<len(ordered))
