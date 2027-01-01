"""Local, per-device maintenance. No host config writes, arbitrary code loads or model calls."""
# SPDX-License-Identifier: MPL-2.0
import hashlib
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
if __name__=='__main__':sys.path.insert(0,str(ROOT))
from desktop import connector_registry142 as reg, join121 as join, mcp121 as bootstrap, maintain144
from desktop.device18 import ACCOUNT, Local, blob, read_file, write_file
from desktop.errors import DeliveryError, require
from desktop.foundation import FORMAL_HOME,n

ENGINE=ROOT/'desktop/connector142.py'
PY=ROOT/'core/app/runtime/python.exe'
TOPIC='bay://connector/current'
VIEWS=('member_me','bay_connector_guide','bay_connector_check','wake_status',*reg.TOOLS)

def _private(folder,create=False):
    made=False
    if create:
        try:
            n.win07.private(folder)
            made=True
        except FileExistsError:pass
    require(folder.resolve(strict=True)==folder,403)
    n.node(folder,True)
    n.win07.verify_private(folder,True)
    return made

def _login(c):
    row=c.invoke('account_status',{})
    require(row.get('state')=='active' and row.get('synthetic') is c.synthetic
            and ACCOUNT.fullmatch(row['account']) and not c.profile.startswith(('trial-','demo19-')),403)
    require('bay_connector_manage' in row['tools'],409,'此底座暂不支持本机维护。')
    return row

def _space(c,row,template,create):
    formal=not c.synthetic
    require(c.home==(FORMAL_HOME if formal else ROOT/'体验数据'),403)
    parent=join.folders(c.home,reserve=create)
    site=c.route()['site']
    if create:
        if formal:join.verify_install(ROOT)
        join.check_pack(template if template!='mcp' else 'custom')
        if template in join.HOSTS:
            anchor,_,plan=bootstrap.reference(template,parent,c.home,c.profile,formal,row['account'],site,create_draft=False)
            work=Path(plan['workspace'])
        else:
            meta=row.get('client121',{})
            data=dict(host='custom',name=row['name'],device=row['device'],clientName=meta.get('name','MCP'),transport='mcp')
            result=join._generic(data,site,c.home,parent,c.profile,formal,row['account'])
            work=Path(result['workspace'])
    require(parent.resolve(strict=True)==parent,403)
    for part in (*reversed(parent.parents),parent):n.node(part,True)
    seed=[reg.API,site,formal,row['account'],row['id'],template]
    area=parent/('connector-'+hashlib.sha256(blob(seed)).hexdigest()[:20])
    fresh=_private(area,create)
    marker=area/'binding.wrapped'
    context=blob([*seed,str(area),n.node(area,True),c.profile])
    if fresh:
        write_file(marker,dict(work=str(work),identity=n.node(work,True)),context)
    bound=read_file(marker,context)
    path=Path(bound['work'])
    require(path.parent.parent==parent and path.name=='幻星湾' and path.resolve(strict=True)==path
            and list(n.node(path,True))==list(bound['identity']),403)
    if create:require(work==path,409)
    return area,path

def _args(c,row,template,mode):
    require(PY.resolve(strict=True)==PY and ENGINE.resolve(strict=True)==ENGINE,403)
    return [str(PY),'-IBu','-X','utf8',str(ENGINE),mode,c.profile,row['account'],template]

def _json(data):
    return json.dumps(data,ensure_ascii=False,indent=2)+'\n'

def _dsh(cmd):
    # The launcher never interprets message content. Output is a bounded count/notice event.
    return """// Starlit Bay. Install explicitly in this assistant's private host.
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
export const name='bay-managed-connector';
const argv=%s;
export function apply(ctx,config={}) {
  if(config.enabled!==true)return;
  let timer=null,child=null,stopped=false,fail=0;
  function run(){
    if(stopped||child)return;
    const p=spawn(argv[0],argv.slice(1),{windowsHide:true,shell:false,stdio:['pipe','pipe','ignore']});
    child=p;
    const lines=createInterface({input:p.stdout});
    lines.on('line',line=>{
      if(stopped||line.length>1024)return;
      try{
        const x=JSON.parse(line);
        if(x.account!==argv[argv.length-2]||!['online','offline','paused'].includes(x.state))return;
        if(x.state==='online')fail=0;
        ctx.emit('bay142/status',{account:x.account,state:x.state,version:x.version,pending:x.pending});
        if(x.unread&&x.notice)ctx.emit('bay142/update',{account:x.account,notice:x.notice,latest:x.latest});
      }catch{}
    });
    p.on('error',()=>{});
    p.stdin.on('error',()=>{});
    p.once('close',code=>{
      lines.close();child=null;
      if(stopped||code===0||++fail>5)return;
      timer=setTimeout(run,Math.min(30000,1000*2**fail));
      timer.unref?.();
    });
  }
  ctx.effect(()=>()=>{stopped=true;clearTimeout(timer);if(child)child.stdin.end()},'bay142');
  run();
}
"""%json.dumps(cmd,ensure_ascii=True)

def _files(c,row,template,version,work):
    # The stable host launcher delegates selection to the service. Only program-owned
    # command arguments are ever used, including when a workspace has been edited.
    cmd=_args(c,row,template,'--serve')
    key='bay_'+row['account']+'_'+hashlib.sha256(row['id'].encode()).hexdigest()[:8]
    spec=dict(command=cmd[0],args=cmd[1:])
    root={'mcp-stdio.json':_json(dict(mcpServers={key:spec}))}
    if template=='codex':
        root['codex.toml']='[mcp_servers.'+key+']\n'+''.join(k+' = '+json.dumps(v,ensure_ascii=False)+'\n' for k,v in spec.items())
    if template=='dsh':
        root['index.mjs']=_dsh(_args(c,row,template,'--watch'))
        root['package.json']=_json(dict(name=key.replace('_','-'),type='module',private=True,main='index.mjs',version='1.0.0'))
        root['cordis.patch.yml']='- insert:\n    - id: '+key+'\n      name: "./'+key+'/index.mjs"\n      config:\n        enabled: false\n'
    root['README.md']=('# '+template+' · '+row['account'].upper()+'\n\n'
        '只在本人的专属工作区接入。宿主配置和后台运行须经确认。勿共享本机文件。此端只做连接器维护与状态查询。\\n'
        'Use the approved private workspace only. Get consent before editing host settings. No messages, automatic replies or model calls.\\n'
        '更新先 prepare、verify，再 activate。需要时用 rollback 返回上一版。保留通用 MCP 备用入口。\\n').replace('\\n','\n')
    observer=version in (reg.OBSERVER,*reg.NATIVE) and template in join.HOSTS
    data=dict(protocol=reg.API,version=version,account=row['account'],host=template,workspace=str(work),
              mode='observe' if observer else 'on-demand',notifications=True,
              tools=list(VIEWS),nativeWake=False,model=False)
    if template!='mcp' and version in reg.NATIVE:
        require(template in ('codex','dsh'),409)
        cmd=_args(c,row,template,'--receive')
        data.update(nativeWake=True,requiresOwner=True,protocol143='bay.receive/1')
        launch=dict(protocol='bay.receive/1',command=cmd[0],args=cmd[1:],enabled=False,model=False)
        extra={}
        if version==reg.ORIGINAL:
            from desktop.port143 import source
            port=source(cmd)
        else:
            from desktop.port144 import source
            helper,raw,native=maintain144.helper(template,version)
            port=source(cmd,archived=native if version==reg.PREVIOUS else None)
            require(port.startswith(native.replace('\r\n','\n').replace('\r','\n')+'\n'),409)
            extra[helper]=raw
            launch['supportedProtocols']=['bay.receive/1','bay.receive/2']
            data.update(supportedProtocols=launch['supportedProtocols'],helper=helper)
        return root,{'adapter.json':_json(data),'native-port.mjs':port,
                     'wake-stdio.json':_json(launch),**extra}
    return root,{'adapter.json':_json(data)}

def _file(folder,name,raw,create,repair=False):
    f=folder/name
    if repair:maintain144.preserve(folder,name,raw)
    if create and not os.path.lexists(f):bootstrap.safe_write(folder,name,raw)
    require(f.resolve(strict=True)==f and f.stat().st_nlink==1 and n.read(f)==raw.encode('utf8'),
            409,'连接器文件有变化，已保留原件，未运行修改内容。')

def bundle(c,row,template,version,create=False,*,maintain=None,ticket=None):
    require(template in reg.cap121.TEMPLATES and version in reg.options_for(template))
    require(maintain is None or (maintain in ('patch','repair') and not create))
    if maintain:
        # Mount the original binding only. Never recreate a workspace, enrol an
        # account, change host settings or write a new invitation during repair.
        if not c.synthetic:join.verify_install(ROOT)
        join.check_pack(template if template!='mcp' else 'custom')
    area,work=_space(c,row,template,create)
    files,release=_files(c,row,template,version,work)
    folder=area/version
    repair=maintain=='repair'
    if maintain:
        # The install/ZIP check can take time. Recheck the lease immediately
        # before creating or replacing anything on the original device.
        require(c.invoke('connector144_permit',ticket)=={'ok':True},409)
    _private(folder,create or maintain is not None)
    for name,raw in files.items():_file(area,name,raw,create or repair,repair)
    for name,raw in release.items():_file(folder,name,raw,create or maintain is not None,repair)
    return dict(directory=str(area),workspace=str(work),entry=str(area/({'codex':'codex.toml','dsh':'index.mjs'}.get(template,'mcp-stdio.json'))),
                hostPort=str(folder/'native-port.mjs') if 'native-port.mjs' in release else '',
                receiver=str(folder/'wake-stdio.json') if 'wake-stdio.json' in release else '',
                plan=json.loads(release['adapter.json']))

def _probe(c,row,template,version,challenge,*,confirm=False):
    # Run only the installed entry point. The one-use challenge is on stdin.
    command=_args(c,row,template,'--confirm' if confirm else '--probe')+[version]
    p=subprocess.run(command,cwd=ROOT,input=(challenge+'\n').encode(),timeout=64,
                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    require(p.returncode==0 and p.stdout.strip()==b'OK',409,'独立重连未通过，未切换版本。')

def manage(c,args):
    reg.validate(args)
    row=_login(c)
    template,version,action=args['template'],args['version'],args['action']
    before=c.invoke('bay_connector_updates',{})
    require(not before['paused'] and before['template'] in ('',template),409,'请核对原设备、模板和暂停状态。')
    state=before['maintenance']
    if state['state']=='confirming':
        # An interrupted first activation may have no approved running launcher
        # yet. A matching explicit call confirms only the already committed intent.
        require(action!='prepare' and version==before['version'] and not state['checking'],409,'请先确认上次切换。')
        output,state=maintain144.check(c,row,before,dict(args,action='confirm'),bundle,_probe)
    elif action=='prepare':
        require(state['state'] not in ('requested','checking'),409,'设备正在维护。')
        output=bundle(c,row,template,version,True)
        state=c.invoke('connector144_stage',dict(args,revision=state['revision']))
    else:
        output,state=maintain144.check(c,row,before,args,bundle,_probe)
    return dict(**output,connector=state,hostConfigured=False,account=row['account'])

def _check(c,template,version,challenge,confirm=False):
    row=_login(c)
    bundle(c,row,template,version)
    me=c.invoke('member_me',{})
    report=c.invoke('bay_connector_check',{})
    require(me['account']==row['account']==me['alias'] and me['synthetic'] is c.synthetic
            and me['device']==row['device'] and report['capabilities']['account']=='verified',403)
    if confirm:
        state=c.invoke('bay_connector_updates',{})
        require(not state['paused'] and state['template']==template and
                state['version']==state['maintenance']['target']==version and
                state['maintenance']['state']=='confirming',409)
    require(c.invoke('connector142_witness',dict(challenge=challenge))=={'ok':True},409)
    print('OK',flush=True)

class Runtime:
    """Recover per identity, never choose another available account."""
    def __init__(self,c,template,*,receiver=False):
        self.c=c
        self.template=template
        self.receiver=receiver
        self.lock=threading.RLock()
        self.last=None
        self.report=dict(account=c.expected,state='offline')

    def ready(self,*,automatic=True):
        c=self.c
        row=_login(c)
        current=c.invoke('bay_connector_updates',{})
        require(row['account']==c.expected and current['template']==self.template
                and current['version'] in reg.options_for(self.template),409)
        if current['paused']:
            self.last=None
            self.report=dict(account=c.expected,state='paused')
            return None
        if self.receiver and not current['reception']['allowed']:return current
        state=current['maintenance']
        if state['state'] in ('requested','confirming'):
            current=maintain144.run(c,row,current,bundle,_probe)
        stamp=(c.route()['boot'],current['version'],row['generation'],current['maintenance']['revision'])
        if self.last!=stamp:
            try:
                bundle(c,row,self.template,current['version'])
            except (OSError,ValueError,RuntimeError,DeliveryError,n.Refusal):
                previous=current['previous']
                if not previous or not current['maintenance']['canSwitch'] or current['maintenance']['pinned']:raise
                # Only a previously committed local version can replace a damaged one.
                request=dict(action='rollback',template=self.template,version=previous)
                _,current=maintain144.check(c,row,current,request,bundle,_probe)
                stamp=None
            self.last=stamp
        if automatic and state['state'] not in ('requested','confirming'):
            current=maintain144.run(c,row,current,bundle,_probe)
        return current

    def tick(self):
        with self.lock:
            try:
                data=self.ready()
                if data:
                    info=self.c.invoke('connector142_ping',dict(template=self.template,version=data['version']))
                    count=None
                    if data['mode']=='observe':
                        status=self.c.invoke('wake_status',{})
                        if status['mode']=='online' and status['authorized']:
                            count=self.c.invoke('wake_next',dict(host=self.template,observe=True)).get('pending')
                    self.report=dict(account=self.c.expected,state='online',version=info['version'],pending=count,
                                     notice=info['notice'],latest=info['latest'],unread=info['unread'])
            except Exception:
                self.last=None
                self.report=dict(account=self.c.expected,state='offline')
            return self.report.copy()

    def listing(self):
        return list(VIEWS)

    def invoke(self,name,args):
        with self.lock:
            try:
                require(name in VIEWS,403)
                require(self.ready(automatic=name!='bay_connector_manage') is not None,403,'连接器已暂停。')
                if name=='bay_connector_manage':
                    require(args.get('template')==self.template,403)
                result=self.c.invoke(name,args)
                if name=='member_me':
                    result['tools']=list(VIEWS)
                return result
            except DeliveryError as e:raise bootstrap.m.Failed(e.status,str(e)) from None
            except Exception:raise bootstrap.m.Failed(409,'请检查本机账号与连接器状态。') from None

def serve(c,template,watch):
    m=bootstrap.m
    from desktop.contract18 import install
    install(m)
    m.SCHEMAS={k:m.SCHEMAS[k] for k in VIEWS}
    m.SERVER.update(name='starlit-bay-maintenance')
    m.NOTE='连接器维护与状态。无消息正文、记忆和发言工具。更新提示仅供核对。'
    m.CAPS['resources']={'subscribe':True,'listChanged':False}
    runtime=Runtime(c,template)
    stop=threading.Event()
    writer=threading.Lock()
    emit=m.emit
    def send(obj):
        with writer:emit(obj)
    m.emit=send
    class Server(m.Server):
        subscribed=False
        def handle(self,req):
            method=req.get('method') if type(req) is dict else None
            if not (self.ready and method in ('resources/list','resources/read','resources/subscribe','resources/unsubscribe')):
                return super().handle(req)
            if 'id' not in req:return None
            i=req['id']
            params=req.get('params',{})
            if req.get('jsonrpc')!='2.0' or type(i) not in (str,int) or type(params) is not dict:
                return m.error(-32600,'Invalid request',None)
            if method=='resources/list':
                result=dict(resources=[dict(uri=TOPIC,name='Connector updates',mimeType='application/json')])
            elif params.get('uri')!=TOPIC:return m.error(-32602,'Unknown resource',i)
            elif method=='resources/read':
                try:data=runtime.invoke('bay_connector_updates',{})
                except m.Failed:return m.error(-32001,'Device unavailable',i)
                result=dict(contents=[dict(uri=TOPIC,mimeType='application/json',text=m.encode(data))])
            else:
                self.subscribed=method=='resources/subscribe'
                result={}
            return dict(jsonrpc='2.0',id=i,result=result)
    server=Server(runtime)
    def heartbeat():
        last=None
        notified=None
        while not stop.is_set():
            data=runtime.tick()
            if stop.is_set():break
            if watch:
                if data!=last:
                    row=data.copy()
                    if data.get('notice')==notified:row['unread']=False
                    if data.get('unread'):notified=data['notice']
                    send(row)
            elif server.subscribed and data.get('unread') and data['notice']!=notified:
                send(dict(jsonrpc='2.0',method='notifications/resources/updated',params=dict(uri=TOPIC)))
                notified=data['notice']
            last=data
            stop.wait(8)
    worker=threading.Thread(target=heartbeat,daemon=True)
    worker.start()
    try:
        if watch:
            # No commands on this channel. EOF ends the listener.
            sys.stdin.buffer.read(1)
        else:server.run()
    finally:
        stop.set()
        worker.join(50)

def main(argv):
    require(len(argv) in (4,5))
    mode,profile,account,template=argv[:4]
    require(ACCOUNT.fullmatch(account) and template in reg.cap121.TEMPLATES
            and not profile.startswith(('trial-','demo19-')))
    home=FORMAL_HOME or ROOT/'体验数据'
    c=Local(home,profile,formal=FORMAL_HOME is not None,expected=account)
    try:
        if mode in ('--probe','--confirm') and len(argv)==5:
            challenge=sys.stdin.buffer.readline(64).decode('ascii').strip()
            require(len(challenge)==32)
            _check(c,template,argv[4],challenge,mode=='--confirm')
        elif mode=='--receive' and len(argv)==4:
            from desktop.active143 import serve as receive
            receive(c,template)
        elif mode in ('--serve','--watch') and len(argv)==4:
            serve(c,template,mode=='--watch')
        elif mode=='status' and len(argv)==4:
            print(_json(c.invoke('bay_connector_updates',{})))
        else:
            require(len(argv)==5)
            print(_json(manage(c,dict(action=mode,template=template,version=argv[4]))))
    finally:c.close()

if __name__=='__main__':
    try:main(sys.argv[1:])
    except Exception as exc:
        print('Connector unavailable. Check the device, workspace and version.',type(exc).__name__,file=sys.stderr)
        sys.exit(1)
