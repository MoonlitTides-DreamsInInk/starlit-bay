"""One request, one fixed first-party module. The host alone owns enrollment and storage."""
import json,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from desktop.errors import DeliveryError,require
from desktop.bay_roster import MEMBERS as FIXED, LABELS

def run():
    if sys.argv[1]=='exchange':
        from modules import exchange as module
    elif sys.argv[1]=='collaboration':
        from modules import collaboration as module
    else:
        raise ValueError()
    event=json.load(sys.stdin)
    if event.get('formal'):
        require(type(event.get('roster')) is dict and 'star' in event['roster'],403)
        LABELS.clear()
    if event.get('roster'):
        # A fresh one-shot worker sees only the host-verified roster for this request.
        LABELS.update(event['roster'])
    MEMBERS=tuple(LABELS) if event.get('roster') else FIXED
    if sys.argv[1]=='collaboration':module._MEMBERS=MEMBERS
    state=event['state']
    action=event['action']
    if action=='_wake19':
        from modules.wake_source19 import scan
        args=event['args']
        require(event['write'] is False and type(args) is dict and
                (not args or (sys.argv[1]=='collaboration' and set(args)=={'id'} and type(args['id']) is str)),403)
        return dict(value=scan(sys.argv[1],state,event['alias'],LABELS,args.get('id')))
    if action in ('_notice','_notice_target'):
        # Kept out of READS/WRITES and imported only for this host operation.
        from modules import notice_source
        require(event['write'] is False,403)
        read=notice_source.pages if action=='_notice' else notice_source.target
        return dict(value=read(sys.argv[1],state,event['alias'],event['args']))
    reply={}
    if action=='_init':
        if state is None:
            state=module.initial(formal=event.get('formal',False))
            reply['state']=state
    else:
        require(action in module.READS|module.WRITES,400)
        if action in module.WRITES:
            require(event['write'],403,'该成员当前没有写入权限。')
            if sys.argv[1]=='exchange':
                count=len(state['messages'])
                if action=='seen':
                    unread=[r for r in state['messages'] if event['alias'] not in r['read_by']]
            else:
                reply['state']=state
        options={'labels':event.get('labels')} if sys.argv[1]=='exchange' else {}
        reply['value']=module.dispatch(state,event['alias'],action,event['args'],**options)
        if sys.argv[1]=='exchange' and action in module.WRITES:
            if action=='send':delta=state['messages'][count:]
            elif action=='seen':delta=[r['id'] for r in unread if event['alias'] in r['read_by']]
            else:delta={k:v for k,v in state.items() if k!='messages'}
            reply['exchange_delta']=delta
    if action in module.WRITES:
        if sys.argv[1]=='exchange':
            room=event['args'].get('room')
            if action=='preference':
                reply['notify']=[event['alias']]
            elif action=='group':
                group=state['groups'][reply['value']['id']]
                reply['notify']=list(group['joined'])+[event['alias'],event['args'].get('peer',''),'star']
            elif action=='profile' or room=='all':
                reply['notify']=list(MEMBERS)
            elif room in MEMBERS:
                reply['notify']=[event['alias'],room,'star']
            else:
                reply['notify']=list(state['groups'][room]['joined'])+['star']
        else:
            rid=reply['value']['id']
            pid=rid if action in ('project','post') else state['tasks'][rid]['project']
            reply['notify']=[*state['projects'][pid]['members'],'star']
    if action=='_init' or action in module.WRITES:
        summaries=(module.summaries(state,MEMBERS) if sys.argv[1]=='exchange'
                   else {a:module.dispatch(state,a,'summary',{}) for a in MEMBERS})
        reply['counts']={a:v['count'] for a,v in summaries.items()}
        if sys.argv[1]=='exchange':reply['summaries']=summaries
    return reply

if __name__=='__main__':
    try:result=run()
    except DeliveryError as error:result=dict(error=str(error),status=error.status)
    json.dump(result,sys.stdout,ensure_ascii=False,separators=(',',':'),allow_nan=False)
