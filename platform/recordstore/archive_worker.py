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


def _example(archive, alias, data):
    """Restricted, bundled fixtures. No text, path, key or target comes from a client."""
    from desktop.example130 import archive_rows
    check(getattr(archive, '_owner_label', None) is None and alias in ('star', 'ink', 'yue', 'xi'))
    check(type(data) is dict and set(data) == {'action', 'lang'} and data['lang'] in ('zh-CN', 'en'))
    write = data['action'] == 'create'
    check(data['action'] == 'probe' or write and alias in ('star', 'ink'))
    plan = archive_rows(alias, data['lang'])
    with archive.v.lock:
        scope, writable = archive.v.scope(write)
        rows = archive.v.inventory(scope)
        # Check inventory by names, without opening other documents or returning
        # a private title, text, member ID or filename in the readiness response.
        names = {archive.v.prefix + row['key'] + '.json': row for row in plan}
        compatible = writable and all(r['name'] in names for r in rows.values())
        if not write:
            return dict(empty=not rows, compatible=compatible)
        check(compatible)
        source = None
        for request in plan:
            linked = request['kind'] == '约定'
            if linked:
                check(source is not None)
                request['source'] = source
            name = archive.v.prefix + request['key'] + '.json'
            prior = next((rid for rid, row in rows.items() if row['name'] == name), None)
            rid = prior or archive.execute(request, fixture=True)['id']
            doc = archive.execute(dict(op='read', id=rid))
            check(doc['origin'] == 'fixture' and doc['title'] == request['title']
                  and doc['topic'] == request['topic'] and doc['kind'] == request['kind']
                  and doc['number'] == 1 and doc['status'] in ('pending','live'))
            if request['kind'] == '原话':
                check(doc['lines'] == request['lines'] and doc['status'] == 'live')
                source = dict(id=rid, version=doc['version'], index=3)
            else:
                check(doc['text'] == request['text'])
            if linked:
                check(doc['source'] and all(doc['source'][k] == v for k,v in source.items()))
                if doc['status'] == 'pending':
                    key = n.hashof(['north-shore-confirm', request['key']])[:32]
                    archive.execute(dict(op='confirm', key=key, id=rid, etag=doc['etag']), fixture=True)
                    check(archive.execute(dict(op='read', id=rid))['status'] == 'live')
            else:
                check(not doc['source'] and doc['status'] == 'live')
        check(archive.v.scope(True)[0] == scope)
        return dict(verified=True)


def dispatch(archive,alias,channel,data):
    if channel=='codex_once':
        from codex_once import import_part
        return import_part(archive,alias,data)
    if channel in ('example130','seed'):
        check(len(archive.features)==2)
    if channel=='example130':
        return _example(archive, alias, data)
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
        if data.get('name')=='archive_context':
            check('archive-room' in archive.features)
        elif data.get('name') not in ('archive_me','archive_search','archive_recall','archive_read'):
            check('memory' in archive.features, '请先启用记忆库。')
        return agents.dispatch(archive,data)
    if channel in ('owner_correction','member_correction'):
        check('memory' in archive.features and data['op']=='edit')
        return archive.execute(data, reviewed=channel)
    check(channel=='desk' and type(data.get('op')) is str)
    if data['op'].startswith('folder_'):
        check('archive-room' in archive.features)
        return folders.dispatch(archive,data)
    if data['op'].startswith('profile_'):
        return profiles.dispatch(archive,data)
    return archive.execute(data)


def decline(status,message):
    send(sink,dict(type='refusal',status=status,message=message))


def main(features=frozenset(('archive-room','memory'))):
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
                archive.features=features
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
