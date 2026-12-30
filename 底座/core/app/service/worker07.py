"""One Windows job, one process and one loopback listener. No public management route."""
import sys

def main():
    # No project import, key, listening socket or data handle until the supervisor
    # has attached and verified the Windows job.
    if sys.stdin.buffer.readline(32)!=b'LDC07-ATTACHED\n':return 3
    from pathlib import Path
    import json,threading,os
    root=Path(__file__).resolve().parent
    sys.path.insert(0,str(root))
    import win07
    if not win07.in_job() or not sys.flags.isolated or not sys.dont_write_bytecode:return 3
    from keyring06 import Access
    from app import Server
    from watch07 import Monitor
    from storage import blob,decode,guard
    from registry import Denied
    from deploy07 import Instance,inventory
    def send(**payload):
        sys.stdout.buffer.write(blob(payload)+b'\n')
        sys.stdout.buffer.flush()
    def receive(limit):
        raw=sys.stdin.buffer.readline(limit)
        guard(raw.endswith(b'\n'))
        return decode(raw[:-1])

    send(result='isolated',pid=os.getpid())
    spec=receive(16384)
    access=Access(rescue=bool(spec['recovery']),recovery=spec.pop('recovery'))
    instance=Instance(root.parent,spec['files'])
    guard(instance.program==root)
    instance.layout()
    inventory(root,instance.files)
    m=Monitor(instance.root)
    m.memory=win07.LIMIT_MB
    server=Server(instance.home,False,spec['port'],instance.archive,access=access,monitor=m)
    p=server.p
    guard(instance.configured(p.store)==server.server_port)
    m.port=server.server_port
    m.base=spec['base']
    m.initial_count=len(p.store.head['backups'])
    thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.1},daemon=True)
    thread.start()

    def health(peak):
        guard(thread.is_alive())
        state=m.pulse(p,peak)
        if state=='full':m.draining.set()
        send(result=state)
    health(0)
    while True:
        command=receive(256)
        op=command.get('op')
        if op=='stop':
            if not m.drain(server,thread):return 4
            send(result='stopped')
            return 0
        if op=='probe':
            health(command['peak'])
            continue
        if m.draining.is_set():send(result='unavailable');continue
        if op=='backup':
            send(result='backup',batch=p.backup())
        elif op=='lock':
            with p.lock:p.clear()
            send(result='locked')
        elif op=='code':
            with p.lock:
                if p.identity.mode() in ('claim','recover'):send(result='code',code=p.issue())
                else:send(result=p.identity.mode())
        else:send(result='unavailable')

if __name__=='__main__':
    try:rc=main()
    except BaseException:rc=4
    sys.exit(rc)
