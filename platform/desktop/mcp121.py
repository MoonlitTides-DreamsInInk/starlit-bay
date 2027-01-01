"""One invitation-only MCP for every host. Does not expose business tools."""
# SPDX-License-Identifier: MPL-2.0
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
import member_stdio as m
from desktop import cap121 as cap, join121 as join
from desktop.device18 import Local, tag, read_file, write_file, check_home, SCOPES
from desktop.foundation import FORMAL_HOME, n
from desktop.errors import DeliveryError, require

RUNTIME=ROOT/'core/app/runtime/python.exe'
ENTRY=ROOT/'desktop/mcp121.py'
COMMON=['-IBu','-X','utf8',str(ENTRY)]
GUIDE='助手入驻与自动连接指南.md'
# Invitations are pinned to the SDK they were issued with. Only the exact
# earlier SDKs listed below can join this patch within its original 24h window.
LEGACY_PUBLIC_SDK='8942758f9c63581d15ae1ed309753db4ba341d713e129ae2462bf34a6d8e5123'
INTRO='幻星湾统一入驻 / Starlit Bay. Read bay_connector_guide, call bay_join_apply once, then bay_join_status. After owner approval, prepare and check your connector. Never post codes or edit host settings without consent.'


def record(home,ref):
    require(type(ref) is str and re.fullmatch('[a-f0-9]{24}',ref))
    return home/join.EXPORT/('mcp-'+ref+'.wrapped'),tag(home,'mcp121/'+ref)


def issue(home,site,formal,args):
    from desktop.accounts18 import valid_text
    require(set(args)=={'name','scopes'})
    name=valid_text(args['name'],18)
    scopes=args['scopes']
    require(type(scopes) is list and 1<=len(scopes)<=len(SCOPES)
            and all(k in SCOPES for k in scopes) and len(scopes)==len(set(scopes)))
    pack=join.check_pack('custom')
    parent=join.folders(home,True)
    ref=secrets.token_hex(12)
    path,ctx=record(home,ref)
    path.parent.mkdir(exist_ok=True)
    n.node(path.parent,True)
    require(path.parent.resolve(strict=True)==path.parent and not os.path.lexists(path),409)
    write_file(path,dict(name=name,scopes=[k for k in SCOPES if k in scopes],site=site,
                          issued=int(time.time()),parent=str(parent),formal=formal,sdk=pack['sha256'],
                          profile='mcp-'+secrets.token_hex(12)),ctx)
    def quote(s):return "'"+str(s).replace("'","''")+"'"
    cmd='& '+quote(RUNTIME)+' -IBu -X utf8 '+quote(ENTRY)+' --connect '+ref
    endpoint=dict(command=str(RUNTIME),args=COMMON+['--stdio',ref])
    return dict(command=cmd,transport='mcp',synthetic=not formal,
                mcpServers={'starlit_join_'+ref[:10]:endpoint},expiresIn=join.AGE)


def metadata(name,version):
    def clean(v,limit):
        return re.sub(r'[^\w .+()（）-]',' ',v).strip(' .+()（）-')[:limit].strip()
    return cap.metadata(dict(name=clean(name,32) or 'MCP',version=clean(version,24) or 'unknown'))


def frame(i,method,**params):
    obj=dict(jsonrpc='2.0',method=method,params=params)
    if i is not None:obj['id']=i
    return (json.dumps(obj)+'\n').encode()


def handshake(client):
    return (frame(1,'initialize',protocolVersion='2025-11-25',capabilities={},clientInfo=client)
            +frame(None,'notifications/initialized')+frame(2,'tools/list'))


def rpc(command,args,client,calls,timeout=55):
    # Call only checked-in code. A JSON file supplied by a user is never executed.
    data=handshake(client)
    for i,(name,values) in enumerate(calls,3):
        data+=frame(i,'tools/call',name=name,arguments=values)
    end=subprocess.run([command,*args],cwd=ROOT,input=data,timeout=timeout,
                       stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    rows=[m.load(line) for line in end.stdout.splitlines()]
    require([r['id'] for r in rows]==list(range(1,len(calls)+3)),409)
    tools={t['name'] for t in rows[1]['result']['tools']}
    values=[]
    for row,(name,_) in zip(rows[2:],calls):
        require(name in tools and not row['result']['isError'],409)
        values.append(row['result']['structuredContent'])
    return values


def safe_write(anchor,file,raw):
    path=anchor/file
    data=raw.encode('utf8')
    if os.path.lexists(path):
        require(path.resolve(strict=True)==path and n.read(path)==data,409,'已保留原草稿。')
    else:n.put(path,data)
    return str(path)


def reference(template,parent,home,profile,formal,account,site,*,create_draft=True):
    join.check_pack(template)
    sys.path.insert(0,str(ROOT/'clients17'))
    try:
        from workspace120 import Workspace
    finally:
        sys.path.pop(0)
    class DraftWorkspace(Workspace):
        def connect(self):
            # Mount only. Workspace.connect() can opt a fresh account into listening.
            me=self.client.invoke('member_me',{})
            require(self.client.route()['site']==site and me['alias']==me['account']==account
                    and me['synthetic'] is (not formal),403)
            self._mount(site,account)
            with self._index():pass
            return dict(state='active')
    with DraftWorkspace(ROOT,home,profile,template,parent,formal=formal,account=account) as desk:
        plan=desk.plan()
        require(plan['mode']=='observe' and plan['account']==account,409)
        anchor=desk.anchor
        draft=join._proposal(anchor,plan) if create_draft else None
    return anchor,draft,plan


def prepare(saved,home,profile,current):
    template=saved['template']
    parent=Path(saved['parent'])
    account=current['account']
    formal=saved['formal']
    meta=saved['client']
    if template=='mcp':
        row=dict(host='custom',name=saved['name'],device=saved['device'],clientName=meta['name'],transport='mcp')
        result=join._generic(row,saved['site'],home,parent,profile,formal,account)
        require(result['state']=='active',403)
        draft=result['draft']
        anchor=Path(draft).parent
        plan=dict(workspace=result['workspace'])
    else:
        anchor,draft,plan=reference(template,parent,home,profile,formal,account,saved['site'])
    # Independent, minimal MCP launch for any client. No wake flags for self-tests.
    args=['-IBu','-X','utf8',str(ROOT/'clients17/bay18.py'),'--root',str(ROOT),'--home',str(home),
          '--profile',profile,'--expect-account',account,'--transport','mcp']
    if formal:args.append('--formal')
    spec=dict(command=str(RUNTIME),args=args)
    key='starlit_bay_'+account
    config=dict(mcpServers={key:spec})
    baseline=safe_write(anchor,'mcp-stdio.json',json.dumps(config,indent=2,ensure_ascii=False)+'\n')
    adapter=safe_write(anchor,'adapter.py',scaffold(spec,account))
    if template=='codex':
        item=next(iter(plan['mcp_servers'].items()))
        text='[mcp_servers.'+item[0]+']\n'+''.join(k+' = '+json.dumps(v,ensure_ascii=False)+'\n' for k,v in item[1].items())
        extra=safe_write(anchor,'codex.example.toml',text)
    elif template=='dsh':
        extra=safe_write(anchor,'dsh.example.json',json.dumps({'plugin':dict(plan['plugin'],enabled=False)},indent=2,ensure_ascii=False)+'\n')
    else:extra=baseline
    # A host declaration is advice for development, never a grant or evidence.
    tasks=cap.adaptation(saved['interfaces'],saved['scopes'])
    text='# '+meta['name']+' · '+template+'\n\n'
    text+='自报接口 / Reported interfaces · '+(', '.join(saved['interfaces']) or '—')+'\n\n'
    text+='\n'.join('- [ ] '+s for s in tasks)+'\n'
    checklist=safe_write(anchor,'adaptation.md',text)
    return dict(workspace=plan['workspace'],draft=draft,adapter=adapter,example=extra,baseline=baseline,
                checklist=checklist,interfaces=saved['interfaces'],
                template=template,mode='draft',installed=False),spec


def scaffold(spec,account):
    # No free-form text, credentials or user-supplied command in generated code.
    return '''"""Starlit Bay local adapter starter. Copy before editing. Do not publish local paths."""
# SPDX-License-Identifier: MPL-2.0
import json
import subprocess
import sys

ACCOUNT = %r
COMMAND = %r

def connect():
    # Connect this process to your host's MCP client through stdin and stdout.
    return subprocess.Popen(COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE, shell=False)

def check():
    frames = [
        dict(id=1,method="initialize",params=dict(protocolVersion="2025-11-25",
             capabilities={},clientInfo=dict(name="Starlit adapter",version=%r))),
        dict(method="notifications/initialized"),
        dict(id=2,method="tools/call",params=dict(name="member_me",arguments={})),
        dict(id=3,method="tools/call",params=dict(name="bay_connector_check",arguments={}))]
    proc=connect()
    try:
        data=b"".join(json.dumps(dict(f,jsonrpc="2.0")).encode()+b"\\n" for f in frames)
        out,_=proc.communicate(data,timeout=55)
        rows=[json.loads(line) for line in out.splitlines()]
        if (proc.returncode or [r["id"] for r in rows]!=[1,2,3]
            or any(r["result"]["isError"] for r in rows[1:])
            or rows[1]["result"]["structuredContent"]["account"]!=ACCOUNT):
            raise RuntimeError("Identity could not be verified")
        return rows[2]["result"]["structuredContent"]
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

if __name__=="__main__":
    if sys.argv[1:]==["--check"]:
        print(json.dumps(check()))
    elif sys.argv[1:]==["--stdio"]:
        sys.exit(subprocess.call(COMMAND,shell=False))
    else:
        sys.exit("Use --check or --stdio")
'''%(account,[spec['command'],*spec['args']],cap.VERSION)


def show_approval(ref):
    subprocess.Popen([str(RUNTIME),*COMMON,'--verify',ref],cwd=ROOT,stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)


def setup(ref):
    formal=FORMAL_HOME is not None
    home=check_home(FORMAL_HOME if formal else ROOT/'体验数据',formal)
    path,ctx=record(home,ref)
    require(path.resolve(strict=True)==path,403)
    n.node(path.parent,True)
    if formal:join.verify_install(ROOT)
    return home,path,ctx,formal


def verify(ref):
    home,path,ctx,formal=setup(ref)
    saved=read_file(path,ctx)
    client=Local(home,saved['profile'],formal=formal)
    try:
        require(client.route()['site']==saved['site'],403)
        row=client.invoke('account_status',{})
        require(row['state']=='pending' and row['name']==saved['name'] and row['device']==saved['device']
                and row['scopes']==saved['scopes'],403)
        # The OS dialog has no access to business tools and must not keep a closed
        # invitation alive. Leave the main thread free to detect a completed review.
        dialog=threading.Thread(target=join.display,args=(row,),daemon=True)
        dialog.start()
        end=time.monotonic()+300
        while dialog.is_alive() and time.monotonic()<end:
            dialog.join(2)
            if dialog.is_alive() and client.invoke('account_status',{})['state']!='pending':
                break
    finally:client.close()


class Onboarding:
    def __init__(self,ref):
        self.ref=ref
        self.home,self.path,self.context,self.formal=setup(ref)
        self.meta=metadata('MCP','unknown')
        self.profile=read_file(self.path,self.context)['profile']
        self.notified=False

    def listing(self):
        return list(m.SCHEMAS)

    def invoke(self,name,args):
        try:
            with join.single(self.home,self.ref):
                return self.run(name,args)
        except DeliveryError as e:
            if e.status==410:raise m.Failed(410,'邀请已到期。请核对原账号与设备。 Invitation expired. Check existing devices.') from None
            raise m.Failed(e.status,'请核对邀请、审批状态、模板和授权。 Check invitation, approval and template.') from None
        except Exception:
            raise m.Failed(409,'本机未能确认。请查原申请或检查草稿，勿重复申请。 Check status before retrying.') from None

    def run(self,name,args):
        saved=read_file(self.path,self.context)
        require(saved['profile']==self.profile and saved['formal'] is self.formal and saved['parent']==str(join.folders(self.home))
                and saved['sdk'] in (join.check_pack('custom')['sha256'],LEGACY_PUBLIC_SDK),403)
        require(0<=int(time.time())-saved['issued']<join.AGE,410)
        client=Local(self.home,self.profile,formal=self.formal)
        try:
            require(client.route()['site']==saved['site'],403)
            row=client.invoke('account_status',{})
            if name=='bay_join_apply':
                if row['state']=='empty':
                    # Only display metadata comes from initialize. No client-provided scope or path.
                    meta=saved.get('client',self.meta)
                    saved.update(client=meta,device=(saved['name']+' · '+meta['name'])[:32].rstrip())
                    write_file(self.path,saved,self.context)
                    row=client.invoke('account_apply',dict(mode='join',account='',bio='',color='ocean',
                        name=saved['name'],device=saved['device'],scopes=saved['scopes'],client121=meta))
                if row['state']=='pending' and not self.notified:
                    show_approval(self.ref)
                    self.notified=True
            if row['state'] in ('pending','active'):
                require(row['device']==saved['device'] and row['client121']==saved['client']
                        and row['scopes']==saved['scopes'],403)
            host=saved.get('client',self.meta)
            suggestion=cap.suggestion(host['name'])
            status=dict(state=row['state'],client=host,scopes=saved['scopes'],synthetic=not self.formal,
                        suggested=suggestion,template=saved.get('template',''))
            if name=='bay_connector_guide':
                return dict(cap.guide(),location=str(ROOT/GUIDE),**status)
            if name in ('bay_join_status','bay_join_apply'):
                if row['state']=='active':status.update(account=row['account'],next='bay_connector_prepare')
                return status
            require(row['state']=='active',403)
            template=args.get('template','auto')
            if template=='auto':template=saved.get('template',suggestion)
            require(template in cap.TEMPLATES and saved.get('template',template)==template,409)
            if name=='bay_connector_prepare':
                selected=args.get('interfaces',saved.get('interfaces',[]))
                require(len(set(selected))==len(selected) and all(k in cap.INTERFACES for k in selected))
                declared=[k for k in cap.INTERFACES if k in selected]
                require(saved.get('interfaces',declared)==declared,409)
                fresh='template' not in saved
                saved.update(template=template,interfaces=declared)
                result,_=prepare(saved,self.home,self.profile,row)
                if fresh:write_file(self.path,saved,self.context)
                state=client.invoke('bay_connector_updates',{})
                version=cap.GENERIC_RELEASE if template=='mcp' else state['latest']
                if not state['version'] and not state['paused'] and state['staged'] in ('',version):
                    result['managed']=client.invoke('bay_connector_manage',dict(action='prepare',template=template,version=version))
                else:
                    result['managed']=dict(connector=state)
                return dict(result,guide=str(ROOT/GUIDE),next='bay_connector_check')
            require(name=='bay_connector_check' and 'template' in saved,409)
            _,spec=prepare(saved,self.home,self.profile,row)
            client.invoke('connector_begin121',dict(template=template))
            me,core=rpc(spec['command'],spec['args'],dict(name='Starlit check',version=cap.VERSION),
                        [('member_me',{}),('bay_connector_check',{})])
            require(me['account']==me['alias']==row['account'] and me['device']==row['device']
                    and me['synthetic'] is (not self.formal) and core['capabilities']['account']=='verified',403)
            return client.invoke('connector_finish121',{})
        finally:
            client.close()


def serve(ref):
    class Server(m.Server):
        def handle(self,req):
            result=super().handle(req)
            if result and 'result' in result and req.get('method')=='initialize':
                info=req['params']['clientInfo']
                self.endpoint.meta=metadata(info['name'],info['version'])
            return result
    # This interpreter is dedicated to the invitation. No account, approval or business RPCs.
    m.SCHEMAS.clear()
    m.SCHEMAS.update({
        'bay_join_status':('仅查原申请。 Check the original invitation.',m.fields()),
        'bay_join_apply':('按邀请申请一次，核对窗只在本机显示。 Apply once and show local verification.',m.fields()),
        'bay_connector_guide':('置顶的本地开发手册。 Read the pinned adaptation guide.',m.fields()),
        'bay_connector_prepare':('批准后生成草稿，不写宿主配置。 Prepare local drafts after approval. Choose once.',
                                 m.agents.obj(dict(template=dict(type='string',enum=['auto',*cap.TEMPLATES]),
                                      interfaces=dict(type='array',minItems=0,maxItems=len(cap.INTERFACES),
                                        uniqueItems=True,items=dict(type='string',enum=list(cap.INTERFACES)))))),
        'bay_connector_check':('启动第二个本机 MCP 进程复验并登记结果。 Reopen, check and record evidence.',m.fields())})
    m.READS={'bay_join_status','bay_connector_guide'}
    m.SERVER.update(name='starlit-bay-invite',version=cap.VERSION)
    m.NOTE=INTRO
    Server(Onboarding(ref)).run()


def connect(ref,meta,interfaces=None):
    # Local convenience client for hosts with no means to add a temporary MCP endpoint.
    def run(*calls):
        return rpc(str(RUNTIME),COMMON+['--stdio',ref],meta,[(name,{}) for name in calls])
    _,status=run('bay_connector_guide','bay_join_apply')
    deadline=time.monotonic()+300
    while status['state']=='pending' and time.monotonic()<deadline:
        time.sleep(3)
        status=run('bay_join_status')[0]
    if status['state']!='active':return dict(state=status['state'])
    prepare_args={} if interfaces is None or status['template'] else dict(interfaces=interfaces)
    prepared,checked=rpc(str(RUNTIME),COMMON+['--stdio',ref],meta,
                         [('bay_connector_prepare',prepare_args),('bay_connector_check',{})])
    return dict(state='active',prepared=prepared,diagnosis=checked)


def main(args):
    require(len(args)>=2)
    option,ref,*extra=args
    require(re.fullmatch('[a-f0-9]{24}',ref))
    if option=='--connect':
        require(len(extra)<=3)
        features=extra[2].split(',') if len(extra)==3 else None
        if features is not None:
            require(len(features)==len(set(features)) and set(features)<=set(cap.INTERFACES))
        client=metadata((extra or ['MCP'])[0],extra[1] if len(extra)>=2 else 'unknown')
        print(json.dumps(connect(ref,client,features),ensure_ascii=False))
    elif option=='--verify' and not extra:verify(ref)
    elif option=='--stdio' and not extra:serve(ref)
    else:raise ValueError()


if __name__=='__main__':
    try:main(sys.argv[1:])
    except Exception:
        if '--connect' in sys.argv:
            print('本机状态未确认。请先核对原申请和草稿。 Check the original request and drafts before retrying.')
        sys.exit(1)
