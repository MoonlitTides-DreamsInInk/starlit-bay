"""One catalog shared by the desktop, authenticated assistants and offline recovery."""
import base64
import hashlib
import re
from pathlib import Path
from threading import RLock

from . import locales130, hxwmod104, business110, installed110
from .errors import require, DeliveryError
from .catalog import ROOM
from .series122 import module_order, split_module

LIMIT = 64
HISTORY = 32
STATES = ('enabled', 'disabled', 'uninstalled')
# 'memory' was a legal ID for declarative utilities before 1.4. The dot in
# this internal alias is not legal in incoming packages. Never rename a signed
# record, assign business privileges or rewrite a library merely by reading it.
_OLD_TOOL = 'v1.memory'
# Durable store markers. 1.4.0 means the first split Memory format.
_FLOORS = {ROOM: '1.2.0', 'memory': '1.4.0'}


def _utility(entry):
    return all(type(r) is dict and type(r.get('tool')) is dict
               and r['tool'].get('kind') in ('sum-lines', 'count-stats')
               for r in entry['versions'].values())


def _runtime_catalog(data):
    modules = data['modules']
    if 'memory' in modules and _utility(modules['memory']):
        modules[_OLD_TOOL] = modules.pop('memory')
        for readings in data['seen'].values():
            if 'mod-memory' in readings:
                readings['mod-' + _OLD_TOOL] = readings.pop('mod-memory')
    return data


def supports_timed(modules):
    """Call only after validating the complete catalog, including historical packages."""
    return any(modules.get(key, {}).get('minimum') == version for key, version in _FLOORS.items())


def validate(data, aliases=None):
    """Reject the entire record if even one archived revision cannot be trusted."""
    def ok(condition):
        if not condition:
            raise ValueError('模块或手册状态不完整，请保留原件并核对备份。')
    ok(type(data) is dict and set(data) == {'schema', 'modules', 'seen'})
    ok(type(data['schema']) is int and data['schema'] == 1)
    modules, seen = data['modules'], data['seen']
    ok(type(modules) is dict and len(modules) <= LIMIT and type(seen) is dict)
    allowed = {}
    for key, entry in modules.items():
        ok(type(key) is str and type(entry) is dict and
           {'current', 'status', 'versions'} <= entry.keys() <= {'current', 'status', 'versions', 'minimum'})
        versions = entry['versions']
        ok(type(versions) is dict and 1 <= len(versions) <= HISTORY)
        ok(type(entry['current']) is str and entry['current'] in versions and entry['status'] in STATES)
        legacy = key in ('memory', _OLD_TOOL) and _utility(entry)
        ok(key != _OLD_TOOL or legacy)
        ok(not (legacy and key == 'memory' and _OLD_TOOL in modules))
        if 'minimum' in entry:
            ok(not legacy and key in _FLOORS and entry['minimum'] == _FLOORS[key]
               and _compatible(entry, entry['current']))
        for version, record in versions.items():
            if key in business110.IDS and not legacy:
                business110.validate(record)
                if entry['status']=='uninstalled':
                    ok('blob' not in record)
                elif version==entry['current']:
                    ok('blob' in record)
            else:
                hxwmod104.validate(record, retained=legacy)
            ok(record['id'] == ('memory' if legacy else key) and record['version'] == version)
        ok(len({r['scope'] for r in versions.values()}) == 1)
        allowed['mod-' + key] = versions
    for alias, readings in seen.items():
        ok(type(alias) is str and re.fullmatch(r'(?:star|ink|xi|yue|hx[0-9]{6})', alias))
        ok(aliases is None or alias in aliases)
        ok(type(readings) is dict and 0 < len(readings) <= LIMIT)
        for section, versions in readings.items():
            ok(section in allowed and type(versions) is list and 0 < len(versions) <= HISTORY)
            ok(all(type(v) is str and v in allowed[section] for v in versions))
            ok(len(set(versions)) == len(versions))


def _number(version):
    return tuple(map(int, version.split('.')))


def _stamp(entry, candidate=''):
    # Bind confirmations to both the preview and the entire version list.
    parts = [candidate]
    if entry:
        parts.extend([entry['current'], entry['status']])
        if 'minimum' in entry:
            parts.append(entry['minimum'])
        parts.extend(sorted(v['digest'] for v in entry['versions'].values()))
    return hashlib.sha256('|'.join(parts).encode()).hexdigest()


def _visible(record, tools, admin):
    if admin:
        return True
    names = {'memory': ('archive_current','memory_resume'), 'archive': ('archive_context','archive_read','archive_current','memory_resume'), 'talk': ('talk_list',), 'work': ('work_board',)}
    return any(k in tools for k in names[record['scope']])


_EXPIRY_WARNING = '本库已启用记忆时效。旧版会误用到期内容，请选用 1.2.0 或更高版本的档案室。'


def _compatible(entry, version):
    return 'minimum' not in entry or module_order(version) >= module_order(entry['minimum'])


def _history(entry):
    result = []
    order = module_order if entry['versions'][entry['current']]['tool']['kind'] == 'business' else _number
    for version in sorted(entry['versions'], key=order, reverse=True):
        row = entry['versions'][version]
        compatible = _compatible(entry, version)
        result.append(dict(version=version, changes=row['changes'] if compatible else row['changes'] + ' ' + _EXPIRY_WARNING,
                           canRollback=compatible and ('blob' in row or row['tool']['kind'] != 'business')))
    return result


def _decode(value):
    require(type(value) is str and len(value) <= (business110.MAX_BYTES + 2)//3 * 4)
    try:
        raw=base64.b64decode(value, validate=True)
        if business110.is_business(raw):
            return business110.parse(raw)
        if len(raw)>hxwmod104.MAX_BYTES:
            raise ValueError('没有匹配的受信业务包。轻量工具最多 256 KiB。')
        return hxwmod104.parse(raw)
    except ValueError as error:
        raise DeliveryError(400, str(error)) from None


def _public(record,exclude=()):
    result={k:v for k,v in record.items() if k not in ('blob','proof','en',*exclude)}
    if 'proof' in record:
        if 'blob' in record:
            result['digest']=hashlib.sha256(base64.b64decode(record['blob'],validate=True)).hexdigest()
        else:
            result['payloadOnly']=True
    return result


def _inspect(entry, record):
    method, previous = 'install', ''
    if entry:
        previous = entry['current']
        require(_compatible(entry, record['version']), 409, _EXPIRY_WARNING)
        versions = entry['versions']
        require(record['scope'] == versions[previous]['scope'], 409, '模块的使用范围发生变化，请使用新标识。')
        before = versions.get(record['version'])
        require(not before or before['digest'] == record['digest'], 409, '同一版本的内容不同，请核对来源并提升版本号。')
        if entry['status'] == 'uninstalled':
            method = 'reinstall'
        elif before and before['id'] in business110.IDS and 'blob' not in before:
            method='restore'
        elif before:
            require(record['version'] == previous, 409, '已保存这个版本，请在版本记录里切换。')
            method = 'same'
        else:
            method = 'update'
        if not before:
            order = module_order if record['tool']['kind'] == 'business' else _number
            require(order(record['version']) > max(map(order, versions)), 409, '安装包版本低于已收录的版本。')
            require(len(versions) < HISTORY, 409, '这个模块已收录 32 版，请保留历史并联系管理员。')
    public = _public(record)
    return dict(item=dict(public, status='enabled' if method in ('install','reinstall') else entry['status']),
                operation=method, previous=previous, stamp=_stamp(entry, record['digest']))


class Manuals:
    def __init__(self, bus, home):
        self.bus, self.home = bus, Path(home)
        self.site = bus.base.members['star'].site
        self.lock = RLock()

    def _read(self):
        from . import manualmedia104
        try:
            data = manualmedia104.read(self.home, self.site, self.bus.base.labels)
            return _runtime_catalog(data) if data is not None else dict(schema=1, modules={}, seen={})
        except Exception:
            raise DeliveryError(409, '手册记录无法核验。请先保留原件，核对备份。') from None

    def _save(self, data):
        from . import manualmedia104
        try:
            manualmedia104.write(self.home, self.site, data, self.bus.base.labels)
        except Exception:
            raise DeliveryError(409, '未确认保存。请刷新后核对容量、权限和当前版本，勿重复提交。') from None

    def require_expiry(self, preflight):
        # Under the catalog switch lock, reserve compatibility before allowing the
        # first timed write. An interrupted operation can leave this conservative
        # floor in place, but can never leave a timed record without one.
        with self.lock:
            data = self._read()
            # When Memory has ever been installed, a disabled or removed copy
            # cannot fall back to a legacy combined worker. Keep its floor even
            # after uninstall so expiry-aware backups remain portable.
            key = 'memory' if 'memory' in data['modules'] else ROOM
            entry = data['modules'].get(key)
            require(entry and entry['status'] == 'enabled'
                    and module_order(entry['current']) >= module_order(_FLOORS[key])
                    and (key != ROOM or not split_module(entry['current'])),
                    409, _EXPIRY_WARNING)
            if not entry.get('minimum'):
                require(preflight(), 409, '未确认本次时效操作，请按原号核对。')
                entry['minimum'] = _FLOORS[key]
                self._save(data)

    def catalog(self, alias, tools, admin=False, version='', section='', *, short=False):
        """One snapshot for a whole response. Never expose owner text in a filtered preview."""
        with self.lock:
            data = self._read()
        seen = data['seen'].get(alias, {})
        rows, updates, articles = [], [], {}
        for key, entry in sorted(data['modules'].items()):
            current, status = entry['current'], entry['status']
            active = entry['versions'][current]
            if not _visible(active, tools, admin):
                continue
            sid = 'mod-' + key
            if status == 'enabled' and current not in seen.get(sid, ()):
                update = dict(section=sid, title=active['name'], version=current)
                if not short:
                    update['changes'] = active['changes']
                update.update(locales130.tool_entries(active, active['name'], update.get('changes', '')))
                updates.append(update)
            if short:
                continue
            row = dict(id=sid, title=active['name'], summary=active['summary'], tools=[], version=current,
                       status=status, versions=_history(entry), changes=active['changes'])
            if status == 'enabled':
                row.update(locales130.tool_entries(active, active['name'], active['summary'], active['changes']))
            rows.append(row)
            selected = version if version and sid == section else current
            require(selected in entry['versions'], 409, '未收录这个版本，请重新查看目录。')
            record = entry['versions'][selected]
            book = record['admin' if admin else 'assistant']
            articles[sid] = dict(row, **book, version=selected, changes=record['changes'],
                                 summary=record['summary'], historical=selected != current, current=current)
            articles[sid].pop('en', None)
            if status == 'enabled' and selected == current:
                articles[sid].update(locales130.tool_entries(record, record['summary'], record['changes'],
                                                            book['title'], *book['steps'], *book['notes']))
        return rows, updates, articles

    def seen(self, alias, tools, args, admin=False):
        require(set(args) == {'section','version'} and all(type(x) is str and len(x)<=64 for x in args.values()))
        sid, version = args['section'], args['version']
        require(sid.startswith('mod-'), 409, '请从有更新的章节确认。')
        with self.lock:
            data = self._read()
            entry = data['modules'].get(sid[4:])
            require(entry and entry['status'] == 'enabled' and entry['current'] == version and
                    _visible(entry['versions'][version], tools, admin), 409, '请先刷新手册，核对可见范围及版本。')
            versions = data['seen'].setdefault(alias, {}).setdefault(sid, [])
            if version not in versions:
                versions.append(version)
                self._save(data)
            return dict(ok=True)

    @staticmethod
    def _list(modules):
        items = []
        for key, entry in sorted(modules.items()):
            record = entry['versions'][entry['current']]
            item = _public(record,('admin','assistant'))
            if entry['status'] == 'enabled' and 'en' in record:
                tool = record['tool']
                item.update(locales130.tool_entries(record, record['name'], record['summary'], record['changes'],
                                                   tool['label'], tool['hint'], tool['button']))
            items.append(dict(item, id=key, status=entry['status'], versions=_history(entry), stamp=_stamp(entry)))
        return dict(admin=True, items=items)

    def page(self, alias, body, tools=()):
        args = {k:v for k,v in body.items() if k != 'op'}
        action = args.pop('action', None)
        require(type(action) is str)
        if action == 'list' and alias != 'star':
            require(not args)
            return dict(admin=False, items=[])
        if action != 'seen':
            require(alias == 'star', 403, '只有所有者可以管理本地工具。')
        self.bus.transit._access(alias, write=action not in ('inspect', 'list', 'run'))
        if action == 'seen':
            return self.seen(alias, tools, args, admin=alias=='star')
        with self.lock:
            data = self._read()
            modules = data['modules']
            if action == 'list':
                require(not args)
                return self._list(modules)
            if action in ('inspect','install'):
                require(set(args) == ({'data'} if action == 'inspect' else {'data','stamp'}))
                record = _decode(args['data'])
                key = record['id']
                entry = modules.get(key)
                require(entry or len(modules) < LIMIT, 409, '手册最多收录 64 个模块。')
                preview = _inspect(entry, record)
                if action == 'inspect':
                    return preview
                require(args['stamp'] == preview['stamp'], 409, '预览已失效，请重新选择模块包。')
                if preview['operation'] == 'same':
                    return self._list(modules)
                entry = modules.setdefault(key, dict(status='enabled', versions={}))
                if entry['status'] == 'uninstalled':
                    entry['status'] = 'enabled'
                entry['current'] = record['version']
                entry['versions'][record['version']] = record
            else:
                require(action in ('enable','disable','uninstall','rollback','run'))
                extra = {'rollback':{'version'}, 'run':{'text'}}.get(action, set())
                require(set(args) == {'id','stamp'} | extra and type(args['id']) is str)
                key = args['id']
                entry = modules.get(key)
                require(entry and entry['status'] != 'uninstalled' and _stamp(entry) == args['stamp'],
                        409, '模块状态已改变，请刷新后重试。')
                if action == 'run':
                    require(key not in business110.IDS,409,'业务模块请从工作台打开。')
                    require(entry['status'] == 'enabled', 409, '模块已停用。')
                    try:
                        return dict(result=hxwmod104.run(entry['versions'][entry['current']], args['text']))
                    except ValueError as error:
                        raise DeliveryError(400, str(error)) from None
                if action == 'rollback':
                    version = args['version']
                    require(type(version) is str and version in entry['versions'], 409, '没有这个版本。')
                    require(key not in business110.IDS or 'blob' in entry['versions'][version],409,'这个版本仅留有说明，请重新选择原模块包。')
                    require(_compatible(entry, version), 409, _EXPIRY_WARNING)
                    entry['current'] = version
                else:
                    entry['status'] = dict(enable='enabled', disable='disabled', uninstall='uninstalled')[action]
            if key in business110.IDS:
                installed110.apply(self.bus,data,key,self._save)
            else:
                self._save(data)
            return self._list(modules)
