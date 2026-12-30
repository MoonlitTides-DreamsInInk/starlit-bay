"""Member-facing profiles, group membership and an independent owner reading view."""
import hashlib, json, re, time
from desktop.bay_roster import LABELS
from desktop.errors import require
from desktop.work_schema110 import COLORS, group

OWNER='star'
KEY=re.compile(r'[A-Za-z0-9_-]{8,96}')
CONTROL=re.compile(r'[\x00-\x1f\x7f-\x9f\ud800-\udfff\u202a-\u202e\u2066-\u2069]')
READS=frozenset(('contacts','observe'))
WRITES=frozenset(('group','profile','preference'))

CURSORS=('before','after','around')

def page(messages,args):
    """Apply a cursor only inside the already filtered, authorized result set."""
    limit=args.get('limit',60)
    keys=[k for k in CURSORS if k in args]
    require(type(limit) is int and 1<=limit<=100 and len(keys)<=1,
            400,'每次可查 1 至 100 条消息，请只选一个翻页方向。')
    size=len(messages)
    lo,hi=max(0,size-limit),size
    if keys:
        key=keys[0]
        target=args[key]
        require(type(target) is str and re.fullmatch('[0-9a-f]{32}',target))
        pos=next((i for i,m in enumerate(messages) if m['id']==target),None)
        require(pos is not None,404,'找不到这条记录，请刷新会话。')
        if key=='before':
            lo,hi=max(0,pos-limit),pos
        elif key=='after':
            lo,hi=pos+1,min(size,pos+1+limit)
        else:
            lo=max(0,min(pos-limit//2,size-limit))
            hi=min(size,lo+limit)
    items=messages[lo:hi]
    return dict(messages=items,total=size,
                before=items[0]['id'] if lo>0 and items else '',
                after=items[-1]['id'] if hi<size and items else '')

def text(s,n,empty=False):
    require(type(s) is str and len(s)<=n and (empty or s.strip()) and not CONTROL.search(s),
            400,'请核对内容长度，并移除换行或控制字符。')
    return s.strip()

def active(state,actor,room):
    return not group(room) or actor in state.get('groups',{}).get(room,{}).get('joined',{})

def visible(rows,actor,row):
    room=row['to']
    if not group(room):return True
    at=rows.state['groups'][room]['joined'].get(actor)
    return at is not None and actor in row['audience'] and rows.positions[row['id']]>=at

def rooms(state,actor):
    return ['all',*(a for a in LABELS if a!=actor),
            *(r for r in state.get('groups',{}) if active(state,actor,r))]

def pref(state,actor,room):
    return state.get('prefs',{}).get(actor,{}).get(room,dict(pinned=False,muted=False))

def details(state,room):
    g=state['groups'][room]
    return dict(id=room,title=g['name'],members=list(g['joined']),owner=g['owner'],
                announcement=g['announcement'],revision=g['revision'],kind='group',conversation=room)

def contacts(state,actor,labels):
    names=labels or LABELS
    profiles=state.get('profiles',{})
    return {a:dict(id=a,name=names[a],**profiles.get(a,dict(nickname=names[a],bio='',
            color=COLORS[i%len(COLORS)]))) for i,a in enumerate(LABELS)}

def manage(state,actor,args):
    mode=args.get('mode')
    key=args.get('key')
    require(type(key) is str and KEY.fullmatch(key))
    key=hashlib.sha256(('bay17:'+actor+':'+key).encode()).hexdigest()
    stamp=hashlib.sha256(json.dumps(args,sort_keys=True).encode()).hexdigest()
    log=state.setdefault('operations',{})
    if key in log:
        old=log[key]
        require(old['stamp']==stamp,409,'同一操作号的内容发生了变化。')
        return dict(old['receipt'],duplicate=True)
    require(len(log)<5000,409,'本次合成试用的管理记录已满。')
    groups=state.setdefault('groups',{})
    room=args.get('room')
    if mode=='create':
        require(set(args)=={'mode','key','name','people'})
        room='g-'+key[:32]
        require(room not in groups and len(groups)<100,409,'请检查群聊数量。')
        g=dict(owner=actor,name=text(args['name'],32),announcement='',revision=0,
               joined={actor:len(state['messages'])})
    else:
        require(group(room) and active(state,actor,room),403,'当前不在该群。')
        g=groups[room]
        require(mode=='leave' or g['owner']==actor,403,'仅群主可管理该群。')
        require(type(args.get('revision')) is int and args['revision']==g['revision'],
                409,'群资料已变化，请重新打开查看。')
    common={'mode','key','room','revision'}
    if mode in ('create','invite'):
        require(mode=='create' or set(args)==common|{'people'})
        people=args['people']
        require(type(people) is list and 0<len(people)<len(LABELS) and
                all(type(x) is str and x in LABELS and x not in g['joined'] for x in people)
                and len(set(people))==len(people),400,'请选择尚未入群的成员。')
        g['joined'].update(dict.fromkeys(people,len(state['messages'])))
    elif mode in ('remove','leave','transfer'):
        require(set(args)==(common if mode=='leave' else common|{'peer'}))
        peer=actor if mode=='leave' else args['peer']
        require(type(peer) is str and peer in g['joined'] and (mode=='leave' or peer!=actor))
        if mode=='transfer':
            g['owner']=peer
        else:
            require(g['owner']!=peer or len(g['joined'])==1,409,'请先转让群主，再退出。')
            del g['joined'][peer]
            if not g['joined']:g['owner']=''
            state.get('prefs',{}).get(peer,{}).pop(room,None)
    elif mode=='announce':
        require(set(args)==common|{'announcement'})
        g['announcement']=text(args['announcement'],240,True)
    else:
        require(False)
    g['revision']+=1
    groups[room]=g
    receipt=dict(id=room,revision=g['revision'],mode=mode)
    log[key]=dict(stamp=stamp,receipt=receipt)
    return dict(receipt,duplicate=False)

def observe(state,actor,args,labels):
    require(actor==OWNER,403,'仅限平台所有者在旁观页查看。')
    require(set(args)<={'conversation','limit',*CURSORS} and type(args.get('conversation','')) is str)
    names=labels or LABELS
    items={'all':dict(title='全员交流' if labels else '海湾小组',members=list(names))}
    for rid,g in state.get('groups',{}).items():
        items[rid]=dict(title=g['name'],members=list(g['joined']))
    chosen=args.get('conversation')
    messages=[]
    for row in state['messages']:
        to=row['to']
        rid=to
        if to in LABELS:
            pair=sorted((to,row['sender']))
            rid='dm:'+':'.join(pair)
            items.setdefault(rid,dict(title=' · '.join(names[x] for x in pair),members=pair))
        meta=items[rid]
        meta.update(count=meta.get('count',0)+1,at=row['at'])
        if rid==chosen:
            messages.append(row)
    require(chosen is None or chosen in items,404)
    result=page(messages,args)
    result['messages']=[{k:row[k] for k in ('id','sender','text','at')} for row in result['messages']]
    return dict(readOnly=True,rooms=[dict(id=k,**v) for k,v in items.items()],**result)

def dispatch(state,actor,action,args,labels):
    if action=='observe':return observe(state,actor,args,labels)
    if action=='group':return manage(state,actor,args)
    if action=='preference':
        require(set(args)=={'room','pinned','muted'} and args['room'] in rooms(state,actor)
                and type(args['pinned']) is bool and type(args['muted']) is bool)
        entry=dict(pinned=args['pinned'],muted=args['muted'])
        state.setdefault('prefs',{}).setdefault(actor,{})[args['room']]=entry
        return entry
    if action=='profile':
        require(set(args)=={'nickname','bio','color'} and args['color'] in COLORS)
        state.setdefault('profiles',{})[actor]=dict(nickname=text(args['nickname'],18),
            bio=text(args['bio'],96,True),color=args['color'])
    else:require(not args)
    return dict(me=actor,people=contacts(state,actor,labels))
