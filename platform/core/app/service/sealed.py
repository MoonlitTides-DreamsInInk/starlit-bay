"""AEAD-backed implementations of the 0.5 immutable file and staging interfaces."""
import os
from hashlib import sha256
from storage import guard,code,node,sync_dir
from vault import Vault,Objects,CHUNK,fingerprint

OVERHEAD=44


def spool(ring,path):
    node(path)
    offset=0
    with path.open('rb') as f:
        while size:=f.read(4):
            n=int.from_bytes(size,'big')
            guard(len(size)==4 and OVERHEAD<n<=CHUNK+OVERHEAD)
            data=f.read(n)
            guard(len(data)==n)
            part=ring.decrypt(['upload',path.stem,offset],data)
            offset+=len(part)
            yield part


def chunks(source):
    buf=bytearray()
    for raw in source:
        buf.extend(raw)
        while len(buf)>=CHUNK:
            yield bytes(buf[:CHUNK])
            del buf[:CHUNK]
    if buf:yield bytes(buf)


class ProtectedObjects(Objects):
    def __init__(self,path,ring,make=False,backup=False):
        super().__init__(path,make)
        self.ring=ring
        self.backup=backup

    def blocks(self,path,mark,size,first=0,last=None):
        node(path)
        count=max(1,(size+CHUNK-1)//CHUNK)
        guard(path.stat().st_size==size+OVERHEAD*count,'密文长度不符')
        with path.open('rb') as f:
            f.seek(first*(CHUNK+OVERHEAD))
            for i in range(first,min(last or count,count)):
                length=min(size-i*CHUNK,CHUNK)+OVERHEAD
                record=f.read(length)
                guard(len(record)==length)
                yield self.ring.decrypt(['object',mark,i,size],record,self.backup)

    def check(self,path,mark,size):
        before=fingerprint(path)
        digest=sha256()
        for part in self.blocks(path,mark,size):digest.update(part)
        guard(before==fingerprint(path) and digest.hexdigest()==mark,'原件校验失败')
        return before

    def verify(self,mark,size):
        return self.check(self.at(mark),mark,size)

    def metadata(self,mark):
        path=self.at(mark)
        node(path)
        size=path.stat().st_size-OVERHEAD
        guard(0<size<=CHUNK)
        return next(self.blocks(path,mark,size))

    def publish(self,src,mark,size):
        dst=self.at(mark)
        if not os.path.lexists(dst):
            if type(src)==bytes:parts=iter((src,))
            elif isinstance(src,ProtectedObjects):parts=src.blocks(src.at(mark),mark,size)
            else:parts=chunks(spool(self.ring,src))
            if size==0:parts=iter((b'',))
            temp=self.path/('.part-'+code())
            with os.fdopen(os.open(temp,os.O_EXCL|os.O_WRONLY|os.O_CREAT|getattr(os,'O_BINARY',0),0o600),'wb') as f:
                for i,block in enumerate(parts):
                    f.write(self.ring.encrypt(['object',mark,i,size],block,self.backup))
                f.flush()
                os.fsync(f.fileno())
            self.check(temp,mark,size)
            guard(not os.path.lexists(self.at(mark)))
            os.rename(temp,dst)
            sync_dir(self.path)
        self.verify(mark,size)


class ProtectedVault(Vault):
    def __init__(self,store,create):
        self.store=store
        self.mirror=ProtectedObjects(store.archive/'objects',store.ring,create,True)
        self.books={}
        self.verified={}

    def primary(self,ref,make=False):
        from storage import identifier
        node(self.store.live,True)
        return ProtectedObjects(self.store.live/(identifier(ref)+'.objects'),self.store.ring,make)

    def restore_object(self,objects,target,sha,size):
        target.publish(objects,sha,size)

    def upload_block(self,k,offset,raw):
        block=self.store.ring.encrypt(['upload',k,offset],raw)
        return len(block).to_bytes(4,'big')+block

    def uploaded_hash(self,path):
        digest=sha256()
        for part in spool(self.store.ring,path):digest.update(part)
        return digest.hexdigest()

    def part(self,v,offset,length):
        mark,size=v['sha'],v['bytes']
        path=self.objects.at(mark)
        fp=fingerprint(path)
        if offset==0 or self.verified.get(mark)!=fp:
            self.verified[mark]=self.objects.verify(mark,size)
        start=offset//CHUNK
        end=(offset+length+CHUNK-1)//CHUNK
        buf=b''.join(self.objects.blocks(path,mark,size,start,end))
        guard(fingerprint(path)==fp)
        return buf[offset%CHUNK:offset%CHUNK+length]
