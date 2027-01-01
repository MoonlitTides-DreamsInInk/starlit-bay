"""Local maintenance for an already bound, approved launcher. No host discovery."""
# SPDX-License-Identifier: MPL-2.0
import io
import os
import secrets
import zipfile
from . import connector_registry142 as reg, join121 as join
from .errors import DeliveryError,require
from .foundation import ROOT,n


# Immutable 1.2.1 templates for existing workspaces, pinned installs and rollback.
_OLD_PACKS={
    'codex':'95dd5c831c0167feed125e8594b13ad88c827483cd38a0ab16c2aa077ae39f8b',
    'dsh':'21e707e8c941c2304bc07674b29b0cacc90b8457e81433c57d009fa9cae49c33',
}


def helper(template,version=reg.LATEST):
    # Verify both the packaged digest and the exact member before making a copy.
    name={'codex':'window144.py','dsh':'window144.mjs'}[template]
    member=template+'/'+name
    require(version in reg.RECOVERABLE,409)
    pack=(join.check_pack(template) if version==reg.LATEST else
          dict(file='Bay-'+template+'-1.2.1.zip',sha256=_OLD_PACKS[template]))
    archive=ROOT/'clients17/packages'/pack['file']
    require(archive.resolve(strict=True)==archive,403)
    body=n.read(archive)
    require(join.digest(body)==pack['sha256'],409)
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        def checked(item):
            if version==reg.PREVIOUS:
                require(z.namelist().count(item)==1,409)
                return z.read(item).decode('utf8')
            source=ROOT/'clients17'/item
            require(source.resolve(strict=True)==source,403)
            raw=n.read(source)
            require(z.namelist().count(item)==1 and z.read(item)==raw,409,'请核对内置客户端包。')
            return raw.decode('utf8')
        return name,checked(member),checked('native144.mjs')


def preserve(folder,name,raw):
    # Only fixed template filenames in the original private directory reach here.
    # Rename instead of overwriting or evaluating any unrecognized bytes.
    path=folder/name
    if not os.path.lexists(path):return
    require(folder.resolve(strict=True)==folder and path.resolve(strict=True)==path,403)
    identity=n.node(path)
    expected=raw.encode('utf8')
    with path.open('rb') as f:
        if f.read(len(expected)+1)==expected:return
    backup=folder/('.preserved-'+name+'-'+secrets.token_hex(8)+'.bak')
    require(not os.path.lexists(backup) and n.node(path)==identity,409)
    os.rename(path,backup)
    require(n.node(backup)==identity,409)


def _finish(c,test,revision,action,version):
    try:return c.invoke('connector142_finish',test)
    except DeliveryError as error:
        if error.status!=503:raise
        # Never reissue a commit after a lost response. Check the original
        # device, monotonic maintenance revision and the exact transition.
        data=c.invoke('bay_connector_updates',{})
        state=data['maintenance']
        require(state['revision']==revision+1,409,'请核对原设备的维护记录。')
        if action=='verify':
            require(data['checked']==version,409)
        elif action=='confirm':
            require(data['version']==data['checked']==version and state['state'] in
                    ('updated','repaired','rolled_back','idle'),409)
        else:
            require(data['version']==state['target']==version and state['state']=='confirming',409)
        return data


def check(c,row,before,request,bundle,probe):
    """Verify the files and independent login before and after selecting a version."""
    version,template=request['version'],request['template']
    action=request['action']
    revision=before['maintenance']['revision']
    test=c.invoke('connector144_begin',dict(request,revision=revision))
    try:
        if action in ('patch','repair'):
            bundle(c,row,template,version,maintain=action,ticket=test)
        output=bundle(c,row,template,version)
        probe(c,row,template,version,test['challenge'],confirm=action=='confirm')
        bundle(c,row,template,version)
    except Exception as error:
        try:c.invoke('connector142_failure',test)
        except Exception:pass
        raise DeliveryError(409,'自检未通过，请核对原设备和回退状态。') from error
    state=_finish(c,test,revision,action,version)
    if action not in ('verify','confirm'):
        require(state['version']==version and state['maintenance']['state']=='confirming',409)
        return check(c,row,state,dict(request,action='confirm'),bundle,probe)
    return output,state


def run(c,row,before,bundle,probe):
    """Called only by the private maintenance launcher or approved receiver."""
    state=before['maintenance']
    version=before['version']
    if state['state']=='confirming':
        require(not state['checking'],503,'正在确认连接器版本。')
        action='confirm'
    elif state['state']=='requested':
        action='repair'
    elif (state['automatic'] and state['canSwitch'] and version in reg.PATCHABLE
          and before['latest']==reg.LATEST and not before['permissionsAdded']
          and not (state['state']=='failed' and state['target']==reg.LATEST)):
        action,version='patch',reg.LATEST
    else:return before
    try:
        request=dict(action=action,template=before['template'],version=version)
        _,current=check(c,row,before,request,bundle,probe)
    except DeliveryError:
        # Another launcher may own this check. Only a confirmed pointer can be
        # used. Never infer success or restore permissions from our stale copy.
        current=c.invoke('bay_connector_updates',{})
    require(current['maintenance']['state']!='confirming',503,'正在确认连接器版本。')
    require(not current['paused'] and current['template']==before['template']
            and current['version'] in reg.options_for(before['template']),409)
    return current
