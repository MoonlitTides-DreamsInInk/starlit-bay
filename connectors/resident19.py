"""Opt-in stdio lifetime, no daily profile or real model. EOF/stop closes isolated hosts."""
import argparse,json,os,sys,threading
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    for key in ('root','home'):p.add_argument('--'+key,type=Path,required=True)
    for key in ('account','profile'):p.add_argument('--'+key,required=True)
    p.add_argument('--host',choices=('codex','dsh'),required=True)
    p.add_argument('--formal',action='store_true')
    p.add_argument('--wake-mode',choices=('observe','receipt','native'))
    args=p.parse_args()
    root=args.root
    if (root.resolve(strict=True)!=root or args.profile.startswith(('trial-','demo19-')) or
        (root/'desktop/device18.py').resolve(strict=True)!=root/'desktop/device18.py'):
        raise ValueError()
    sys.path.insert(0,str(root))
    # Match the wire protocol, independent of the desktop release.
    from member_stdio import SERVER
    from desktop.listener19 import Listener
    if SERVER['version']!='1.2.0':raise ValueError()
    def report(state):
        print(json.dumps(dict(host=args.host,state=state,synthetic=not args.formal,
                              mode=link.mode,pending=link.pending)),flush=True)
    link=Listener(args.home,args.profile,args.account,args.host,notify=report,
                  formal=args.formal,mode=args.wake_mode)
    # os.read avoids holding the buffered stdin lock when revoked by the owner.
    def parent():
        while True:
            data=os.read(0,256)
            if not data or b'stop' in data:break
        link.stop()
    threading.Thread(target=parent,daemon=True).start()
    link.run()

if __name__=='__main__':
    try:main()
    except Exception:
        print('Bay19 unavailable',file=sys.stderr)
        sys.exit(2)
