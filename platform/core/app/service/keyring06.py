"""LDC 0.6 local key protection. No secrets in command line arguments or HTTP responses."""
import os
import secrets
import base64
import hmac
import re
from getpass import getpass
from hashlib import sha256
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from cryptography.exceptions import InvalidTag
from storage import blob,hashof,code,decode,guard,identifier,Locked,node,read,put

def b64(data):
    return base64.b64encode(data).decode('ascii')


def un64(s):
    if not isinstance(s,str):raise ValueError()
    raw=base64.b64decode(s,validate=True)
    if b64(raw)!=s:raise ValueError()
    return raw


def derive(key,domain):
    return HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=domain.encode()).derive(key)


def password(value):
    if type(value)!=str or not 15<=len(value)<=128 or not value.strip() or any(ord(c)<32 for c in value):
        raise ValueError('请使用 15 至 128 个字符')
    return value.encode()


def stretch(secret,salt):
    return Argon2id(salt=salt,length=32,iterations=3,lanes=1,memory_cost=65536).derive(password(secret))


def verifier(secret):
    salt=secrets.token_bytes(16)
    return dict(kdf='argon2id-64m-3-1',salt=b64(salt),value=b64(stretch(secret,salt)))


def matches(secret,rec):
    if rec['kdf']!='argon2id-64m-3-1':raise Locked('不支持的口令格式')
    return hmac.compare_digest(stretch(secret,un64(rec['salt'])),un64(rec['value']))


def seal(key,data,context):
    nonce=secrets.token_bytes(12)
    return nonce+AESGCM(key).encrypt(nonce,data,context)


def reveal(key,data,context):
    guard(len(data)>=28,'密文不完整')
    try:return AESGCM(key).decrypt(data[:12],data[12:],context)
    except InvalidTag:raise Locked('解锁凭据不匹配或密文已改变') from None


def dpapi(raw,context,opening=False):
    """Current Windows user. No machine-wide flag, UI or fallback key file."""
    guard(os.name=='nt','需要原 Windows 用户或离线恢复材料')
    import ctypes as c
    from ctypes import wintypes as w
    class Data(c.Structure):
        _fields_=[('length',w.DWORD),('data',c.c_void_p)]
    src=c.create_string_buffer(raw)
    extra=c.create_string_buffer(context)
    source=Data(len(raw),c.addressof(src))
    entropy=Data(len(context),c.addressof(extra))
    dest=Data()
    api=c.WinDLL('crypt32.dll',use_last_error=True)
    release=c.WinDLL('kernel32.dll').LocalFree
    release.argtypes=[c.c_void_p]
    release.restype=c.c_void_p
    fn=api.CryptUnprotectData if opening else api.CryptProtectData
    fn.argtypes=[c.POINTER(Data),c.c_void_p,c.POINTER(Data),c.c_void_p,c.c_void_p,w.DWORD,c.POINTER(Data)]
    fn.restype=w.BOOL
    try:
        guard(fn(c.byref(source),None,c.byref(entropy),None,None,1,c.byref(dest)),'Windows 用户密钥不可用')
        return c.string_at(dest.data,dest.length)
    finally:
        c.memset(src,0,len(raw))
        if dest.data:
            c.memset(dest.data,0,dest.length)
            release(dest.data)


class Access:
    def __init__(self,*,machine=None,recovery=None,rescue=False):
        self.machine=machine
        self.recovery=recovery
        self.rescue=rescue


def emergency():
    return secrets.token_hex(32),secrets.token_hex(32)


def recovery_key(pair):
    guard(pair and len(pair)==2 and all(re.fullmatch('[0-9a-f]{64}',v) for v in pair)
          and pair[0]!=pair[1],'须分别提供身份恢复码和解锁码')
    return derive(bytes.fromhex(''.join(pair)),'ldc06/offline')


def interactive(create=False,rescue=False):
    import sys
    guard(sys.stdin.isatty() and sys.stdout.isatty(),'请在本机交互终端执行')
    if rescue:
        return Access(rescue=True,recovery=(getpass('身份恢复码 A　').strip(),getpass('解锁码 B　').strip()))
    secret=None
    if os.name!='nt':
        secret=getpass('主机解锁口令，至少 15 个字符　')
        password(secret)
        if create:guard(secret==getpass('再输入一遍　'),'两次输入不一致')
    if not create:return Access(machine=secret)
    pair=emergency()
    print('仅显示一次。请分开离线保存，不要发到聊天或放在实例目录里。')
    for tag,key in zip(('身份恢复码 A','解锁码 B'),pair):
        print(tag,key,flush=True)
        guard(getpass('请完整回填确认　').strip()==key,'未核对成功，未初始化')
    return Access(machine=secret,recovery=pair)


class Ring:
    def __init__(self,store,access,create):
        self.store=store
        self.keys={}
        self.cached={}
        self.ids=[]
        self.rescue=access.rescue
        guard(not (self.rescue and create))
        path=store.keyfile
        aad=blob(['ldc06',store.target,store.location])
        self.aad=aad
        if create:
            root=secrets.token_bytes(32)
            packet=self.envelope(root,access)
            put(path,blob([packet]))
        self.wrap=read(path)
        boxes=decode(self.wrap)
        guard(type(boxes)==list and 1<=len(boxes)<=2)
        self.opened={}
        for box in boxes:
            try:opened=self.unlock(box,access)
            except (Locked,KeyError,TypeError,ValueError):continue
            guard(len(opened)==32)
            if self.opened:guard(self.root==opened,'解锁材料不属于同一实例')
            self.opened[hashof(box)]=box
            self.root=opened
        guard(self.opened,'解锁材料不匹配，请检查本机用户或两份恢复材料')
        self.slot=next(iter(self.opened))
        if create:guard(self.root==root)
        self.auth=derive(self.root,'ldc06/authority')
        self.mac=derive(self.root,'ldc06/evidence')
        self.wrapping=derive(self.root,'ldc06/wrapping')
        if create:self.add()

    def envelope(self,root,access):
        recovery=recovery_key(access.recovery)
        if os.name=='nt':
            local=dict(kind='dpapi',box=b64(dpapi(root,self.aad)))
        else:
            salt=secrets.token_bytes(16)
            local=dict(kind='argon2id',salt=b64(salt),box=b64(seal(stretch(access.machine,salt),root,self.aad)))
        packet=dict(local=local,recovery=b64(seal(recovery,root,self.aad+b'/recover')))
        guard(self.unlock(packet,access)==root)
        guard(self.unlock(packet,Access(rescue=True,recovery=access.recovery))==root)
        return packet

    def unlock(self,packet,access):
        if access.rescue:
            return reveal(recovery_key(access.recovery),un64(packet['recovery']),self.aad+b'/recover')
        local=packet['local']
        if local['kind']=='dpapi':
            return dpapi(un64(local['box']),self.aad,True)
        guard(os.name!='nt' and local['kind']=='argon2id')
        return reveal(stretch(access.machine,un64(local['salt'])),un64(local['box']),self.aad)

    def select(self,slot):
        guard(slot in self.opened,'该恢复材料已退役，或本机解锁材料缺失')
        self.slot=slot

    def rewrap(self,new_access):
        """Offline two-slot transition. Only the envelope named in authority may unlock."""
        s=self.store
        guard(self.rescue and not s.opened and not new_access.rescue)
        h=s.current()
        guard(h['phase']=='clean','须先完成离线救援')
        self.select(h['wrap'])
        s.verify_chain()
        for batch in h['backups']:s.rebuild(batch)
        s.files.audit(s.read(h['active']),h['active'])
        old=self.opened[self.slot]
        new=self.envelope(self.root,new_access)
        try:self.unlock(old,Access(rescue=True,recovery=new_access.recovery))
        except Locked:pass
        else:raise ValueError('恢复材料必须更换')
        slot=hashof(new)
        try:
            both=blob([old,new])
            put(s.keyfile,both,replace=True)
            self.wrap=both
            self.opened[slot]=new
            s.fault('before_wrap_switch')
            s.transition(dict(wrap=slot,wraps=h['wraps']+1,candidate=None))
            self.select(slot)
            s.fault('after_wrap_switch')
            raw=blob([new])
            put(s.keyfile,raw,replace=True)
            self.wrap=raw
            self.opened={slot:new}
            s.current()
            return s.head['wraps']
        except BaseException:
            s.failed=True
            raise

    def path(self,k):
        return self.store.keyfile.with_name(identifier(k)+'.dek')

    def load(self,k):
        raw=read(self.path(k))
        if k not in self.cached:
            data=reveal(self.wrapping,raw,self.aad+k.encode())
            guard(len(data)==64)
            self.keys[k]=(data[:32],data[32:])
            self.cached[k]=raw
        guard(raw==self.cached[k],'历史密钥材料已改变')

    def add(self):
        k=code()
        raw=secrets.token_bytes(64)
        put(self.path(k),seal(self.wrapping,raw,self.aad+k.encode()))
        self.load(k)
        guard(self.keys[k]==(raw[:32],raw[32:]))
        self.ids=self.ids+[k]

    def verify(self,ids):
        guard(ids and len(ids)==len(set(ids)),'密钥版本缺失')
        for k in ids:self.load(k)
        self.ids=list(ids)

    def encrypt(self,purpose,data,backup=False):
        k=self.ids[-1]
        return bytes.fromhex(k)+seal(self.keys[k][int(backup)],data,self.aad+blob([k,purpose,backup]))

    def decrypt(self,purpose,raw,backup=False):
        k=raw[:16].hex()
        guard(k in self.ids,'密钥版本不可用')
        return reveal(self.keys[k][int(backup)],raw[16:],self.aad+blob([k,purpose,backup]))

    def pack(self,kind,raw):
        if kind in ('event','backup'):
            return self.encrypt(kind,raw,kind=='backup')
        return seal(self.auth,raw,self.aad+kind.encode())

    def unpack(self,kind,raw):
        if kind in ('event','backup'):
            return self.decrypt(kind,raw,kind=='backup')
        return reveal(self.auth,raw,self.aad+kind.encode())
