"""Reclaim only the disposable host folders registered by this build.

The desktop may terminate stdio runners without Python shutdown. An OS file
lock, independent of heartbeats, distinguishes an abandoned host from a slow one.
"""
import msvcrt,re,shutil,stat,threading
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'checks'
VALID=re.compile(r'(native15|xi19)-[a-z0-9_]{8}')
def registered(folder):
    if not (folder.parent==ROOT and VALID.fullmatch(folder.name) and folder.resolve(strict=True)==folder):
        raise ValueError('unregistered folder')
    s=folder.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('temporary folder')
    return f'bay19|{folder.name}|{s.st_dev}|{s.st_ino}|{s.st_ctime_ns}'.encode('ascii')

def lock(f):
    f.seek(0)
    msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)

class Ownership:
    def __init__(self,folder):
        value=registered(folder)
        self.folder=folder
        self.path=ROOT/('.guard19-'+folder.name)
        self.handle=self.path.open('xb+')
        try:
            lock(self.handle)
            self.handle.write(value)
            self.handle.flush()
        except Exception:
            self.handle.close()
            raise

    def close(self):
        self.handle.close()
        if not self.folder.exists():self.path.unlink(missing_ok=True)

def reap():
    if ROOT.resolve()!=ROOT:return
    for mark in ROOT.glob('.guard19-*'):
        try:
            name=mark.name[len('.guard19-'):]
            if not VALID.fullmatch(name) or mark.resolve()!=mark or not mark.is_file():continue
            folder=ROOT/name
            with mark.open('r+b') as handle:
                lock(handle)
                stamp=handle.read(128)
                if not stamp.startswith(('bay19|'+name+'|').encode()):continue
                if folder.exists():
                    if stamp!=registered(folder):continue
                    if any(x.lstat().st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT for x in folder.rglob('*')):continue
                    if stamp!=registered(folder):continue
                    shutil.rmtree(folder)
            mark.unlink(missing_ok=True)
        except (OSError,ValueError):continue

def watch(stop):
    def loop():
        while not stop.wait(6):reap()
        reap()
    thread=threading.Thread(target=loop,name='bay19-temp',daemon=True)
    thread.start()
    return thread
