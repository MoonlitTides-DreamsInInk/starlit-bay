"""Synthetic two-member exchanges. Only explicit typed decisions may become shared messages."""
from hashlib import sha256
import secrets
from desktop.errors import require
from desktop.members import Lease,TALK,WORK
from desktop.xi_pair import invoke_confirmed

NAMES={'ink':'助手甲','xi':'助手丙'}
SIDE={'east':'东岸','west':'西岸'}
def other(a):return 'xi' if a=='ink' else 'ink'
def across(s):return 'east' if s=='west' else 'west'
def key(r,step):return sha256((r['id']+'/'+step).encode()).hexdigest()[:32]
def run(kind,room=None):
    daily=kind=='daily'
    lead=room['lead'] if room else ('xi' if kind=='xi' else 'ink')
    prior=room.get('agreed') if room else None
    return dict(id=secrets.token_hex(16),room=room['id'] if room else '',lead=lead,
        daily=daily,step='hello' if daily else 'propose',events=[],side='',first='',task='',last='',
        counts={a:[secrets.randbelow(60)+16 for _ in range(3)] for a in SIDE},
        counter=False,offer=prior or secrets.choice(list(SIDE)),total=None,outcome='',redone=False)

def packet(room,r):
    which=r['step']
    actor=r['lead'] if which in ('hello','settle','propose','decide','review') else other(r['lead'])
    payload=dict(v=15,synthetic=True,id=key(r,'event'+str(len(r['events']))),to=actor,
                 room=room['id'],title=room['title'],kind=which,
                 previous=r['events'][-1]['say'] if r['events'] else '')
    if which=='propose':payload['suggest']=r['offer']
    if which=='consider':
        # A follow-up starts from this project's last accepted division of work.
        lighter=room.get('agreed') or across(r['offer'])
        payload.update(side=r['side'],capacity=5,load={lighter:3,across(lighter):7})
    if which=='decide':payload.update(side=r['side'],changed=r['counter'])
    if which in ('accept','submit'):payload.update(side=r['side'],counts=list(r['counts'][r['side']]))
    if which in ('review','check'):
        payload.update(side=r['side'],east=r['counts']['east'][:],west=r['counts']['west'][:],submitted=r['submitted'])
        if which=='check':payload['total']=r['total']
    return payload

def choices(e):
    """A finite set of validated actions. Rendering runs here, never from private model prose."""
    k=e['kind']
    if k=='hello':return {'invite':'今晚去灯塔看星星，还是去栈道散步？'}
    if k=='choose':return {'stars':'去看星星吧，我带上望远镜。','walk':'沿栈道走走吧，刚好看看夜景。'}
    if k=='settle':return {'meet':'好，灯塔下见。' if '望远镜' in e['previous'] else '好，栈道入口见。'}
    if k=='propose':
        return {s:'这轮请你清点'+SIDE[s]+'，我负责'+SIDE[across(s)]+'和复核。' for s in SIDE}
    if k=='consider':
        side=e['side']
        out={'decline':'两边都不适合我，这次先暂缓。'}
        if e['load'][side]<=e['capacity']:out['agree']='可以，我来清点'+SIDE[side]+'。'
        if e['load'][across(side)]<=e['capacity']:out['counter']='这边工作量有点大，建议换一下，我来清点'+SIDE[across(side)]+'。'
        return out
    if k=='decide':
        return {'assign':'按商量好的分工，你负责'+SIDE[e['side']]+'，我负责'+SIDE[across(e['side'])]+'。',
                'decline':'本轮分工暂未达成，先不派单。'}
    if k=='accept':return {'accept':'已接单，开始清点'+SIDE[e['side']]+'。'}
    if k=='review':
        if e['submitted']!=sum(e[e['side']]):return {'return':'小计有出入，请再核对一次。'}
        result=sum(e['east'])+sum(e['west'])
        return {'approve':SIDE[across(e['side'])]+'有 '+str(sum(e[across(e['side'])]))+' 盏，复核两岸共 '+str(result)+' 盏。'}
    if k=='check':
        total=sum(e['east'])+sum(e['west'])
        if total==e['total'] and e['submitted']==sum(e[e['side']]):
            return {'confirm':'我也复算了，两岸共 '+str(total)+' 盏，结果一致。'}
        return {'dispute':'两边结果不一致，暂停并请所有者核对。'}
    return {}

def validate(e,reply):
    require(type(reply) is dict and all(reply.get(k)==e[k] for k in ('id','room','to')),409)
    action=reply.get('action')
    require(type(action) is str,409)
    extra=set(reply)-{'id','room','to','action'}
    if e['kind']=='submit':
        total=reply.get('total')
        require(action=='submit' and extra=={'total'} and type(total) is int and 3<=total<=297,409)
        return SIDE[e['side']]+'三个点共 '+str(total)+' 盏，请复核。'
    options=choices(e)
    require(not extra and action in options,409)
    return options[action]

def fixed(e):
    """Standalone offline defaults for UI previews and the loopback fixture."""
    k=e['kind']
    r={a:e[a] for a in ('room','id','to')}
    if k=='submit':return dict(r,action='submit',total=sum(e['counts']))
    options=choices(e)
    if k=='consider':act=next(a for a in ('agree','counter','decline') if a in options)
    elif k=='propose':act=e['suggest']
    else:act=next(iter(options))
    return dict(r,action=act)

def text(e):
    # Keep the visible conversation readable. The port carries the full typed
    # event separately and verifies the full receipt, never a prefix alone.
    k=e['kind']
    title=e['title']
    if title.startswith('巡灯手记 · '):
        lines=['【幻星湾 · 合成】'+title.split(' · ')[-1]+' · 巡灯手记']
    else:lines=['【幻星湾 · 合成演练】'+title]
    if e['previous']:
        who=e['to'] if k=='submit' and '已接单' in e['previous'] else other(e['to'])
        lines.append(NAMES[who]+'：'+e['previous'])
    if k=='hello':detail='准备一条晚间活动邀请，问问对方想去哪里。'
    elif k=='choose':detail='选一项活动，回复对方。'
    elif k=='settle':detail='按刚才的约定确认碰头地点。'
    elif k=='propose':detail='请商量两岸分工。初步建议由对方清点'+SIDE[e['suggest']]+'。'
    elif k=='consider':
        detail='东岸工作量 %d，西岸工作量 %d。你最多能承担 %d，请决定接下、换岸或暂缓。'%(
            e['load']['east'],e['load']['west'],e['capacity'])
    elif k=='decide':detail='请确认分工。对方将负责'+SIDE[e['side']]+'。'
    elif k in ('accept','submit'):
        detail=SIDE[e['side']]+'三个点分别有 '+'、'.join(map(str,e['counts']))+' 盏灯。'
        detail+='请确认接单。' if k=='accept' else '请计算小计并提交。'
    else:
        detail='东岸 '+'、'.join(map(str,e['east']))+' 盏，西岸 '+'、'.join(map(str,e['west']))+' 盏。'
        detail+='请核对'+SIDE[e['side']]+'小计 '+str(e['submitted'])+' 盏'
        detail+=('及两岸合计 '+str(e['total'])+' 盏。' if k=='check' else '，有出入就退回。')
    lines.append(detail)
    lines.append('发给'+NAMES[e['to']]+' · 合成事件 '+e['id'][:8].upper())
    return '\n'.join(lines)

class Apply:
    def __init__(self,bus,guard):
        self.bus=bus
        self.guard=guard
        self.leases={}
    def call(self,actor,op,**args):
        self.guard()
        if actor not in self.leases:self.leases[actor]=Lease(self.bus,actor,{TALK,WORK},True,90)
        return self.leases[actor].call(op,args)
    def write(self,a,op,k,**args):
        return invoke_confirmed(lambda name,data:self.call(a,name,**data),op,key=k,**args)
    def close(self):
        for lease in self.leases.values():lease.close()
    def create_room(self,r):
        if r['daily']:
            rid,title='daily','灯塔下的约定'
        else:
            title='巡灯手记 · '+r['id'][:5].upper()
            rid=self.write(r['lead'],'work_project',key(r,'project'),title=title,members=[other(r['lead'])])['id']
        return dict(id=rid,title=title,lead=r['lead'],daily=r['daily'],last='',maps={})
    def enact(self,room,r,reply,tracking):
        e=packet(room,r)
        line=validate(e,reply)
        a,op,k=e['to'],reply['action'],e['kind']
        event=e['id']
        def save(name,**kw):
            return self.write(a,'work_'+name,key(r,event+name),**kw)
        def post():
            save('post',project=room['id'],text=line)
        if r['daily']:
            mid=self.write(a,'talk_send',event,room=other(a),text=line,reply_to=room['last'],
                           request_reply=k!='settle')['id']
            seen=self.call(other(a),'talk_read',id=mid)
            require((seen['sender'],seen['text'],seen['reply_to'])==(a,line,room['last']),409)
            room['last']=mid
            r['step']={'hello':'choose','choose':'settle','settle':'done'}[k]
            if k=='settle':r['outcome']='已确认约定'
        elif k=='propose':
            post()
            r.update(step='consider',side=op)
        elif op=='decline':
            post()
            r.update(step='deferred',outcome='分工暂缓，未派单')
        elif k=='consider':
            post()
            if op=='counter':
                r['counter']=True
                r['side']=across(r['side'])
            r['step']='decide'
        elif k=='decide':
            post()
            s=r['side']
            task=save('create',project=room['id'],assignee=other(a),reviewer=a,
                title='清点'+SIDE[s]+'三个点',text='合成巡灯记录 · '+'、'.join(map(str,r['counts'][s])))
            item=self.call(other(a),'work_read',id=task['id'])
            require(item['status']=='assigned' and item['project']==room['id'] and item['assignee']==other(a),409)
            r.update(step='accept',task=task['id'])
        elif k=='accept':
            save('accept',id=r['task'],rev=1)
            r['step']='submit'
        elif k=='submit':
            save('submit',id=r['task'],rev=4 if r['redone'] else 2,text=line)
            current=self.call(other(a),'work_read',id=r['task'])
            require(current['history'][-1]['text']==line and current['history'][-1]['actor']==a,409)
            r.update(step='review',submitted=reply['total'])
        elif k=='review':
            if op=='return' and r['redone']:
                post()
                r.update(step='hold',outcome='两次小计不符，等待复核')
            elif op=='return':
                save('return',id=r['task'],rev=3,text=line)
                r.update(step='submit',redone=True)
            else:
                save('approve',id=r['task'],rev=5 if r['redone'] else 3,text=line)
                task=self.call(other(a),'work_read',id=r['task'])
                require(task['status']=='done',409)
                r.update(step='check',total=sum(e['east'])+sum(e['west']))
        else:
            post()
            if op=='confirm':room['agreed']=r['side']
            r.update(step='done' if op=='confirm' else 'hold',outcome=line)
        r['events'].append(dict(actor=a,say=line,kind=k,action=op,source=tracking['source'],
                                native=tracking['native'],verified=tracking['verified']))
        require(len(r['events'])<=9,409)
