"""Build account wake candidates from committed module events. No seen/unread mutation."""
import hashlib,re
from desktop.errors import require

def eid(*parts):
    return hashlib.sha256('|'.join(map(str,parts)).encode()).hexdigest()[:32]

def mentioned(text,actor,labels):
    # A direct account tag is stable. Plain nicknames in prose don't count.
    tags={actor,labels[actor]}
    return any(re.search(r'(?<![\w@])@'+re.escape(tag)+r'(?![A-Za-z0-9_-])',text,re.I) for tag in tags)

def scan(mid,state,actor,labels,wanted=None):
    require(actor in labels and re.fullmatch(r'hx[0-9]{6}',actor),403)
    require(wanted is None or (mid=='collaboration' and re.fullmatch('[0-9a-f]{32}',wanted)),403)
    result=[]
    def add(body,**event):
        # Keep only references in the queue. A work lookup repeats the same
        # membership and assignment checks, returning just the selected body.
        if wanted is not None:
            if event['id']!=wanted:return
            event['body']=body
        # Only titles from a currently visible room can reach the client.
        if mid=='collaboration':
            event['room_title']=state['projects'][event['dest']]['title']
        elif event['kind']=='mention':
            event['room_title']='全员交流' if event['dest']=='all' else state['groups'][event['dest']]['name']
        event.update(chars=len(body),sha256=hashlib.sha256(body.encode('utf8')).hexdigest())
        result.append(event)

    if mid=='exchange':
        from modules import exchange as ex
        rows=ex._index(state)
        for r in rows.values():
            sender=r['sender']
            if sender==actor or actor in r.get('silent',[]):continue
            room=ex._visible_room(rows,r,actor)
            if not room or ex.social.pref(state,actor,room)['muted']:continue
            reserved=r['reply_to'] and r['id']==ex._message_id(sender,'reply18-'+r['reply_to'])
            # Reserved replies are inert unless a private continuation was
            # explicitly authorized in the platform's same-event receipt.
            if reserved and (room!=sender or r['id'] in rows.automatic):continue
            if room==sender:
                kind='dm'
                addr='dm:'+':'.join(sorted((actor,sender)))
            else:
                parent=rows.get(r['reply_to'])
                if not (mentioned(r['text'],actor,labels) or
                        room!='all' and parent and parent['sender']==actor and
                        ex._visible_room(rows,parent,actor)==room):continue
                kind='mention'
                addr=room
            # Do not duplicate years of text into the resident queue. A claimed
            # event is read under the current lease, by its exact message id.
            add(r['text'],id=r['id'],source=mid,at=r['at'],sender=sender,room=addr,
                dest=room,kind=kind,automatic_parent=r['reply_to'] if reserved else '')
    else:
        require(mid=='collaboration')
        for pid,p in state['projects'].items():
            if actor not in p['members']:continue
            for post in state.get('posts',{}).get(pid,[]):
                if post['actor']==actor or post['text'].startswith('〔合成回执〕'):continue
                if not mentioned(post['text'],actor,labels):continue
                add(p['title']+' · '+post['text'],id=eid('post',pid,post['rev']),source=mid,
                    at=post['at'],room='project:'+pid,dest=pid,sender=post['actor'],kind='discussion')
        recipients={'create':'assignee','reassign':'assignee','return':'assignee','submit':'reviewer',
                    'ask_help':'helper','answer_help':'assignee','request_reassign':'owner','decline':'owner',
                    'approve':'assignee','keep':'assignee'}
        for tid,t in state['tasks'].items():
            pid=t['project']
            p=state['projects'][pid]
            if actor not in p['members']:continue
            # A superseded assignment must not be revived on reconnect.
            for change in reversed(t['history']):
                op=change['op']
                if op=='discuss':
                    if change['actor']!=actor and mentioned(change['text'],actor,labels):
                        add(t['title']+' · '+change['text'],id=eid('task',tid,change['rev']),source=mid,
                            at=change['at'],room='project:'+pid,sender=change['actor'],dest=pid,kind='discussion')
                    continue
                if op not in recipients or change['actor']==actor:break
                who=recipients[op]
                target=p['owner'] if who=='owner' else change.get('helper') if who=='helper' else t[who]
                if target==actor:
                    add(t['title']+' · '+(change['text'] or t['text']),id=eid('task',tid,change['rev']),
                        source=mid,at=change['at'],room='project:'+pid,dest=pid,sender=change['actor'],kind=op)
                break
    return dict(events=result)
