"""Short synthetic handoffs. No chat reader, transcript hooks or local cache."""
import re
from .catalog import ROOM
from .errors import require


def _object(required, **properties):
    return dict(type='object', additionalProperties=False, properties=properties, required=required)


def _line(limit):
    return dict(type='string', minLength=1, maxLength=limit,
                pattern=r'^[^\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]+$')


_KEY = dict(type='string', minLength=8, maxLength=96, pattern='^[a-zA-Z0-9_-]{8,96}$')
_ID = dict(type='string', minLength=32, maxLength=32, pattern='^[0-9a-f]{32}$')
READS = {'memory_receipt'}
SCHEMAS = {
    'memory_checkpoint': (
        '记录本人合成演练的下一步或笔记。只写精炼要点，勿填对话原文、真实资料、约定或偏好。每项用独立 request_id，未确认请按原号查回执。',
        _object(['request_id', 'kind', 'title', 'text'], request_id=_KEY,
                kind=dict(type='string', enum=['待办', '笔记']), title=_line(48),
                text=_line(144), topic=_line(28))),
    'memory_finish': (
        '只在实际完成后办结本人留下的合成日常待办。用 memory_resume 中 finishable 为 true 的 id 和 version。另用新的 request_id。',
        _object(['request_id', 'id', 'version'], request_id=_KEY, id=_ID, version=_ID)),
    'memory_receipt': (
        '按原 request_id 查本人的日常记录或办结回执。回执记录当时写入的版本，最新进度请重读 memory_resume。',
        _object(['request_id'], request_id=_KEY)),
}


def valid(name, args):
    if type(name) is not str or name not in SCHEMAS or type(args) is not dict:
        return False
    schema = SCHEMAS[name][1]
    fields = schema['properties']
    if not set(schema['required']) <= set(args) <= set(fields):
        return False
    for key, value in args.items():
        spec = fields[key]
        if type(value) is not str or not value.strip():
            return False
        if 'enum' in spec:
            if value not in spec['enum']:
                return False
        elif len(value) > spec['maxLength'] or not re.fullmatch(spec['pattern'], value):
            return False
    if name == 'memory_checkpoint':
        if args.get('topic', '').strip() in ('助手工作笔记', '助手工作待办'):
            return False
        # Reject common transcript formats. A single line cannot prove provenance.
        for field in ('title', 'text', 'topic'):
            if re.match(r'^\s*(?:user|assistant|system|developer|tool|用户|助手|系统|助手甲|助手乙|助手丙)\s*[:：]',
                        args.get(field, ''), re.I):
                return False
    return True


def call(lease, name, args):
    """Only this trusted adapter supplies the internal daily12 operation marker."""
    require(valid(name, args), 400, '请核对日常操作参数，仅接受简短的合成要点。')
    write = name not in READS
    method = 'archive_write' if write else 'archive_receipt'
    require(method in lease.tools and ROOM in lease.parts, 403, '本次连接没有所需的个人记忆权限。')
    bus, port = lease.bus, lease.parts[ROOM]
    with bus.serial:
        lease.guard()
        bus._bound(port, write)
        try:
            result = bus.supervisor.invoke(lease.alias, 'agent', dict(
                name=method, daily12=name, arguments=dict(args)))
            bus._bound(port, write)
            lease.guard()
            return result
        finally:
            # A commit may have succeeded even if the response was interrupted.
            if write:
                bus.changes[lease.alias] += 1
