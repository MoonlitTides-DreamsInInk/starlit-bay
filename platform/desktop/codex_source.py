"""Strict one-time extraction of visible text. No network, model, watcher or disk cache."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import re
from contextlib import ExitStack
from io import BufferedReader
from .codex_index import ID, norm, origin, transcript

MAX_PART = 800 * 1024
SKIP = (
    '<environment_context>', '<turn_aborted>', '<send_user_message_question_reply>',
    '<user_instructions>', '<system-reminder>', '<developer_instructions>', '<app-context>',
    '<permissions instructions>', '<subagent_notification>', '<collaboration_mode>',
    '<skill>', '# AGENTS.md instructions for ', '<instructions>', '<system_instruction>',
    '<image>', '<user_shell_command>', '<hook_prompt>', '<untrusted_text>',
    '<local-command-caveat>', '<local-command-stdout>', '<context_window>',
)
SYNTH = re.compile(r'【幻星湾\s*·\s*(?:合成|联调)|【幻星湾合成|合成事件 [A-F0-9]{8}|【[^】\r\n]{1,32}\s*·\s*本机固定回包】')
SECRET = re.compile(r'(?i)(?:\b(?:sk-[a-z0-9_-]{20,}|gh[pousr]_[a-z0-9_]{20,}|github_pat_\w{20,})'
                    r'|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:bearer\s+|(?:password|api[_-]?key|token)\s*[:=]\s*)\S{8,}'
                    r'|(?:口令|恢复码|密码)\s*[:：=]\s*\S{4,}|data:\w+/[a-z0-9.+-]+;base64,)')


class Blocked(Exception):
    """Stable labels only. Never put paths, payloads or secrets in an exception."""


def require(ok, reason):
    if not ok:
        raise Blocked(reason)


def packed(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode('utf8')


def digest(obj):
    return sha256(packed(obj)).hexdigest()


def timestamp(raw):
    require(isinstance(raw, str), 'missing_time')
    dt = datetime.fromisoformat(raw.replace('Z','+00:00'))
    require(dt.utcoffset() is not None, 'missing_offset')
    return dt.astimezone(timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')


def safe_body(text, role):
    require(isinstance(text, str), 'bad_content')
    text0 = text.lstrip('\ufeff \t\n\r')
    if not text0 or text0.startswith(SKIP):
        return None
    # The desktop wraps attachments and IDE context in user text. Keep only a
    # separately marked user request. Never follow, read, or store attachments.
    if role == 'user' and text0.startswith(('# Files mentioned by the user:', '# Context from my IDE setup:',
                                           '## Active file:', '## Open tabs:', '# Files mentioned by user:')):
        marker = re.search(r'(?m)^## My request(?: for Codex)?:[ \t]*\r?\n', text)
        if marker is None:
            return None
        text = text[marker.end():]
        text = re.split(r'(?i)(?:^|\r?\n)[ \t]*<image(?: [^>\r\n]*)?>', text, maxsplit=1)[0]
        if not text.strip() or text.lstrip().startswith(SKIP):
            return None
    require(not SYNTH.search(text), 'synthetic_conversation')
    require(not SECRET.search(text), 'sensitive_manual_review')
    require('\0' not in text, 'invalid_text')
    return text


def message(event):
    """Use event_msg as canonical, or a message-only legacy stream. No tool fragments."""
    p = event.get('payload')
    if not isinstance(p, dict):
        return
    typ = event.get('type')
    if typ == 'event_msg' and p.get('type') in ('user_message','agent_message'):
        role = 'user' if p['type']=='user_message' else 'assistant'
        text = p.get('message', '')
    elif typ == 'response_item' and p.get('type') == 'message' and p.get('role') in ('user','assistant'):
        role = p['role']
        key = 'input_text' if role == 'user' else 'output_text'
        parts = p.get('content')
        require(isinstance(parts, list), 'bad_message')
        text = '\n'.join(x['text'] for x in parts if isinstance(x,dict) and x.get('type') == key)
    else:
        return
    if role == 'assistant' and p.get('phase') not in ('final_answer',None):
        return
    if role == 'assistant' and (p.get('recipient') not in (None,'all') or p.get('channel') not in (None,'final')):
        return
    text = safe_body(text, role)
    if text is None:
        return
    return role, timestamp(event['timestamp']), text


def parts(home, sid, row, root, store=None, *, family=None, checkpoint=None):
    """Verify file identity at both ends of each pass. Callers preflight before writing."""
    path, archived, source, parent = row
    require(ID(sid) and transcript(home, sid, str(path), store) == path, 'untrusted_path')
    st = path.stat()
    streams = {'event_msg': [], 'response_item': []}
    seen = {}
    first = False
    visible_bytes = 0
    with ExitStack() as opened:
        raw_file = opened.enter_context(path.open('rb'))
        require(os.path.samestat(st, os.fstat(raw_file.fileno())), 'changed_file')
        f = raw_file
        if path.suffix=='.zst':
            from .codex_zstd import ZstdRaw
            f = opened.enter_context(BufferedReader(ZstdRaw(raw_file),buffer_size=256*1024))
        from collections import Counter
        from .codex_rows import entries as records
        for e in records(f,Counter(),strict=True):
            if checkpoint:checkpoint()
            if e.get('type') == 'session_meta':
                p = e['payload']
                require(not first and p.get('id') == sid and norm(p.get('cwd'))==norm(root)
                        and origin(p.get('source')) == source
                        and source in ('desktop','vscode','appserver','app_server','cli')
                        and not any(p.get(k) for k in ('agent_role','agent_nickname','subagent'))
                        and all(not p.get(k) or p[k]==parent for k in
                                ('attached_thread_parent_id','parent_thread_id','forked_from_id'))
                        and p.get('agent_path') in (None, '', '/', '/root'), 'session_mismatch')
                require(not re.search(r'(?i)bay[0-9]+_|synthetic|mock|fixture', p.get('model_provider') or ''),
                        'synthetic_conversation')
                first = True
                continue
            require(first, 'missing_header')
            if e.get('type') == 'event_msg' and e.get('payload',{}).get('type') in (
                    'thread_rolled_back','conversation_rolled_back','turn_aborted'):
                raise Blocked('branch_needs_review')
            if e.get('type') not in streams:
                continue
            entry = message(e)
            if not entry:
                continue
            message_id = e['payload'].get('id')
            if message_id:
                key = (e['type'], message_id)
                if key in seen:
                    require(seen[key] == entry, 'conflicting_message_id')
                    continue
                seen[key] = entry
            visible_bytes += len(entry[2].encode('utf8'))
            require(visible_bytes<=128*1024**2 and len(streams[e['type']])<250000, 'review_large_thread')
            streams[e['type']].append(entry)
        require(raw_file.tell()==st.st_size, 'changed_file')
    end = path.stat()
    require(os.path.samestat(st,end) and (st.st_mtime_ns,st.st_size)==(end.st_mtime_ns,end.st_size)
            and transcript(home, sid, str(path), store)==path, 'changed_file')
    canonical, legacy = streams.values()
    if canonical and legacy:
        require([(s,t) for s,_,t in canonical]==[(s,t) for s,_,t in legacy], 'streams_disagree')
    entries = canonical or legacy
    # Attached conversations may replay their parent's history. Match role,
    # timestamp and exact text together. Equal wording at a new time counts.
    if family is not None:
        if parent:
            require(family.get('sid')==parent, 'parent_unavailable')
            entries=[e for e in entries if digest(e) not in family['marks']]
        else:
            family.update(sid=sid,marks={digest(e) for e in entries})
    else:
        require(not parent,'parent_unavailable')
    require(first,'missing_header')
    return chunks(entries,sid,parent,checkpoint)


def chunks(entries,sid,parent,checkpoint=None,*,namespace='codex/1'):
    """Common immutable envelope. Preserve Codex v1 identifiers on upgrade."""
    require(entries and entries[0][0]=='user', 'no_user_message')
    blocks, block, size = [], [], 0
    for role, stamp, body in entries:
        if checkpoint:checkpoint()
        # Do not strip whitespace or collapse identical turns. Avoid whitespace-only fragments.
        for start in range(0,len(body),64000):
            item = dict(role=role, when=stamp, text=body[start:start+64000])
            require(item['text'].strip(), 'whitespace_fragment')
            length = len(packed(item)) + 64
            if len(block)==400 or size+length > MAX_PART:
                require(block, 'oversize_fragment')
                blocks.append(block)
                block, size = [], 0
            block.append(item)
            size += length
    if block:
        blocks.append(block)
    source_id = digest([namespace,sid])
    seals = [digest(b) for b in blocks]
    batch = digest([namespace,source_id,seals])
    return [dict(source=source_id, parent=digest([namespace,parent]) if parent else '',
                 batch=batch, number=i, total=len(blocks), lines=lines)
            for i,lines in enumerate(blocks,1)], len(entries)
