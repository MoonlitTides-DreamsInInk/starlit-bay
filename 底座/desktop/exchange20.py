"""Atomic, sealed exchange pages. The single manifest is the only commit point."""
import hashlib
import os
import re
import secrets
from .foundation import n,dpapi
from .recovery13 import before_commit

FOLDER='交流分段'
SIZE=96
BAD='交流分段无法核验，请保留原目录。'


def _name(digest):
    n.require(type(digest) is str and re.fullmatch('[0-9a-f]{64}',digest),BAD)
    return digest+'.wrapped'


class Pages:
    def __init__(self,home,site):
        self.folder=home/FOLDER
        self.tag=n.blob(['bay-exchange-v2',str(home),site])
        self.previous=set()
        self.cache={}

    def _read(self,digest):
        path=self.folder/_name(digest)
        raw=n.read(path)
        token=hashlib.sha256(raw).digest()
        cached=self.cache.get(digest)
        if cached and cached[0]==token:
            return cached[1]
        data=dpapi(raw,self.tag+digest.encode(),True)
        n.require(hashlib.sha256(data).hexdigest()==digest,BAD)
        page=n.decode(data)
        n.require(type(page) is list and 0<len(page)<=SIZE,BAD)
        self.cache[digest]=(token,page)
        return page

    def unpack(self,index,tree=None):
        if index.get('version')==1:
            # The next successful write migrates all historic ids and read receipts.
            n.require(type(index.get('messages')) is list,BAD)
            self.previous=set()
            return index
        n.require(set(index)=={'version','pages','count','meta'} and index['version']==2
                  and type(index['meta']) is dict and 'messages' not in index['meta']
                  and index['meta'].get('version')==1 and type(index['count']) is int
                  and type(index['pages']) is list,BAD)
        pages=index['pages']
        if pages:n.node(self.folder,True)
        ids=set()
        messages=[]
        for number,digest in enumerate(pages,1):
            name=_name(digest)
            n.require(digest not in ids and (tree is None or FOLDER+'/'+name in tree),BAD)
            part=self._read(digest)
            n.require(number==len(pages) or len(part)==SIZE,BAD)
            ids.add(digest)
            messages.extend(part)
        n.require(len(messages)==index['count'],BAD)
        self.previous=ids
        self.cache={k:self.cache[k] for k in ids}
        return dict(index['meta'],messages=messages)

    def prepare(self,state):
        """Write changed pages first, retaining every page of the old manifest."""
        messages=state['messages']
        pages=[]
        if messages:n.private_folder(self.folder)
        for offset in range(0,len(messages),SIZE):
            chunk=messages[offset:offset+SIZE]
            raw=n.blob(chunk)
            digest=hashlib.sha256(raw).hexdigest()
            # Slot._save rechecks every page of the old manifest immediately
            # before publication and every page of the new one afterwards.
            # No third disk read or speculative rewrite for shared chunks.
            if digest in self.previous:
                pages.append(digest)
                continue
            dest=self.folder/_name(digest)
            if not os.path.lexists(dest):
                # Interrupted writes leave a disposable temp, never a partial page.
                temp=dest.with_name('.segment-'+secrets.token_hex(12))
                try:
                    n.put(temp,dpapi(raw,self.tag+digest.encode()))
                    before_commit(self.folder.parent)
                    os.rename(temp,dest)
                finally:
                    if os.path.lexists(temp):
                        n.node(temp)
                        temp.unlink()
            n.require(self._read(digest)==chunk,BAD)
            pages.append(digest)
        return dict(version=2,count=len(messages),pages=pages,
                    meta={k:v for k,v in state.items() if k!='messages'})

    def discard(self,old):
        """Only superseded, previously validated chunks, after verified commit."""
        for digest in old-self.previous:
            try:
                n.node(self.folder,True)
                path=self.folder/_name(digest)
                n.node(path)
                before_commit(self.folder.parent)
                path.unlink()
            except (OSError,n.Locked):
                # A retained page cannot become active by directory enumeration.
                pass


def verify_tree(home,site,tree):
    if 'exchange.wrapped' not in tree:
        n.require(not any(k.startswith(FOLDER+'/') for k in tree),BAD)
        return
    entropy=n.blob(['suite-1',site,str(home),'exchange'])
    index=n.decode(dpapi(n.read(home/'exchange.wrapped'),entropy,True))
    Pages(home,site).unpack(index,tree)
