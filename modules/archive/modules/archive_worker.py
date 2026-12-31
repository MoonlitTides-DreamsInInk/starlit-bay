"""Bundled first-party archive process. Requests and callbacks only use parent pipes."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desktop.worker import WIRE,send,receive
from bridge import n, Invalid, Changed, Unavailable, check
from records import Archive
import profiles, folders, agents

source=sys.stdin.buffer
sink=sys.stdout.buffer


class CoreProxy:
    def call(self,path,payload=None,extra=None):
        if path=='/files/chunk':
            send(sink,dict(type='call',path=path,data=dict(upload=extra['X-Upload'],
                       offset=int(extra['X-Offset']))),payload)
        else:
            send(sink,dict(type='call',path=path,data=payload or {}))
        result=receive(source)
        if result['type']=='denied':
            raise n.Refusal(result['status'])
        if result['type']!='reply':
            raise EOFError()
        return result['binary'] if path=='/files/read' else result['value']

    def receipt(self,group,key,*,scope):
        check(group=='files')
        return self.call('/files/receipt',dict(**scope,key=key))


def dispatch(archive,alias,channel,data):
    if channel=='health':
        _,writable=archive.v.scope()
        return dict(ok=True,writable=writable)
    if channel=='seed':
        check(not getattr(archive,'_owner_label',None))
        from lab import fixture,_secondary
        with archive.v.lock:
            scope,_=archive.v.scope(True)
            if archive.v.inventory(scope):
                return dict(ok=True,seeded=False)
            if alias=='ink':
                fixture(archive)
            else:
                _secondary(archive,alias)
            return dict(ok=True,seeded=True)
    if channel=='agent':
        return agents.dispatch(archive,data)
    check(channel=='desk' and type(data.get('op')) is str)
    if data['op'].startswith('folder_'):
        return folders.dispatch(archive,data)
    if data['op'].startswith('profile_'):
        return profiles.dispatch(archive,data)
    return archive.execute(data)


def decline(status,message):
    send(sink,dict(type='refusal',status=status,message=message))


def main():
    instances={}
    send(sink,dict(type='ready',wire=WIRE,module='archive-room'))
    while True:
        request=receive(source)
        if request.get('type')!='request':
            break
        alias=request['alias']
        try:
            if alias not in instances:
                archive=Archive(CoreProxy())
                archive._lab_alias=alias
                instances[alias]=archive
            instances[alias]._owner_label=request.get('owner_label')
            result=dispatch(instances[alias],alias,request['channel'],request['payload'])
            send(sink,dict(type='return',value=result))
        except Changed as e:
            decline(409,str(e))
        except Unavailable as e:
            instances.pop(alias,None)
            decline(403,str(e))
        except Invalid as e:
            decline(400,str(e))
        except n.Refusal as e:
            if e.status in (401,403):
                instances.pop(alias,None)
            decline(e.status,str(e))
        except (KeyError,ValueError,TypeError,UnicodeError,RecursionError):
            decline(400,'内容或格式不符合要求。')


if __name__=='__main__':
    try:main()
    except (EOFError,BrokenPipeError):pass
