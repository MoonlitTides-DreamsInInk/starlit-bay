"""Local invitation for a single assistant. No server credential in a command or an invitation."""
# SPDX-License-Identifier: MPL-2.0
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0,str(ROOT))

from desktop.device18 import Local, check_home, SCOPES, tag, read_file, write_file, blob
from desktop.foundation import FORMAL_HOME, n
from desktop.errors import DeliveryError, require
from desktop.clients17 import PACKS, digest, EXPORT
from install13 import workspace_parent, verify_install, InstallError

HOSTS = {'codex':'Codex','dsh':'DSH'}
# Display presets share a single local interface. No third-party executables are looked up.
PRESETS = {
    'claude-code':'Claude Code', 'claude-desktop':'Claude Desktop', 'cursor':'Cursor',
    'gemini-cli':'Gemini CLI', 'vscode-copilot':'GitHub Copilot (VS Code)',
    'opencode':'OpenCode', 'windsurf':'Windsurf', 'cline':'Cline', 'trae':'TRAE',
    'cherry-studio':'Cherry Studio', 'kiro':'Kiro', 'qwen-code':'Qwen Code',
}
AGE = 24*3600


def folders(home, reserve=False):
    if FORMAL_HOME:
        return workspace_parent(ROOT, reserve=reserve)
    # Synthetic workspaces can only be created in the unpacked test tree.
    return ROOT/'checks'/'Demo workspaces'


def check_pack(host):
    require(host in HOSTS or host in PRESETS or host=='custom',400)
    pack = PACKS[host if host in HOSTS else 'sdk']
    path = ROOT/'clients17'/'packages'/pack['file']
    require(path.resolve(strict=True)==path and digest(n.read(path))==pack['sha256'],409,'客户端包校验失败。')
    return pack


def label(row):
    host=row['host']
    return row['clientName'] if host=='custom' else (HOSTS[host] if host in HOSTS else PRESETS[host])


def normalize(row):
    from desktop.accounts18 import valid_text
    require(type(row) is dict and type(row.get('host')) is str)
    host=row['host']
    extra={}
    if host=='custom':
        name=valid_text(row.get('clientName'),32)
        require(re.fullmatch(r'[\w][\w .+()（）-]{0,31}',name)
                and name.casefold() not in {s.casefold() for s in (*HOSTS.values(),*PRESETS.values())},
                400,'请填写不同于已有选项的客户端名称，仅用文字、数字、空格或常用连接符。')
        require(row.get('transport') in ('mcp','lines'),400)
        extra=dict(clientName=name,transport=row['transport'])
    else:
        require(host in HOSTS or host in PRESETS,400)
    require(set(row)-{'device'}=={'host','name','scopes',*extra})
    scopes=row['scopes']
    require(type(scopes) is list and 1<=len(scopes)<=len(SCOPES)
            and all(k in SCOPES for k in scopes) and len(set(scopes))==len(scopes))
    name=valid_text(row['name'],18)
    device=row.get('device','')
    if device=='':
        device=(name+' · '+label(row))[:32].rstrip()
    return dict(host=host,name=name,device=valid_text(device,32),
                scopes=[k for k in SCOPES if k in scopes],**extra)


def receipt(home, ref):
    require(type(ref) is str and re.fullmatch('[a-f0-9]{24}',ref),400)
    return home/EXPORT/('invite-'+ref+'.wrapped'), tag(home,'invite121/'+ref)


def identity(site, row):
    parts=[site,row['host'],row['name'].casefold(),row['device'].casefold()]
    if row['host']=='custom':
        parts.extend((row['clientName'].casefold(),row['transport']))
    return hashlib.sha256(json.dumps(parts,separators=(',',':')).encode()).hexdigest()[:24]


def page(server,alias,body):
    require(alias=='star' and not server.locked14 and server.bay18 is not None,403)
    home = check_home(server.bus.base._folder,server.formal)
    action=body.get('action')
    require(set(body)=={'op','action','args'} and type(body['args']) is dict)
    server.bus.transit._access(alias,write=action=='invite')
    try:
        if action=='locations':
            require(not body['args'])
            check_pack('custom')
            return dict(program=str(ROOT),data=str(home),workspaces=str(folders(home)),
                        transport='mcp',synthetic=not server.formal)
        require(action=='invite')
        from .mcp121 import issue
        return issue(home,server.bus.base.members['star'].site,server.formal,body['args'])
    except (OSError,ValueError,KeyError,InstallError,n.Refusal):
        raise DeliveryError(409,'无法核对邀请或工作区位置。请检查本机安装和目录。') from None


@contextmanager
def single(home,ref):
    import msvcrt
    path=home/EXPORT/('invite-'+ref+'.lock')
    if not os.path.lexists(path):
        try:
            n.put(path,b'0')
        except FileExistsError:
            pass
    n.node(path)
    with path.open('r+b',buffering=0) as f:
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


def _proposal(anchor,plan):
    # Idempotent reruns must not overwrite an operator's edited draft.
    draft=anchor/'connection-proposal.json'
    raw=(json.dumps(plan,ensure_ascii=False,indent=2)+'\n').encode('utf8')
    if os.path.lexists(draft):
        require(n.read(draft)==raw,409)
    else:
        n.put(draft,raw)
    return str(draft)


def _generic(row,site,home,parent,profile,formal,account):
    """An approved account can use the common stdio client without a native wake host."""
    client=Local(home,profile,formal=formal,expected=account)
    try:
        current=client.invoke('account_status',{})
        if current['state']!='active':
            return dict(state=current['state'])
        me=client.invoke('member_me',{})
        require(client.route()['site']==site and current['account']==me['account']==me['alias']==account
                and me['synthetic'] is (not formal),403)
    finally:
        client.close()
    host=row['host']
    wire=row.get('transport','mcp')
    # A custom display label never supplies a path, command, CLI option or JSON key.
    key=identity(site,row)
    parent.mkdir(parents=True,exist_ok=True)
    require(parent.resolve(strict=True)==parent,403)
    for part in (*reversed(parent.parents),parent):
        n.node(part,True)
    anchor=parent/(host+'-'+key[:16])
    work=anchor/'幻星湾'
    marker=anchor/'workspace121.wrapped'
    try:
        n.win07.private(anchor)
        fresh=True
    except FileExistsError:
        fresh=False
    n.node(anchor,True)
    n.win07.verify_private(anchor,True)
    if fresh:
        n.win07.private(work)
    context=blob(['bay.stdio/1',site,account,key,n.node(anchor,True),n.node(work,True),str(work)])
    n.win07.verify_private(work,True)
    binding=dict(host=host,account=account,transport=wire)
    if fresh:
        write_file(marker,binding,context)
    require(read_file(marker,context)==binding,403)
    runtime=ROOT/'core/app/runtime/python.exe'
    entry=ROOT/'clients17/bay18.py'
    require(runtime.resolve(strict=True)==runtime and entry.resolve(strict=True)==entry,403)
    args=['-IBu','-X','utf8',str(entry),'--root',str(ROOT),'--home',str(home),
          '--profile',profile,'--expect-account',account,'--transport',wire]
    if formal:
        args.append('--formal')
    plan=dict(protocol='bay.accounts/1',**binding,client=label(row),mode='on-demand',
              workspace=str(work),command=str(runtime),args=args)
    if wire=='mcp':
        plan['mcpServers']={'starlit_bay_'+key[:12]:dict(command=str(runtime),args=args)}
    return dict(state='active',host=host,workspace=str(work),draft=_proposal(anchor,plan))


def enroll(ref, notify):
    formal=FORMAL_HOME is not None
    home=check_home(FORMAL_HOME if formal else ROOT/'体验数据',formal)
    path,context=receipt(home,ref)
    n.node(path.parent,True)
    require(path.resolve(strict=True)==path,403)
    if formal:
        verify_install(ROOT)
    with single(home,ref):
        saved=read_file(path,context)
        row=normalize(saved['request'])
        host=row['host']
        parent=folders(home)
        require(saved['formal'] is formal and saved['parent']==str(parent)
                and check_pack(host)['sha256']==saved['client'] and ref==identity(saved['site'],row),403)
        profile='join-'+ref
        client=Local(home,profile,formal=formal)
        try:
            require(client.route()['site']==saved['site'],403)
            current=client.invoke('account_status',{})
            if current['state']=='empty':
                require(0<=int(time.time())-saved['issued']<AGE,409)
                current=client.invoke('account_apply',dict(mode='join',account='',bio='',color='ocean',
                                      name=row['name'],device=row['device'],scopes=row['scopes']))
            if current['state']=='pending':
                require(current['name']==row['name'] and current['device']==row['device']
                        and set(current['scopes'])==set(row['scopes']),403)
                notify(current)
                current=client.invoke('account_status',{})
            if current['state']!='active':
                return dict(state=current['state'])
            account=current['account']
        finally:
            client.close()
        if host not in HOSTS:
            return _generic(row,saved['site'],home,parent,profile,formal,account)
        # Reopen via the actual client, bind the account and verify the workspace identity.
        sys.path.insert(0,str(ROOT/'clients17'))
        try:
            from workspace120 import Workspace
        finally:
            sys.path.pop(0)
        with Workspace(ROOT,home,profile,host,parent,formal=formal,account=account) as desk:
            first=desk.connect()
            if first['state']!='active':
                return dict(state=first['state'])
            plan=desk.plan()
            require(plan['account']==account and plan['host']==host and plan['mode']=='observe',403)
            draft=_proposal(desk.anchor,plan)
        return dict(state='active',host=host,workspace=first['workspace'],draft=str(draft))


def display(row):
    names={'archive-room':'个人档案 / Personal archive','exchange':'交流 / Messaging','collaboration':'协作 / Collaboration'}
    lines=[row['name'],row['device'],*(names[k] for k in row['scopes']),'',
           '核对码 / Check code   '+row['code'],'',
           '请在幻星湾「账号与设备」逐项核对后批准。若此窗口仍在，请点确定。',
           'Verify and approve in Accounts & devices. Choose OK if this window stays open.',
           '不要转发核对码。 Keep this code on this computer.']
    ctypes.windll.user32.MessageBoxW(None,'\n'.join(lines),'幻星湾 · Starlit Bay',0x40|0x10000)


if __name__=='__main__':
    try:
        require(len(sys.argv)==2)
        result=enroll(sys.argv[1],display)
        print(json.dumps(result,ensure_ascii=False))
    except Exception as exc:
        print(json.dumps(dict(state='unconfirmed',reason=type(exc).__name__)))
        sys.exit(1)
