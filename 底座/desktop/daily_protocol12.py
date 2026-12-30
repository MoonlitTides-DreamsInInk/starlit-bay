"""No automatic installation. A recipe for one folder, one member and one desktop."""
from pathlib import Path
import ctypes
import hashlib
import json
import re
from .catalog import ROOT
from .link_local import node, proof

SERVER = 'ldc_daily14'
ENTRY = ROOT/'daily12.py'
PYTHON = ROOT/'core/app/runtime/python.exe'
READ = ('member_me', 'memory_resume', 'memory_source')
WRITE = ('memory_checkpoint', 'memory_finish', 'memory_receipt')
DANGER = re.compile(r'[\x00-\x1f\x7f"<>%&|!^*?$\x27\x60\u2018-\u201b\u2028\u2029]')


def workspace(value):
    """Check a local directory, including its identity. Do not list its contents."""
    if (type(value) is not str or not 4<=len(value)<=360 or value!=value.strip()
            or not re.fullmatch(r'[A-Za-z]:[\\/][^:]+',value) or DANGER.search(value)):
        raise ValueError()
    parts=value[3:].replace('/','\\').rstrip('\\').split('\\')
    if any(not s or s.endswith((' ','.')) or Path(s).is_reserved() for s in parts):
        raise ValueError()
    folder=Path(value)
    if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(folder.anchor)) not in (2,3,6):
        raise ValueError()
    for part in reversed((folder,*folder.parents)):
        ident=node(part, True)
    if folder.resolve(strict=True)!=folder:
        raise ValueError()
    return str(folder), list(ident)


def signature(row, body):
    data=json.dumps(body,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)
    return proof(row['key'],'daily-12/'+hashlib.sha256(data.encode('ascii')).hexdigest())


def recipe(home, channel, rule):
    """No key, prompts, trust decisions or filesystem changes in this preview."""
    if not re.fullmatch('[0-9a-f]{32}',channel):
        raise ValueError()
    for path in (PYTHON,ENTRY):
        if not path.is_file() or path.resolve()!=path:
            raise ValueError()
    def parts(action):
        cmd=[str(PYTHON),'-IBu','-X','utf8',str(ENTRY),action,
             '--work',rule['daily'],'--home',str(home),'--channel',channel]
        if any(DANGER.search(v) for v in cmd):
            raise ValueError()
        return cmd
    def quoted(s):
        return json.dumps(s,ensure_ascii=False)
    command,*args=parts('--mcp')
    lines=['[mcp_servers.'+SERVER+']','command = '+quoted(command),'args = '+quoted(args)]
    events=[('SessionStart','--start')]
    if rule['memory_write']:
        events.append(('Stop','--settle'))
    for event,action in events:
        # The Windows Codex hook runner uses PowerShell. A quoted executable
        # without its invocation operator is parsed as a string expression.
        cmd="& "+" ".join("'"+part.replace("'", "''")+"'" for part in parts(action))
        lines.extend(['','[[hooks.'+event+']]'])
        if event=='SessionStart':
            lines.append('matcher = "^(startup|resume|compact)$"')
        lines.extend(['[[hooks.'+event+'.hooks]]','type = "command"',
                      'command = '+quoted(cmd),'timeout = 12'])
    return '\n'.join(lines)+'\n'
