"""Current-user, per-client storage. No raw key in arguments, tool replies or configuration."""
import hashlib,hmac,http.client,json,os,re,secrets,threading,time
from pathlib import Path
from .catalog import ROOT
from .errors import DeliveryError,require
from .link_local import blob,decode,dpapi,node,put,read
from install13 import data_home, installed, InstallError

PRODUCT='bay.accounts/1'
ID=re.compile('[a-f0-9]{32}')
ACCOUNT=re.compile('hx[0-9]{6}')
KEY=re.compile('[a-f0-9]{64}')
COLORS=('ocean','mint','gold','iris','rose','slate')
SCOPES=('exchange','collaboration','archive-room')
MANAGE=('account_status','account_apply','account_devices','account_review','account_revoke',
        'account_renew','account_cancel','account_take','account_answer')
def tag(home,kind):
    return blob([PRODUCT,str(home),kind])

def write_file(path,row,context):
    put(path,dpapi(blob(row),context),replace=os.path.lexists(path))
def read_file(path,context):
    return decode(dpapi(read(path),context,True))

def sign(key,body):
    return hmac.digest(bytes.fromhex(key),blob(body),'sha256').hex()

def seal(key,site,sid):
    return dpapi(bytes.fromhex(key),blob([PRODUCT,site,sid])).hex()

def fingerprint(site,sid,key):
    return hashlib.sha256(blob([site,sid,key])).hexdigest()[:8].upper()

def check_home(home,formal):
    """A candidate must be explicitly selected. Never fall back to another store."""
    home=Path(home)
    require(type(formal) is bool and home.is_absolute(),403)
    live=installed(ROOT)
    test=not live and ROOT/'checks' in home.parents
    if formal:
        try:
            require(test or live and home==data_home(ROOT),403)
        except InstallError:
            raise DeliveryError(403,'请核对单机登记与数据目录。') from None
    else:
        require(not live and (home==ROOT/'体验数据' or test),403)
    require(home==home.resolve(strict=True) and not os.path.lexists(home/'.importing203'),403)
    if formal:
        require((home/'主库').is_dir() and (home/'owner13.wrapped').is_file()
                and not any(os.path.lexists(home/name) for name in ('pending13.wrapped','独立示例库','member.wrapped')),403)
    else:
        require(not any(os.path.lexists(home/f) for f in ('主库','owner13.wrapped','pending13.wrapped')),403)
    return home

class Local:
    def __init__(self,home,profile,*,formal=False,expected=None):
        self.home=check_home(home,formal)
        self.synthetic=not formal
        require(expected is None or type(expected)==str and ACCOUNT.fullmatch(expected),403)
        self.expected=expected
        self.bound=None
        require(type(profile)==str and re.fullmatch('[a-z][a-z0-9_-]{2,39}',profile),400,'请核对本机客户端代号。')
        self.profile=profile
        self.path=self.home/('terminal18-'+profile+'.wrapped')
        self.context=tag(self.home,'terminal/'+profile)
        self.identity=node(self.home,True)
        self.instance=secrets.token_hex(16)
        self.lock=threading.RLock()
        self.online=False
        # One outstanding delivery per account. Never cache its text or persist a claim.
        self.wake_claim=None

    def route(self):
        require(node(self.home,True)==self.identity,403)
        try:r=read_file(self.home/'service18.wrapped',tag(self.home,'route'))
        except Exception:raise DeliveryError(503,'请先启动对应版本的工作台。') from None
        require(r.get('synthetic') is self.synthetic,403,'请核对单机版与体验版的连接范围。')
        require(r['protocol']==PRODUCT and type(r['port'])==int and 0<r['port']<65536,503)
        return r

    def load(self,site):
        if not os.path.lexists(self.path):return None
        row=read_file(self.path,self.context)
        if row==dict(empty=site):return None
        require(row['site']==site and KEY.fullmatch(row['key']) and ID.fullmatch(row['id']),403,'当前绑定与工作台不符。')
        return row

    def save(self,row):
        write_file(self.path,row,self.context)
        require(self.load(row['site'])==row,503)

    def post(self,r,item,action,params,key=None):
        data=dict(site=r['site'],boot=r['boot'],at=int(time.time()),nonce=secrets.token_hex(16),
                  instance=self.instance,id=item['id'],action=action,params=params)
        signature=sign(key or item['key'],data)
        c=http.client.HTTPConnection('127.0.0.1',r['port'],timeout=45)
        try:
            c.request('POST','/account18',blob(data),{'Content-Type':'application/json','X-LDC-Claim':signature})
            resp=c.getresponse()
            raw=resp.read(16*1024*1024+1)
            require(len(raw)<=16*1024*1024,503)
            value=json.loads(raw)
            if resp.status!=200:raise DeliveryError(resp.status,value.get('error','本次操作未确认。'))
            return value
        except (OSError,ValueError,http.client.HTTPException):
            raise DeliveryError(503,'未连接工作台或回执不明，请先按原号核对。') from None
        finally:c.close()

    def invoke(self,name,args):
        with self.lock:
            r=self.route()
            item=self.load(r['site'])
            require(type(args)==dict)
            if self.expected:
                require(item and name!='account_apply',403,'仅可用于原授权账号。')
            if name=='account_apply':
                if item and self.post(r,item,'status',{})['state'] in ('rejected','expired','cancelled','revoked'):
                    item=None
                fresh=not item
                if item:
                    require(item.get('request')==args,409,'这个客户端已有申请或登录记录。请先查询状态，换端时另选本机代号。')
                else:
                    item=dict(site=r['site'],id=secrets.token_hex(16),key=secrets.token_hex(32),request=args)
                    self.save(item)
                proof=seal(item['key'],r['site'],item['id'])
                try:return self.post(r,item,'apply',dict(data=args,offer=proof))
                except DeliveryError as exc:
                    # Only a definite validation refusal to a just-created local identity is reset.
                    if fresh and exc.status in (400,403,404,409):
                        if self.load(r['site'])==item:write_file(self.path,dict(empty=r['site']),self.context)
                    raise
            if item is None:
                require(name=='account_status' and not args,403,'此客户端尚未申请。')
                return dict(state='empty',synthetic=self.synthetic)
            if 'next' in item:
                # A dropped rotate response may have committed. Only query, never replay a write.
                try:
                    self.post(r,item,'status',{},item['next'])
                    item['key']=item['next']
                except DeliveryError as exc:
                    if exc.status!=403:raise
                    self.post(r,item,'status',{})
                del item['next']
                self.save(item)
            binding=(r['site'],r['boot'],item['id'])
            if name=='account_status' or self.expected and self.bound!=binding:
                result=self.post(r,item,'status',{})
                require(result.get('synthetic') is self.synthetic and
                        (not self.expected or result.get('account')==self.expected),403,'本机账号与当前连接不符。')
                self.online=result['state']=='active'
                if self.online:self.bound=binding
                if name=='account_status':
                    require(not args)
                    return result
            if name=='bay_connector_manage':
                from .connector142 import manage
                return manage(self,args)
            if name=='account_renew':
                require(not args)
                item['next']=secrets.token_hex(32)
                self.save(item)
                value=self.post(r,item,'rotate',dict(offer=seal(item['next'],r['site'],item['id'])))
                item['key']=item.pop('next')
                self.save(item)
                return value
            if name=='wake_next' and not args.get('observe'):
                # Tell the service before reserving so older running clients cannot
                # take a delivery that they would be unable to confirm.
                args=dict(args,with_digest=True)
            elif name in ('wake_validate','wake_confirm','wake_fail','receiver144_bind','receiver144_result','receiver144_defer') and self.wake_claim:
                mid,claim,digest=self.wake_claim
                if args.get('id')==mid:
                    args=dict(args)
                    args.setdefault('claim',claim)
                    if name in ('wake_validate','wake_confirm'):args.setdefault('prompt_sha256',digest)
            value=self.post(r,item,'call',dict(name=name,arguments=args))
            if name=='wake_next' and value.get('state')=='ready':
                self.wake_claim=(value['id'],value.pop('claim'),hashlib.sha256(value['prompt'].encode('utf8')).hexdigest())
            self.online=True
            return value

    def close(self):
        with self.lock:
            self.wake_claim=None
            try:
                r=self.route()
                item=self.load(r['site'])
                if item:self.post(r,item,'close',{})
            except Exception:pass
            self.online=False
