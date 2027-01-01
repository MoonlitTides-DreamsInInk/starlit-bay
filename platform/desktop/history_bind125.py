"""Local history capability resolution. Never infer a destination from a display name."""
from pathlib import Path
from contextlib import closing
from dataclasses import dataclass
import os,re,hmac
from .codex_index import norm
from .codex_live import workspace
from .codex_source import require,digest
from .device18 import Local,ACCOUNT,read_file,write_file,tag,node
from .history_sources125 import PROTOCOL,Dsh,Exchange,NAME

def _location(home,profile,device,site):
    return home/('history125-'+profile+'.wrapped'),tag(home,'/'.join((PROTOCOL,site,device,profile)))

def attach(client,provider,location):
    """Called only by the local device SDK, after the platform login. No conversation access."""
    require(not client.synthetic and NAME(provider) and provider!='mcp','unsupported')
    current=client.invoke('account_status',{})
    require(current['state']=='active' and 'archive-room' in current['scopes'],'grant')
    account=current['account']
    require(ACCOUNT.fullmatch(account) and client.expected==account,'grant')
    site=client.route()['site']
    bound=client.load(site)
    require(bound and bound['id']==current['id'],'grant')
    state=client.invoke('bay_connector_updates',{})
    require(not state.get('paused') and state.get('template','') in ('',provider if provider in ('codex','dsh') else 'mcp'),'grant')
    folder=workspace(str(location))
    require(folder!=client.home and not folder.is_relative_to(client.home),'invalid_root')
    path,context=_location(client.home,client.profile,bound['id'],site)
    value=dict(protocol=PROTOCOL,account=account,provider=provider,location=str(folder),identity=list(node(folder,True)))
    if os.path.lexists(path):
        require(read_file(path,context)==value,'changed_scope')
    else:write_file(path,value,context)
    require(read_file(path,context)==value,'grant')
    return dict(protocol=PROTOCOL,provider=provider,account=account,registered=True,collecting=False)

def authorized(data,device):
    person=data['people'].get(device.get('account'))
    c=device.get('connector142',{})
    return bool(person and device['state']=='active' and not person['frozen'] and
                not c.get('paused') and not c.get('pending144') and
                all('archive-room' in item['scopes'] for item in (device,person)))

@dataclass(frozen=True)
class Route:
    account:str
    profile:str
    device:str
    provider:str
    location:str
    identity:tuple
    generation:int
    @property
    def caption(self):
        return {'codex':'Codex','dsh':'DSH'}.get(self.provider,self.provider)
    def reader(self):
        home=workspace(self.location)
        if self.identity:require(tuple(node(home,True))==self.identity,'changed_scope')
        if self.provider=='codex':
            # Public builds accept only this explicitly resolved root, never a cross-volume alias.
            return home,home,None
        if self.provider=='dsh':return home,home,Dsh(home)
        return home,home,Exchange(home,self.provider,self.account,self.device)

def discover(home,registry):
    """Only inspect the installation's own sealed device records, never host session data."""
    routes=[]
    for file in home.glob('terminal18-*.wrapped'):
        profile=file.name[11:-8]
        if not re.fullmatch('[a-z][a-z0-9_-]{1,39}',profile) or profile.startswith(('trial-','demo19-')):continue
        try:
            with closing(Local(home,profile,formal=True)) as c:bound=c.load(registry.site)
            if not bound:continue
            d=registry.data['devices'].get(bound['id'])
            if not d or not authorized(registry.data,d) or not hmac.compare_digest(bound['key'],d['key']):continue
            account=d['account']
            state=d.get('connector142',{})
            host=state.get('template','')
            path,context=_location(home,profile,bound['id'],registry.site)
            if os.path.lexists(path):
                info=read_file(path,context)
                provider=info['provider']
                if info['account']!=account or info['protocol']!=PROTOCOL or not NAME(provider):continue
                if host and host!=(provider if provider in ('codex','dsh') else 'mcp'):continue
                folder=info['location']
                identity=tuple(info['identity'])
            else:
                if not state.get('version'):continue
                if host not in ('codex','dsh'):continue
                provider=host
                folder=str(Path(os.environ.get('DSH_HOME') or Path.home()/'.dsh') if host=='dsh' else
                           Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex'))
                identity=()
            routes.append(Route(account,profile,bound['id'],provider,folder,identity,d['generation']))
        except Exception:
            continue # Never fall back to a different account on a corrupt binding.
    # A source directory must not silently map to more than one personal archive.
    return [r for r in routes if len({other.account for other in routes
            if norm(other.location)==norm(r.location)})==1]
