"""Optional Windows regression with a pinned 1.2.0 or 1.2.1 public ZIP.

Only test-created public installations and synthetic records are used.
No repository access, existing installation, chat transcript or credentials.
"""
# SPDX-License-Identifier: MPL-2.0
import argparse
from base64 import b64encode
from hashlib import sha256
from http.client import HTTPConnection
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_install import PACKS, check, env_for, host, setup
from native_smoke import stage

PIN = '9b0b545916faf844a0376ee74c41144cc0035859fde90d21c7e560a6470070e3'


class LocalDesk:
    def __init__(self, url):
        self.m = re.fullmatch(r'(http://127\.0\.0\.1:(\d+))/#([a-f0-9]{64})', url)
        check(self.m, 'Unexpected service address')

    def call(self, op, **fields):
        http = HTTPConnection('127.0.0.1', int(self.m[2]), timeout=90)
        try:
            http.request('POST', '/api', body=json.dumps(dict(op=op, **fields)).encode(),
                         headers={'Content-Type':'application/json','Origin':self.m[1],'X-Archive':self.m[3]})
            res = http.getresponse()
            payload = json.loads(res.read())
            check(res.status == 200, f'{op} failed ({res.status})')
            return payload
        finally:
            http.close()

    def wait(self, *want):
        end = time.monotonic() + 75
        while time.monotonic() < end:
            state = self.call('first130', action='status')
            if all(state['states'].get(mid)=='enabled' for mid in want):
                return state
            time.sleep(.25)
        raise RuntimeError('Did not activate the expected package set')

    def confirm(self, markers, version, policy):
        state = self.wait(*(PACKS if version=='split' else PACKS[:3]))
        check(state['missing']==([] if version=='split' else ['memory']), 'Unexpected grants')
        check(self.call('member_memory120',action='status',args={})['requireConfirmation'] == policy,
              'An existing library was opted into direct corrections')
        for row in markers:
            item = self.call('read', id=row['id'])
            check((item['text'],item['version'])==(row['text'],row['version']), 'Record identity or content changed')

    def update(self, setup_folder, name):
        data = b64encode((setup_folder/'packages'/(name+'.hxwmod')).read_bytes()).decode('ascii')
        preview = self.call('manual104',action='inspect',data=data)
        check(preview['item']['version']==('1.2.4' if preview['item']['id']=='memory' else '1.2.2'), 'Incoming package version')
        self.call('manual104',action='install',data=data,stamp=preview['stamp'])


def open_existing(ask, password):
    check(ask(b'1')['state']=='ready','Expected enrolled public installation')
    return LocalDesk(ask(dict(op='login', password=password, resident=False),'READY'))


def run(source, old, work):
    env = env_for(work)
    blob = old.read_bytes()
    rev = {PIN:'1.2.0', '84731e16302b1863682a74a38862cedd8080748eedc611eb7f4ef1fbf7da81e8':'1.2.1'}.get(sha256(blob).hexdigest())
    check(rev, 'Use an original 1.2.0 or 1.2.1 public Windows archive')
    prior = work/('StarlitBay-' + rev)
    policy = rev == '1.2.0'
    with ZipFile(BytesIO(blob)) as package:
        for name in package.namelist():
            p = work/name
            check(p.resolve().is_relative_to(prior) and ':' not in name, 'Unexpected entry')
            p.parent.mkdir(exist_ok=True,parents=True)
            with p.open('xb') as out:
                out.write(package.read(name))
    setup_folder = work/'installer'
    stage(source,setup_folder)
    target, data = work/'old',work/'data'
    setup(prior,env,['5',target,data,'INSTALL',''],'已跳过开机启动')
    password = secrets.token_urlsafe(25)
    markers = []
    with host(target,env) as ask:
        check(ask(b'1')['state']=='new','Unexpected existing state')
        key = ask(dict(op='generate16'))['code']
        ask(dict(op='create16',code=key,name='合成用户',password=password,consent=True))
        api = LocalDesk(ask(dict(op='login',password=password,resident=False),'READY'))
        if rev == '1.2.1':
            api.wait(*PACKS)
            check(api.call('member_memory120',action='status',args={})['requireConfirmation'] is False,
                  'Unexpected starting policy')
        else:
            for name,mid in zip(('档案室','交流','协作'),PACKS):
                data64 = b64encode((prior/'packages'/(name+'.hxwmod')).read_bytes()).decode('ascii')
                preview = api.call('manual104',action='inspect',data=data64)
                check(preview['item']['version']=='1.2.0','Previous pinned module')
                api.call('manual104',action='install',data=data64,stamp=preview['stamp'])
                for _ in range(240):
                    if any(row['id']==mid and row['status']=='enabled' for row in api.call('desktop_modules')['modules']):
                        break
                    time.sleep(.25)
                else: raise RuntimeError('Initial module not ready')
        for kind, text in [('资料','Western marker Z18'),('待办','Review marker Z18')]:
            ident = api.call('create',kind=kind,title='Synthetic exercise',text=text,key=secrets.token_hex(16))['id']
            row = api.call('read',id=ident)
            markers.append(dict(id=ident,text=text,version=row['version']))
    print('PASS original ' + rev + ' installation, separate data folder and records')
    setup(setup_folder,env,['4',target,'UPDATE'],'原安装登记已核对')
    with host(target,env) as ask:
        api = open_existing(ask,password)
        api.confirm(markers,'split',policy)
        rows = api.call('manual104',action='list')['items']
        check(len(rows)==4 and all(r['version']==('1.2.4' if r['id']=='memory' else '1.2.2') for r in rows),'Expected four default packages')
        check(all(len(r['versions'])==(1 if rev=='1.2.0' and r['id']=='memory' else 2) for r in rows),'Expected historical versions')
    print('PASS updated modules, preserved previous versions, IDs and memory settings')
    backup = work/'synthetic.hxwbak'
    with host(target,env) as ask:
        check(ask(b'1')['state']=='ready','Expected clean stop')
        stats = ask(dict(op='export16',file=str(backup),key=key,password=password))['counts']
        check(stats==ask(dict(op='verify16',file=str(backup),key=key))['counts'],'Backup read-back')
    restore = work/'new'
    setup(setup_folder,env,['1',restore,'INSTALL',''],'已跳过开机启动')
    with host(restore,env) as ask:
        check(ask(b'1')['state']=='new','Expected empty target')
        plan = ask(dict(op='prepare16',file=str(backup),key=key))
        check(plan['counts']==stats,'Portable backup contents')
        ask(dict(op='commit16',code=plan['code'],name='合成用户',password=password,consent=True))
        api = LocalDesk(ask(dict(op='login',password=password,resident=False),'READY'))
        api.wait(*PACKS)
        check(api.call('member_memory120',action='status',args={})['requireConfirmation'] == policy,
              'Import must not relax memory review')
        found = api.call('list')['items']
        for row in markers:
            check(any(api.call('read',id=x['id'])['text']==row['text'] for x in found),
                  'Missing recovered content')
    print('PASS portable export, read-back and independent restore of records and review policy')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--previous',type=Path,required=True)
    ap.add_argument('--dist',type=Path,required=True)
    args = ap.parse_args()
    root=Path(os.path.abspath(args.dist))
    temp=Path(os.path.abspath(os.environ['TEMP']))
    check(sys.platform=='win32' and temp.resolve(strict=True)==temp and not temp.is_relative_to(root),
          'Use an independent Windows TEMP')
    with tempfile.TemporaryDirectory(dir=temp, prefix='up14-') as folder:
        run(root,args.previous,Path(folder))
    print('PASS isolated upgrade and restore installations removed')
