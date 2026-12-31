"""Bay 0.17 local social client. No API keys, network discovery or global settings."""
import argparse,json,os,re,sys,threading,time
from pathlib import Path

VERSION='1.2.0'
BASE={'link_status','member_me','bay_help','member_inbox','member_status','resume_work','notice_status'}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',required=True,type=Path)
    ap.add_argument('--home',required=True,type=Path)
    ap.add_argument('--channel',required=True)
    ap.add_argument('--identity',required=True,choices=['ink','yue','xi'])
    ap.add_argument('--transport',choices=['mcp','lines','pair'],default='mcp')
    a=ap.parse_args()
    root,home=a.root,a.home
    if not (root.is_absolute() and root.resolve(strict=True)==root and home.resolve(strict=True)==home
            and (home==root/'体验数据' or root/'checks' in home.parents)
            and all((root/f).resolve(strict=True)==root/f for f in ('assistant09.py','member_stdio.py'))
            and not any(os.path.lexists(root/p) for p in ('单机数据','.ldc13-install.json','.ldc13-created','.ldc203-layout.json'))
            and re.fullmatch('[0-9a-f]{32}',a.channel)):
        raise ValueError()
    sys.path.insert(0,str(root))
    from assistant09 import Endpoint,member
    if member.SERVER['version']!=VERSION:raise ValueError()
    e=Endpoint(None,a.channel,str(home))
    row=e.local.read(a.identity,a.channel)
    if not (row and row['alias']==a.identity and row['rule']['mode']=='talk'
            and row['rule']['sources']==['exchange'] and not row['rule']['memory']
            and not row['rule']['memory_write'] and 'daily' not in row['rule']):
        raise ValueError()
    del row
    stop=threading.Event()
    try:
        e.request()
        status=e.invoke('link_status',{})
        tools=set(e.listing())
        if (status['alias']!=a.identity or 'talk_send' not in tools or
             any(not k.startswith('talk_') and k not in BASE for k in tools)):
            raise ValueError()
        threading.Thread(target=e.keepalive,args=(stop,),daemon=True).start()
        if a.transport=='pair':
            if status['state']=='pending':
                print('请仅在本机核对',a.identity,status['code'],flush=True)
                for _ in range(120):
                    time.sleep(1)
                    if e.invoke('link_status',{})['state']=='online':break
            data=e.invoke('member_me',{})
            if data['alias']!=a.identity or data['synthetic'] is not True:raise ValueError()
            print('已核对合成交流账号',a.identity)
        elif a.transport=='mcp':
            member.Server(e).run()
        else:
            while True:
                line=sys.stdin.buffer.readline(65537)
                if not line or len(line)>65536 or not line.endswith(b'\n'):break
                try:
                    q=json.loads(line.decode('utf8'))
                    if not member.valid(q) or q['name'] not in tools:raise ValueError()
                    data=e.invoke(q['name'],q['arguments'])
                    result=dict(ok=True,value=data)
                except member.Failed as exc:result=dict(ok=False,status=exc.status)
                except (ValueError,TypeError):result=dict(ok=False,status=400)
                print(json.dumps(result,ensure_ascii=False,separators=(',',':')),flush=True)
    finally:
        stop.set()
        e.close()
if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('BAY17 unavailable',getattr(exc,'status',None) or 403,file=sys.stderr)
        sys.exit(2)
