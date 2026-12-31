"""Pass the same --root, --home, --channel, --identity arguments as bay17.py."""
import json,pathlib,subprocess,sys
if __name__=='__main__':
    cmd=[sys.executable,'-IBu','-X','utf8',str(pathlib.Path(__file__).with_name('bay17.py')),*sys.argv[1:],'--transport','lines']
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            for name in ('link_status','member_me','talk_summary'):
                p.stdin.write(json.dumps(dict(name=name,arguments={})).encode()+b'\n')
                p.stdin.flush()
                raw=p.stdout.readline()
                if not raw:raise SystemExit('请核对绑定与工作台状态')
                r=json.loads(raw)
                if not r.get('ok'):raise SystemExit('未完成，请先完成本机核对')
                value=r['value']
                if name=='link_status' and value['state']!='online':raise SystemExit('请先在本机核准')
                if name=='member_me':print('合成账号',value['alias'])
                if name=='talk_summary':print('未读',value['count'])
        finally:p.stdin.close()
