"""Exercise the guided installer, separate host workspaces and restart behavior in one scratch tree."""
# SPDX-License-Identifier: MPL-2.0
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from smoke_install import check, env_for, host, PACKS
from smoke_upgrade140 import LocalDesk
from native_smoke import stage


def guided(source, env, request, fails=False):
    res=subprocess.run([source/'core/app/runtime/python.exe','-IBu','-X','utf8','install13.py','guided'],
                       cwd=source,env=env,input=json.dumps(request).encode()+b'\n',
                       stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=140)
    if fails:
        check(res.returncode!=0 and b'Stopped.' in res.stdout,'Expected guided installer refusal')
    else:
        check(res.returncode==0 and res.stdout.strip()==b'OK','Guided setup failed: '+res.stdout.decode()[:240])


def invite_rpc(app,env,ref,client,*calls,fail=False):
    # The only replacement is the Windows check-code dialog.
    entry="""import sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from desktop import mcp121 as onboarding
onboarding.show_approval=lambda ref: None
onboarding.serve(sys.argv[1])
"""
    frames=[dict(id=1,method='initialize',params=dict(protocolVersion='2025-11-25',capabilities={},
            clientInfo=dict(name=client,version='2.5.1'))),dict(method='notifications/initialized'),
            dict(id=2,method='tools/list',params={})]
    frames.extend(dict(id=i,method='tools/call',params=dict(name=k,arguments=v)) for i,(k,v) in enumerate(calls,3))
    command=[app/'core/app/runtime/python.exe','-IBu','-X','utf8','-c',entry,ref]
    result=subprocess.run(command,cwd=app,env=env,timeout=80,check=True,stdout=subprocess.PIPE,
                          input=b''.join(json.dumps(dict(jsonrpc='2.0',**f)).encode()+b'\n' for f in frames))
    replies=[json.loads(line) for line in result.stdout.splitlines()]
    check([r['id'] for r in replies]==list(range(1,3+len(calls))),'MCP sequence')
    check({t['name'] for t in replies[1]['result']['tools']}=={'bay_join_apply','bay_join_status',
          'bay_connector_prepare','bay_connector_check','bay_connector_guide'},'Invitation exposed unexpected tools')
    results=[]
    for i,r in enumerate(replies[2:]):
        failed='error' in r or r['result']['isError']
        check(failed==fail,'Unexpected outcome for '+calls[i][0]+' / '+client)
        if not fail:
            v=r['result']['structuredContent']
            check(not set(v)&{'key','code','id','token','profile','boot','path'},'Unnecessary account data')
            results.append(v)
    return results


def check_reopened_draft(original, reopened):
    """A device keeps its workspace while the enabled module set changes."""
    before = original['managed']['connector']
    current = reopened['managed']['connector']
    check('exchange' in before['features'] and 'collaboration' in before['features'],
          'Missing grant in the original connector view')
    expected = [name for name in before['features'] if name not in ('exchange', 'memory')]
    check(current['features'] == expected, 'Disabled or removed feature advertised on reconnect')
    check(current['notice'] != before['notice'] and current['unread'],
          'Expected an updated device notice after the module change')
    # Compare every remaining field, including paths, template, account, history and consent.
    updated = dict(before, features=expected, notice=current['notice'])
    managed = dict(original['managed'], connector=updated)
    check(reopened == dict(original, managed=managed), 'Reopening changed the workspace or device')


def check_invite(api):
    for bad in [dict(host='codex'),dict(clientName='fake'),dict(device='test'),dict(command='unused'),
                dict(scopes=['unknown']),dict(scopes=[]),dict(scopes=['exchange','exchange'])]:
        try:
            api.call('onboard121',action='invite',args=dict({'name':'Check','scopes':['exchange']},**bad))
        except RuntimeError as exc:
            check('failed (400)' in str(exc),'Unexpected validation error')
        else:raise RuntimeError('Unexpected host, command, scope or device field accepted')


def adapter_check(app,env,prepared):
    check(Path(prepared['guide']).is_file() and Path(prepared['example']).is_file(),'Missing connector reference')
    entry=Path(prepared['adapter'])
    out=subprocess.run([app/'core/app/runtime/python.exe','-IBu','-X','utf8',entry,'--check'],cwd=entry.parent,
                       env=env,stdout=subprocess.PIPE,check=True,timeout=80)
    result=json.loads(out.stdout)
    check(result['capabilities']['reopen']=='verified' and result['capabilities']['sessions']=='pending',
          'Starter check did not get verified evidence')


def probe_stdio(app,env,draft,active=True):
    cmd=draft['command']
    args=draft['args']
    check(Path(cmd)==app/'core/app/runtime/python.exe' and Path(args[3])==app/'clients17/bay18.py'
          and '--wake-host' not in args and '--workspace' not in args and '--formal' in args,
          'Expected only the bundled generic client')
    request=dict(name='member_me',arguments={})
    mcp=draft['transport']=='mcp'
    if mcp:
        check(list(draft['mcpServers'].values())==[dict(command=cmd,args=args)],'MCP arguments differ')
        frames=[
            dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2025-11-25',
                 capabilities={},clientInfo=dict(name='Offline probe',version='1'))),
            dict(jsonrpc='2.0',method='notifications/initialized'),
            dict(jsonrpc='2.0',id=2,method='tools/list',params={}),
            dict(jsonrpc='2.0',id=3,method='tools/call',params=request)]
    else:
        check('mcpServers' not in draft,'Lines client must not be advertised as MCP')
        frames=[request]
    run=subprocess.run([cmd,*args],cwd=app,env=env,input=b''.join(json.dumps(r).encode()+b'\n' for r in frames),
                       stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=60,check=True)
    replies=[json.loads(line) for line in run.stdout.splitlines()]
    if mcp:
        check([r['id'] for r in replies]==[1,2,3],'MCP sequence')
        if active:
            check('member_me' in [t['name'] for t in replies[1]['result']['tools']],'Missing member_me')
        result=replies[-1]['result']
        ok=not result['isError']
        value=result.get('structuredContent',{})
    else:
        ok=replies[0]['ok']
        value=replies[0].get('value',{})
    check(ok==active and (not active or value['account']==draft['account']),'Unexpected stdio identity or revocation')


def run(src,work):
    env=env_for(work)
    media=work/'media'
    stage(src,media)
    base=work/'新 121'
    app=base/'Application'
    data=base/'Data'
    spaces=work/'separate'/'Workspaces'
    cfg=dict(program=str(app),data=str(data),workspaces=str(spaces))
    for bad in (dict(workspaces=str(app/'nested')),dict(data=str(app)),dict(workspaces=str(work)),
                dict(workspaces=str(media/'internal')),dict(workspaces='relative')):
        guided(media,env,dict(cfg,**bad),True)
        check(not app.exists() and not data.exists() and not spaces.exists(),'Failed preflight created folders')
    guided(media,env,cfg)
    guided(media,env,cfg,True)
    binding=app/'.ldc121-workspaces.json'
    original=binding.read_bytes()
    check(original==(spaces/binding.name).read_bytes(),'Workspace registration not paired')
    print('PASS guided install, custom workspace, conflicts and occupied destinations')
    secret=secrets.token_urlsafe(24)
    expected={}
    with host(app,env) as ask:
        start=ask(b'1')
        check(start['state']=='new' and Path(start['home'])==data/'单机数据','Bad data location')
        code=ask({'op':'generate16'})['code']
        ask(dict(op='create16',code=code,name='合成管理员',password=secret,consent=True))
        api=LocalDesk(ask(dict(op='login',password=secret,resident=False),'READY'))
        check(api.wait(*PACKS)['missing']==[],'Missing default module')
        paths=api.call('onboard121',action='locations',args={})
        check(Path(paths['workspaces'])==spaces and not paths['synthetic'],'Bad workspace location')
        check_invite(api)
        generic=[]
        for i,(client,template) in enumerate([('Codex','codex'),('DSH','dsh'),('Cursor','mcp'),
                                               ('Example Editor','mcp'),('MCP','mcp')]):
            args=dict(name='合成助手'+str(i),scopes=['exchange','collaboration']+(['archive-room'] if not i else []))
            before=set(spaces.iterdir())
            invite=api.call('onboard121',action='invite',args=args)
            cmd=invite['command']
            ref=cmd.split(' ')[-1]
            spec,=invite['mcpServers'].values()
            check(re.fullmatch('[0-9a-f]{24}',ref) and 'mcp121.py' in cmd and '--connect' in cmd and
                  spec['args'][-2:]==['--stdio',ref] and invite['transport']=='mcp','Malformed MCP invitation')
            check(not api.call('accounts18',action='list',args={})['requests'],'Unexpected automatic application')
            if not i:
                invite_rpc(app,env,ref,client,('bay_join_apply',{'scopes':['archive-room']}),
                    ('account_review',{}),('bay_connector_prepare',{}),('member_me',{}),
                    ('bay_connector_check',{}),('bay_connector_prepare',{'template':'../bad'}),
                    ('bay_connector_prepare',{'interfaces':['exec']}),fail=True)
            guide,first=invite_rpc(app,env,ref,client,('bay_connector_guide',{}),('bay_join_apply',{}))
            check(guide['pinned'] and first['state']=='pending' and first['suggested']==template,'Guide or submission')
            again,=invite_rpc(app,env,ref,'Changed label',('bay_join_apply',{}))
            check(again==first,'Repeated application changed original')
            req,=api.call('accounts18',action='list',args={})['requests']
            check(req['name']==args['name'] and req['scopes']==args['scopes'],'Changed permissions')
            check(set(spaces.iterdir())==before,'Workspace before approval')
            check(req['device']==args['name']+' · '+client and req['client121']['name']==client,'Device label')
            api.call('accounts18',action='review',args=dict(id=req['id'],accept=True,code=req['code']))
            features=['subprocess','sessions','startup'] if i==3 else []
            status,result,report=invite_rpc(app,env,ref,client,('bay_join_status',{}),('bay_connector_prepare',dict(interfaces=features)),
                                            ('bay_connector_check',{}))
            check(status['state']=='active' and result['template']==template and not result['installed'],'Draft type')
            checklist=Path(result['checklist']).read_text(encoding='utf8')
            check(('Map rooms' in checklist)==bool(features) and 'Keep native wake off' in checklist,'Adaptation plan')
            directory=Path(result['workspace'])
            check(directory.parent.parent==spaces and directory.name=='幻星湾' and directory.is_dir(),'Wrong root')
            draft=json.loads(Path(result['draft']).read_text(encoding='utf8'))
            check(draft['workspace']==str(directory) and draft['account']==status['account'],'Wrong account')
            caps=report['capabilities']
            check(caps['account']==caps['reopen']=='verified' and caps['autonomous']==caps['wake']=='pending'
                  and caps['listener']=='offline','Overstated evidence')
            check(caps['memoryRead']==caps['memoryWrite']==('denied' if i else 'available')
                  and caps['messaging']==caps['projects']=='available','Incorrect tools '+str(caps))
            members=api.call('accounts18',action='list',args={})['members']
            device=next(d for person in members for d in person['devices'] if d['id']==req['id'])
            check(device['diagnosis121']==report,'Owner report differs')
            if template!='mcp':
                check(draft['mode']=='observe' and draft['host']==template,'Unsafe reference defaults')
                if template=='dsh':
                    check(not json.loads(Path(result['example']).read_text(encoding='utf8'))['plugin']['enabled'],'DSH default')
            else:
                check(draft['mode']=='on-demand' and draft['transport']=='mcp','Wrong generic mode')
                probe_stdio(app,env,draft)
                generic.append((req['id'],draft))
            if i in (0,2):adapter_check(app,env,result)
            if i==2:
                # Edited starter must never be executed or overwritten by self-check.
                changed=Path(result['adapter'])
                original_adapter=changed.read_bytes()
                changed.write_text('raise RuntimeError("fixture")',encoding='utf8')
                invite_rpc(app,env,ref,client,('bay_connector_check',{}),fail=True)
                check(changed.read_bytes().startswith(b'raise RuntimeError'),'Overwrote an edited draft')
                changed.write_bytes(original_adapter)
            if not i:
                invite_rpc(app,env,ref,client,('bay_connector_prepare',{'template':'mcp'}),fail=True)
                # Use the actual convenience client on an already approved invitation.
                end=subprocess.run([spec['command'],*spec['args'][:-2],'--connect',ref],cwd=app,env=env,
                                   stdout=subprocess.PIPE,timeout=100,check=True)
                check(json.loads(end.stdout)['prepared']==result,'CLI did not reuse the same workspace')
            expected[ref]=result
            print('PASS',template,'approval, independent MCP process, guide, permissions, listener state')
        check(len({v['workspace'] for v in expected.values()})==5,'Shared workspace')
        api.call('module_control',id='exchange',action='disable')
        row=next(r for r in api.call('manual104',action='list')['items'] if r['id']=='memory')
        api.call('manual104',action='uninstall',id='memory',stamp=row['stamp'])
    guided(media,env,dict(action='update',program=str(app)))
    check(binding.read_bytes()==original,'Repair changed workspace root')
    with host(app,env) as ask:
        check(ask(b'1')['state']=='ready','Stop was not clean')
        api=LocalDesk(ask(dict(op='login',password=secret,resident=False),'READY'))
        states=api.call('first130',action='status')['states']
        check(states['exchange']=='disabled' and states['memory']=='uninstalled','Restart overrode user choice')
        for ref,result in expected.items():
            reopened=invite_rpc(app,env,ref,'MCP',('bay_connector_prepare',{}))[0]
            check_reopened_draft(result,reopened)
        check(len(api.call('accounts18',action='list')['members'])==5,'Duplicate accounts')
        api.call('accounts18',action='revoke',args={'id':generic[0][0]})
        probe_stdio(app,env,generic[0][1],False)
        probe_stdio(app,env,generic[1][1])
        probe_stdio(app,env,generic[2][1])
        print('PASS one device revoked, other clients still available')
        print('PASS same identity after repair, no duplicate workspace, disabled and removed modules stay off')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--dist',type=Path,required=True)
    opts=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='sb121-',dir=os.environ['TEMP']) as tmp:
        run(opts.dist.resolve(strict=True),Path(tmp).absolute())
    print('PASS isolated onboarding cleaned up')
