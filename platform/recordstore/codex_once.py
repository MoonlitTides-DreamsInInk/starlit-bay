"""Private Codex transcript ingestion. This operation is never a desk or agent op."""
from datetime import datetime
import re
from bridge import Changed, check, n
from records import clean

HEX = re.compile('[a-f0-9]{64}').fullmatch


def _labels(ar,alias,action,part):
    """Keep only a current display name. One-off title recovery remains immutable."""
    from desktop.codex_labels import META,FORMAT,valid_names
    check(valid_names(part))
    names=part['names']
    with ar.v.lock:
        scope,_=ar.v.scope(True)
        present={r['name'] for r in ar.v.inventory(scope).values()}
        for ref in names:
            anchor=n.hashof(['codex-private/1',alias,ref,1])[:32]
            check(ar.v.prefix+anchor+'.json' in present,'未找到已归档的会话。')
        rev,prior=ar.v.meta_read(META)
        check(not rev or valid_names(prior))
        old=prior.get('names',{})
        if action!='names_sync' and any(k in old and old[k]!=name for k,name in names.items()):
            raise Changed('已有会话名称不同，未覆盖。')
        count=sum(old.get(k)!=value for k,value in names.items())
        if not count:
            return dict(state='existing',matched=len(names),missing=0)
        merged=dict(format=FORMAT,names={**old,**names})
        check(valid_names(merged) and len(n.blob(merged))<=384*1024)
        if action=='names_check':
            return dict(state='new',matched=len(names),missing=count)
        check(action in ('names_commit','names_sync') and ar.v.scope(True)[0]==scope)
        revision=ar.v.meta_write(META,merged,rev)
        check(ar.v.meta_read(META)==(revision,merged),'请核对会话名称的保存结果。')
        return dict(state='created',matched=len(names),added=count)


def _outline(ar,alias,part,human,provider):
    """Compare immutable prefixes without disclosing any dialogue to the caller."""
    from desktop.codex_source import digest
    check(type(part) is dict and set(part)=={'source','parent'} and HEX(part['source'])
          and (not part['parent'] or HEX(part['parent'])))
    rows=[]
    with ar.v.lock:
        scope,_=ar.v.scope(True)
        files={x['name']:x for x in ar.v.inventory(scope).values()}
        who={'user':clean(human,40),'assistant':clean(ar._owner_label,40)}
        for i in range(1,100000):
            key=n.hashof(['codex-private/1',alias,part['source'],i])[:32]
            row=files.get(ar.v.prefix+key+'.json')
            if not row:break
            record=ar.v.read(scope,row)
            link=record.get('codex',{})
            check(record['kind']=='原话' and record['status']=='live' and
                  record['topic']==provider and link.get('thread')==part['source'] and link.get('parent')==part['parent']
                  and link.get('part')==i and link['total']>=i)
            rows.append((len(record['lines']),digest(record['lines']),link['total']))
        return dict(parts=rows,who=who)


def import_part(ar, alias, data):
    check('archive-room' in ar.features and getattr(ar, '_owner_label', None)
          and re.fullmatch(r'hx[0-9]{6}',alias))
    check(set(data)-{'provider'}=={'action','human','part'})
    provider=data.get('provider','Codex')
    check(provider in ('Codex','DSH') or re.fullmatch('[a-z][a-z0-9-]{1,31}',provider))
    if data['action']=='anchors':
        part=data['part']
        check(type(part) is dict and set(part)=={'refs'} and type(part['refs']) is list
              and 0<len(part['refs'])<=1024 and all(type(t) is str and HEX(t) for t in part['refs']))
        with ar.v.lock:
            scope,_=ar.v.scope(False)
            entries={v['name'] for v in ar.v.inventory(scope).values()}
            return dict(present=[t for t in part['refs'] if
                      ar.v.prefix+n.hashof(['codex-private/1',alias,t,1])[:32]+'.json' in entries])
    if data['action']=='outline':
        return _outline(ar,alias,data['part'],data['human'],provider)
    if data['action'] in ('names_check','names_commit','names_sync'):
        return _labels(ar,alias,data['action'],data['part'])
    check(data['action'] in ('check','commit'))
    p = data['part']
    check(type(p) is dict and set(p)=={'source','parent','batch','number','total','lines'})
    check(p['parent']=='' or (HEX(p['parent']) and p['parent']!=p['source']))
    check(HEX(p['source']) and HEX(p['batch']) and type(p['number']) is int
          and type(p['total']) is int and 1 <= p['number'] <= p['total'] <= 99999)
    check(type(p['lines']) is list and 1 <= len(p['lines']) <= 400)
    # Neither identity, personal namespace nor on-disk name comes from the JSONL.
    who = {'user':clean(data['human'],40), 'assistant':clean(ar._owner_label,40)}
    lines = []
    for x in p['lines']:
        check(type(x) is dict and set(x)=={'text','role','when'} and x['role'] in who)
        when = clean(x['when'],30,exact=True)
        check(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z',when))
        datetime.fromisoformat(when)
        lines.append(dict(who=who[x['role']],when=when,text=clean(x['text'],64000,exact=True)))
    day = lines[0]['when'][:10]
    name = provider+' · '+lines[0]['when'][:16].replace('T',' ')+' UTC'
    if p['total']>1:
        name += ' · %d/%d'%(p['number'],p['total'])
    # Stable across retries and namespace remaps. A changed transcript must
    # not acquire another name or overwrite the accepted snapshot.
    key = n.hashof(['codex-private/1',alias,p['source'],p['number']])[:32]
    stamp = n.hashof(['codex-private/1',alias,p,who])
    link = dict(thread=p['source'],parent=p['parent'],part=p['number'],total=p['total'])
    item = dict(kind='原话', origin='manual', topic=provider, title=name, source=None, codex=link,
                number=1, status='live', history_date=day, lines=lines, request=stamp)
    check(len(n.blob(item)) <= 900*1024)
    with ar.v.lock:
        scope, writable = ar.v.scope(data['action']=='commit')
        check(writable, '当前档案只读。')
        filename = ar.v.prefix+key+'.json'

        def lookup():
            found = [r for r in ar.v.inventory(scope).values() if r['name']==filename]
            check(len(found)<=1)
            if not found:
                return None
            actual = ar.v.read(scope, found[0])
            if {k:v for k,v in actual.items() if k!='at'} != item:
                raise Changed('原话或状态与先前版本有差异，未覆盖。')
            return found[0]['id']

        rid = lookup()
        if rid is not None:
            return dict(state='existing', id=rid)
        if data['action']=='check':
            return dict(state='new')
        if p['parent']:
            anchor=n.hashof(['codex-private/1',alias,p['parent'],1])[:32]
            matching=[r for r in ar.v.inventory(scope).values()
                      if r['name']==ar.v.prefix+anchor+'.json']
            check(len(matching)==1,'请先确认对应的主对话。')
            root=ar.v.read(scope,matching[0])
            ref=root.get('codex',{})
            check(root['kind']=='原话' and root['status']=='live' and root.get('topic')==provider and ref.get('thread')==p['parent']
                  and ref.get('part')==1 and ref.get('parent')=='','无法核对主对话。')
        # Derive "at" from the event so a retry produces byte-identical content.
        at = int(datetime.fromisoformat(lines[0]['when']).timestamp()*1000)
        result = ar.v.commit(scope,dict(item,at=at),key)
        receipt = ar.v.c.receipt('files',key,scope=scope)
        check(receipt==result and lookup()==result['id'], '请核对档案写入回执。')
        return dict(state='created',id=result['id'])
