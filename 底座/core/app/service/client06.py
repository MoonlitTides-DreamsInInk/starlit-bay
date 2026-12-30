"""Small synchronous signing client for local integration, no redirects or proxy discovery."""
import os,sys
from pathlib import Path
from hashlib import sha256
from http.client import HTTPConnection
from cryptography.hazmat.primitives import serialization as ser, hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils
sys.path.insert(0,str(Path(__file__).resolve().parent))
from storage import code,blob,decode,guard,read,put
from keyring06 import b64,un64,dpapi

def public(key):
    return key.public_key().public_bytes(ser.Encoding.X962,ser.PublicFormat.UncompressedPoint)


def sign(key,data):
    r,s=utils.decode_dss_signature(key.sign(data,ec.ECDSA(hashes.SHA256())))
    return b64(r.to_bytes(32,'big')+s.to_bytes(32,'big'))


class Credentials:
    def __init__(self,site,channel='mcp',keys=None):
        self.site=site
        self.channel=channel
        self.device,self.app=keys or [ec.generate_private_key(ec.SECP256R1()) for _ in range(2)]
        self.token=''

    def save(self,directory):
        guard(os.name=='nt' and not directory.exists())
        directory.mkdir(mode=0o700)
        for role,key in [('device',self.device),('app',self.app)]:
            raw=key.private_bytes(ser.Encoding.DER,ser.PrivateFormat.PKCS8,ser.NoEncryption())
            put(directory/(role+'.wrapped'),dpapi(raw,blob(['ldc06/client',self.site,self.channel,role])))
        put(directory/'site',blob([self.site,self.channel]))

    @classmethod
    def load(cls,directory):
        site,channel=decode(read(directory/'site'))
        keys=[]
        for role in ('device','app'):
            data=dpapi(read(directory/(role+'.wrapped')),blob(['ldc06/client',site,channel,role]),True)
            keys.append(ser.load_der_private_key(data,None))
        return cls(site,channel,keys)

    def begin(self,pair=''):
        return dict(public=b64(public(self.device)),app=b64(public(self.app)),channel=self.channel,
                    op='pair' if pair else 'login',code=pair)

    def fingerprint(self):
        return sha256(public(self.device)+public(self.app)+self.channel.encode()).hexdigest()

    def prove(self,c,password,name='',op='login'):
        raw=un64(c['message'])
        m=decode(raw)
        guard(len(m)==9 and m[:2]==['ldc06/proof',self.site] and m[3:5]==[c['id'],op] and
              m[7:]==[self.fingerprint(),self.channel] and (m[5]!='owner' or self.channel=='workbench'))
        return dict(id=c['id'],password=password,name=name,
                    signature=sign(self.device,raw),appSignature=sign(self.app,raw))

    def headers(self,path,raw,extra=None):
        h=dict(extra or {})
        t=self.token
        n=code()
        mcp={k.lower():v for k,v in h.items() if k.lower().startswith('mcp-')}
        body=blob(['ldc06/request',t,n,path,sha256(raw).hexdigest(),h.get('X-Upload',''),h.get('X-Offset',''),mcp])
        return {**h,'Authorization':'Bearer '+t,'X-LDC-Nonce':n,
                'X-LDC-Signature':sign(self.device,body),'X-LDC-App-Signature':sign(self.app,body)}


def post(port,path,raw,headers):
    conn=HTTPConnection('127.0.0.1',port,timeout=45)
    try:
        kind='application/octet-stream' if path=='/files/chunk' else 'application/json'
        conn.request('POST',path,raw,{'Content-Type':kind,'Origin':'http://127.0.0.1:'+str(port),**headers})
        res=conn.getresponse()
        data=res.read()
        return res.status,(data if path=='/files/read' and res.status==200 else decode(data) if data else {})
    finally:conn.close()
