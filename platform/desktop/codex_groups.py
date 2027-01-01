"""Build the thread tree *after* account, record state and per-version filtering."""
from collections import defaultdict


def ordered_dialogs(rows, visible=None):
    # Inputs are already ordered and scoped by the caller. Parent/side labels
    # and sequence numbers must never hint at rows outside this viewer's grant.
    catalog = {r['id']:r for r in rows} if visible is None else visible
    anchors={}
    for r in catalog.values():
        info=r.get('codex')
        if info and info['part']==1 and r.get('status','live')=='live':
            anchors[info['thread']]=r
    roots={k for k,r in anchors.items() if not r['codex']['parent']}
    by_root=defaultdict(list)
    for thread,r in anchors.items():
        parent=r['codex']['parent']
        if parent in roots:
            by_root[parent].append(thread)
    numbers={}
    for group in by_root.values():
        for pos,k in enumerate(sorted(group,key=lambda t:(anchors[t]['at'],t)),1):
            numbers[k]=pos
    members=defaultdict(list)
    groups={}
    for row in rows:
        rec=catalog[row['id']]
        info=rec.get('codex')
        if not info or rec.get('status','live')!='live' or info['thread'] not in anchors:
            groups[row['id']]=[row]
            continue
        tid=info['thread']
        side=numbers.get(tid,0)
        root=info['parent'] if side else tid
        anchor=anchors[root]
        rid=anchor['id']
        # External entries use only authorized record handles, never file paths.
        row=dict(row)
        if side:
            row.update(parentId=rid,sideIndex=side)
            if visible is not None:
                row['title']='　↳ 侧聊 %d · %s'%(side,row['title'])
        if tid in roots and info['part']==1 and by_root[tid]:
            row['sideCount']=len(by_root[tid])
            if visible is not None:
                row['title']+=' · %d 个侧聊'%row['sideCount']
        members[rid].append((side,info['part'],row))
    for rid,block in members.items():
        groups[rid]=[entry[2] for entry in sorted(block,key=lambda t:(t[0],t[1]))]
    order=sorted(groups, key=lambda rid:catalog[rid]['at'], reverse=True)
    return [row for rid in order for row in groups[rid]]
