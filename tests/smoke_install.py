"""Windows-only. Exercise public setup, repair, portable backup and withdrawal in TEMP."""
# SPDX-License-Identifier: MPL-2.0
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
from queue import Queue, Empty
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread


def check(ok, step):
    if not ok:
        raise RuntimeError(step)


def env_for(work):
    env = {k: os.environ[k] for k in ('SystemRoot', 'SystemDrive', 'WINDIR') if k in os.environ}
    env['PATH'] = str(Path(env['SystemRoot']) / 'System32')
    for key,name in [('TEMP','tmp'), ('TMP','tmp'), ('USERPROFILE','user'),
                     ('LOCALAPPDATA','user/Local'), ('APPDATA','user/Roaming')]:
        (work/name).mkdir(parents=True, exist_ok=True)
        env[key] = str(work/name)
    return env


def setup(src, env, lines, expected, *, fails=False):
    # Input never selects the optional startup action. No PowerShell or desktop profile is loaded.
    cmd = Path(env['SystemRoot'])/'System32/cmd.exe'
    result = subprocess.run([cmd, '/d', '/c', '安装幻星湾.cmd'], cwd=src, env=env,
                            input=('\n'.join(map(str, lines)) + '\n\n\n').encode(),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=150)
    out = result.stdout.decode('utf8',errors='replace')
    check((result.returncode != 0) == fails and expected in out, 'Installer did not report: ' + expected)


@contextmanager
def host(root, env):
    # Check the same pipe protocol as the native shell. Never log generated secrets or session URLs.
    process = subprocess.Popen([root/'core/app/runtime/python.exe', '-IBu', '-X', 'utf8',
                                'desktop/host.py', '--formal'], cwd=root, env=env,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    q = Queue()

    def collect():
        for raw in process.stdout:
            q.put(raw)
        q.put(None)

    reader = Thread(target=collect, daemon=True)
    reader.start()

    def command(body=None, want='FORMAL'):
        if body is not None:
            process.stdin.write(body if isinstance(body,bytes) else json.dumps(body).encode()+b'\n')
            process.stdin.flush()
        while True:
            try:
                event = q.get(timeout=120)
            except Empty as exc:
                raise RuntimeError('Timed out waiting for ' + want) from exc
            check(event is not None, 'Desktop stopped before ' + want)
            kind,_,data = event.decode().strip().partition(' ')
            if kind in ('VERIFY','MODULE','OPEN','RUN','STOPPING','BACKINGUP'):
                continue
            check(kind == want, f'Expected {want}, got {kind}')
            if kind == 'FORMAL':
                info = json.loads(data)
                check(info['ok'], 'Request failed: ' + (body.get('op') if isinstance(body,dict) else 'open'))
                return info
            return None

    try:
        yield command
    finally:
        if process.poll() is None:
            try:
                process.stdin.write(b'0')
                process.stdin.close()
            except (BrokenPipeError, OSError):
                pass
        try:
            check(process.wait(timeout=100) == 0, 'Unclean host exit')
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise
        finally:
            reader.join(timeout=2)
            process.stdout.close()


def exercise(src, work):
    env = env_for(work)
    target, data, other = work/'用户 安装', work/'示例数据', work/'other'
    setup(src, env, ['5', target, data, 'INSTALL', ''], '已跳过开机启动')
    setup(src, env, ['2',target], '通过程序及安装登记核对')
    setup(src, env, ['1',target], '目标已存在', fails=True)
    marker = target/'.ldc13-install.json'
    before = marker.read_bytes()
    record = json.loads(before)
    check(record['edition']=='starlit-bay-public' and not (data/'单机数据').exists(), 'New install state')
    # Simulate the registration from a different release line, only inside this temporary fixture.
    marker.write_text(json.dumps(dict(record, edition='standalone')),encoding='utf-8')
    setup(src, env, ['4',target,'UPDATE'], '只能更新公开版', fails=True)
    check(not (target/'.ldc20-updating.json').exists(), 'Unrelated install changed')
    marker.write_bytes(before)
    print('PASS setup with split data path, existing target and foreign edition rejected',flush=True)

    secret = secrets.token_urlsafe(24)
    with host(target, env) as ask:
        start = ask(b'1')
        check(start['state']=='new' and Path(start['home']) == data/'单机数据','Uninitialized location')
        code = ask({'op':'generate16'})['code']
        created = ask(dict(op='create16',code=code,name='合成管理员',password=secret,consent=True))
        check(created['state']=='ready' and not created['resident'],'First creation')
        ask(dict(op='login',password=secret,resident=False), 'READY')
    print('PASS synthetic owner, first login and normal stop',flush=True)
    path = work/'local-copy.hxwbak'
    with host(target, env) as ask:
        check(ask(b'1')['state']=='ready','Reopen installed library')
        exported = ask(dict(op='export16',file=str(path),key=code,password=secret))
        verified = ask(dict(op='verify16',file=str(path),key=code))
        check(path.is_file() and verified['counts']==exported['counts'],'Read-back mismatch')
    print('PASS portable synthetic backup and read-back on this computer',flush=True)

    removed = target/'web/base/index.html'
    original = removed.read_bytes()
    removed.unlink()
    setup(src, env, ['2',target], '程序不完整', fails=True)
    setup(src, env, ['4',target,'UPDATE'], '原安装登记已核对')
    check(marker.read_bytes()==before and removed.read_bytes()==original,'Same-line repair')
    with host(target, env) as ask:
        check(ask(b'1')['state']=='ready','Repair preserved library')
        ask(dict(op='login',password=secret,resident=False), 'READY')
    print('PASS file loss detected, repaired, same installation and login preserved',flush=True)

    setup(src, env, ['1',other,'INSTALL',''], '已跳过开机启动')
    setup(src, env, ['3',other,'UNDO'], '已撤回')
    check(not other.exists(), 'Unused installation not withdrawn')
    print('PASS one-directory setup and withdrawal before data creation',flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist',type=Path,required=True)
    args=parser.parse_args()
    if sys.platform!='win32':
        parser.error('Windows x64 is required')
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from native_smoke import stage
    source=Path(os.path.abspath(args.dist))
    temp=Path(os.path.abspath(os.environ['TEMP']))
    check(temp.resolve(strict=True)==temp and not temp.is_relative_to(source),'Choose a separate local TEMP')
    with TemporaryDirectory(prefix='si-',dir=temp) as folder:
        work=Path(folder)
        stage(source,work/'setup')
        exercise(work/'setup',work)
    print('PASS isolated installer test removed')


if __name__=='__main__':
    main()
