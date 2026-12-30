"""Start the registered single-user installation or a separate synthetic desktop."""
from pathlib import Path
import contextlib
import io
import os
import runpy
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]

def emit(value):
    try:
        sys.stdout.write(value + '\n')
        sys.stdout.flush()
        return True
    except (OSError,ValueError):
        return False

def channel():
    # The controlling process supplies one pipe. Its closure is also a stop request.
    event = threading.Event()
    def read():
        try:
            os.read(sys.stdin.fileno(),1)
        except OSError:
            pass
        finally:
            event.set()
    threading.Thread(target=read, name='desktop-owner', daemon=True).start()
    return event

def verify():
    with contextlib.redirect_stdout(io.StringIO()):
        runpy.run_path(str(ROOT/'core'/'tools'/'verify_files.py'),run_name='__main__')

def run():
    if sys.stdin.isatty() or sys.stdout.isatty() or os.read(sys.stdin.fileno(),1)!=b'1':
        return 2
    if os.path.lexists(ROOT/'.ldc20-updating.json'):
        emit('ERROR VERIFY')
        return 1
    registered=any(os.path.lexists(ROOT/k) for k in ('.ldc13-install.json','.ldc13-created','.ldc203-layout.json','单机数据'))
    if sys.argv[1:]==['--pair15'] and not registered:
        emit('VERIFY')
        sys.path.insert(0,str(ROOT/'checks'))
        import isolated15
        return isolated15.run(emit,channel(),verify)
    formal=sys.argv[1:]==['--formal']
    splash=sys.argv[1:]==['--splash']
    if not formal and (sys.argv[1:] not in ([],['--splash']) or registered):
        emit('ERROR VERIFY')
        return 1
    stage='VERIFY'
    try:
        emit(stage)
        verify()
        sys.path.insert(0,str(ROOT))
        if formal:
            if os.path.lexists(ROOT/'体验数据'):
                raise ValueError('mixed installation')
            from install13 import verify_install
            verify_install(ROOT)
            from desktop.formal13 import launch
            return launch(emit,channel)
        closed=channel()
        if closed.is_set():return 0
        from desktop.foundation import open_base,check_stopped
        from desktop.bus import Bus
        from desktop.gateway import serve
        folder=ROOT/'体验数据'
        stage='OPEN'
        first=not os.path.lexists(folder/'独立示例库')
        emit('CREATE' if first else 'REOPEN')
        def progress(index,total):
            emit(f'SPACE {index}/{total}')
        with open_base(folder,progress=progress if splash else None) as base:
            stage='MODULE'
            emit(stage)
            if not closed.is_set():
                bus=Bus(base,folder)
                try:
                    bus.start(first)
                    with serve(bus) as server:
                        stage='RUN'
                        if splash and bus.supervisor.status=='starting':
                            # Don't load the base UI just to reload it once the archive opens.
                            # Slow or missing modules must still leave a usable workbench.
                            emit('ARCHIVE')
                            limit=time.monotonic()+16
                            while bus.supervisor.status=='starting' and not closed.is_set():
                                remaining=limit-time.monotonic()
                                if remaining<=0:break
                                bus.supervisor.start_job.join(min(.10,remaining))
                        if not closed.is_set() and emit('READY '+server.url):
                            while not closed.is_set() and not server.done.wait(.16):
                                pass
                        server.done.set()
                finally:
                    bus.close()
            stage='STOP'
            emit('STOPPING')
        check_stopped(folder)
        emit('STOPPED')
        return 0
    except (Exception,SystemExit):
        emit('ERROR '+stage)
        return 1

if __name__=='__main__':
    raise SystemExit(run())
