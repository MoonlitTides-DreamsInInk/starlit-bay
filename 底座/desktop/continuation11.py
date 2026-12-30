"""Read current personal notes under one live lease, without a session cache."""
from .catalog import ROOM
from .errors import require


def private(lease, args):
    require(set(args) <= {'topic'})
    topic=args.get('topic','')
    require(type(topic) is str and len(topic)<=28 and ('topic' not in args or topic.strip())
            and '\x00' not in topic and topic not in ('助手工作笔记','助手工作待办'))
    bus, port=lease.bus,lease.parts[ROOM]
    with bus.serial:
        generation=bus.supervisor.generation
        bus._bound(port)
        view=bus._continuity().brief(lease.alias,topic)
        bus._bound(port)
        require(generation==bus.supervisor.generation and bus.supervisor.online,503,'档案室已切换。')
        lease.guard()
        return view


def organize(lease, args, write):
    """The tool can select current candidates. Only the desktop can confirm them."""
    require(('archive_write' if write else 'archive_read') in lease.tools, 403)
    required = {'keys'} if write else set()
    require(required <= args.keys() <= required | {'source'})
    bus, port = lease.bus, lease.parts[ROOM]
    generation = bus.supervisor.generation
    with bus.serial:
        lease.guard()
        bus._bound(port, write)
        try:
            result = bus.supervisor.invoke(lease.alias, 'desk', dict(
                op='curate11', action='stage' if write else 'scan', args=args), timeout=45 if write else 15)
            require(generation == bus.supervisor.generation, 503, '档案室已切换。')
            bus._bound(port, write)
        finally:
            if write:
                bus.changes[lease.alias] += 1
    if not write:
        result.pop('policy', None)
        result['writable'] = 'archive_write' in lease.tools
    return result
