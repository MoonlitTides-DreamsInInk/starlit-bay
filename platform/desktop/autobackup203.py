"""Opt-in, local cold backups. The preferences and history grant no restore rights."""
import os
from pathlib import Path
import time

from . import identity13 as ids, recovery13 as media
from .foundation import core, n


_FILE = 'autobackup203.wrapped'
_LIMIT = 16
_OFF = '未开启自动备份。'
_LOG_ERROR = '自动备份记录无法核验。请保留原库，手动核对最近的独立备份。'
_TARGET_ERROR = '请保留原库，检查备份盘和目录是否仍在原处。更换目录后需要重新选择。'
_FAILED = '自动备份未通过核验。请保留原库，检查可用空间和目录权限，停服后手动备份。'
_PENDING = '上次自动备份未确认完成。请保留原库，先核验备份。'


def _event(result, message, path='', *, manual=False):
    return dict(result=result, at=int(time.time()), path=str(path), message=message, manual=manual)


def _default():
    return dict(folder='', identity=[], points=[], stops=[], last=dict(_event('off', _OFF), at=0))


def _report(config, event=None):
    return dict(enabled=bool(config['folder']), folder=config['folder'], **(event or config['last']))


def _configured_file(home):
    home = Path(home)
    n.require(home == ids.HOME or (media.ROOT/'checks' in home.parents and '..' not in home.parts),
              '仅支持本版单机库。')
    return os.path.lexists(home/'主库'/'core-data152'/_FILE)


def _load(p):
    path = p.data/_FILE
    if not os.path.lexists(path):
        return _default()
    try:
        data = media._deploy._unseal(p, _FILE, path)
        n.require(set(data) == {'folder', 'identity', 'points', 'stops', 'last'}, _LOG_ERROR)
        return data
    except Exception:
        raise n.Problem(_LOG_ERROR) from None


def _save(p, config):
    # Kept apart from the media stamps, committed module files and media itself.
    path = p.data/_FILE
    raw = media._deploy._seal(p, _FILE, config)
    if os.path.lexists(path):
        n.put(path, raw, replace=True)
    else:
        media._first(path, raw)
    n.require(_load(p) == config, _LOG_ERROR)


def status(home):
    """Last recorded attempt, not a live availability or recovery check."""
    try:
        if not _configured_file(home):
            return _report(_default())
        return _report(_load(media._deploy._load(ids._location(home)/'主库')))
    except Exception:
        return _report(_default(), _event('failed', _LOG_ERROR))


def _parent(p, folder):
    try:
        path = media._directory(p, folder, create=True)
        return path, list(n.node(path, True))
    except Exception:
        raise n.Problem('请选择已存在、可写的本机独立目录，避开 S 盘、程序目录、已有备份和链接。') from None


@media._public
def configure(home, folder):
    """Opt in only while offline. Never create a missing destination or trust a replacement."""
    with media._lock(home) as p:
        dest, identity = _parent(p, folder)
        config = _load(p)
        config.update(folder=str(dest), identity=identity,
                      last=_event('configured', '已启用自动备份。正常停服时会核验备份，有变化再新建。'))
        _save(p, config)
        return _report(config)


@media._public
def disable(home):
    with media._lock(home) as p:
        config = _load(p)
        config.update(folder='', identity=[], last=_event('off', '已关闭自动备份，保留原有备份和记录。'))
        _save(p, config)
        return _report(config)


def _remember(config, event):
    # Rechecking an unchanged point must not push distinct copies out of history.
    path = event['path']
    old = config['points']
    config['points'] = [event, *[x for x in old if x['path'] != path][:_LIMIT-1]]


def note_manual(home, path):
    """Called immediately after a successful manual backup. A log error cannot revoke it."""
    config = _default()
    try:
        with media._lock(home) as p:
            config = _load(p)
            point = media._directory(p, path)
            stamp = media._stamp(p)
            n.require(stamp.get('state') == 'ready' and point.name == 'HXW-20-' + stamp['id'], _LOG_ERROR)
            doc = media._deploy._unseal(p, 'desktop20-' + stamp['id'], point/'seal')
            n.require(doc['id'] == stamp['id'], _LOG_ERROR)
            row = _event('saved', '手动备份已生成并核验。', point, manual=True)
            from . import portable101
            row = portable101.publish(p, row, None)
            _remember(config, row)
            _save(p, config)
            return _report(config, row)
    except Exception:
        return _report(config, _event('failed', '手动备份已完成，历史记录未更新。请保留本次备份位置。', manual=True))


def _verify_locked(p, path):
    doc, inner, _ = media._read(p, path)
    return media._status(p, doc, inner)


def _run(p, config):
    try:
        parent, identity = _parent(p, config['folder'])
        n.require(identity == config['identity'], _TARGET_ERROR)
    except n.Problem:
        return _event('failed', _TARGET_ERROR)
    home = p.root.parent
    ids.check_stopped(home)  # Never let an automatic run repair an unclean shutdown.
    stamp = media._stamp(p)
    replaced = False
    if stamp.get('state') == 'ready':
        if media._snapshot(home) != stamp['tree']:
            return _event('failed', '本机资料缺失或有变化，自动备份已暂停。请保留原库，先核验最近的备份。')
        point = parent/('HXW-20-' + stamp['id'])
        try:
            checked = _verify_locked(p, point)
        except (n.Problem, n.Locked, ValueError, OSError, KeyError, TypeError):
            # Never repair or overwrite an unreadable copy. A fresh point can
            # only be published by the regular complete offline checks below.
            replaced = os.path.lexists(point) or any(r['path'] == str(point) for r in config['points'])
        else:
            if checked['current']:
                n.require(checked['mode'] == 'present', _FAILED)
                return _event('unchanged', '上次停服已核验，资料没有变化，沿用原备份。', point)
    elif stamp.get('state') == 'restoring':
        return _event('failed', '恢复尚未完成。请保留原库，先用原备份继续恢复。')
    config['last'] = _event('failed', _PENDING)
    _save(p, config)
    folder = media._backup_locked(p, parent)
    checked = _verify_locked(p, folder)
    n.require(checked['current'] and checked['mode'] == 'present', _FAILED)
    return _event('saved', '原备份未能读回，已另建并核验新备份，原目录保留。' if replaced else
                  '上次停服已新建并核验独立备份。', folder)


def on_stop(home):
    """Best effort after all host locks are released. Never fail the desktop shutdown."""
    config = _default()
    try:
        if not _configured_file(home):
            return _report(config)
        with media._lock(home) as p:
            config = _load(p)
            if not config['folder']:
                return _report(config)
            try:
                event = _run(p, config)
                if event['result'] in ('saved', 'unchanged'):
                    from . import portable101
                    previous = next((x for x in config['points'] if x['path']==event['path']), None)
                    event = portable101.publish(p, event, previous)
            except Exception:
                event = _event('failed', _FAILED)
            if event['result'] in ('saved', 'unchanged'):
                _remember(config, event)
            config.update(last=event, stops=[event, *config['stops'][:_LIMIT-1]])
            _save(p, config)
            return _report(config)
    except Exception:
        return _report(config, _event('failed', _LOG_ERROR))


def _describe(p, stamp, row):
    """Only one signed point can match. Do not read all historical backup bodies."""
    info = dict(row, current=False, eligible=False)
    point = Path(row['path'])
    try:
        media._directory(p, point.parent, create=True)
        n.node(point, True)
    except Exception:
        return dict(info, mode='unavailable', message='备份目录不可用，请核对原备份盘。')
    if stamp.get('state') not in ('ready', 'restoring') or point.name != 'HXW-20-' + stamp['id']:
        return dict(info, mode='stale', message='历史记录，不可回滚。')
    try:
        checked = _verify_locked(p, point)
    except Exception:
        return dict(info, mode='damaged', message='本次未能核验，请保留原件并手动检查。')
    if checked.get('reason') == 'unconfirmed-registration':
        return dict(info, mode='unconfirmed', message='无法核实上次中断后的登记。请保留原库和全部备份。')
    label = ('匹配本库，可补缺或续办。' if checked['eligible'] else
             '匹配本库，目前无需恢复。' if checked['current'] else '历史记录，不可回滚。')
    return dict(info, current=checked['current'], eligible=checked['eligible'], mode=checked['mode'], message=label)


@media._public
def history(home):
    """Most recent distinct media known to this version, newest first. Offline only."""
    with media._lock(home) as p:
        rows = _load(p)['points']
        stamp = media._stamp(p)
        return [_describe(p, stamp, row) for row in rows]
