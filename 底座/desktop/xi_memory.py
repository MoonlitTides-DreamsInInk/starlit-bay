"""Narrow trial grant for Xi. Both the service and the local adapters enforce the shape."""
import re

from .bay_roster import XI_READ
from .errors import require, DeliveryError

WRITE = ('memory_checkpoint', 'memory_receipt')
KEY = 'xi-tide-next-01'
HEAD = {'request_id':KEY, 'kind':'待办', 'title':'助手丙的潮汐交接', 'topic':'潮汐观测演练'}
NOTE = re.compile(r'复核潮位站 T0[123] 的(?:潮位|风速|能见度)，交接码 [0-9A-F]{10}')
CANARY = re.compile(r'核对合成潮汐标记 [0-9A-F]{10}')


def capabilities(lease, rule):
    require(not lease.bus.base.formal and rule['mode']=='personal'
            and not rule['persistent'] and not rule['sources'] and rule['memory'] is True
            and 'memory_resume' in lease.tools, 403)
    if rule['memory_write']:
        require({'archive_write','archive_receipt'}<=set(lease.tools),403)
        return list(XI_READ+WRITE)
    return list(XI_READ)


def permitted(name, args):
    if type(args) is not dict:
        return False
    if name in ('member_me','memory_resume'):
        return not args
    if name=='bay_help':
        return args=={'section':'onboarding'}
    if name=='memory_receipt':
        return args=={'request_id':KEY}
    if name=='memory_checkpoint':
        text=args.get('text')
        return type(text) is str and bool(NOTE.fullmatch(text)) and args==dict(HEAD,text=text)
    return False


def resume(lease,writable):
    # Do not expose a similarly titled manual edit, a stale version, or another note.
    from .daily_memory12 import call
    def read(topic):
        return lease.call('memory_resume',{'topic':topic})['items']
    with lease.bus.serial:
        initial=[r for r in read('幻星湾首次接入') if r['title']=='助手丙的接入核验'
                 and not r['truncated'] and CANARY.fullmatch(r['text'])]
        require(len(initial)==1,409,'合成核验资料不可用。')
        result=[dict(title=initial[0]['title'],text=initial[0]['text'])]
        if writable:
            notes=[r for r in read(HEAD['topic']) if r['title']==HEAD['title']]
            if notes:
                require(len(notes)==1,409)
                note=notes[0]
                require(note.get('finishable') and note['kind']==HEAD['kind'] and
                        not note['truncated'] and NOTE.fullmatch(note['text']),409)
                prior=call(lease,'memory_receipt',{'request_id':KEY})
                require(prior.get('confirmed') and prior['action']=='memory_checkpoint'
                        and all(note[k]==prior[k] for k in ('id','version')),409)
                result.insert(0,dict(title=note['title'],text=note['text']))
        return dict(alias='xi',items=result)


def dispatch(lease,rule,name,args):
    from .daily_link12 import _call
    require(permitted(name,args),403,'仅接受本次合成演练规定的动作和字段。')
    if name=='memory_resume':
        return resume(lease,rule['memory_write'])
    if name in WRITE:
        require(rule['memory_write'],403)
        try:
            return _call(lease,True,name,args)
        except DeliveryError as exc:
            if name!='memory_receipt' or exc.status!=404:
                raise
            lease.guard()
            return dict(request_id=KEY, confirmed=False)
    return None
