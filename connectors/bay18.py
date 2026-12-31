"""One client per profile. No chat log, global configuration, secrets or remote endpoints."""
import argparse,json,sys,os,threading
from pathlib import Path

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',required=True,type=Path)
    ap.add_argument('--home',required=True,type=Path)
    ap.add_argument('--profile',required=True)
    ap.add_argument('--transport',choices=['mcp','lines'],default='mcp')
    ap.add_argument('--wake-account')
    ap.add_argument('--wake-host',choices=('codex','dsh'),default='codex')
    ap.add_argument('--formal',action='store_true')
    ap.add_argument('--wake-mode',choices=('observe','receipt','native'))
    ap.add_argument('--expect-account')
    ap.add_argument('--status-only',action='store_true')
    ap.add_argument('--workspace',type=Path)
    ap.add_argument('--workspace-mode',choices=('observe','native'))
    a=ap.parse_args()
    if a.wake_mode and not a.wake_account:raise ValueError()
    if a.workspace_mode and not a.workspace:raise ValueError()
    if a.workspace and (a.wake_account or a.status_only):raise ValueError()
    if a.expect_account and a.wake_account and a.expect_account!=a.wake_account:raise ValueError()
    if a.status_only and not a.wake_account:raise ValueError()
    r=a.root
    if (a.profile.startswith(('trial-','demo19-')) or r.resolve(strict=True)!=r or
        (r/'desktop/device18.py').resolve(strict=True)!=r/'desktop/device18.py'):
        raise ValueError()
    sys.path.insert(0,str(r))
    import member_stdio as m
    from desktop.contract18 import install
    from desktop.device18 import Local,MANAGE
    from desktop.errors import DeliveryError
    if m.SERVER['version']!='1.2.0':raise ValueError()
    install(m)
    m.SERVER.update(name='bay18')
    client=Local(a.home,a.profile,formal=a.formal,expected=a.expect_account or a.wake_account)
    if a.workspace:
        m.SCHEMAS['workspace_status']=('核对本人专属工作区和收件连接，不含路径、凭据或消息。',m.fields())
        m.READS.add('workspace_status')
    if a.status_only:
        m.SCHEMAS.clear()
        m.SCHEMAS['bay20_status']=('查看此端收件状态和数量，不显示正文。',m.fields())
        m.READS={'bay20_status'}
        m.NOTE='此入口只提供幻星湾收件状态。不能读取内容、发言或更改设置。'
    stop=threading.Event()
    class Endpoint:
        def invoke(self,name,args):
            try:
                if a.workspace and name=='workspace_status' and not args:
                    return dict(listener.report)
                if a.status_only:
                    if name!='bay20_status' or args:raise DeliveryError(403,'仅限查询收件状态。')
                    row=client.invoke('account_status',{})
                    data=dict(synthetic=client.synthetic,state=row['state'],mode=listener.mode,listener=listener.state)
                    if row['state']=='active':
                        wake=client.invoke('wake_status',{})
                        if wake['account']!=a.wake_account:raise DeliveryError(403,'请核对原账户。')
                        data.update(online=a.wake_host in wake['listeners'],receiving=wake['mode'],
                                    held=wake['held'],working=wake['working'],pending=wake['pending'],
                                    completed=wake['completed'])
                    return data
                return client.invoke(name,args)
            except DeliveryError as e:raise m.Failed(e.status,str(e)) from None
            except Exception:raise m.Failed(503,'本机绑定未核对，请稍后查看状态。') from None
        def listing(self):
            if a.status_only:return ['bay20_status']
            try:
                current=self.invoke('account_status',{})
                if current['state']=='active':
                    result=[i for i in current['tools'] if i not in ('account_apply','account_cancel')]
                    if a.workspace:result.append('workspace_status')
                    return result
                if current['state']=='pending':return ['account_status','account_cancel']
                return ['account_status','account_apply']
            except m.Failed:return ['account_status']
    ep=Endpoint()
    listener=None
    if a.workspace:
        folder=Path(__file__).resolve().parent
        tool=folder/'workspace120.py'
        if tool.resolve(strict=True)!=tool:raise ValueError()
        sys.path.insert(0,str(folder))
        from workspace120 import Workspace,WorkspaceListener
        ws=Workspace(r,a.home,a.profile,a.wake_host,a.workspace,formal=a.formal,account=a.expect_account)
        listener=WorkspaceListener(ws,a.workspace_mode or 'observe').start()
    elif a.wake_account is not None:
        from desktop.listener19 import Listener
        listener=Listener(a.home,a.profile,a.wake_account,a.wake_host,
                          formal=a.formal,mode=a.wake_mode).start()
    def heartbeat():
        while not stop.wait(15):
            try:ep.invoke('account_status',{})
            except m.Failed:continue
    if listener is None:threading.Thread(target=heartbeat,daemon=True).start()
    try:
        if a.transport=='mcp':
            m.Server(ep).run()
        else:
            while True:
                line=sys.stdin.buffer.readline(65537)
                if not line or len(line)>65536 or not line.endswith(b'\n'):break
                try:
                    req=json.loads(line.decode('utf8'))
                    if not m.valid(req):raise ValueError()
                    value=ep.invoke(req['name'],req['arguments'])
                    result=dict(ok=True,value=value)
                except m.Failed as exc:result=dict(ok=False,status=exc.status,error=str(exc))
                except (TypeError,ValueError):result=dict(ok=False,status=400)
                print(json.dumps(result,ensure_ascii=False,separators=(',',':')),flush=True)
    finally:
        stop.set()
        if listener:listener.close()
        client.close()
if __name__=='__main__':
    try:main()
    except Exception:
        print('Bay18 unavailable',file=sys.stderr)
        sys.exit(2)
