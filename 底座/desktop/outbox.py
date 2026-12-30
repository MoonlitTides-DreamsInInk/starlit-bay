"""Durable, per-operator delivery of small authorized notes. No chat or file import."""
import os, hashlib, re, threading, time
from .foundation import n,dpapi
from .recovery13 import before_commit

from .errors import DeliveryError,require

def eligible(args):
    if type(args)!=dict or args.keys()-{'title','text','topic','request_id','kind'}:
        return False
    if args.get('kind') not in ('笔记','待办'):return False
    for key,lim in [('title',90),('text',4000),('topic',28)]:
        value=args.get(key,'未分类' if key=='topic' else None)
        if type(value)!=str or not value.strip() or len(value)>lim or '\0' in value:return False
        if re.search(r'[\ud800-\udfff]',value):return False
    return True

def operation(source,seq):
    require(type(seq) is str and re.fullmatch(r'[a-zA-Z0-9_-]{8,96}',seq))
    # Bind the idempotency key to the issuing channel, separate from the UI.
    return hashlib.sha256(n.blob(['archive-v1',source,seq])).hexdigest()

MONTH=30*86400

class Outbox:
    """Archive-only durable requests. Keep a compact acknowledgement instead of the payload."""
    def __init__(self,folder,site):
        self.root=n.private_folder(folder/'待归档')
        self.identity=n.node(self.root,True)
        self.context=n.blob(['desktop-pending-1',str(folder),site])
        self.items={}
        self.receipts={}
        self.damaged=set()
        self.lock=threading.RLock()
        for path in self.root.iterdir():
            if re.fullmatch(r'\.transfer-[a-f0-9]{32}',path.name):
                try:
                    n.node(path)
                    path.unlink()
                except Exception:self.damaged.add(path.name)
                continue
            if path.suffix!='.wrapped' or not re.fullmatch('[0-9a-f]{64}',path.stem):continue
            key=path.stem
            try:
                value=self._load(key)
                require(type(value)==dict)
                if value.get('state') in ('delivered','removed'):
                    require(value['key']==key and type(value['expires']) is int and
                            re.fullmatch('[a-f0-9]{64}',value['digest']))
                    self.receipts[key]=value
                else:
                    require(self.key(value)==key and eligible(value['args']))
                    require(value['state'] in ('pending','held') and type(value['at']) is int)
                    self.items[key]=value
            except Exception:
                self.damaged.add(key)
        self.sweep()

    @staticmethod
    def key(row):
        return hashlib.sha256(n.blob([row['alias'],row['caller'],row['args']['request_id']])).hexdigest()

    @staticmethod
    def lookup(alias,caller,seq):
        return Outbox.key(dict(alias=alias,caller=caller,args=dict(request_id=seq)))

    @staticmethod
    def deadline(item):
        return item['at']//1000000000 + MONTH

    def _path(self,key):
        require(n.node(self.root,True)==self.identity and re.fullmatch('[a-f0-9]{64}',key),
                503,'暂存目录已改变，请保留原目录。')
        return self.root/(key+'.wrapped')

    def _load(self,key):
        return n.decode(dpapi(n.read(self._path(key)),self.context+key.encode(),True))

    def _verify(self,key,item):
        try:
            require(key not in self.damaged and self._load(key)==item)
        except Exception:
            self.damaged.add(key)
            raise DeliveryError(409,'原请求无法核验，未进行变更。') from None

    def _save(self,key,item):
        path=self._path(key)
        encrypted=dpapi(n.blob(item),self.context+key.encode())
        temp=self.root/('.transfer-'+n.code())
        try:
            n.put(temp,encrypted)
            before_commit(self.root.parent)
            if key in self.items:
                self._verify(key,self.items[key])
                os.replace(temp,path)
            else:os.rename(temp,path)
        finally:
            if os.path.lexists(temp):
                n.node(temp)
                temp.unlink()
        if item['state'] in ('delivered','removed'):
            self.items.pop(key,None)
            self.receipts[key]=item
        else:self.items[key]=item

    def known(self,key):
        with self.lock:return key in self.items or key in self.receipts or key in self.damaged

    def receipt(self,key,args):
        with self.lock:
            require(key not in self.damaged,409,'原请求待核对，未重新提交。')
            old=self.receipts.get(key)
            if not old:return None
            self._verify(key,old)
            require(old['digest']==n.hashof(args),409,'同一操作号不能更换内容。')
            require(old['state']=='delivered',409,'原暂存请求已撤回。')
            return dict(id=old['id'],request_id=args['request_id'],duplicate=True,
                        requires_confirmation=False,confirmed_write=True)

    def put(self,alias,caller,binding,args,*,held=False):
        require(eligible(args))
        item=dict(alias=alias,caller=caller,args=dict(args),binding=binding,
                  state='held' if held else 'pending',at=time.time_ns())
        key=self.key(item)
        with self.lock:
            require(key not in self.damaged and key not in self.receipts,409,'原操作号已使用。')
            old=self.items.get(key)
            if old:
                self._verify(key,old)
                require(old['args']==args and old['binding']==binding,409,'原请求号已有其他内容或授权已变化。')
                return key,old
            require(len(self.items)<128 and len(self.items)+len(self.receipts)<2048,409,'待归档已满，未接受本次写入。')
            self._save(key,item)
            return key,item

    def hold(self,key):
        with self.lock:
            if key in self.items and self.items[key]['state']!='held' and key not in self.damaged:
                self._save(key,dict(self.items[key],state='held'))

    def rebind(self,key,binding):
        with self.lock:
            item=self.items.get(key)
            require(item and all(item['binding'].get(k)==binding.get(k) for k in ('site','member')),
                    403,'原请求与当前身份不符。')
            updated=dict(item,state='pending',binding=binding,at=time.time_ns())
            self._save(key,updated)
            return updated

    def done(self,key,confirmed=None):
        with self.lock:
            if key in self.items:
                row=self.items[key]
                self._save(key,dict(key=key,expires=int(time.time())+MONTH,digest=n.hashof(row['args']),
                                    state='delivered' if confirmed else 'removed',id=confirmed or ''))

    def sweep(self):
        with self.lock:
            now=int(time.time())
            for k,row in tuple(self.receipts.items()):
                if now>=row['expires'] and k not in self.damaged:
                    try:
                        self._verify(k,row)
                        before_commit(self.root.parent)
                        self._path(k).unlink()
                        self.receipts.pop(k)
                    except Exception:self.damaged.add(k)
            for k,row in tuple(self.items.items()):
                if self.deadline(row)<=now and k not in self.damaged:self.hold(k)

    def pending(self):
        with self.lock:
            self.sweep()
            result=[]
            for k,row in self.items.items():
                if row['state']!='pending' or k in self.damaged:continue
                try:self._verify(k,row)
                except DeliveryError:continue
                result.append((k,row))
            return sorted(result,key=lambda kv:kv[1]['at'])

    def rows(self,alias,source=None):
        with self.lock:
            return [(k,v) for k,v in self.items.items() if k not in self.damaged and
                    v['alias']==alias and (source is None or source==v['caller'])]

    def counts(self,alias):
        values=[x['state'] for _,x in self.rows(alias)]
        return values.count('pending'),values.count('held')

    def get(self,alias,key,source=None):
        with self.lock:
            item=self.items.get(key)
            if not item:return None
            require(item['alias']==alias and (source is None or source==item['caller']),404,'没有这条暂存记录。')
            self._verify(key,item)
            return item

    def find(self,alias,caller,seq):
        return self.get(alias,self.lookup(alias,caller,seq),caller)
