"""Private documents, transcripts, decisions and actionable continuity. No chat collector."""
import time
from datetime import date
from searchindex import Index
import re
import hashlib
from bridge import Invalid, Changed, Unavailable, Vault, check, ID, LIMIT, n

MEMORY=('约定','待办','偏好','笔记')
KINDS=(*MEMORY,'原话','资料')
def clean(s, limit, *, exact=False):
    check(isinstance(s,str) and s.strip() and '\0' not in s and len(s)<=limit,'请核对必填项和字数。')
    s.encode('utf8')
    return s if exact else s.strip()

def excerpt(text,q=''):
    pos=text.casefold().find(q.casefold()) if q else 0
    at=max(0,pos-26)
    return ('…' if at else '')+text[at:at+122].replace('\r',' ').replace('\n',' ')+('…' if len(text)>at+122 else '')

def lines(x):
    if x['kind']=='原话':
        return x['lines']
    return [dict(who='',text=t) for t in x['text'].split('\n')]

def now():
    return int(time.time()*1000)

def finishable(item):
    return (item.get('daily12',{}).get('action')=='memory_checkpoint'
            and item.get('origin')=='agent' and item['kind']=='待办'
            and item['status']=='live' and not item.get('source') and item['number']==1)

class Archive:
    def __init__(self, client):
        self.features=frozenset(('archive-room','memory'))
        self.v=Vault(client)
        self.index=Index()
        self.rows={}
        self.current={}
        self.scope=None

    def _clear(self):
        self.index.close()
        self.index=Index()
        self.v.cache.clear()
        self.current={}
        self.rows={}
        self.scope=None

    def _item(self, rid, version=''):
        check(type(rid) is str and rid in self.rows,'未找到可读的档案。')
        row=self.rows[rid]
        if not version or row['latest']['id']==version:
            return self.v.read(self.scope,row)
        vs=self.v.versions(self.scope,row)
        v=next((v for v in vs if v['id']==version),None)
        check(v,'未找到该版本。')
        return self.v.read(self.scope,row,v)

    def visible_kind(self, kind):
        return ('memory' if kind in MEMORY else 'archive-room') in self.features

    def _status(self, item):
        if not self.visible_kind(item['kind']):
            return 'hidden'
        if item['status']=='paused':
            return 'paused'
        until=item.get('personal120',{}).get('until',0)
        if item['status']=='live' and until and now()>=until:
            return 'expired'
        ref=item.get('source')
        if ref:
            target=self.current.get(ref['id'])
            if not target or target['status']=='paused':
                return 'hidden'
            if self.rows[ref['id']]['latest']['id']!=ref['version']:
                return 'review'
        return item['status']

    def _reference(self, ref, allow_old):
        check('archive-room' in self.features,'请先启用档案室，再核对原文。')
        check(type(ref) is dict and set(ref)=={'id','version','index'} and
              type(ref['version']) is str and ID(ref['version']),'请重新选择出处。')
        src=self._item(ref['id'])
        check(src['kind'] in ('资料','原话') and self._status(src)=='live','出处已停用。')
        row=self.rows[ref['id']]
        if not allow_old and row['latest']['id']!=ref['version']:
            raise Changed('出处已经更新，请重新选定原文。')
        item=self._item(ref['id'],ref['version'])
        parts=lines(item)
        i=ref['index']
        check(type(i) is int and 0<=i<len(parts) and parts[i]['text'].strip(),'请选择一段确切的原文。')
        return dict(**ref,title=item['title'],kind=item['kind'],number=item['number'],**parts[i])

    def _summary(self,rid,q='',author='',parts=False):
        x=self.current[rid]
        row=self.rows[rid]
        status=self._status(x)
        if status=='hidden':return None
        snippet='' if status=='paused' else x['preview']
        match_count=0
        hit=0
        matches=[]
        if q or author and x['kind']=='原话':
            item=self._item(rid)
            for i,line in enumerate(lines(item)):
                if author and line['who'] and line['who']!=author:continue
                if q in line['text'].casefold() or q in line['who'].casefold():
                    if not match_count:
                        snippet=excerpt(line['text'],q)
                        hit=i
                    match_count+=1
                    if parts and len(matches)<60:matches.append(i)
        result=dict(id=rid,title=x['title'],kind=x['kind'],topic=x['topic'],status=status,
                    at=x['at'],number=x['number'],version=row['latest']['id'],etag=row['etag'],
                    snippet=snippet,index=hit,matches=match_count if q else 0,linked=bool(x.get('source')),
                    authors=x['authors'],origin=x.get('origin','manual'))
        if x.get('history_date'):result['history_date']=x['history_date']
        if x['kind']=='原话' and x.get('codex'):
            result['codex']=dict(x['codex'])
        if parts:result['parts']=matches
        return result

    def _list(self,q=''):
        check(isinstance(q,str) and len(q)<=100,'请将关键词缩短到 100 字以内。')
        items=[v for rid in self.current if (v:=self._summary(rid,q.strip()))]
        ordered=sorted(items,key=lambda i:i['at'],reverse=True)
        if any(item.get('codex') for item in ordered):
            from desktop.codex_groups import ordered_dialogs
            return ordered_dialogs(ordered)
        return ordered

    def _formed120(self,versions):
        # Return only first-save times for the visible page. File commits can be
        # later than the original save (notably after a portable restore).
        check(type(versions) is dict and 0<len(versions)<=20)
        times={}
        for rid,first in versions.items():
            check(type(first) is str and ID(first) and rid in self.current)
            current=self.current[rid]
            check(current['kind'] in MEMORY and self._status(current) not in ('hidden','paused'))
            initial=current if self.rows[rid]['latest']['id']==first else self._item(rid,first)
            times[rid]=initial.get('personal120',{}).get('created',initial['at'])
        return times

    def _changes120(self,rid):
        # Called after the live record's access and status were checked by _detail.
        # Compare immutable revisions inside the archive. Never return previous
        # bodies, hidden sources or the contents of a paused version in this feed.
        row=self.rows[rid]
        check(self.current[rid]['kind'] in MEMORY)
        history=[]
        prior=None
        for meta in reversed(self.v.versions(self.scope,row)):
            item=self.v.read(self.scope,row,meta)
            status=item['status']
            changes=[]
            if prior is not None:
                for key,label in (('title','标题'),('topic','主题'),('text','正文'),('source','出处')):
                    if item.get(key)!=prior.get(key):
                        changes.append(label)
                for key,label in (('until','有效期'),('source','来源说明')):
                    if item.get('personal120',{}).get(key)!=prior.get('personal120',{}).get(key):
                        changes.append(label)
                if status!=prior['status']:
                    action={'paused':'停用','done':'办结待办','pending':'待确认'}.get(status)
                    if prior['status']=='paused':action='恢复'
                    elif prior['status']=='done' and status=='live':action='重新打开待办'
                    elif prior['status']=='pending' and status=='live':action='确认生效'
                    changes.append(action or '状态')
            history.append(dict(version=meta['id'], at=item['at'], changes=changes, status=status))
            prior=item
        return history[::-1]

    def _detail(self,rid,version):
        item=self._item(rid)
        check(self._status(item) not in ('hidden','paused'),'这条档案或它的出处已停用。')
        row=self.rows[rid]
        x=self._item(rid,version)
        check(self._status(x) not in ('hidden','paused'),'该版本已停用。')
        src=x.get('source')
        # Only document content versions are navigable. Administrative state changes are separate.
        history=[]
        if x['kind']=='资料':
            for v in self.v.versions(self.scope,row):
                history.append(dict(id=v['id'],at=v['at']))
        related=[self._summary(i) for i,v in self.current.items()
                 if (v.get('source') or {}).get('id')==rid and self._status(v) not in ('paused','hidden')]
        return dict(**self._summary(rid),title_at_version=x['title'],display_number=x['number'],
                    selected=version or row['latest']['id'],history=history,related=related,
                    selected_status=self._status(x),selected_at=x['at'],selected_topic=x['topic'],
                    selected_personal=x.get('personal120'),
                    text=x.get('text',''),lines=x.get('lines',[]),filename=x.get('filename',''),
                    source=self._reference(src,True) if src and 'archive-room' in self.features else None,
                    sourceOffline=bool(src and 'archive-room' not in self.features))

    def _write(self,req,allow_fixture=False,agent=False,*,daily=None,personal=None,reviewed=None):
        op=req['op']
        key=req['key']
        check(type(key) is str and ID(key))
        base=None
        digest=hashlib.sha256(n.blob(req)).hexdigest()
        if op=='create':
            check(self.visible_kind(req.get('kind')), '未启用对应的模块。')
            for existing,row in self.rows.items():
                if row['name']==self.v.prefix+key+'.json':
                    first=self.current[existing]
                    if first['request']==digest:
                        return dict(id=existing,duplicate=True)
                    raise Changed('这次保存已经处理，请重新核对。')
            kind=req['kind']
            check(kind in KINDS)
            ref=req.get('source')
            if ref is not None:
                check(kind in MEMORY)
                self._reference(ref,False)
            item=dict(kind=kind,origin='agent' if agent else ('fixture' if allow_fixture else 'manual'),title=clean(req['title'],90),topic=clean(req.get('topic') or '未分类',28),
                      source=ref,number=1,status='pending' if ref else 'live')
            if kind=='原话':
                check(allow_fixture,'真实对话导入与采集均未开启。')
                check(type(req['lines']) is list and 0<len(req['lines'])<=400)
                if 'history_date' in req:
                    day=req['history_date']
                    check(type(day) is str and date.fromisoformat(day).isoformat()==day)
                    item['history_date']=day
                item['lines']=[dict(who=clean(line['who'],40),text=clean(line['text'],64000,exact=True),
                                    when=clean(line['when'],30)) for line in req['lines']]
            else:
                item['text']=clean(req['text'],LIMIT,exact=True)
                check(len(item['text'].encode('utf8'))<=LIMIT,'本体验版单篇文本上限为 1 MiB。')
                if kind=='资料':
                    item['filename']=clean(req.get('filename') or '正文.txt',128)
        else:
            rid=req['id']
            prior=self._item(rid)
            check(self.visible_kind(prior['kind']),'未启用对应的模块。')
            base=self.rows[rid]
            if prior['request']==digest:
                return dict(id=rid,duplicate=True)
            if base['etag']!=req['etag']:
                raise Changed('另一个窗口已经更新了这份档案，请先刷新。')
            item=prior.copy()
            status=self._status(item)
            check(status!='hidden','出处不可用。')
            if op=='pause':
                check(status!='paused')
                item.update(previous=item['status'],status='paused')
            elif op=='restore':
                check(status=='paused')
                item['status']=item.pop('previous')
            elif op=='confirm':
                check(status=='pending')
                item['status']='live'
            elif op in ('finish','undo'):
                check(item['kind']=='待办' and status==('live' if op=='finish' else 'done'))
                item['status']='done' if op=='finish' else 'live'
            elif op=='edit':
                check(item['kind']!='原话' and status in ('pending','live'))
                item.update(title=clean(req['title'],90),topic=clean(req.get('topic') or '未分类',28),
                            text=clean(req['text'],LIMIT,exact=True),number=prior['number']+1)
                check(len(item['text'].encode('utf8'))<=LIMIT,'本体验版单篇文本上限为 1 MiB。')
                if reviewed:
                    check(prior['kind'] in MEMORY and prior['title']==item['title'] and prior['topic']==item['topic'])
                    # The current source was already validated by _status.
                    # Accepting a revision is the confirmation for this version.
                    item['status']='live'
                elif item.get('source'):
                    item['status']='pending'
                if item['kind']=='资料' and req.get('filename'):
                    item['filename']=clean(req['filename'],128)
            elif op=='relink':
                check(status=='review')
                check(req['source']['id']==item['source']['id'])
                self._reference(req['source'],False)
                item.update(source=req['source'],status='pending')
            else:raise Invalid('操作不可用。')
        # The private marker comes from the worker adapter, never the supplied fields.
        # Even a pause/restore or manual undo returns control to the owner.
        item.pop('daily12',None)
        if daily is not None:
            item['daily12']=daily
        if personal is not None:
            item['personal120']=personal
        elif op=='edit' and 'personal120' in item:
            item['personal120']=dict(item['personal120'],source=(
                '所有者纠正' if reviewed=='owner_correction' else '本人修订'))
        item.update(at=now(),request=digest)
        result=self.v.commit(self.scope,item,key,base)
        return dict(id=result['id'],receipt=key[:10])

    def _load(self,write=False):
        try:scope,self.writable=self.v.scope(write)
        except (Unavailable,n.Refusal):
            self._clear()
            raise
        if self.scope is not None and self.scope!=scope:self._clear()
        self.scope=scope
        rows=self.v.inventory(scope)
        if self.rows is rows:return
        try:
            with self.index.db:
                for rid in self.current.keys()-rows.keys():
                    del self.current[rid]
                    self.index.drop(rid)
                for rid,row in rows.items():
                    if rid in self.rows and self.rows[rid]['etag']==row['etag']:continue
                    raw=self.v.read(scope,row)
                    summary={k:v for k,v in raw.items() if k not in ('text','lines')}
                    if 'lines' in raw:
                        summary.update(authors=list(dict.fromkeys(t['who'] for t in raw['lines'])),preview=excerpt(raw['lines'][0]['text']))
                        if raw['kind']=='原话':
                            from desktop.dialog_tree import day_offsets
                            summary['dayFirst']=day_offsets(raw['lines'])
                        if raw.get('codex'):
                            summary['dialogLength']=len(raw['lines'])
                            summary['dialogEnd']=raw['lines'][-1]['when']
                    else:
                        author={'agent':'助手','manual':'本人','fixture':'示例'}.get(raw.get('origin'),'本人')
                        summary.update(authors=[author],preview=excerpt(raw['text']))
                    self.current[rid]=summary
                    if raw['status']=='paused':self.index.drop(rid)
                    else:self.index.insert(rid,raw)
                self.rows=rows
                # Withdraw all derived records when their referenced document is no longer visible.
                for rid,x in self.current.items():
                    if self._status(x) in ('hidden','paused'):self.index.drop(rid)
                    elif rid not in self.index.rowids:self.index.insert(rid,self.v.read(scope,rows[rid]))
        except Exception:
            self._clear()
            raise

    def _brief(self, req):
        # Resolve a bounded handoff in a single inventory snapshot. No transcript
        # excerpts, source file bodies or inactive items enter the window context.
        pins,topic=req['pins'],req['topic']
        check(type(pins) is dict and type(topic) is str and len(topic)<=28)
        limits={'next_steps':5,'core':3,'decisions':5,'long':3,'recent':3}
        buckets={k:[] for k in limits}
        cutoff=now()-7*86400000
        for row in self._list():
            if row['status']!='live' or row['kind'] not in MEMORY:continue
            if topic and row['topic']!=topic:continue
            if row['origin']=='agent' and row['topic'] in ('助手工作笔记','助手工作待办'):continue
            layer=pins.get(row['version'])
            if row['kind']=='待办':group='next_steps'
            elif layer=='core':group='core'
            elif row['kind'] in ('约定','偏好'):group='decisions'
            elif layer=='long':group='long'
            elif row['at']>=cutoff:group='recent'
            else:continue
            if len(buckets[group])>=limits[group]:continue
            item=self._item(row['id'])
            text=item['text']
            out={k:row[k] for k in ('id','version','kind','topic','title')}
            out.update(group=group,text=text[:320],truncated=len(text)>320)
            if finishable(item):
                out['finishable']=True
            if item.get('source') and 'archive-room' in self.features:
                out['source']={k:item['source'][k] for k in ('id','version','index')}
            buckets[group].append(out)
        return dict(items=[entry for rows in buckets.values() for entry in rows])

    def execute(self, req, *, fixture=False, agent=False, reviewed=None):
        check(type(req) is dict and type(req.get('op')) is str)
        op=req['op']
        with self.v.lock:
            if op in ('organizer11','curate11','relink'):
                check(len(self.features)==2,'请启用档案室和记忆库。')
            if op in ('resume','brief11','confirm','finish','undo'):
                check('memory' in self.features,'请先启用记忆库。')
            if op=='history11' or req.get('folder'):
                check('archive-room' in self.features,'请先启用档案室。')
            if op=='organizer11':
                check(not (agent or fixture) and set(req)=={'op','enabled','revision'}
                      and type(req['enabled']) is bool and type(req['revision']) is str)
                revision=self.v.meta_write('organizer11',dict(enabled=req['enabled']),req['revision'])
                return dict(enabled=req['enabled'],revision=revision)
            if op in ('history11','curate11'):
                check(not (agent or fixture) and set(req)=={'op','action','args'}
                      and type(req['args']) is dict, '请核对整理请求。')
                choices=('preview','import') if op=='history11' else ('scan','stage')
                action=req['action']
                check(action in choices,'请核对整理操作。')
                self._load(action==choices[1])
                scope=self.scope
                if op=='history11':
                    from history11 import history as handler
                else:
                    from curate11 import curate as handler
                result=handler(self,action,req['args'])
                if action=='scan':
                    from organizer11 import policy
                    result['policy']=policy(self)
                if action=='import':
                    from organizer11 import after_save
                    after_save(self,result,[row['archive_id'] for row in result['receipts'] if row['status']=='imported'])
                if self.v.scope(action==choices[1])[0]!=scope:
                    raise Unavailable('授权已改变。')
                return result
            self._load(op not in ('list','read','resume','search','recall','brief11'))
            if op=='brief11':
                out=self._brief(req)
            elif op=='list':
                if 'formed120' in req:
                    check(not (agent or fixture))
                    out=dict(formed120=self._formed120(req['formed120']))
                else:
                    out=dict(items=self._list(),writable=self.writable)
                    if req.get('calendar125') is True:
                        check(not (agent or fixture) and 'archive-room' in self.features)
                        for r in out['items']:
                            if r['kind']=='原话' and r['status']=='live':
                                r['dayFirst']=self.current[r['id']].get('dayFirst',{})
                    if req.get('threaded') is True:
                        check(not (agent or fixture) and 'archive-room' in self.features)
                        from desktop.codex_labels import META,valid_names
                        rev,labels=self.v.meta_read(META)
                        check(not rev or valid_names(labels),'会话名称需要核对。')
                        for r in out['items']:
                            if not r.get('codex') or r['status']!='live':continue
                            summary=self.current[r['id']]
                            r.update(dialogLength=summary['dialogLength'],dialogEnd=summary['dialogEnd'],
                                     dialogName=labels.get('names',{}).get(r['codex']['thread'],''))
            elif op in ('search','recall'):
                out=self.index.search(self,req)
            elif op=='read':
                out=self._detail(req['id'],req.get('version',''))
                if req.get('changes120') is True:
                    check(not (agent or fixture))
                    out['changes120']=self._changes120(req['id'])
            elif op=='resume':
                data=[x for x in self._list() if x['status']=='live' and x['kind'] in MEMORY
                      and (x['topic']==req['topic'] if req.get('topic') else
                           not (x['origin']=='agent' and x['topic'] in ('助手工作笔记','助手工作待办')))]
                def pack(row):
                    item=self._item(row['id'])
                    return dict(id=row['id'],kind=item['kind'],title=item['title'],topic=item['topic'],
                                text=item['text'][:1600],truncated=len(item['text'])>1600,
                                source=item['source'] if 'archive-room' in self.features else None)
                out=dict(next_steps=[pack(x) for x in data if x['kind']=='待办'][:5],
                         decisions=[pack(x) for x in data if x['kind'] in ('约定','偏好')][:5])
            else:
                result=self._write(req,fixture,agent,reviewed=reviewed)
                if (not fixture and not agent and
                        (op=='create' and req.get('kind')=='资料' or
                         op=='edit' and self.current[req['id']]['kind']=='资料')):
                    from organizer11 import after_save
                    after_save(self,result,[result['id']])
                return result
            # Revalidate the bound principal and scope immediately before returning a view.
            if self.v.scope()[0]!=self.scope:
                raise Unavailable('授权已改变。')
            return out
