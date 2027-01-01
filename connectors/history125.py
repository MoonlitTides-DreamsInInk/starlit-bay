"""bay.history/1 device SDK. Imported by a private local client, never a chat tool."""
from pathlib import Path
from contextlib import closing
import sqlite3
from desktop.history_sources125 import NAME,PROTOCOL,Exchange,Dsh,metadata
from desktop.history_bind125 import attach
from desktop.codex_live import workspace
from desktop.codex_index import regular
from desktop.codex_source import require

def capabilities():
    return dict(protocol=PROTOCOL,templates=['codex','dsh','exchange'],history=True,incremental=True,
                titles=True,branches=['codex','exchange'],ownerReview=True,collecting=False)

def check_source(provider,source):
    """Format discovery only. Never reads the conversation body or advertises a grant."""
    root=workspace(str(source))
    if provider=='auto':
        signs={'codex':(root/'state_5.sqlite').is_file(),
               'dsh':(root/'storages/workspace.json').is_file(),
               'exchange':(root/'history125.json').is_file()}
        matches=[k for k,b in signs.items() if b]
        require(len(matches)==1,'ambiguous_source')
        provider=matches[0]
        if provider=='exchange':
            provider=metadata(root,root/'history125.json')['provider']
            require(provider not in ('codex','dsh'),'unsupported')
    require(NAME(provider) and provider not in ('mcp','auto'),'unsupported')
    if provider=='dsh':
        require(metadata(root,root/'storages/workspace.json')['unit']==dict(name='workspace',version=3),'unsupported')
    elif provider=='codex':
        db=root/'state_5.sqlite'
        require(regular(db) and db.stat().st_nlink==1,'unsafe_index')
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=3)) as conn:
            conn.execute('pragma query_only=on')
            conn.execute('pragma trusted_schema=off')
            tables={r[0] for r in conn.execute("select name from sqlite_schema where type='table'")}
            require({'threads','project_roots','thread_spawn_edges'}<=tables,'unsupported')
            fields={r[1] for r in conn.execute('pragma table_info(threads)')}
            require({'id','cwd','project_id','rollout_path','attached_thread_parent_id','name'}<=fields,'unsupported')
    else:
        info=metadata(root,root/'history125.json')
        require(set(info)=={'protocol','provider','account','device','sessions'}
                and info['protocol']==PROTOCOL and info['provider']==provider and type(info['sessions']) is list,'unsupported')
    return dict(protocol=PROTOCOL,provider=provider,recognized=True,collecting=False)

def register(client,source,provider='auto'):
    """Opt into source discovery only. Caller must be a locally bound, approved client."""
    provider=check_source(provider,source)['provider']
    if provider not in ('codex','dsh'):
        local=client.load(client.route()['site'])
        data=metadata(Path(source),Path(source)/'history125.json')
        require(local and data.get('account')==client.expected and data.get('device')==local['id'],'changed_scope')
    return attach(client,provider,source)

def identity(client,provider):
    """For a connector implementing an interchange stream. Public identifiers only."""
    require(NAME(provider) and provider not in ('codex','dsh','mcp','auto'),'unsupported')
    row=client.invoke('account_status',{})
    require(not client.synthetic and row['state']=='active' and row['account']==client.expected
            and 'archive-room' in row['scopes'],'grant')
    return dict(protocol=PROTOCOL,provider=provider,account=row['account'],device=row['id'])
