"""Names for an explicitly approved, already archived Codex selection.

No transcript parsing and no connection from the desktop or an agent to the
Codex profile. The local maintenance caller supplies a closed selection.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
import re

from .codex_index import INTERACTIVE, ID, regular, norm, origin
from .codex_source import SECRET, SYNTH, require, digest

META = 'codexnames'
FORMAT = 'codex.names/1'


def valid_name(value):
    return (type(value) is str and 0 < len(value) <= 240 and value.strip()
            and not re.search(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]',value)
            and not SECRET.search(value) and not SYNTH.search(value))


def valid_names(data):
    return (type(data) is dict and set(data)=={'format','names'} and data['format']==FORMAT
            and type(data['names']) is dict and 0<len(data['names'])<=1024 and
            all(type(ref) is str and re.fullmatch('[0-9a-f]{64}',ref) and valid_name(label)
                for ref,label in data['names'].items()))


def selected_names(home, project, parents, active, *, optional=False):
    """Read only the explicit name field. Never fall back to a prompt-derived title."""
    home=Path(home)
    db=home/'state_5.sqlite'
    require(home.is_absolute() and home.resolve(strict=True)==home and regular(home,True)
            and regular(db) and db.stat().st_nlink==1,'unsafe_index')
    require(type(parents) is dict and 0<len(parents)<=1024 and active not in parents
            and all(ID(i) and (not p or (p in parents and not parents[p]))
                    for i,p in parents.items()),'bad_selection')
    names={}
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=3)) as c:
        for option in ('query_only=ON','trusted_schema=OFF','temp_store=MEMORY'):
            c.execute('pragma '+option)
        c.execute('begin')
        if optional and 'name' not in {row[1] for row in c.execute('PRAGMA table_info(threads)')}:
            return dict(format=FORMAT,names={})
        for sid,parent in parents.items():
            rows=c.execute("""SELECT name,coalesce(attached_thread_parent_id,''),cwd,source
                FROM threads t WHERE id=? AND archived=0 AND coalesce(agent_role,'')=''
                AND coalesce(agent_nickname,'')='' AND coalesce(agent_path,'') IN ('','/','/root')
                AND NOT EXISTS(SELECT 1 FROM thread_spawn_edges WHERE child_thread_id=t.id)""",(sid,)).fetchall()
            require(len(rows)==1,'changed_selection')
            name,ref,cwd,kind=rows[0]
            require(ref==parent and norm(cwd)==norm(project) and origin(kind) in (INTERACTIVE if optional else ('vscode',)),'changed_selection')
            if optional and not valid_name(name):
                continue
            require(valid_name(name),'name_unavailable')
            names[digest(['codex/1',sid])]=name
    return dict(format=FORMAT,names=names)
