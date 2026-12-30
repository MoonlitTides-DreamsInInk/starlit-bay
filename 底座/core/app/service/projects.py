"""Core-only schema. Kept under its 1.52 import name for the existing verifier."""
import sys
import re
from pathlib import Path
import json
from hashlib import sha256
from storage import ROOT,guard,blob,decode,hashof
sys.path.insert(0,str(ROOT/'modules'))
from center import uid,is_id,need,fresh,Denied,Conflict
COLORS=('blue','apricot','iris','rose','slate')
ROUTES=('local',)
SCHEMA='ldc-core-152.2'


def empty():
    return dict(usage='local',version=SCHEMA,owner=None,space=uid(),platform=uid(),
                members={},invitations={},devices={},catalog={},file_grants={},
                security=dict(accounts={},bindings={},epoch=0,events=[],locked=False),
                routes={},receipts={},permits={},originals={},extensions={})
def validate(data):
    d=decode(blob(data))
    guard(set(d)==set(empty()) and d['version']==SCHEMA and d['usage']=='local')
    from extension import validate_modules
    validate_modules(d)
    guard(is_id(d['space']) and is_id(d['platform']))
    guard(set(d['security'])==set(empty()['security']))
    guard(d['permits']==d['originals']=={} and all(v=={} for v in d['routes'].values()))
    guard(d['owner'] or not (d['file_grants'] or d['catalog']))
    if not d['owner']:
        guard(not any(d[k] for k in ('members','invitations','devices','routes','permits','receipts','originals')))
    else:
        o=d['owner']
        guard(all(is_id(o[k]) for k in ('id','admin','library','root','request')))
        guard(o['request'] in d['receipts'] and d['receipts'][o['request']]['op']=='claim')
    private=set()
    for key,m in d['members'].items():
        guard(is_id(key) and is_id(m['private']) and m['private'] not in private and m['color'] in COLORS)
        private.add(m['private'])
        guard(d['invitations'][m['invitation']]['member']==key)
    for key,i in d['invitations'].items():
        guard(is_id(key))
        if i.get('source')=='self':
            from admission import validate_admission
            validate_admission(i)
        else:guard(i['stage'] in ('issued','pending','accepted','closed'))
        if i['stage']=='accepted':guard(d['members'][i['member']]['invitation']==key)
        else:guard(not i['member'])
    guard(set(d['devices'])==set(d['routes']))
    for did,dev in d['devices'].items():
        guard(is_id(did) and dev['member'] in d['members'] and dev['route'] in ROUTES)
        scopes=d['routes'][did]
        guard(dev['state'] in ('waiting','bound','revoked') and (dev['state']=='bound' or not scopes))
    for key,receipt in d['receipts'].items():
        guard(is_id(key) and type(receipt)==dict and set(receipt)=={'op','hash','result'})
    from identity06 import validate_identity
    from archive import validate_files
    validate_identity(d)
    validate_files(d)
    guard(d==data)
