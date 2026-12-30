"""Business operations in the archive worker. Argument schemas belong to the base."""
import datetime, hashlib, re
from desktop.archive_contract110 import valid

def operation(ar,key):
    # Agent request IDs live in their own per-member domain, separate from GUI keys.
    return hashlib.sha256(('archive-agent/1/'+ar.v.ns+'/'+key).encode()).hexdigest()[:32]

def selected(record, names):
    return {k:record[k] for k in names.split() if k in record}

def bounded_context(record, index, radius):
    from bridge import check
    from records import lines
    check(record['kind'] in ('原话','资料'),'请使用原话或资料的档号。')
    parts=lines(record)
    check(index<len(parts),'位置超出原文。')
    results=[]
    for pos in range(max(index-radius,0),min(len(parts),index+radius+1)):
        part=parts[pos]
        row=selected(part,'who when')
        row.update(index=pos,text=part['text'][:4096],truncated=len(part['text'])>4096)
        results.append(row)
    return dict(index=index,count=len(parts),lines=results)

def read(ar,a,around):
    from bridge import check
    record=ar.execute(dict(op='read',id=a['id'],version=a.get('version','')))
    version=record['selected']
    historical=version!=record['version']
    check(not historical or record['kind']=='资料','只支持查阅资料的历史版本。')
    out=selected(record,'id kind status origin')
    out.update(version=version,title=record['title_at_version'],historical=historical,number=record['display_number'])
    if around:
        out.update(bounded_context(record,a['index'],a.get('radius',2)))
        return out
    offset=a.get('offset',0)
    out.update(topic=record['topic'],offset=offset)
    if record['kind']=='原话':
        out.update(bounded_context(record,offset,0))
        out['next_offset']=offset+1 if offset+1<out['count'] else None
    else:
        body=record['text']
        check(offset<len(body),'位置超出原文。')
        out.update(text=body[offset:offset+8192],next_offset=offset+8192 if offset+8192<len(body) else None)
    if record.get('source'):
        out['source']=selected(record['source'],'id version index title kind number')
    return out

def search(ar,args,recall):
    from bridge import check,Invalid
    args=dict(args)
    for field in ('from','to'):
        if field in args:
            try:datetime.date.fromisoformat(args[field])
            except ValueError:raise Invalid('日期无效。') from None
    check('from' not in args or 'to' not in args or args['from']<=args['to'],'日期范围无效。')
    args.setdefault('limit',4 if recall else 10)
    result=ar.execute(dict(op='recall' if recall else 'search',**args))
    rows=[selected(row,'id title kind topic snippet version at index matches origin status history_date') for row in result['items']
          if row['status'] not in ('hidden','paused') and (not recall or row['status']=='live')]
    return dict(items=rows[:args['limit']],total=result.get('total',len(rows)))

def request_for(ar,name,a,scope,writable):
    from bridge import check
    if name=='archive_me':
        from profiles import dispatch as profile
        info=profile(ar,{'op':'profile_get'})
        fields=info.get('fields',{})
        return dict(member=ar.v.member,label=info['label'],nickname=fields.get('nickname',''),
                    role=fields.get('role',''),visibility='private',writable=writable,synthetic=not getattr(ar,'_owner_label',None))
    if name=='archive_current':
        result=ar.execute(dict(op='resume',**a))
        return dict(next_steps=result['next_steps'][:5],decisions=result['decisions'][:5])
    if name in ('archive_search','archive_recall'):
        return search(ar,a,name=='archive_recall')
    if name in ('archive_read','archive_context'):
        return read(ar,a,name=='archive_context')
    key=operation(ar,a['request_id'])
    if name=='archive_receipt':
        receipt=ar.v.c.receipt('files',key,scope=scope)
        return dict(request_id=a['request_id'],confirmed=True,id=receipt['id'])
    check(name=='archive_write' and writable,'当前没有写入权限。')
    check(a['kind'] in ('待办','笔记') or 'source' in a,'偏好与约定需绑定获准的原话或资料。')
    req=dict(op='create',key=key,**selected(a,'kind title topic text source'))
    result=ar.execute(req,agent=True)
    return dict(id=result['id'],request_id=a['request_id'],duplicate=result.get('duplicate',False),
                requires_confirmation='source' in a,confirmed_write=True)

def dispatch(ar,request):
    """Called only by the loopback host with a pre-bound Archive. Recheck after every call."""
    from bridge import check,Unavailable
    if type(request) is dict and 'daily12' in request:
        from daily_record12 import dispatch as daily
        return daily(ar, request)
    check(valid(request),'工具名称或参数不符合档案室约定。')
    name=request['name']
    with ar.v.lock:
        scope,writable=ar.v.scope(name=='archive_write')
        result=request_for(ar,name,request['arguments'],scope,writable)
        if ar.v.scope()[0]!=scope:
            raise Unavailable('授权有变化，请重新连接。')
        return result
