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
ORIGINAL='1.2.0'
from .series122 import NATIVE_RELEASE as LATEST, GENERIC_RELEASE
PREVIOUS='1.2.1'
RECOVERABLE=(PREVIOUS,LATEST)
PATCHABLE=(ORIGINAL,PREVIOUS)
NATIVE=(ORIGINAL,*RECOVERABLE)
GENERIC=(BASE,OBSERVER,GENERIC_RELEASE)
HOST_VERSIONS=(BASE,OBSERVER,*NATIVE)
SUPPORTED=tuple(dict.fromkeys((*HOST_VERSIONS,*GENERIC)))

def options_for(template):
    return GENERIC if template=='mcp' else HOST_VERSIONS

API='bay.connector/1'
TOOLS=('bay_connector_updates','bay_connector_seen','bay_connector_manage')
INTERNAL=('connector142_stage','connector142_begin','connector142_witness','connector142_finish',
          'connector142_ping','connector142_failure','native143_attach',
          'connector144_begin','connector144_stage','connector144_permit','receiver144_report')
ACTIONS=('prepare','activate','rollback','verify')
FEED='connector-inbox-v2'
NOTICE={
    'zh':'已接入的 Codex、DSH 原生端可自动核验同权限补丁。可固定或回退版本。主动收件仍须所有者另行允许。',
    'en':'Approved Codex and DSH native connectors can check compatible patches automatically. Pin or roll back as needed. Delivery still requires owner permission.'}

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
            args['template'] in cap121.TEMPLATES and args['version'] in options_for(args['template'])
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
    view='|'.join((FEED,options_for(get(d).get('template'))[-1],d['id'],*features(service,d)))
    return hashlib.sha256(view.encode()).hexdigest()[:24]+'-'+str(get(d).get('sequence',1))

def eligible(d):
    c=get(d)
    return bool(c.get('template') in ('codex','dsh') and c.get('version') in NATIVE and
                set(d['scopes']).intersection(('exchange','collaboration')))

def attached(service,d,instance=None):
    rx=service.receivers143.get(d['id'])
    return bool(rx and rx[1]>time.monotonic() and (instance is None or rx[0]==instance))

def active(service,d):
    c=get(d)
    return (service._active(d['id']) and eligible(d) and c.get('native143') is True
            and not c.get('paused') and not c.get('pending144'))

def _pinned(c):
    if 'pinned144' in c:return c['pinned144'] is True
    # Existing installations can carry an explicit rollback predating the pin flag.
    return next((x['kind']=='rollback' for x in reversed(c.get('history',()))
                 if x['kind'] in ('activate','rollback')),False)

def _test(service,did):
    t=service.test142.get(did)
    return t if t and t['until']>=time.monotonic() else None

def _inflight(service,d,*,repair=False):
    flight=service.wake.get(d['account']).get('flight')
    # A held receipt is never touched by a same-version repair. Switching
    # versions, including a fallback, must wait for its resolution.
    return bool(flight and flight['device']==d['id'] and not (repair and service.wake._held(flight)))

def _repairing(c,action):
    return action=='repair' or (action=='confirm' and c['pending144']['action']=='repair')

def maintenance(service,d):
    c=get(d)
    test=_test(service,d['id'])
    status=c.get('maintenance144',{})
    requested=status.get('state')=='requested'
    native=c.get('template') in ('codex','dsh') and c.get('version') in NATIVE
    pinned=native and _pinned(c)
    free=bool(service._active(d['id']) and c.get('version') in options_for(c.get('template')) and
              not (c.get('paused') or c.get('staged') or c.get('pending144') or
                   requested or test or _inflight(service,d,repair=True)))
    can_switch=free and not _inflight(service,d)
    checking=test and not c.get('pending144')
    return dict(automatic=native and not pinned,pinned=pinned,repair=requested,checking=bool(test),
                state='checking' if checking else status.get('state','idle'),
                target=test['request']['version'] if checking else status.get('target',''),
                at=test['at'] if checking else status.get('at',0),revision=c.get('revision144',0),
                canRepair=free,canPin=can_switch and native,canSwitch=can_switch)

def _status(state,version):
    return dict(state=state,target=version,at=int(time.time()))

def summary(service,d):
    from . import health144
    c=get(d)
    ver=c.get('version','')
    enabled=service._active(d['id']) and not c.get('paused',False) and not c.get('pending144')
    fresh=any(k[0]==d['id'] and until>time.monotonic() for k,until in service.managed142.items())
    options=options_for(c.get('template'))
    allowed=eligible(d) and c.get('native143') is True
    return dict(protocol=API,template=c.get('template',''),version=ver,latest=options[-1],
                available=list(options),compatible=not ver or ver in options,optional=ver!=options[-1],
                reception=dict(eligible=eligible(d),allowed=allowed,
                    attached=bool(enabled and allowed and attached(service,d)),model=False),
                maintenance=maintenance(service,d),health=health144.summary(service,d),
                previous=c.get('previous',''),staged=c.get('staged',''),checked=c.get('checked',''),
                running=bool(enabled and fresh and ver),paused=bool(c.get('paused')),
                features=features(service,d),notice=notice(service,d),unread=notice(service,d)!=c.get('seen'),description=NOTICE,
                history=c.get('history',[]),permissionsAdded=[],mode='observe' if ver in (*NATIVE,OBSERVER) and c.get('template')!='mcp' else 'on-demand')

def save(service,d,kind,*,evidence=None,event_target=None,**changes):
    updated=copy.deepcopy(service.registry.data)
    row=updated['devices'][d['id']]
    if evidence is not None:row['checked121']=evidence
    c=row.setdefault('connector142',{})
    if 'pinned144' not in c and _pinned(c):c['pinned144']=True
    if changes.get('native143') is False and c.get('native143') is True:
        changes['consent144']=c.get('consent144',0)+1
    c.update(changes)
    if kind not in ('seen','notify'):c['revision144']=c.get('revision144',0)+1
    log=c.setdefault('history',[])
    log.append(dict(at=int(time.time()),kind=kind,version=c.get('version',''),
                    target=c.get('staged','') if event_target is None else event_target))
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
            and args['action'] in ('notify','pause','resume','allow_receive','stop_receive','pin','unpin','repair'))
    d=service.rows.get(args['id'])
    require(d and service._active(d['id']),409,'设备已停用。')
    c=get(d)
    op=args['action']
    if op in ('pin','unpin','repair'):
        state=maintenance(service,d)
        if op=='repair':
            if not state['repair']:
                require(state['canRepair'],409,'请先核对启用、更新和在途收件状态。')
                d=save(service,d,op,maintenance144=_status('requested',c['version']))
        else:
            require(state['canPin'],409,'请先核对启用、更新和在途收件状态。')
            if state['pinned']!=(op=='pin'):
                d=save(service,d,op,pinned144=op=='pin',maintenance144={})
    elif op in ('allow_receive','stop_receive'):
        enable=op=='allow_receive'
        require(not enable or (eligible(d) and not c.get('paused') and not c.get('pending144')
                                and not _test(service,d['id'])),409,'请先核对设备和连接器版本。')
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
        require(version==c.get('previous') and not c.get('staged'),409,'只允许回到本设备已验证的上一版。')
    elif action=='activate':
        require(version==c.get('staged'),409,'请先准备对应版本。')
    elif action=='verify':
        require(version in (c.get('staged'),c.get('version')),409,'请先准备或启用此版本。')
    else:require(False)

def _begin(service,d,instance,args,modern):
    c=get(d)
    did=d['id']
    require(not _test(service,did),409,'另一端正在核验，请稍后重试。')
    require(set(args)=={'template','version','action'} and args['template']==c.get('template')
            and args['template'] in cap121.TEMPLATES and args['version'] in options_for(args['template']),409)
    action,version=args['action'],args['version']
    if action=='confirm' and modern:
        require(c.get('pending144') and c.get('version')==version,409)
    else:
        require(not c.get('pending144'),409,'请先确认上次切换。')
        requested=c.get('maintenance144',{}).get('state')=='requested'
        if action=='repair' and modern:
            require(requested and c.get('version')==version and not c.get('staged'),409)
        elif action=='patch' and modern:
            state=maintenance(service,d)
            require(state['automatic'] and state['canSwitch'] and c['version'] in PATCHABLE
                    and version==LATEST,409,'当前版本或维护选项已变化。')
        else:
            validate(args)
            require(not requested and (modern or version not in RECOVERABLE),409)
            target(c,version,action)
    if action in ('patch','repair'):
        # A live receiver performs its own maintenance between deliveries.
        require(not attached(service,d) or attached(service,d,instance),409,'请等待当前收件端核验。')
    require(action=='verify' or not _inflight(service,d,repair=_repairing(c,action)),409,'请先完成在途收件。')
    test=dict(parent=instance,until=time.monotonic()+90,challenge=secrets.token_hex(16),
              seen=False,request=args.copy(),revision=c.get('revision144',0),
              modern=modern,at=int(time.time()))
    service.test142[did]=test
    return dict(challenge=test['challenge'])

def _failed(service,d,req):
    c=get(d)
    version=req['version']
    changes={}
    kind='failed'
    if req['action']=='confirm':
        # Restore only the old pointers. Never restore a stale permission, owner
        # preference or unrelated account state from an earlier registry image.
        prior=c['pending144']
        changes.update(prior['pointers'],pending144=None)
        if changes['checked']==version:changes['checked']=''
        if changes['version'] and changes['version']!=version:
            kind='rolled_back'
            if changes['version'] in PATCHABLE and version==LATEST:changes['pinned144']=True
    elif c.get('checked')==version:
        changes['checked']=''
    result=changes['version'] if kind=='rolled_back' else version
    return save(service,d,kind,maintenance144=_status(kind,result),event_target=result,**changes)

def _finish(service,d,test):
    c=get(d)
    req=test['request']
    action,version=req['action'],req['version']
    if action!='verify' and _inflight(service,d,repair=_repairing(c,action)):
        service.test142.pop(d['id'],None)
        require(False,409,'请先完成在途收件。')
    if test['modern'] and action not in ('confirm','verify'):
        # Persist the intent and old pointers in the SAME write that selects the
        # candidate. Delivery stays fenced until a fresh process confirms it.
        prior={k:c.get(k,'') for k in ('version','staged','previous','checked')}
        return save(service,d,'commit',version=version,staged='',checked='',event_target=version,
                    previous=prior['version'] if prior['version']!=version else prior['previous'],
                    pending144=dict(action=action,pointers=prior),
                    maintenance144=_status('confirming',version))
    tools=service._tools(service._lease(d))
    evidence=dict(at=int(time.time()),template=req['template'],
                  tools=[k for k in ('member_me','memory_resume','memory_checkpoint','talk_send','work_board') if k in tools])
    changes=dict(checked=version)
    old=c.get('version','')
    if action=='confirm':
        prior=c['pending144']
        action=prior['action']
        old=prior['pointers']['version']
        changes['pending144']=None
    kind={'patch':'updated','repair':'repaired'}.get(action,action)
    if action!='verify':
        changes.update(version=version,staged='')
        state={'patch':'updated','repair':'repaired','rollback':'rolled_back'}.get(action,'idle')
        changes['maintenance144']=_status(state,version)
        if old!=version:
            changes['previous']=old
            if req['template']=='mcp' or old not in NATIVE or version not in NATIVE:changes['native143']=False
            # A deliberate return to the old patch must survive new launches.
            if req['template']!='mcp' and version in PATCHABLE and (action=='rollback' or old in RECOVERABLE):
                changes['pinned144']=True
    return save(service,d,kind,event_target=version,evidence=evidence,**changes)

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
    modern=name in ('connector144_stage','connector144_begin')
    if modern:
        args=args.copy()
        rev=args.pop('revision',None)
        require(type(rev) is int and rev==c.get('revision144',0),409,'版本已变化，请先核对当前状态。')
    if name in ('connector142_stage','connector144_stage'):
        validate(args)
        require(args['action']=='prepare' and c.get('template',args['template'])==args['template'],409)
        require(not _test(service,did) and not c.get('pending144') and
                c.get('maintenance144',{}).get('state')!='requested',409,'设备正在维护。')
        if c.get('staged')!=args['version']:
            d=save(service,d,'prepare',template=args['template'],staged=args['version'],checked='')
        return summary(service,d)
    if name in ('connector142_begin','connector144_begin'):
        return _begin(service,d,instance,args,modern)
    if name=='receiver144_report':
        from . import health144
        require(active(service,d) and attached(service,d,instance),403)
        return health144.report(service,d,args)
    if name=='native143_attach':
        require(not c.get('pending144'),503,'正在确认连接器版本。')
        require(active(service,d) and args==dict(version=c['version'],template=c['template']),403)
        require(not attached(service,d) or attached(service,d,instance),409,'已有主动收件端。')
        service.receivers143[did]=(instance,time.monotonic()+35)
        service.managed142[(did,instance)]=time.monotonic()+35
        return dict(ok=True)
    if name=='connector142_ping':
        require(not c.get('pending144') and c.get('version') and args==dict(version=c['version'],template=c['template']),409)
        service.managed142[(did,instance)]=time.monotonic()+45
        return summary(service,d)
    test=_test(service,did)
    require(test and args==dict(challenge=test['challenge'])
            and test['revision']==c.get('revision144',0),409,'版本或自检已变化，请先核对当前状态。')
    if name=='connector142_witness':
        require(test['parent']!=instance and not test['seen'],403)
        test['seen']=True
        return dict(ok=True)
    require(instance==test['parent'],403)
    if name=='connector144_permit':
        require(test['request']['action'] in ('patch','repair'),409)
        if (_inflight(service,d,repair=test['request']['action']=='repair')
                or (attached(service,d) and not attached(service,d,instance))):
            service.test142.pop(did,None)
            require(False,409,'请等待当前收件端核验。')
        return dict(ok=True)
    if name=='connector142_failure':
        updated=_failed(service,d,test['request'])
    else:
        require(name=='connector142_finish' and test['seen'],409,'未验证第二个独立进程。')
        updated=_finish(service,d,test)
    service.test142.pop(did,None)
    if c.get('native143') and not get(updated).get('native143'):drop(service,did)
    return summary(service,updated)
