"""Typed, synthetic-only conversations. Only a real peer reply advances the turn."""
from hashlib import sha256
import secrets
from desktop.errors import require
from desktop.members import Lease,TALK,WORK
from desktop.xi_pair import SIDES,other,invoke_confirmed

KINDS={'greeting':'星湾晚间问候','ink':'助手甲发起清点','xi':'助手丙发起清点','full':'双方忙碌'}
CAP=6
def token(job,act):
    return sha256((job['id']+'@'+act).encode()).hexdigest()[:32]


def make(kind):
    require(kind in KINDS)
    first=secrets.choice(list(SIDES))
    def loads(fav,other_cost):
        return {fav:secrets.randbelow(3)+1,other(fav):other_cost}
    # The requester is flexible. The other agent independently chooses what it can accept.
    counts={k:[secrets.randbelow(70)+10 for _ in range(3)] for k in SIDES}
    cost={'ink':loads(first,9 if kind=='xi' else 5),
          'xi':loads(first,5 if kind=='xi' else 9)}
    if kind=='full':cost['xi']={'east':8,'west':9}
    return dict(id=secrets.token_hex(16),kind=kind,stage='begin',cost=cost,counts=counts,turn=0,
                events=[],wake=None,reply=None,project='',task='',last='',counter=False,redo=False,
                title=KINDS[kind],side='',total=None)


def valid(w,r):
    if type(r) is not dict or r.get('id')!=w['id'] or type(r.get('action')) is not str:return False
    event,act=w['event'],r['action']
    plain=set(r)=={'id','action'}
    if event=='greeting':
        return act=='greet' and set(r)=={'id','action','choice'} and r['choice'] in ('walk','stars')
    if event in ('offer','propose'):
        if act=='decline':return plain
        side=r.get('side')
        if (set(r)!={'id','action','side'} or type(side) is not str or
            side not in SIDES or w['cost'][side]>w['capacity']):return False
        if event=='propose':return act=='propose'
        return ((act=='agree' and side==w['side']) or
                (act=='counter' and w['canCounter'] and side!=w['side']))
    if event=='active':
        return act=='submit' and set(r)=={'id','action','total'} and type(r['total']) is int and 1<=r['total']<=297
    if event=='assigned':return act=='accept' and plain
    return event=='result' and plain and act in ('confirm','dispute')


class Turn:
    """All posts use stable operation keys. Replaying a committed step checks its original receipts."""
    def __init__(self,bus,j,guard):
        self.j=j
        self.guard=guard
        self.leases={}
        self.bus=bus

    def call(self,a,name,args):
        self.guard()
        if a not in self.leases:
            self.leases[a]=Lease(self.bus,a,{TALK,WORK},True,90)
        return self.leases[a].call(name,args)

    def save(self,a,name,tag,**args):
        f=lambda op,body:self.call(a,op,body)
        return invoke_confirmed(f,name,key=token(self.j,a+'-'+tag),**args)

    def say(self,a,text,tag,request=True):
        b='xi' if a=='ink' else 'ink'
        mid=self.save(a,'talk_send',tag,room=b,text=text,reply_to=self.j['last'],request_reply=request)['id']
        # Wake only for a message the recipient can actually see.
        got=self.call(b,'talk_read',{'id':mid})
        require(got['sender']==a and got['text']==text and got['reply_to']==self.j['last'],409)
        self.j['last']=mid
        self.log(a,text)

    def log(self,a,text):
        self.j['events'].append(dict(who=a,text=text))

    def wake(self,event,**fields):
        j=self.j
        j['turn']+=1
        require(j['turn']<=8,409)
        j.update(stage=event,wake=dict(alias='xi',synthetic=True,id=token(j,'wake'+str(j['turn'])),
                                     event=event,**fields),reply=None)

    def finish(self,outcome,summary):
        self.j.update(stage=outcome,summary=summary,wake=None,reply=None)

    def offer(self,side,can_counter):
        j=self.j
        self.say('ink','助手丙，'+j['title']+'，你能负责'+SIDES[side]+'吗？我负责'+SIDES[other(side)]+'。',
                 'offer' if can_counter else 'adjust')
        self.wake('offer',side=side,cost=j['cost']['xi'],capacity=CAP,canCounter=can_counter)

    def prepare(self,side):
        j=self.j
        ink=other(side)
        require(j['cost']['ink'][ink]<=CAP and j['cost']['xi'][side]<=CAP,409)
        j['side']=side
        self.say('ink','好，就这样分。我清点'+SIDES[ink]+'，你核对'+SIDES[side]+'，在项目里汇总。','deal',False)
        pid=self.save('ink','work_project','project',title=j['title'],members=['xi'])['id']
        j['project']=pid
        def nums(k):return '、'.join(map(str,j['counts'][k]))
        self.save('ink','work_post','plan',project=pid,text='东岸 '+nums('east')+'。西岸 '+nums('west')+
                  '。助手丙负责'+SIDES[side]+'，助手甲负责'+SIDES[ink]+'并复核。')
        tid=self.save('ink','work_create','task',project=pid,assignee='xi',reviewer='ink',
                      title='清点'+SIDES[side]+'三处灯标',text='请核对三个合成点的灯标数量。'+nums(side)+'。')['id']
        j['task']=tid
        task=self.call('xi','work_read',dict(id=tid))
        require(task['status']=='assigned' and task['assignee']=='xi' and task['project']==pid and
                task['reviewer']=='ink' and task['text'].endswith(nums(side)+'。'),409)
        self.wake('assigned',side=side,counts=j['counts'][side])

    def advance(self):
        j=self.j
        stage=j['stage']
        if stage=='begin':
            if j['kind']=='greeting':
                self.say('ink','助手丙，今晚海湾很安静。去看星星，还是沿栈道散步？','hello')
                return self.wake('greeting')
            j['title']='双岸巡灯 · '+j['id'][:5].upper()
            if j['kind']=='xi':
                self.log('desk','新巡灯单已送到助手丙，由她先提分工。')
                return self.wake('propose',cost=j['cost']['xi'],capacity=CAP)
            best=min(SIDES,key=j['cost']['ink'].get)
            return self.offer(other(best),True)
        r=j['reply']
        require(valid(j['wake'],r),409)
        act=r['action']
        if stage=='greeting':
            stars=r['choice']=='stars'
            self.say('xi','我想在灯塔边看星星。' if stars else '我想沿栈道走走，看看水面的灯影。','choice')
            self.say('ink','好，我带上星图，灯塔下见。' if stars else '好，我在栈道入口等你。','reply',False)
            return self.finish('done','约好一起看星星' if stars else '约好一起散步')
        if stage in ('offer','propose'):
            if act=='decline':
                self.say('xi','这轮工作量超出了我的余量，先不接单。','decline',False)
                return self.finish('deferred','没有合适的分工，未派单')
            side=r['side']
            j['counter']|=act=='counter'
            lead={'propose':'我来提个分工，我负责','counter':'原安排工作量偏大，我建议改由我负责','agree':'可以，我来负责'}[act]
            self.say('xi',lead+SIDES[side]+'，你来清点'+SIDES[other(side)]+'。','reply'+str(j['turn']))
            if j['cost']['ink'][other(side)]>CAP:
                if stage=='propose' and j['cost']['ink'][side]<=CAP:
                    j['counter']=True
                    return self.offer(other(side),False)
                self.say('ink','这次暂时排不开，先不分派。','hold',False)
                return self.finish('deferred','协商未达成，未派单')
            return self.prepare(side)
        side=j['side']
        peer=other(side)
        tid=j['task']
        if stage=='assigned':
            self.save('xi','work_accept','accept',id=tid,rev=1)
            self.save('xi','work_post','ack',project=j['project'],text='我已接单，核对'+SIDES[side]+'。')
            self.save('ink','work_post','subtotal',project=j['project'],text=SIDES[peer]+'清点完毕，共 '+
                      str(sum(j['counts'][peer]))+' 盏。')
            self.log('xi','已接单，正在核对'+SIDES[side]+'。')
            return self.wake('active',side=side,counts=j['counts'][side])
        if stage=='active':
            rev=4 if j['redo'] else 2
            sent=SIDES[side]+'合计 '+str(r['total'])+' 盏。'
            self.save('xi','work_submit','submit'+str(rev),id=tid,rev=rev,text=sent)
            task=self.call('ink','work_read',dict(id=tid))
            require(task['history'][rev]['actor']=='xi' and task['history'][rev]['op']=='submit' and
                    task['history'][rev]['text']==sent and task['reviewer']=='ink',409)
            self.log('xi',sent)
            if r['total']!=sum(j['counts'][side]):
                if j['redo']:return self.finish('hold','再次核算仍不一致，待人工复核')
                self.save('ink','work_return','return',id=tid,rev=3,text='小计与三个点不一致，请重算一次。')
                j['redo']=True
                self.log('ink','小计不一致，已退回重算。')
                return self.wake('active',side=side,counts=j['counts'][side])
            mine=sum(j['counts'][peer])
            total=mine+r['total']
            self.save('ink','work_approve','approve',id=tid,rev=rev+1,text='独立核对六个灯标点，两岸共 '+str(total)+' 盏。')
            thread=self.call('xi','work_thread',dict(project=j['project']))
            require(thread['progress']['done']==1 and thread['progress']['total']==1,409)
            j['total']=total
            self.log('ink','复核完成，合计 '+str(total)+' 盏。')
            return self.wake('result',side=side,**j['counts'],mine=r['total'],theirs=mine,total=total)
        require(stage=='result',409)
        if act=='dispute':
            self.say('xi','结果有出入，需要再核对。','dispute',False)
            return self.finish('hold','结果有异议，请核对项目')
        self.say('xi','我也核对过了，'+j['title']+'两岸合计 '+str(j['total'])+' 盏。','confirmed',False)
        self.finish('done','双方核对一致，共 '+str(j['total'])+' 盏')

    def run(self):
        try:self.advance()
        finally:
            for lease in self.leases.values():lease.close()
