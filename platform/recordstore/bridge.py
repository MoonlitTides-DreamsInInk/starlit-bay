"""Trusted adapter. All record bodies are M01 objects. No local shadow DB."""
import hashlib
import json
import re
import threading
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'core' / 'app'))
import core152 as core
import native_core as n

MANIFEST = dict(id='archive-room', version='0.2.0', api=1, capabilities=['identity', 'private.access'])
LIMIT = 1024*1024
ID = re.compile('[0-9a-f]{32}').fullmatch

class Invalid(Exception):
    pass

class Changed(Invalid):
    pass

class Unavailable(Invalid):
    pass

def check(ok, message='记录不完整，请刷新后核对。'):
    if not ok:
        raise Invalid(message)

def mount(client, operation, entry):
    """Owner-only. The host explicitly chooses each transition."""
    args = dict(operation=operation)
    if operation == 'register':
        args['manifest'] = MANIFEST.copy()
    else:
        args.update(id=entry['id'], revision=entry['revision'])
    key = n.code()
    result = client.action(client.call('/state'), 'module', args, key)
    check(client.receipt('admin', key)['result'] == result)
    return result

class Vault:
    def __init__(self, client):
        self.c = client
        self.lock = threading.RLock()
        rows = client.call('/modules/list')['modules']
        selected = [r for r in rows if r['manifest']==MANIFEST and r['status']=='enabled']
        if len(selected)!=1:
            raise Unavailable('档案室尚未启用，或接口版本不符。')
        self.entry = dict(id=MANIFEST['id'], revision=selected[0]['revision'], api=1)
        first = self.context()
        self.member, self.ns = first['member'], first['namespace']
        self.prefix = 'ar-' + self.ns[:28] + '-'
        self.cache = {}
        self.meta_prefix = 'am-' + self.ns[:28] + '-'
        self._last = None

    def context(self):
        return self.c.call('/modules/context', self.entry)

    def scope(self, write=False):
        ctx = self.context()
        if (ctx['member'],ctx['namespace']) != (self.member,self.ns) or ctx['private_access']=='none':
            self.cache.clear()
            raise Unavailable('当前身份没有这个私人空间的读取权限。')
        rows = self.c.call('/files/spaces')['spaces']
        room = next((x for x in rows if x['room']=='mine'), None)
        if not room:
            raise Unavailable('当前私人空间不可访问。')
        writable = room['write'] and ctx['private_access']=='write'
        if write and not writable:
            raise Unavailable('当前空间为只读。')
        return dict(room='mine', stamp=room['stamp']), writable

    def inventory(self, scope):
        page, found, rev = 0, {}, None
        while True:
            data = self.c.call('/files/list',dict(**scope,folder='*',q=self.prefix,trash=False,page=page))
            if page and rev!=data['revision']:
                raise Changed('目录有变动，请刷新。')
            rev = data['revision']
            if page==0 and self._last and self._last[:2]==(scope['stamp'],rev):
                return self._last[2]
            for row in data['items']:
                if re.fullmatch(self.prefix+r'[0-9a-f]{32}\.json',row['name']) and '档案室' in row['tags']:
                    found[row['id']]=row
            page += 1
            if page*data['size'] >= data['total']:
                self._last = (scope['stamp'],rev,found)
                return found

    def read(self, scope, row, version=None, *, meta=''):
        v = version or row['latest']
        check(v['bytes'] <= LIMIT+16384)
        key = (scope['stamp'],row['id'],v['id'],v['sha'])
        if key in self.cache:
            return self.cache[key]
        buf = bytearray()
        while len(buf)<v['bytes']:
            chunk = self.c.call('/files/read',dict(**scope,id=row['id'],version=v['id'],offset=len(buf),length=LIMIT))
            check(len(chunk)==min(LIMIT,v['bytes']-len(buf)))
            buf.extend(chunk)
        check(hashlib.sha256(buf).hexdigest()==v['sha'])
        value = json.loads(buf)
        check(value['format']=='archive/1' and value['space']==self.ns and value['member']==self.member)
        if meta:
            check(value['record']==meta and row['name']==self.meta_prefix+meta+'.json')
        else:
            check(row['name']==self.prefix+value['record']+'.json')
        record = value['item']
        if len(self.cache)>=96:
            self.cache.clear()
        self.cache[key]=record
        return record

    def versions(self, scope, row):
        out = []
        for page in range((row['total']+19)//20):
            part = self.c.call('/files/history',dict(**scope,id=row['id'],page=page))
            if part['item']['etag']!=row['etag']:
                raise Changed('已产生新的版本。')
            out.extend(part['versions'])
        check(len(out)==row['total'])
        return out

    def _meta(self,scope,name):
        check(name in ('profile','folders','organizer11','codexnames'))
        filename=self.meta_prefix+name+'.json'
        rows=self.c.call('/files/list',dict(**scope,folder='*',q=filename,trash=False,page=0))
        entries=[r for r in rows['items'] if r['name']==filename and '档案室' in r['tags']]
        check(rows['total']<=rows['size'] and len(entries)<=1,'元数据不唯一，请核对当前成员。')
        return entries[0] if entries else None

    def meta_read(self,name):
        with self.lock:
            scope,_=self.scope()
            row=self._meta(scope,name)
            if row is None:return '',{}
            item=self.read(scope,row,meta=name)
            check(item['type']==name and isinstance(item['payload'],dict))
            if self.scope()[0]!=scope:raise Unavailable('授权已改变。')
            return row['etag'],json.loads(n.blob(item['payload']))

    def meta_write(self,name,payload,revision):
        with self.lock:
            scope,_=self.scope(True)
            row=self._meta(scope,name)
            if revision!=(row['etag'] if row else ''):
                raise Changed('另一窗口已更新，请刷新后再修改。')
            check(type(payload) is dict and len(n.blob(payload))<=384*1024,'资料过大，请缩减后再保存。')
            result=self.commit(scope,dict(type=name,payload=payload),n.code(),row,meta=name)
            return result['etag']

    def commit(self, scope, item, key, base=None, *, meta=''):
        check(type(key) is str and ID(key))
        same, _ = self.scope(True)
        if same!=scope:
            raise Changed('授权有变动，请重新打开。')
        filename = base['name'] if base else self.prefix+key+'.json'
        if meta:filename=self.meta_prefix+meta+'.json'
        raw=n.blob(dict(format='archive/1',space=self.ns,member=self.member,
                        record=meta or filename[len(self.prefix):-5],item=item))
        check(len(raw)<=LIMIT+16384,'本次条目过长，请拆分成多份资料。')
        body=dict(**scope,key=key,name=filename,folder='',tags=['档案室'],note='私人档案',
                  id=base['id'] if base else '',base=base['etag'] if base else '',
                  bytes=len(raw),sha=hashlib.sha256(raw).hexdigest())
        start = self.c.call('/files/begin',body)
        if 'committed' in start:
            return start['committed']
        job=start['upload']
        off=start['offset']
        try:
            while off<len(raw):
                chunk=raw[off:off+LIMIT]
                got=self.c.call('/files/chunk',chunk,{'X-Upload':job,'X-Offset':str(off)})
                off+=len(chunk)
                check(got['offset']==off)
        except Exception:
            try:self.c.call('/files/abort',dict(upload=job))
            except Exception:pass
            raise
        result=self.c.call('/files/finish',dict(**scope,key=key,upload=job))
        check(self.c.receipt('files',key,scope=scope)==result)
        return result
