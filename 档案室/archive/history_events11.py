"""Optional, pure JSONL adapter for synthetic event fixtures. No file or archive access."""
from datetime import datetime
import json

from bridge import check, Invalid, n
from history11 import FORMAT, normalize, _id
from records import clean


def _unique(fields):
    value = {}
    for key, item in fields:
        check(key not in value, '合成事件有重复字段。')
        value[key] = item
    return value


def preview_lines(lines):
    """Pass an iterator of synthetic lines, never a path. No implicit time zone conversion."""
    check(not isinstance(lines, (str, bytes)))
    session = None
    days = {}
    seen = {}
    filtered = dict(agent=0, tool=0, context=0, duplicate=0, other=0)
    size = 0
    for number, raw in enumerate(lines, 1):
        check(type(raw) is str and len(raw)<=262144 and number<=20000)
        size += len(raw.encode('utf-8'))
        check(size <= 8*1024*1024, '合成样本过大，请分段预览。')
        try:
            entry = json.loads(raw, object_pairs_hook=_unique)
        except (ValueError,RecursionError):
            raise Invalid('合成事件格式有误。') from None
        check(type(entry) is dict)
        kind = entry.get('type')
        payload = entry.get('payload')
        check(type(payload) is dict and type(kind) is str)
        if session is None:
            check(kind=='session_meta' and payload.get('format')=='ldc.synthetic.events/1')
            check(payload.get('source') in ('main','subagent'))
            session = _id(payload['id'])
            child = payload['source']=='subagent'
            title = clean(payload['title'],90)
            topic = clean(payload['topic'],28)
            continue
        check(kind!='session_meta','一个输入只能有一份合成会话头。')
        tag = payload.get('type')
        if child or kind=='subagent':
            filtered['agent']+=1
        elif tag in ('function_call','function_call_output','tool_call','tool_result'):
            filtered['tool']+=1
        elif kind in ('response_item','turn_context','compacted'):
            # response_item can mirror an already displayed user/assistant message.
            filtered['context']+=1
        elif kind!='event_msg' or tag not in ('user_message','agent_message') or (
                tag=='agent_message' and payload.get('phase')!='final_answer'):
            filtered['other']+=1
        else:
            ident = _id(payload.get('id'))
            try:
                at = datetime.fromisoformat(entry['timestamp'])
            except (KeyError,TypeError,ValueError):
                raise Invalid('请核对合成发言的时间。') from None
            check(at.tzinfo is not None,'时间需包含时区。')
            row = dict(type='message', role='user' if tag=='user_message' else 'assistant',
                       id=ident, who=clean(payload['who'],40), when=at.strftime('%H:%M'),
                       text=clean(payload['message'],64000,exact=True))
            signature = n.hashof([row,entry['timestamp']])
            if ident in seen:
                check(seen[ident]==signature,'合成发言编号冲突。')
                filtered['duplicate']+=1
                continue
            seen[ident]=signature
            day = at.date().isoformat()
            days.setdefault(day,[]).append(row)
    check(session is not None)
    sessions = []
    for day, turns in days.items():
        sid = n.hashof(['events/11',session,day])[:32]
        sessions.append(dict(id=sid,date=day,topic=topic,title=title,turns=turns))
    return dict(items=normalize(dict(format=FORMAT,sessions=sessions))['items'] if sessions else [],
                filtered=filtered)
