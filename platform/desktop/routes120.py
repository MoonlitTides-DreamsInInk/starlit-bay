"""One routing table for independent device tools. The gateway supplies the actor."""
from .catalog import ROOM
from .archive_contract110 import ID, text, obj, conforms
from .members import TALK, WORK
from .work_schema110 import CRITERIA, _criteria
from .errors import require
from . import lookup120, member_memory120
from . import personal120


def extensions():
    return (lookup120, member_memory120, personal120)


_actor = text(8, r'^(?:star|ink|yue|xi|hx[0-9]{6})$')
_source = obj(dict(key=ID, id=ID, room=text(34, r'^(?:star|ink|yue|xi|hx[0-9]{6}|g-[0-9a-f]{32}|all)$'),
                   confirmed=dict(type='boolean'), title=text(90), text=text(4000), project=ID,
                   assignee=_actor, reviewer=_actor, criteria=CRITERIA),
              'key','id','room','confirmed','title','text','project','assignee','reviewer')


def register(m, tools):
    tools['work_from_message'] = (
        '经确认后把本人参与的讨论转为项目任务。id 与 room 必须匹配，confirmed 必须为 true。'
        '只填写经确认的独立任务说明和可选验收标准 criteria，不自动转发私聊、记忆或命令。用 work_receipt 查原 key。', _source)
    tools['wake_confirm'] = (tools['wake_confirm'][0]+' 仅两位助手私聊可显式选 handoff 继续，受轮次与冷却约束。',
                             m.agents.obj(dict(id=m.ID,text=m.body(500,empty=True),handoff=dict(type='boolean')), 'id','text'))
    tools['wake_set'] = ('设置本助手的在线、忙碌、免打扰或暂停状态。不能越过所有者的总开关或撤权。',
                         m.agents.obj(dict(mode=dict(type='string', enum=['online','busy','quiet','paused']),
                                           initial=dict(type='boolean')), 'mode'))
    tools['wake_receipt'] = ('按事件号核对是否已签收，不发消息。', m.fields(id=m.ID))
    tools['wake_validate'] = (tools['wake_validate'][0],
                              m.agents.obj(dict(id=m.ID, routed=dict(type='boolean')), 'id'))
    m.READS.add('wake_receipt')
    for mod in extensions():
        if set(mod.SCHEMAS).intersection(tools):
            raise ValueError('duplicate 1.2 account tool')
        tools.update(mod.SCHEMAS)
        m.READS.update(getattr(mod, 'READS', mod.SCHEMAS))


def available(accounts, lease):
    result = []
    for mod in extensions():
        if mod is not lookup120 and ROOM not in lease.parts:
            continue
        result.extend(mod.tools(accounts,lease))
    if {'talk_read','work_create'} <= set(lease.tools):
        result.append('work_from_message')
    return result


def _from_message(accounts, lease, name, args, instance):
    # A structured client action is required. The sender cannot specify actor, source,
    # project identity or executable actions inside a message to bypass confirmation.
    lease.guard()
    require(set(('talk_read','work_create')) <= set(lease.tools),403)
    require(type(args) is dict and set(_source['required']) <= set(args) <= set(_source['properties'])
            and args['confirmed'] is True,400, '请先核对原讨论和分工，确认后才能转为任务。')
    fields = set(_source['required']) - {'confirmed'}
    require(conforms({k:args[k] for k in fields},
                     obj({k:_source['properties'][k] for k in fields})),400)
    chat,work = lease.parts[TALK],lease.parts[WORK]
    spec={key:args[key] for key in ('key','project','title','text','assignee','reviewer')}
    if 'criteria' in args:
        _criteria(args['criteria'])
        spec['criteria'] = args['criteria']
    with chat.slot.lock, work.slot.lock:
        message = chat.call('read',{'id':args['id']})
        require(message['room']==args['room'] and message['id']==args['id'],403,
                '当前讨论与消息不匹配。')
        lease.guard()
        # Only the explicit brief crosses module boundaries.
        result=work.slot.execute(lease.alias,'create',dict(spec,source=TALK),work.binding)
        lease.guard()
        return result


def business(name):
    if name=='work_from_message':return _from_message
    for mod in extensions():
        if name in mod.SCHEMAS:
            return _dispatch
    return None


def _dispatch(accounts, lease, name, args, instance):
    lease.guard()
    if name in lookup120.SCHEMAS:
        return lookup120.invoke(accounts, lease, name, args, instance=instance)
    require(ROOM in lease.parts, 403, '此端未获个人档案权限。')
    if name in member_memory120.SCHEMAS:
        require(name in member_memory120.tools(accounts,lease),403,'无权执行该操作。')
        return member_memory120.assistant(accounts,lease,name,args)
    require(name in personal120.tools(accounts,lease),403,'请核对本人档案权限。')
    return personal120.invoke(accounts,lease,name,args)
