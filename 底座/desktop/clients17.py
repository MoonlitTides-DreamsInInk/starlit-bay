"""Export only locally packaged, content-checked clients into the selected local data directory."""
import hashlib,os,threading,secrets
from .catalog import ROOT
from .errors import DeliveryError,require
from .clients17_manifest import PACKS
from .foundation import FORMAL_HOME,n

EXPORT='客户端下载'
_guard=threading.Lock()
def digest(raw):return hashlib.sha256(raw).hexdigest()

def deliver(home,body):
    if FORMAL_HOME:
        from .device18 import check_home
        check_home(home,True)
    else:
        require(home==ROOT/'体验数据' or ROOT/'checks' in home.parents,403)
    action=body.get('action')
    require(action in ('list','export','folder') and set(body)==({'op','action','id'} if action=='export' else {'op','action'}))
    if action=='list':return dict(items=list(PACKS.values()))
    require(home.resolve(strict=True)==home,403)
    folder=home/EXPORT
    with _guard:
        try:
            if not os.path.lexists(folder):folder.mkdir()
            require(folder.resolve(strict=True)==folder and folder.is_dir(),409)
            if action=='folder':
                require(home in (ROOT/'体验数据',FORMAL_HOME),403)
                os.startfile(str(folder))
                return dict(opened=True)
            key=body['id']
            require(type(key) is str and key in PACKS,404)
            pack=PACKS[key]
            src=ROOT/'clients17'/'packages'/pack['file']
            require(src.resolve(strict=True)==src and src.is_file(),409)
            data=n.read(src)
            require(digest(data)==pack['sha256'],409,'客户端文件校验失败，请使用完整版本。')
            dest=folder/src.name
            reused=os.path.lexists(dest)
            if not reused:
                temp=folder/('.export-'+secrets.token_hex(12))
                try:
                    n.put(temp,data)
                    os.rename(temp,dest)
                finally:
                    if temp.is_file():temp.unlink()
            require(dest.resolve(strict=True)==dest and dest.is_file() and digest(n.read(dest))==pack['sha256'],
                    409,'已有同名文件且内容不同，请保留并移走原件。')
            return dict(path=str(dest),sha256=pack['sha256'],reused=reused)
        except (OSError,ValueError,RuntimeError):
            raise DeliveryError(409,'无法导出，请检查本版本的客户端包或下载目录。') from None
