"""Local desktop onboarding. Bundled modules use the normal package API."""
# SPDX-License-Identifier: MPL-2.0
from base64 import b64encode
from hashlib import sha256
import json
import os

from . import business110 as biz, locales130
from .catalog import ROOT
from .series122 import module_order
from .errors import DeliveryError, require
from .foundation import n

VERSION = '1.2.5'
BUNDLE_VERSIONS = {'archive-room':'1.2.2','memory':'1.2.4','exchange':'1.2.2','collaboration':'1.2.2'}
INJECT = (b'<link rel="stylesheet" href="/base/welcome130.css">'
          b'<script defer src="/base/lang130.js"></script>'
          b'<script defer src="/base/welcome130.js"></script>')
FILES = {'base':'base/base.en.json', 'quick':'base/quick.en.json',
         'shell':'desktop/shell.en.json', 'aux':'desktop/panels.en.json',
         'desk':'desk.en.json'}


def _cache(server, *, create=False):
    # Match the native browser profile. No library, user profile or registry writes.
    root = ROOT if server.formal else server.bus.base._folder
    n.node(root, True)
    path = root/'桌面缓存'
    if create:
        path.mkdir(exist_ok=True)
    n.node(path, True)
    return path


def _preference(server, key):
    try:
        path = _cache(server)/key
        n.node(path)
        if path.stat().st_size <= 8:
            return n.read(path)
    except (OSError, ValueError, n.Refusal):
        pass
    return b''


def _remember(server, key, value):
    try:
        path = _cache(server, create=True)/key
        n.put(path, value, replace=os.path.lexists(path))
    except (OSError, ValueError, n.Refusal):
        raise DeliveryError(409, '无法保存本机偏好。') from None


def shell(server, raw):
    lang = b'en' if _preference(server,'ui-language.txt') == b'en' else b'zh-CN'
    if getattr(server.bus,'initial121',False) and not server.formal and _preference(server,'started-130.txt')!=b'done':
        raw = raw.replace(b'<html ', b'<html data-begin-demo="1" ', 1)
    raw = raw.replace(b'<html ', b'<html data-ui-lang="' + lang + b'" ', 1)
    return raw.replace(b'<head>', b'<head>' + INJECT, 1)


def bootstrap(server, script):
    # Only static reviewed UI comes through this route. No tool names, user-defined
    # catalogs, messages or private memory. JSON.parse avoids object literal keys.
    tables = {}
    for scope, relative in FILES.items():
        path = ROOT/'web'/relative
        try:
            if path.resolve(strict=True) != path:
                continue
            table = json.loads(n.read(path).decode('utf-8'))
            if isinstance(table, dict) and all(type(v) is str for v in table.values()):
                tables[scope] = table
        except (OSError, ValueError, n.Refusal):
            continue
    tables.update(locales130.active(server.bus))
    encoded = json.dumps(json.dumps(tables, ensure_ascii=False, separators=(',',':')))
    return script.replace(b'/*TABLES*/"{}"', encoded.replace('<',r'\u003c').encode('ascii'), 1)


def _absent(manuals):
    catalog = manuals.page('star', {'action':'list'})['items']
    entries = {row['id']:row['status'] for row in catalog if row['id'] in biz.IDS}
    return entries, [mid for mid in biz.IDS if entries.get(mid,'uninstalled')=='uninstalled']


def _bundle(mid):
    base = ROOT/'packages'
    path = base/(biz.NAMES[mid]+'.hxwmod')
    try:
        n.node(base, True)
        n.node(path)
        require(path.stat().st_size <= biz.MAX_BYTES,409,'模块包超出限制。')
        raw = n.read(path)
    except (OSError, ValueError, n.Refusal):
        raise DeliveryError(409,'请核对解压目录中的四个原始模块包。') from None
    require(biz.RELEASES.get((mid,BUNDLE_VERSIONS[mid])) == sha256(raw).hexdigest(),409,'模块包未通过原版核验。')
    return b64encode(raw).decode('ascii')


def defaults(bus):
    """Validate the complete starter set before publishing a single catalog, ahead of boot."""
    from .manual104 import _decode, _inspect, LIMIT
    with bus.manuals.lock:
        data = bus.manuals._read()
        modules = data['modules']
        archive = modules.get('archive-room')
        fresh = not any(mid in modules for mid in biz.IDS)
        changed = False
        for mid in biz.IDS:
            entry = modules.get(mid)
            if entry:
                # Keep intentional uninstalls, disabled slots, new versions and rollbacks.
                if (entry['status'] != 'enabled' or entry['current'] not in ('1.2.0','1.4.0') or
                        (mid,entry['current']) not in biz.RELEASES or
                        any(module_order(v) > module_order(entry['current']) for v in entry['versions'])):
                    continue
            elif mid == 'memory' and archive and archive['status'] != 'enabled':
                # The old combined archive supplied memory.
                continue
            record = _decode(_bundle(mid))
            require(record['id'] == mid and record['version'] == BUNDLE_VERSIONS[mid], 409)
            require(_inspect(entry,record)['operation'] == ('update' if entry else 'install'), 409)
            entry = modules.setdefault(mid, dict(status='enabled', versions={}))
            entry['current'] = record['version']
            entry['versions'][record['version']] = record
            changed = True
        if changed:
            bus.transit._access('star', write=True)
            require(len(modules) <= LIMIT, 409, '手册最多收录 64 个模块。')
            bus.manuals._save(data)
        bus.initial121 = fresh


def _install(manuals, requested, *, pristine=False):
    with manuals.lock:
        entries, missing = _absent(manuals)
        # A second window, or a workstation with all four packages removed,
        # must not turn a stale demo button into a reinstall.
        if pristine:
            require(not entries,409,'模块状态已改变，请刷新。')
        require(type(requested) is list and requested==missing,409,'模块状态已改变，请刷新。')
        plans = []
        # Validate all packages before the first change. A previous disabled or
        # already-installed module must never turn into an upgrade or activation.
        for mid in missing:
            data = _bundle(mid)
            preview = manuals.page('star',dict(action='inspect',data=data))
            item = preview['item']
            require(item['id']==mid and item['version']==BUNDLE_VERSIONS[mid] and
                    preview['operation'] in ('install','reinstall'),409,'请在模块管理中逐项核对。')
            plans.append((data,preview['stamp']))
        for data,stamp in plans:
            manuals.page('star',dict(action='install',data=data,stamp=stamp))
        # Activation is independent of catalog commits. Re-read status after a
        # failure before retrying. Never remove a successfully installed module.
        return missing


def page(server, alias, body):
    require(alias=='star' and not server.locked14,403)
    require(body.get('op')=='first130')
    action=body.get('action')
    manuals=server.bus.manuals
    added=[]
    if action=='dismiss':
        require(set(body)=={'op','action'})
        _remember(server,'started-130.txt',b'done')
        return dict(ok=True)
    if action=='language':
        # Used only by the authenticated desktop when no native bridge exists.
        require(set(body)=={'op','action','lang'} and body['lang'] in ('zh-CN','en'))
        _remember(server,'ui-language.txt',body['lang'].encode('ascii'))
        return dict(ok=True)
    if action=='demo_install':
        require(server.formal is False and server.bus.base.formal is False and not server.done.is_set(),403)
        require(set(body)=={'op','action','confirm'} and body['confirm'] is True)
        from .foundation import _demo_location
        _demo_location(server.bus.base._folder)
        added=_install(manuals,list(biz.IDS),pristine=True)
    elif action=='install':
        require(set(body)=={'op','action','confirm','missing'} and body['confirm'] is True)
        added=_install(manuals,body['missing'])
    else:
        require(action=='status' and set(body)=={'op','action'})
    entries,missing=_absent(manuals)
    states={row['id']:row['status'] for row in server.bus.snapshot(alias)['modules']}
    welcome = bool(getattr(server.bus,'initial121',False) and not server.formal and
                   _preference(server,'started-130.txt')!=b'done')
    return dict(version=VERSION,missing=missing,installed=added,states=states,synthetic=not server.formal,
                demoAvailable=welcome and not missing and server.bus.base.formal is False,
                first=welcome and not missing)
