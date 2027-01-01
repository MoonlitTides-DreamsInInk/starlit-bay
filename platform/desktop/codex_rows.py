"""Read complete JSONL records with bounded buffers. Ignore only recognized non-dialog events."""
import json
import re
from .codex_source import Blocked

# The type match must be at the top of the record, never inside a quoted message.
_TOP = re.compile(br'^\s*\{\s*(?:"timestamp"\s*:\s*"[^"\\]*"\s*,\s*)?"type"\s*:\s*"([a-z0-9_]+)"\s*,\s*"payload"\s*:\s*\{\s*')
_TYPE = re.compile(br'"type"\s*:\s*"([a-z0-9_]+)"')
_ROLE = re.compile(br'\s*,\s*"role"\s*:\s*"(system|developer|tool)"')
_KEEP = {b'event_msg':{b'user_message',b'agent_message',b'thread_rolled_back',b'turn_aborted'},
         b'response_item':{b'message'}}
_IMG = re.compile(br'(?<!\\)"image_url"\s*:\s*"data:image/[A-Za-z0-9.+_-]{1,32};base64,')
BUF = 512*1024
MAX_TEXT_ROW = 16*1024*1024


def classify(buf):
    m=_TOP.match(buf,0,512)
    if not m:
        return 'unknown'
    if m[1] in (b'compacted',b'turn_context'):
        return 'skip_context'
    tag=_TYPE.match(buf,m.end(),512)
    if m[1] in _KEEP and tag:
        if tag[1] not in _KEEP[m[1]]:
            return 'skip_tools'
        if m[1]==b'response_item' and _ROLE.match(buf,tag.end(),512):
            return 'skip_system'
        return 'message'
    return 'unknown'


def _shrink(data,state):
    """Remove only the contents of an inline image_url, never a text or tool string."""
    tail,inside=state
    raw=tail+data
    pos=0
    out=bytearray()
    while True:
        if inside:
            end=raw.find(b'"',pos)
            if end<0:
                return out,(b'',True)
            pos=end
            inside=False
        tag=_IMG.search(raw,pos)
        if not tag:
            end=len(raw) if raw.endswith(b'\n') else max(pos,len(raw)-128)
            out.extend(raw[pos:end])
            return out,(raw[end:],False)
        out.extend(raw[pos:tag.end()])
        pos=tag.end()
        inside=True


def entries(f,stats,limit=None,*,strict=False):
    def fail(reason):
        if strict:raise Blocked(reason)
        stats[reason]+=1
    while limit is None or limit>0:
        raw=f.readline(BUF if limit is None else min(BUF,limit))
        if not raw:
            break
        if limit is not None:limit-=len(raw)
        cls=classify(raw)
        ignore=cls.startswith('skip_')
        if raw.endswith(b'\n'):
            if ignore:
                stats['other_records']+=1
                continue
        else:
            state=(b'',False)
            compact=bytearray()
            size=0
            over=False
            while True:
                size+=len(raw)
                if not ignore and not over:
                    part,state=_shrink(raw,state)
                    if len(compact)+len(part)>MAX_TEXT_ROW:
                        over=True
                    else:
                        compact.extend(part)
                if raw.endswith(b'\n'):
                    break
                raw=f.readline(BUF if limit is None else min(BUF,limit))
                if not raw:
                    fail('incomplete_tail')
                    return
                if limit is not None:limit-=len(raw)
            if size>32*1024*1024:
                stats['huge_'+cls]+=1
            if ignore:
                stats['other_records']+=1
                continue
            if over or state!=(b'',False):
                fail('oversize_'+cls)
                continue
            if size!=len(compact):
                stats['image_payload_skipped']+=1
            raw=compact
        try:
            e=json.loads(raw)
            if not isinstance(e,dict):raise ValueError()
        except (ValueError,UnicodeError,RecursionError):
            fail('bad_record')
            continue
        yield e
