"""Narrow one temporary TALK + WORK lease to two actors, one direct invitation and one project."""
import os
import re
import time
from pathlib import Path
from .catalog import ROOT
from .errors import require
from .link_local import blob, decode, dpapi, node, put, read

SIDES={'east':'东岸','west':'西岸'}
TITLE='双岸灯标清点'
INVITE=re.compile(r'助手丙，来一起清点灯标吧。东岸 (\d{2})、(\d{2})、(\d{2})，西岸 (\d{2})、(\d{2})、(\d{2})。请选一岸，另一岸由我来核对。')
TOTAL=re.compile(r'复核通过。助手丙清点 ([0-9]{1,3}) 盏，助手甲清点 ([0-9]{1,3}) 盏，两岸共 ([0-9]{1,3}) 盏。')
DELIVERY=re.compile(r'(东岸|西岸)三个点共 ([1-9][0-9]{0,2}) 盏，请助手甲复核。')
TOOLS=('member_me','talk_read','talk_send','talk_receipt','work_thread','work_read',
       'work_accept','work_post','work_submit','work_receipt')


def other(side):
    return 'east' if side=='west' else 'west'


def choose(side):
    return '我来清点'+SIDES[side]+'，'+SIDES[other(side)]+'交给助手甲。两边算好后再合计。'


def agree(side):
    return '我已接单，负责'+SIDES[side]+'三个点，逐一核对后提交小计。'


def keypath(work):
    require(work.resolve(strict=True)==work and (work==ROOT.parent/'outputs'/'BayXi' or ROOT/'checks' in work.parents),403)
    return work/'pair-once.wrapped'


def protect(work):
    return blob(['bay-xi-one-round',str(work),node(work,True)])


def publish(work,data):
    path=keypath(work)
    require(not os.path.lexists(path),409)
    content=dpapi(blob(data),protect(work))
    put(path,content)
    return content


def withdraw(work,content):
    path=keypath(work)
    if os.path.lexists(path) and read(path)==content:path.unlink()


def connection(work):
    # Only the host creates a grant. No credential is printed or passed in process arguments.
    path=keypath(work)
    info=decode(dpapi(read(path),protect(work),True))
    require(info['actor']=='xi' and 0<=time.time()-info['issued']<600,403)
    return info


def invoke_confirmed(call,name,**args):
    op='talk_receipt' if name=='talk_send' else 'work_receipt'
    def receipt():return call(op,dict(key=args['key']))
    known=receipt()
    if known['confirmed']:
        require(known['action']==name.split('_',1)[1],409)
        return known
    try:
        result=call(name,args)
    except Exception:
        known=receipt()
        if known['confirmed'] and known['action']==name.split('_',1)[1]:
            return known
        raise
    known=receipt()
    require(known['confirmed'] and known['id']==result['id'] and
            known['action']==name.split('_',1)[1] and known['rev']==result.get('rev',0),409)
    return known


class XiSeat:
    """The invitation and assignment must come through the real business modules."""
    def __init__(self,lease,state):
        self.lease,self.state=lease,state
        self.until=lease.until
        require(lease.alias=='xi' and not lease.bus.base.formal and
                set(lease.parts)=={'exchange','collaboration'} and set(TOOLS)<=set(lease.tools),403)

    def close(self):
        self.lease.close()

    def call(self,name,args):
        require(type(args) is dict and name in TOOLS,403)
        s=self.state
        p,invite,keys=s['project'],s['invite'],s['keys']
        side=s.get('side')
        task=s.get('task')
        if name=='member_me':
            info=self.lease.call(name,args)
            info['tools']=list(TOOLS)
            return info
        if name=='talk_read':
            ok=args==dict(id=invite)
        elif name=='talk_send':
            ok=any(args==dict(room='ink',key=keys['choose'],reply_to=invite,text=choose(k)) for k in SIDES)
        elif name=='talk_receipt':
            ok=args==dict(key=keys['choose'])
        elif name=='work_receipt':
            ok=any(args==dict(key=keys[k]) for k in ('accept','post','submit'))
        elif name=='work_thread':
            ok=args==dict(project=p)
        elif name=='work_read':
            ok=task is not None and args==dict(id=task)
        elif name=='work_accept':
            ok=task is not None and args==dict(key=keys['accept'],id=task,rev=1)
        elif name=='work_post':
            ok=bool(side and task and args==dict(key=keys['post'],project=p,text=agree(side)))
        else:
            text=args.get('text')
            match=type(text) is str and DELIVERY.fullmatch(text)
            ok=bool(side and task and match and match[1]==SIDES[side] and
                    args==dict(key=keys['submit'],id=task,rev=2,text=text))
        require(ok,403,'仅限双岸灯标合成项目和原邀请。')
        # The task can be visible before the issuer has received its original receipt.
        # Do not release its ID until it belongs to this lease.
        if name=='work_thread' and not s['assigned'].wait(3):
            return dict(project=p,items=[],more=False,next_before=None,
                        progress=dict(total=0,active=0,review=0,done=0))
        value=self.lease.call(name,args)
        if name=='work_thread':
            require(all(not row['task'] or row['task']==s.get('task') for row in value['items']),403)
            if value['progress']['done']==1:s['read_back'].set()
        return value
