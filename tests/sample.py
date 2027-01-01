# SPDX-License-Identifier: MPL-2.0
"""Generated fixtures only. No access to a user's .codex or environment database."""
from pathlib import Path
import json
import sqlite3
import uuid

BASE = r'X:\Fixtures'
WHEN = '2026-10-12T14:04:03.123Z'
MARK = '纸帆远航青松塔'
ANSWER = '灯色为青蓝，记录完成。'
TIME = '2026-10-12T14:04:03.123000Z'


def make_db(home):
    home.mkdir()
    with sqlite3.connect(home/'state_5.sqlite') as c:
        c.executescript("""
            CREATE TABLE threads (id TEXT PRIMARY KEY,project_id TEXT,cwd TEXT,archived INT,
              has_user_event INT,source TEXT,thread_source TEXT,model_provider TEXT,
              rollout_path TEXT,agent_path TEXT,agent_role TEXT,agent_nickname TEXT,
              attached_thread_parent_id TEXT, tokens_used INT DEFAULT 0);
            CREATE TABLE project_roots(project_id TEXT,position INT,path TEXT);
            CREATE TABLE thread_spawn_edges(parent_thread_id TEXT,child_thread_id TEXT);
        """)
        c.execute("INSERT INTO project_roots VALUES ('main',0,?)",(BASE,))
        c.execute("INSERT INTO project_roots VALUES ('other',0,?)",(BASE+'-other',))
    c.close()


def entry(kind, **p):
    return dict(timestamp=WHEN,type=kind,payload=p)


def lines(sid):
    return [entry('session_meta',id=sid,cwd=BASE,source='vscode'),
            entry('response_item',type='message',role='system',content=[dict(type='input_text',text='not_user')]),
            entry('response_item',type='message',role='user',content=[dict(type='input_text',text='<environment_context>fake')]),
            entry('event_msg',type='user_message',message=MARK),
            entry('response_item',type='message',role='user',content=[dict(type='input_text',text=MARK),
                                                              dict(type='input_image',image_url='data:never')]),
            entry('event_msg',type='agent_message',phase='commentary',message='ignore_commentary'),
            entry('response_item',type='reasoning',summary='no_reasoning'),
            entry('response_item',type='function_call_output',output='ignore_tools'),
            entry('event_msg',type='agent_message',phase='final_answer',message=ANSWER),
            entry('response_item',type='message',role='assistant',phase='final_answer',
                  content=[dict(type='output_text',text=ANSWER)])]


def emit(path,events):
    with path.open('wb') as f:
        for e in events:
            f.write(json.dumps(e,ensure_ascii=False).encode()+b'\n')


def compress(raw):
    import ctypes as c
    from desktop.codex_zstd import DLL, PIN, library
    import hashlib, sys, unittest
    if (sys.platform != 'win32' or not DLL.is_file() or DLL.stat().st_size > 16*1024*1024
            or hashlib.sha256(DLL.read_bytes()).hexdigest() != PIN):
        raise unittest.SkipTest('The optional pinned Git for Windows zstd runtime is unavailable')
    z=library()
    z.ZSTD_compressBound.argtypes=[c.c_size_t]
    z.ZSTD_compressBound.restype=c.c_size_t
    z.ZSTD_compress.argtypes=[c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t,c.c_int]
    z.ZSTD_compress.restype=c.c_size_t
    out=c.create_string_buffer(z.ZSTD_compressBound(len(raw)))
    used=z.ZSTD_compress(out,len(out),raw,len(raw),1)
    assert not z.ZSTD_isError(used)
    return out.raw[:used]


def to_zstd(path):
    raw=path.read_bytes()
    z=path.with_suffix('.jsonl.zst')
    n=len(raw)//2
    z.write_bytes(compress(raw[:n])+compress(raw[n:]))
    path.unlink()
    return z


def add(home,custom=lines,**opts):
    sid=str(uuid.uuid4())
    props=dict(project_id='main',cwd=BASE,archived=0,has_user_event=1,source='vscode',thread_source=None,
               model_provider='real',agent_path=None,agent_role=None,agent_nickname=None,attached_thread_parent_id=None)
    props.update(opts)
    folder=home/('archived_sessions' if props['archived'] else 'sessions/2026/10/12')
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/('rollout-2026-10-12T14-04-03-'+sid+'.jsonl')
    props.setdefault('rollout_path',str(path))
    if custom:emit(path,custom(sid))
    with sqlite3.connect(home/'state_5.sqlite') as c:
        c.execute('INSERT INTO threads(id,'+','.join(props)+') VALUES (?'+',?'*len(props)+')',(sid,*props.values()))
    c.close()
    return sid,path
