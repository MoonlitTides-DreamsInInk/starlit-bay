"""Local request-scoped memory and auto grants. No desktop profile writes."""
from pathlib import Path
import re
import secrets
from .catalog import ROOM
from .daily_protocol12 import READ, WRITE, signature, workspace, recipe
from .errors import require, DeliveryError
from .link_local import DURATION


def preview(links, a, x):
    rule=x['rule']
    detail=dict(work=rule['daily'],config=recipe(links.local.home,x['channel'],rule),
                starts=x.get('starts',0),tools=x.get('tools',0),auto=x.get('auto',0))
    if rule.get('auto14'):
        detail.update(auto14=True,mode=rule['mode'],persistent=rule['persistent'],
                      capabilities=list(rule['tools']),last_seen=x.get('last_seen',0),
                      report=x.get('report'))
    remaining=0 if rule.get('persistent') else int(links._remaining(x))
    return dict(state='saved',alias=a,label=links.bus.base.labels[a],channel=x['channel'],
                mode=rule['mode'],sources=list(rule['sources']),memory=True,memory_write=rule['memory_write'],
                remember=True,remember_seconds=remaining,seconds=0,calls=x['calls'],
                code='',command='',args=[],daily=detail)


def bind(links,a,body):
    # Only the already authenticated desktop window can create the grant.
    require(a not in links.sessions,409,'请先核对或撤销已有接入。')
    require(body['confirm'] is True and type(body['memory_write']) is bool)
    try:
        work,identity=workspace(body['work'])
    except Exception:
        raise DeliveryError(400,'请选择实际存在的本地工作文件夹，避开根目录、链接和命令特殊字符。') from None
    for row in links.sessions.values():
        other=row['rule']
        require('daily' not in other or
                (other['folder_id']!=identity and Path(other['daily'])!=Path(work)),
                409,'该目录已有其他助手身份，请另选工作目录。')
    rule=dict(mode='read',memory=True,memory_write=body['memory_write'],sources=[],
              daily=work,folder_id=identity)
    if body.get('action')=='auto14':
        from .auto14 import configure
        configure(links,a,body,rule)
    channel=secrets.token_hex(16)
    lease=links._new(a,rule,120)
    try:
        if rule.get('auto14'):
            from .auto14 import capabilities
            rule['tools']=capabilities(links,lease,rule)
        # Reject non-runnable recipes before committing any local binding.
        recipe(links.local.home,channel,rule)
        row=dict(alias=a,channel=channel,key=secrets.token_hex(32),port=links.server.server_port,
                 rule=rule,signature=links._signature(lease),approved=links.wall())
        links.local.save(row)
    except Exception:
        raise DeliveryError(409,'未能建立日常绑定，请检查数据目录与应用文件。') from None
    finally:
        lease.close()
    links.sessions[a]=dict(state='saved',channel=channel,record=row,rule=rule,calls=0,
                           deadline=links.clock()+DURATION)


def _summary(lease, writable):
    raw=lease.call('memory_resume',{})
    quotas={'next_steps':2,'decisions':2,'core':1,'long':1,'recent':1,'instant':1}
    rows=[]
    for item in raw['items']:
        group=item['group']
        if not quotas.get(group):
            continue
        quotas[group]-=1
        rows.append(dict(group=group,topic=item.get('topic','')[:28],
                         title=item['title'][:48],text=item['text'][:144],
                         truncated=item['truncated'] or len(item['text'])>144 or len(item['title'])>48))
    return dict(alias=lease.alias,label=lease.bus.base.labels[lease.alias],items=rows,writable=writable)


def _source(lease,args):
    # Accept a live *memory* id/version, never an arbitrary document id or offset.
    require({'id','version'}<=args.keys()<={'id','version','topic'})
    with lease.bus.serial:
        items=lease.call('memory_resume', {k:args[k] for k in ('topic',) if k in args})['items']
        ref=next((x.get('source') for x in items if x.get('id')==args['id']
                  and x.get('version')==args['version'] and x['group']!='instant'),None)
        require(ref,409,'未找到该版本的有效出处，请先重读记忆。')
        result=lease.call('archive_context',dict(**ref,radius=0))
        require(result['status']=='live' and not result['historical'] and result['version']==ref['version'],409)
        return result


def _settle(lease):
    # A Stop signal carries no transcript here. Recheck the member's existing
    # organizer flag and stage only unambiguous, already archived sources.
    bus=lease.bus
    with bus.serial:
        lease.guard()
        bus._bound(lease.parts[ROOM],True)
        generation=bus.supervisor.generation
        result=bus.supervisor.invoke(lease.alias,'agent',dict(
            name='archive_write',daily12='settle12',arguments={}),timeout=15)
        if result['created']:
            bus.changes[lease.alias]+=1
        bus._bound(lease.parts[ROOM],True)
        require(bus.supervisor.generation==generation,503)
        lease.guard()
        return result


def _call(lease,writable,name,args):
    tools=list(READ+(WRITE if writable else ()))
    if name=='start12':
        require(not args)
        return _summary(lease,writable)
    if name=='settle12':
        require(not args and writable,403)
        return _settle(lease)
    require(name in tools,403,'该工具不在日常续接范围。')
    if name=='member_me':
        data=lease.call(name,args)
        return dict(alias=lease.alias,label=data['label'],version=data['version'],
                    synthetic=data['synthetic'],tools=tools,writable=writable)
    if name=='memory_resume':
        return lease.call(name,args)
    if name=='memory_source':
        return _source(lease,args)
    from .daily_memory12 import call
    return call(lease,name,args)


def dispatch(links,claim,body):
    require(set(body)=={'action','channel','at','nonce','name','arguments'}
            and type(body['at']) is int and abs(links.wall()-body['at'])<=30
            and type(body['nonce']) is str and re.fullmatch('[a-f0-9]{32}',body['nonce'])
            and type(body['channel']) is str and re.fullmatch('[a-f0-9]{32}',body['channel'])
            and type(body['name']) is str and type(body['arguments']) is dict,403)
    name=body['name']
    with links.lock:
        links._check()
        a=next((a for a,x in links.sessions.items() if x['channel']==body['channel']),None)
        require(a,403)
        x=links.sessions[a]
        rule=x['rule']
        record=x['record']
        require('daily' in rule and x['state']=='saved' and record and
                secrets.compare_digest(claim,signature(record,body)),403)
        try:
            require(workspace(rule['daily'])[1]==rule['folder_id'],403)
        except Exception:
            raise DeliveryError(403,'工作目录有变，请重新核对。') from None
        seen={k:v for k,v in x.get('recent',{}).items() if v>=links.wall()-30}
        require(claim not in seen and len(seen)<512,403)
        seen[claim]=body['at']
        x['recent']=seen
        # A separate short lease for each request. Multiple Codex windows can
        # be open at once and none can displace the principal of another one.
        lease=links._reopen(a,x)
        x.setdefault('inflight',set()).add(lease)
    try:
        if rule.get('auto14'):
            from .auto14 import call
            result=call(links,lease,rule,name,body['arguments'])
        else:
            result=_call(lease,rule['memory_write'],name,body['arguments'])
        with links.lock:
            links._check()
            require(links.sessions.get(a) is x and x['record'] is record and
                    links.local.valid(record) and links._signature(lease)==record['signature'],403)
            lease.guard()
            if rule.get('auto14'):
                x['last_seen']=int(links.wall()*1000)
                if name=='bay_report':
                    x['report']=dict(result)
            x['calls']+=1
            if name=='settle12':
                x['auto']=x.get('auto',0)+result['created']
            else:
                k='starts' if name=='start12' else 'tools'
                x[k]=x.get(k,0)+1
            signed=dict(nonce=body['nonce'],value=result)
            return dict(**signed,proof=signature(record,signed))
    finally:
        with links.lock:
            x['inflight'].discard(lease)
            lease.close()
