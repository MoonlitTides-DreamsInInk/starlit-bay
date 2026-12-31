"""Member-private filing metadata. Folder operations never rewrite source records."""

from collections import defaultdict
from copy import deepcopy
import hashlib
import unicodedata

from bridge import Changed, ID, Unavailable, check, n

EMPTY = {'nodes': [], 'links': {}}
FIELDS = {
    'folder_create': {'name', 'parent'},
    'folder_rename': {'id', 'name'},
    'folder_move': {'id', 'parent'},
    'folder_delete': {'id'},
    'folder_assign': {'ids', 'folder'}
}


def _valid_id(value):
    return isinstance(value, str) and ID(value)


def _name(value):
    check(isinstance(value, str), '请输入目录名称。')
    name = unicodedata.normalize('NFC', value.strip())
    check(0 < len(name) <= 64 and name not in ('.', '..') and
          not any(c in '/\\' or unicodedata.category(c) in ('Cc','Cf','Cs','Zl','Zp') for c in name),
          '名称请用 1 至 64 个字符，不含路径分隔符和控制字符。')
    return name


def _validate(data):
    """Validate the complete graph before a commit, including descendant moves."""
    nodes, links = data.get('nodes'), data.get('links')
    check(isinstance(nodes, list) and isinstance(links, dict))
    tree, labels = {}, set()
    for node in nodes:
        check(type(node) is dict and set(node)=={'id','parent','name'})
        fid, parent = node['id'], node['parent']
        check(_valid_id(fid) and fid not in tree and (parent=='' or _valid_id(parent)))
        name = _name(node['name'])
        check(node['name']==name)
        label = (parent, unicodedata.normalize('NFKC',name).casefold())
        check(label!=('', '未分类'), '“未分类”已用于显示没有目录的档案。')
        check(label not in labels, '同一位置已有这个名称，请换一个。')
        labels.add(label)
        tree[fid] = node
    # Each parent chain is visited only once. Iteration also covers deep directories.
    seen = {''}
    for start in tree:
        path = set()
        cursor = start
        while cursor not in seen:
            check(cursor in tree, '目标目录不存在，请刷新后再试。')
            check(cursor not in path, '不能把目录移到自身或自己的子目录中。')
            path.add(cursor)
            cursor=tree[cursor]['parent']
        seen.update(path)
    check(all(_valid_id(rid) and _valid_id(fid) and fid in tree for rid,fid in links.items()))
    return tree


def descendants(tree, fid):
    """Include the selected folder itself; a missing ID must never broaden a search."""
    children = defaultdict(list)
    for node in tree['nodes']:
        children[node['parent']].append(node['id'])
    result=set()
    pending=[fid]
    check(isinstance(fid,str) and any(x['id']==fid for x in tree['nodes']),
          '目录不可用，请重新选择。')
    while pending:
        current = pending.pop()
        if current not in result:
            result.add(current)
            pending.extend(children[current])
    return result


def _get(vault):
    rev,data=vault.meta_read('folders')
    if rev=='' and not data:
        data=EMPTY
    check(type(data) is dict)
    # Never edit the vault's cached response in place, including failed operations.
    data=deepcopy(data)
    return rev,data,_validate(data)


def _view(ar, rev, data):
    links = data['links']
    if links and 'memory' not in ar.features:
        # Keep dormant assignments in storage, but do not expose their IDs
        # through an Archive-only folder listing or a mutation receipt.
        ar._load()
        links = {rid: folder for rid, folder in links.items()
                 if rid in ar.current and ar.visible_kind(ar.current[rid]['kind'])}
    return dict(revision=rev,nodes=data['nodes'],links=links)


def snapshot(ar):
    # meta_read validates the active grant, checks the storage stamp and binds
    # the payload to this module and member. Do not perform extra network reads
    # while the caller is collecting a single search result.
    with ar.v.lock:
        rev,data,_=_get(ar.v)
        return _view(ar,rev,data)


def dispatch(ar, req):
    check(type(req) is dict and type(req.get('op')) is str)
    op=req['op']
    if op=='folder_list':
        check(set(req)=={'op'})
        return snapshot(ar)
    check(op in FIELDS and set(req)-{'key'}=={'op','revision'}|FIELDS[op], '请核对目录操作参数。')
    key=req.get('key','')
    check('key' not in req or _valid_id(key))
    digest=hashlib.sha256(n.blob(req)).hexdigest() if key else ''
    with ar.v.lock:
        scope,_=ar.v.scope(True)
        rev,data,tree=_get(ar.v)
        previous=data.get('last',{})
        if key and key==previous.get('key'):
            if digest!=previous.get('digest'):
                raise Changed('这个操作号已用于其他目录操作。')
            return dict(_view(ar,rev,data),id=previous['id'],duplicate=True)
        if req['revision']!=rev:
            raise Changed('其他窗口已更新目录。请刷新，再核对目标。')
        fid=req.get('id','')
        if 'id' in req:
            check(_valid_id(fid) and fid in tree, '目录不存在，请刷新后再试。')
        if 'parent' in req:
            parent=req['parent']
            check(parent=='' or _valid_id(parent) and parent in tree, '上级目录不可用。')
        if op=='folder_create':
            fid=n.code()
            data['nodes'].append(dict(id=fid,parent=parent,name=_name(req['name'])))
        elif op=='folder_rename':
            tree[fid]['name']=_name(req['name'])
        elif op=='folder_move':
            tree[fid]['parent']=parent
        elif op=='folder_delete':
            removed=descendants(data,fid)
            if 'memory' not in ar.features:
                ar._load(True)
                check(ar.scope == scope and all(ar.visible_kind(ar.current[r]['kind'])
                      for r,k in data['links'].items() if k in removed and r in ar.current),
                      '请先启用记忆库。')
            data['nodes']=[row for row in data['nodes'] if row['id'] not in removed]
            data['links']={r:k for r,k in data['links'].items() if k not in removed}
        elif op=='folder_assign':
            dest=req['folder']
            check(dest=='' or _valid_id(dest) and dest in tree,'目标目录不可用。')
            ids=req['ids']
            check(type(ids) is list and ids and all(_valid_id(r) for r in ids) and
                  len(ids)==len(set(ids)), '请选择需要整理的档案。')
            ar._load(True)
            check(ar.scope == scope and all(r in ar.current and ar.visible_kind(ar.current[r]['kind'])
                  for r in ids),'所选档案中有不可用的条目，请刷新后重新选择。')
            for rid in ids:
                if dest:
                    data['links'][rid]=dest
                else:
                    data['links'].pop(rid,None)
        _validate(data)
        if key:data['last']=dict(key=key,digest=digest,id=fid)
        else:data.pop('last',None)
        if ar.v.scope(True)[0]!=scope:
            raise Unavailable('访问权限已变化，请重新打开。')
        revision=ar.v.meta_write('folders',data,rev)
        return dict(_view(ar,revision,data),id=fid)
