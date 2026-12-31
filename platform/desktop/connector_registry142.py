"""Per-device connector lifecycle. Only the host can prepare local files.
No downloadable instructions, command paths, credentials or message text in the registry.
"""
# SPDX-License-Identifier: MPL-2.0
import copy
import hashlib
import secrets
import time
from . import cap121
from .errors import require

# Versions belong to the adapter contract, not the desktop or module bundles.
BASE='1.0.0'
OBSERVER='1.1.0'
LATEST='1.2.0'
SUPPORTED=(BASE,OBSERVER,LATEST)
API='bay.connector/1'
TOOLS=('bay_connector_updates','bay_connector_seen','bay_connector_manage')
INTERNAL=('connector142_stage','connector142_begin','connector142_witness','connector142_finish',
          'connector142_ping','connector142_failure','native143_attach')
ACTIONS=('prepare','activate','rollback','verify')
FEED='connector-inbox-v1'
NOTICE={
    'zh':'Codex、DSH 可选主动收件。须由所有者另行允许，原配置继续只看数量。通用 MCP 保留按需连接。',
    'en':'Optional delivery for Codex and DSH requires owner approval. Existing connectors continue to work. Generic MCP remains on demand.'}

def schema(m):
    m.SCHEMAS.update({
        'bay_connector_updates':('查看本设备的连接器版本、通知和回退状态。No message content.',m.fields()),
        'bay_connector_seen':('只确认本设备当前版本的更新提示，不安装或批准权限。',m.fields(notice=dict(type='string',maxLength=80))),
        'bay_connector_manage':('仅维护已登录的本机设备。prepare 生成独立文件，verify 自检，activate 启用已核验版本，rollback 回退。不会改动宿主设置。只在私有端调用。',m.agents.obj(dict(
            action=dict(type='string',enum=list(ACTIONS)),template=dict(type='string',enum=list(cap121.TEMPLATES)),
            version=dict(type='string',enum=list(SUPPORTED))), 'action','template','version'))})
    m.READS.add('bay_connector_updates')

def validate(args):
    require(type(args) is dict and set(args)=={'template','version','action'} and
            args['template'] in cap121.TEMPLATES and args['version'] in SUPPORTED
            and not (args['template']=='mcp' and args['version']==LATEST)
            and args['action'] in ACTIONS,400,'请核对模板、版本和操作。')

def get(d):
    return d.get('connector142',{})

def features(service,d):
    # Only module availability and the authorized public interface surface.
    # No private text or guide text becomes the content of a notice.
    result=[]
    if service._active(d['id']):
        if 'archive-room' in d['scopes']:
            if service.bus.supervisor.online:result.append('archive-room')
            if service.bus.supervisor.available('memory'):result.append('memory')
        for name in ('exchange','collaboration'):
            if name in d['scopes'] and service.bus.suite.slots[name].status=='enabled':result.append(name)
    return result

def notice(service,d):
    view='|'.join((FEED,LATEST,d['id'],*features(service,d)))
    return hashlib.sha256(view.encode()).hexdigest()[:24]+'-'+str(get(d).get('sequence',1))

def eligible(d):
    c=get(d)
    return bool(c.get('template') in ('codex','dsh') and c.get('version')==LATEST and
                set(d['scopes']).intersection(('exchange','collaboration')))

def attached(service,d,instance=None):
    rx=service.receivers143.get(d['id'])
    return bool(rx and rx[1]>time.monotonic() and (instance is None or rx[0]==instance))

def active(service,d):
    c=get(d)
    return service._active(d['id']) and eligible(d) and c.get('native143') is True and not c.get('paused')

def summary(service,d):
    c=get(d)
    ver=c.get('version','')
    enabled=service._active(d['id']) and not c.get('paused',False)
    fresh=any(k[0]==d['id'] and until>time.monotonic() for k,until in service.managed142.items())
    options=SUPPORTED[:-1] if c.get('template')=='mcp' else SUPPORTED
    allowed=eligible(d) and c.get('native143') is True
    return dict(protocol=API,template=c.get('template',''),version=ver,latest=options[-1],
                available=list(options),compatible=not ver or ver in options,optional=ver!=options[-1],
                reception=dict(eligible=eligible(d),allowed=allowed,
                    attached=bool(enabled and allowed and attached(service,d)),model=False),
                previous=c.get('previous',''),staged=c.get('staged',''),checked=c.get('checked',''),
                running=bool(enabled and fresh and ver),paused=bool(c.get('paused')),
                features=features(service,d),notice=notice(service,d),unread=notice(service,d)!=c.get('seen'),description=NOTICE,
                history=c.get('history',[]),permissionsAdded=[],mode='observe' if ver in (LATEST,OBSERVER) and c.get('template')!='mcp' else 'on-demand')

def save(service,d,kind,**changes):
    updated=copy.deepcopy(service.registry.data)
    row=updated['devices'][d['id']]
    c=row.setdefault('connector142',{})
    c.update(changes)
    log=c.setdefault('history',[])
    log.append(dict(at=int(time.time()),kind=kind,version=c.get('version',''),target=c.get('staged','')))
    c['history']=log[-12:]
    service.registry.save(updated)
    return service.rows[d['id']]

def drop(service,did):
    service.test142.pop(did,None)
    receiver=service.receivers143.pop(did,None)
    if receiver:
        service.wake.instances.discard((did,receiver[0]))
    for key in list(service.managed142):
        if key[0]==did:service.managed142.pop(key,None)

def owner(service,args):
    require(type(args) is dict and set(args)=={'id','action'} and type(args['id']) is str
            and args['action'] in ('notify','pause','resume','allow_receive','stop_receive'))
    d=service.rows.get(args['id'])
    require(d and service._active(d['id']),409,'设备已停用。')
    c=get(d)
    op=args['action']
    if op in ('allow_receive','stop_receive'):
        enable=op=='allow_receive'
        require(not enable or (eligible(d) and not c.get('paused')),409,'请先核对设备和连接器版本。')
        if bool(c.get('native143'))!=enable:
            d=save(service,d,op,native143=enable)
            if not enable:drop(service,d['id'])
    elif op=='notify':
        if c.get('seen')==notice(service,d):
            d=save(service,d,op,sequence=c.get('sequence',1)+1)
    elif bool(c.get('paused'))!=(op=='pause'):
        d=save(service,d,op,paused=op=='pause')
        drop(service,d['id'])
    return summary(service,d)

def target(c,version,action):
    if action=='rollback':
        require(version==c.get('previous'),409,'只允许回到本设备已验证的上一版。')
    elif action=='activate':
        require(version==c.get('staged'),409,'请先准备对应版本。')
    elif action=='verify':
        require(version in (c.get('staged'),c.get('version')),409,'请先准备或启用此版本。')
    else:require(False)

def invoke(service,d,instance,name,args):
    require(type(args) is dict)
    c=get(d)
    did=d['id']
    if name=='bay_connector_updates':
        require(not args)
        return summary(service,d)
    if name=='bay_connector_seen':
        require(args=={'notice':notice(service,d)},409,'更新提示有变化，请重新核对。')
        if c.get('seen')!=notice(service,d):d=save(service,d,'seen',seen=notice(service,d))
        return summary(service,d)
    require(not c.get('paused'),403,'专属连接器已暂停。')
    if name=='connector142_stage':
        validate(args)
        require(args['action']=='prepare' and c.get('template',args['template'])==args['template'],409)
        if c.get('staged')!=args['version']:
            d=save(service,d,'prepare',template=args['template'],staged=args['version'],checked='')
        return summary(service,d)
    if name=='connector142_begin':
        validate(args)
        require(c.get('template')==args['template'],409)
        target(c,args['version'],args['action'])
        old=service.test142.get(did)
        require(not old or old['until']<time.monotonic() or old['parent']==instance,409,'另一端正在核验，请稍后重试。')
        test=dict(parent=instance,until=time.monotonic()+90,challenge=secrets.token_hex(16),
                  seen=False,request=args.copy(),current=c.get('version'),staged=c.get('staged'))
        service.test142[did]=test
        return dict(challenge=test['challenge'])
    if name=='native143_attach':
        require(active(service,d) and args==dict(version=LATEST,template=c['template']),403)
        require(not attached(service,d) or attached(service,d,instance),409,'已有主动收件端。')
        service.receivers143[did]=(instance,time.monotonic()+35)
        service.managed142[(did,instance)]=time.monotonic()+35
        return dict(ok=True)
    if name=='connector142_ping':
        require(c.get('version') and args==dict(version=c['version'],template=c['template']),409)
        service.managed142[(did,instance)]=time.monotonic()+45
        return summary(service,d)
    test=service.test142.get(did)
    require(test and test['until']>=time.monotonic() and args==dict(challenge=test['challenge'])
            and test['current']==c.get('version') and test['staged']==c.get('staged'),409,'版本或自检已变化，请先核对当前状态。')
    if name=='connector142_witness':
        require(test['parent']!=instance and not test['seen'],403)
        test['seen']=True
        return dict(ok=True)
    require(instance==test['parent'],403)
    if name=='connector142_failure':
        del service.test142[did]
        return summary(service,save(service,d,'failed',checked='' if c.get('checked')==test['request']['version'] else c.get('checked','')))
    require(name=='connector142_finish' and test['seen'],409,'未验证第二个独立进程。')
    req=test['request']
    action,version=req['action'],req['version']
    target(c,version,action)
    # All changes, including the active version pointer, commit in a single registry write.
    tools=service._tools(service._lease(d))
    updated=copy.deepcopy(service.registry.data)
    row=updated['devices'][did]
    row['checked121']=dict(at=int(time.time()),template=req['template'],
             tools=[k for k in ('member_me','memory_resume','memory_checkpoint','talk_send','work_board') if k in tools])
    change=row['connector142']
    change['checked']=version
    if action!='verify':
        if c.get('version')!=version:
            change.update(previous=c.get('version',''),version=version,native143=False)
        change['staged']=''
    change['history']=(change['history']+[dict(at=int(time.time()),kind=action,
                            version=change.get('version',''),target=version)])[-12:]
    service.registry.save(updated)
    service.test142.pop(did,None)
    if action!='verify' and version!=c.get('version'):drop(service,did)
    return summary(service,service.rows[did])
