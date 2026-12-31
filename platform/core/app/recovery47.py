"""Authenticated independent media for the original local installation only."""
from pathlib import Path
import os
import re
import sqlite3
import time
from types import SimpleNamespace

import deploy46 as d
import native_core as n
from keyring06 import Ring, Access
from remember import HomeBinding

_BAD = '独立备份未通过校验，或不属于当前 Windows 账户和原安装。'
_STALE = '无法确认这是最后一次正常停服的最新状态。请保留现场，禁止倒退或覆盖。'
_WHERE = '请选择独立的本机目录，请避开安装目录及其父子目录、旧版原目录和链接。'
_MARK = 'external47.latest'
_WITNESS = '.external47.witness'


def _location(p, directory, *, create=False):
    folder = Path(directory)
    n.require(os.name == 'nt' and re.fullmatch(r'[A-Za-z]:\\', folder.anchor)
              and folder != Path(folder.anchor) and all(
                  part not in ('.', '..') and not part.endswith(('.', ' ')) and ':' not in part
                  for part in folder.parts[1:])
              and not folder.is_relative_to(p.root) and not p.root.is_relative_to(folder)
              and not folder.is_relative_to(n.assist.HERE)
              and not folder.is_relative_to(Path(folder.anchor, 'DataCenter')), _WHERE)
    for ancestor in (*reversed(folder.parents), folder):
        n.node(ancestor, True)
        if create or ancestor != folder:
            n.require(not re.fullmatch(r'(LDC-4[678]-|\.writing-)[a-f0-9]{32}', ancestor.name, re.I), _WHERE)
        if p.root.is_relative_to(ancestor):
            continue
        # Never create a backup inside a sibling installation, even if the
        # program or backup directory was renamed by the operator.
        n.require(not any(os.path.lexists(ancestor / x) for x in ('.desktop48.install',d.ORIGIN)), _WHERE)
        app = ancestor / 'app'
        if os.path.lexists(app) and app.is_dir():
            n.node(app, True)
            n.require(not any(os.path.lexists(app / tag) for tag in
                              ('candidate46.txt', 'edition48.txt', 'native_core.py')), _WHERE)
    n.require(folder.resolve(strict=True) == folder, _WHERE)
    n.win07.disk(folder)
    return folder


def _latest(p):
    # Replacing just the personal configuration with an older copy must not
    # reactivate a revoked device. A torn two-file update means no recovery.
    if not all(os.path.lexists(path) for path in (p.profile / _MARK, p.data / _WITNESS)):
        return None
    record = d._unseal(p, 'latest47', p.profile / _MARK)
    if d._unseal(p, 'witness47', p.data / _WITNESS) != n.hashof(record):
        return None
    return record


def _record(p, record):
    for location, kind, value in ((p.profile / _MARK, 'latest47', record),
                                  (p.data / _WITNESS, 'witness47', n.hashof(record))):
        raw = d._seal(p, kind, value)
        if os.path.lexists(location):
            d._check(location)
            n.put(location, raw, replace=True)
        else:
            # A first-time publication must never expose a partial marker.
            temp = location.with_name('.writing-' + n.code())
            n.put(temp, raw)
            temp.rename(location)
    n.require(_latest(p) == record, _STALE)


def _change(point, current):
    """Classify a signed service state. Restrictive changes take precedence."""
    if current.get('site') != point['site']:
        return 'binding'
    if current.get('restrictions', -1) > point['restrictions']:
        return 'permissions'
    if current.get('seq', -1) > point['seq']:
        return 'writes'
    if current.get('seq') != point['seq'] or current.get('restrictions') != point['restrictions']:
        return 'mismatch'
    return ''


def _stale_reason(p, point):
    # The failed audit check is authoritative. Reading the current head here is
    # solely for an explanatory label, never used to permit recovery.
    try:
        instance = d._build(p, d._CURRENT)
        with instance.exclusive(), instance.offline() as store:
            h = store.current()
            if h['phase'] != 'clean' or h['candidate']:
                return 'unclean'
            return _change(point, dict(site=h['site'], seq=h['seq'], restrictions=h['w'])) or 'control'
    except (n.Problem, n.Locked, ValueError, OSError, KeyError):
        return 'unclean'


def status(base, stopped=None):
    """Local maintenance summary. Never scan or remember any media location.

    The GUI supplies its freshly checked service state, avoiding a second full
    file audit on its main thread. Only verify/restore can confirm external media.
    """
    result = dict(state='unconfirmed', reason='mismatch', mode='blocked',
                  media_verified=False, eligible=False)
    try:
        p = d.paths(base)
        if not os.path.lexists(p.instance):
            result['mode'] = 'missing'
        elif not os.path.lexists(p.instance / 'deployment.json') and not os.path.lexists(
                p.instance / 'deployment-1150.json'):
            result['mode'] = 'registration'
        else:
            result['mode'] = 'present'
        if not any(os.path.lexists(path) for path in (p.profile / _MARK, p.data / _WITNESS)):
            return dict(result, state='none', reason='unregistered')
        record = _latest(p)
        if not record:
            return result
        if record['state'] != 'ready':
            reason = record.get('reason', 'unclean')
            expired = record['state'] == 'stale' and reason in ('permissions', 'writes', 'control')
            if 'point' in record:
                report = record['point']['report']
                result.update(id=report['id'], created=report['created'])
            return dict(result, state='expired' if expired else 'unconfirmed', reason=reason)
        point = record['point']['report']
        gen = record['generation']
        if point['version'] != d._CURRENT or gen < point['generation']:
            return result
        result.update(id=point['id'], created=point['created'], seq=point['seq'],
                      restrictions=point['restrictions'], generation=gen,
                      backup_generation=point['generation'])
        if record.get('owner'):
            _binding(p, point['site'], record['owner'])
        if result['mode'] == 'present':
            current = n.inspect(p.instance) if stopped is None else stopped
            if current.get('status') != 'stopped' or current.get('upgrade'):
                return dict(result, reason='unclean', mode='blocked')
            reason = _change(point, current)
            if reason:
                return dict(result, reason=reason,
                            state='expired' if reason in ('permissions', 'writes') else 'unconfirmed')
            if current['generation'] != gen or current.get('owner_proof') != record.get('owner'):
                return result
        if gen > point['generation']:
            if set(record.get('hashes', ())) != set(d._CYCLING):
                return result
            # Presence and private ownership only. verify() also audits bytes.
            tail = d._folder(p.data / 'restart47')
            for name in d._CYCLING:
                path = tail / name
                for part in reversed(path.parents):
                    if part.is_relative_to(tail):
                        d._folder(part)
                d._check(path)
            return dict(result, state='readonly', reason='media')
        return dict(result, state='registered', reason='media')
    except (n.Problem, n.Locked, ValueError, OSError, KeyError, TypeError):
        return result


def before_start(root):
    """Called inside the manager lock. A crash leaves an unresolved run."""
    if not any(os.path.lexists(path) for path in (root.parent / 'profile' / _MARK,
                                                  root.parent / _WITNESS)):
        return None
    with d._exclusive(root.parent.parent) as p:
        n.require(p.instance == root, _BAD)
        record = _latest(p)
        if not record:
            _record(p, dict(state='unconfirmed', reason='mismatch'))
            return None
        if record['state'] != 'ready':
            return None
        ticket = n.code()
        _record(p, dict(record, state='running', ticket=ticket))
        return ticket


def _save_tail(p):
    # Only restart metadata can change under the signed read-only audit check.
    # Keep one bounded copy here so disconnected media is never modified.
    tail = d._folder(p.data / 'restart47', True)
    hashes = {}
    for name in d._CYCLING:
        path = tail / name
        for part in reversed(path.parents):
            if part.is_relative_to(tail):
                d._folder(part, True)
        tmp = path.with_name('.writing-' + n.code())
        hashes[name] = d._transfer(p.instance / name, tmp, None)
        n.require(d._transfer(tmp, None, None) == hashes[name], _STALE)
        if os.path.lexists(path):
            d._check(path)
        os.replace(tmp, path)
    return hashes


def after_stop(root, ticket):
    """The service and writer locks must both have been released successfully."""
    with d._exclusive(root.parent.parent) as p:
        record = _latest(p)
        n.require(p.instance == root and record and record.get('ticket') == ticket
                  and record.get('state') == 'running', _STALE)
        _finish_run(p, record)


def _finish_run(p, record):
    # Exactly the same read-only audit is required after both a normal and a
    # recovered stop. Never infer that a point is current from its files alone.
    try:
        with d._stopped(p, d._CURRENT, reverting=record['point']) as (report, proof):
            hashes = _save_tail(p)
    except n.Problem as exc:
        if str(exc) not in (d._STALE, n.OWNER_HELP):
            raise
        reason = _stale_reason(p, record['point']['report'])
        _record(p, dict(record, state='stale', reason=reason, ticket=None))
        return
    _record(p, dict(record, state='ready', ticket=None, hashes=hashes,
                    generation=report['generation'], proof=proof))


def _complete_commit(store, head, state):
    """Only the signed last patch may be missing between Store.transition and Store.write."""
    n.require(head['seq'] > 1, _STALE)
    with d.db(store.db, readonly=True) as control:
        changes = control.execute('SELECT body FROM changes WHERE seq>=? ORDER BY seq',
                                  (head['seq'] - 1,)).fetchall()
        n.require(len(changes) == 2, _STALE)
        previous, last = [store.unpack('event', row[0]) for row in changes]
    with d.db(store.path(head['active']), readonly=True) as data:
        old = {k: n.decode(store.ring.decrypt('part/' + k, raw))
               for k, raw in data.execute('SELECT name,raw FROM parts')}
    n.require(n.hashof(old) == previous['hash'] and last['prev'] == n.hashof(previous)
              and n.hashof(last) == head['chain'] and last['seq'] == head['seq']
              and set(old) == set(state) and {**old, **last['patch']} == state, _STALE)
    store.confirm_owner(old)
    store.current()
    n.require(store.write(head['active'], last['patch']) == state, _STALE)


def _append_close(store, manager, head):
    """Close this exact generation, retaining its receipts, permissions and active copy."""
    manager.check()
    store.transition(dict(phase='clean'))
    closed = store.current()
    n.require(closed == dict(head, phase='clean', control=head['control'] + 1,
                             last=closed['last'], prior=n.hashof(head)), _STALE)
    store.verify_chain()
    manager.check()


def _close_interrupted(p):
    """Prove latest state under all three locks. Never promote a recovery candidate."""
    instance = d._build(p, d._CURRENT)
    with instance.exclusive() as manager, instance.offline() as store:
        # Registered already checked the instance, deployment, independent
        # witness, key material, entire control history and event chain.
        head = store.current()
        n.require(head['candidate'] is None, _STALE)
        if head['phase'] == 'clean':
            return False
        n.require(head['phase'] == 'open', _STALE)
        n.inventory(instance.program, instance.files)
        n.win07.verify_private(instance.program)
        state = store.rebuild(instance.plan(store))
        owner = n._owner_evidence(store, head, state)
        n.require(owner['status'] == 'stopped' and owner['usage'] == 'local', n.OWNER_HELP)
        _binding(p, head['site'], owner['owner_proof'])
        store.files.audit(state, head['active'])
        manager.check()
        try:
            actual = store.read(head['active'])
        except n.Locked:
            _complete_commit(store, head, state)
            actual = store.read(head['active'])
        n.require(actual == state and n.owner_snapshot(store) == owner, _STALE)
        _append_close(store, manager, head)
        return True


def reconcile_interrupted(base, *, stopped=False):
    """Complete a verified offline run and, independently, its pending media check.

    A caller with a recent stopped inspection may skip redundant work. This
    hint never makes a backup current, or authorizes an instance or a restore.
    """
    with d._exclusive(base) as p:
        # Missing instances/registration need the existing two-share restore.
        if not os.path.lexists(p.instance) or not os.path.lexists(p.instance / 'deployment.json'):
            return False
        record = _latest(p)
        changed = False if stopped else _close_interrupted(p)
        if record and record.get('state') == 'running':
            n.require(record.get('ticket') and _latest(p) == record, _STALE)
            _finish_run(p, record)
            return True
        return changed


def _new_point(doc):
    report, proof = doc['report'], doc['proof']
    return dict(state='ready', ticket=None, generation=report['generation'],
                point=dict(report=report, proof=proof), proof=proof,
                digest=n.hashof(doc), owner=doc['info']['owner'], hashes={})


def create(base, directory, *, prepare_only=False):
    """Publish a new private sibling outside the installation. No profile or codes."""
    info = {}
    with d._exclusive(base) as p:
        parent = _location(p, directory, create=True)
        with d._stopped(p, d._CURRENT, seal_info=info) as (report, proof):
            uid = n.code()
            tmp = parent / ('.writing-' + uid)
            dest = parent / ('LDC-48-' + uid)
            n.win07.private(tmp)
            tree = d._tree(p.instance, tmp / 'instance', locked=True)
            n.require(tree == d._tree(tmp / 'instance') == d._tree(p.instance, locked=True), _BAD)
            report.update(id=uid, created=int(time.time()))
            doc = dict(report=report, proof=proof, tree=tree, info=info)
            n.put(tmp / 'seal', d._seal(p, 'external47-' + uid, doc))
            n.require(d._unseal(p, 'external47-' + uid, tmp / 'seal') == doc, _BAD)
            tmp.rename(dest)
            if prepare_only:
                # The desktop publisher commits the two linked points only
                # after the outer backup and its module files are also durable.
                return dict(report, folder=str(dest))
            _record(p, _new_point(doc))
            return dict(report, folder=str(dest))


def _read(p, folder):
    root = d._folder(_location(p, folder))
    n.require(root.name.startswith('LDC-48-'), _BAD)
    uid = d._id(root.name[7:])
    doc = d._unseal(p, 'external47-' + uid, root / 'seal')
    n.require(doc['report']['id'] == uid and doc['report']['version'] == d._CURRENT
              and {child.name for child in root.iterdir()} == {'seal', 'instance'}
              and d._tree(root / 'instance') == doc['tree'], _BAD)
    n.inventory(root / 'instance' / doc['info']['runtime'], n.FILES)
    return root, doc


def _binding(p, site, owner):
    bound = HomeBinding(p.profile).verify(dict(site=site, owner_proof=owner))
    n.require(bound == dict(site=site, owner=owner, claimed=True), n.OWNER_HELP)


def _tail(p, record):
    if record['hashes']:
        root = d._folder(p.data / 'restart47')
        n.require(set(record['hashes']) == set(d._CYCLING), _STALE)
        for name, digest in record['hashes'].items():
            path = root / name
            for part in reversed(path.parents):
                if part.is_relative_to(root):
                    d._folder(part)
            n.require(d._transfer(path, None, None) == digest, _STALE)
        return root


def _interrupted_registration(p, folder, doc, record, *, finish=False):
    """Audit the live store using only the missing registration from verified media.

    Never install the borrowed file for inspection. Interrupted runs have no
    usable point unless *all* other files and both signed histories still agree.
    The final close is performed only after both recovery shares were accepted.
    """
    info, point = doc['info'], doc['report']
    instance = d._build(p, d._CURRENT)
    n.require(record['state'] == 'running' and record.get('ticket')
              and record['digest'] == n.hashof(doc) and record['owner'] == info['owner']
              and record['point'] == dict(report=point, proof=doc['proof'])
              and record['generation'] >= point['generation']
              and info['config'] == instance.config.name and not os.path.lexists(instance.config), _STALE)
    original = instance.config
    instance.config = folder / 'instance' / info['config']
    # Instance.offline validates the sealed deployment against the LIVE site,
    # storage location, runtime release and configured port, under both locks.
    with instance.exclusive() as manager, instance.offline() as store:
        expected = dict(doc['tree'])
        del expected[info['config']]
        actual = d._tree(p.instance, locked=True)
        n.require(actual.keys() == expected.keys() and set(d._CYCLING) <= actual.keys()
                  and all(k in d._CYCLING or actual[k] == v for k, v in expected.items()), _STALE)
        head = store.current()
        n.require(head['candidate'] is None and head['phase'] in ('open', 'clean')
                  and head['generation'] in (record['generation'], record['generation'] + 1)
                  and head['wrap'] == info['slot'] and store.target == info['target']
                  and store.location == info['location'], _STALE)
        state = store.rebuild(instance.plan(store))
        n.require(state == store.read(head['active']), _STALE)
        store.files.audit(state, head['active'])
        owner = n.owner_snapshot(store)
        n.require(owner['status'] == 'stopped' and owner['usage'] == 'local'
                  and owner['owner_proof'] == info['owner'], n.OWNER_HELP)
        _binding(p, point['site'], info['owner'])
        port = instance.configured(store)
        unfinished = head['phase'] == 'open'
        anchor = dict(report=dict(point, generation=record['generation']), proof=record['proof'])
        # Bind the original cold point as well as the last verified clean stop.
        d._readonly_cycles(store, record['point'], owner, port, unfinished=unfinished)
        d._readonly_cycles(store, anchor, owner, port, unfinished=unfinished)
        manager.check()
        n.require(_latest(p) == record and not os.path.lexists(original), _STALE)
        if finish:
            if unfinished:
                _append_close(store, manager, head)
                owner = n.owner_snapshot(store)
            d._readonly_cycles(store, record['point'], owner, port)
            proof = n.hashof([owner, head['site'], port, head['hash']])
            hashes = _save_tail(p)
            manager.check()
            store.current()
            n.require(_latest(p) == record and d._tree(p.instance, locked=True) == {**expected, **hashes}, _STALE)
            _record(p, dict(record, state='ready', ticket=None, hashes=hashes,
                            generation=head['generation'], proof=proof))
        return head['generation']


def _status(p, directory):
    folder, doc = _read(p, directory)
    report, info = doc['report'], doc['info']
    result = dict(report, folder=str(folder), current=False, mode='stale',
                  media_verified=True, eligible=False, backup_generation=report['generation'])
    record = _latest(p)
    if not record or record.get('digest') != n.hashof(doc):
        return result, doc, None
    if record['state'] == 'running' and os.path.lexists(p.instance) and not os.path.lexists(
            p.instance / info['config']):
        try:
            generation = _interrupted_registration(p, folder, doc, record)
        except (n.Problem, n.Locked, OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            return dict(result, reason='unconfirmed-registration'), doc, None
        return dict(result, current=True, mode='registration', generation=generation, eligible=True), doc, record
    if record['state'] != 'ready':
        return result, doc, None
    _binding(p, report['site'], info['owner'])
    _tail(p, record)
    if not os.path.lexists(p.instance):
        mode = 'missing'
    elif not os.path.lexists(p.instance / info['config']):
        # Only a missing deployment file qualifies. Refuse a changed live tree,
        # auxiliary writes, missing encrypted objects and running service locks.
        expected = {**doc['tree'], **record['hashes']}
        del expected[info['config']]
        n.require(d._tree(p.instance) == expected, _STALE)
        mode = 'registration'
    else:
        with d._stopped(p, d._CURRENT) as (_, proof):
            if proof != record['proof']:
                return result, doc, None
        mode = 'present'
    result.update(current=True, mode=mode, generation=record['generation'],
                  eligible=mode in ('registration', 'missing'))
    return result, doc, record


def verify(base, folder):
    """Distinguish verified bytes from eligibility for the current installation."""
    with d._exclusive(base) as p:
        return _status(p, folder)[0]


def _authorize(root, info, pair):
    # Ask the native recovery-key reader for the specific active slot. Both the
    # user's Windows account and the offline pair must open the same root.
    key = root / 'instance' / '.vault.ldc06-control' / 'operator' / 'root.wrapped'
    source = SimpleNamespace(keyfile=key, target=info['target'], location=info['location'])
    message = '两份原恢复材料核验失败，未恢复。请按 A 码、B 码顺序核对。'
    try:
        n.require(type(pair) in (list, tuple) and len(pair) == 2
                  and all(type(item) is str for item in pair), message)
        user = Ring(source, Access(), False)
        offline = Ring(source, Access(rescue=True, recovery=pair), False)
        for reader in (user, offline):
            reader.select(info['slot'])
        n.require(offline.root == user.root, message)
    except (ValueError, TypeError, n.Locked) as exc:
        raise n.Problem(message) from exc


def restore(base, folder, pair):
    """Restore an absent instance or missing deployment record to an empty target."""
    with d._exclusive(base) as p:
        result, doc, latest = _status(p, folder)
        n.require(latest and result['mode'] in ('missing', 'registration'), _STALE)
        source = Path(result['folder'])
        _authorize(source, doc['info'], pair)
        if latest['state'] == 'running':
            _interrupted_registration(p, source, doc, latest, finish=True)
            # Admit only a regular, fully stopped restore. Keep the original
            # installation and its final audit tail through the usual journal.
            result, doc, latest = _status(p, folder)
            n.require(latest and latest['state'] == 'ready' and result['mode'] == 'registration', _STALE)
        uid = n.code()
        branch = d._folder(p.data / 'frozen', True) / uid
        n.win07.private(branch)
        stage = branch / 'replacement'
        target = d._tree(source / 'instance', stage)
        n.require(target == doc['tree'], _BAD)
        if latest['hashes']:
            d._overlay(stage, _tail(p, latest), target, latest['hashes'])
        n.require(d._tree(stage) == target and latest == _latest(p), _STALE)
        original = None
        if result['mode'] == 'registration':
            original = d._check(p.instance, True, True)
        # Durably authorize the already verified local stage. A disconnected
        # external drive is no longer needed to resume this particular switch.
        record = dict(kind='external47', frozen=uid, report=result, owner=doc['info']['owner'],
                      config=doc['info']['config'], proof=latest['proof'], witness=n.hashof(latest),
                      origin=original, replacement=d._check(stage, True, True), target=target)
        n.put(branch / 'ready', d._seal(p, 'switch', record))
        n.require(d._unseal(p, 'switch', branch / 'ready') == record, _BAD)
        (branch / 'ready').rename(p.data / '.restoring')
        return resume_switch(p, record)


def resume_switch(p, record):
    """Called under the same installation lock by restore or deploy46.resume."""
    journal = p.data / '.restoring'
    n.require(record['witness'] == n.hashof(_latest(p)), _STALE)
    result = record['report']
    _binding(p, result['site'], record['owner'])
    branch = d._folder(d._folder(p.data / 'frozen') / d._id(record['frozen']))
    old, stage = branch / 'source', branch / 'replacement'
    if os.path.lexists(stage):
        n.require(d._check(stage, True, True) == record['replacement']
                  and d._tree(stage) == record['target'], _BAD)
    if record['origin'] is not None:
        expected = dict(record['target'])
        del expected[record['config']]
        if not os.path.lexists(old):
            n.require(os.path.lexists(stage) and d._check(p.instance, True, True) == record['origin']
                      and d._tree(p.instance) == expected, _STALE)
            p.instance.rename(old)
        n.require(d._check(old, True, True) == record['origin'] and d._tree(old) == expected, _STALE)
    if os.path.lexists(stage):
        d._activate(p, stage)
    n.require(d._check(p.instance, True, True) == record['replacement'], _STALE)
    with d._stopped(p, d._CURRENT) as (report, proof):
        n.require(proof == record['proof'] and all(result[k] == v for k, v in report.items())
                  and d._tree(p.instance, locked=True) == record['target'], _STALE)
    n.require(d._unseal(p, 'switch', journal) == record, _STALE)
    journal.rename(branch / 'completed')
    return dict(result, frozen=record['frozen'], preserved=record['origin'] is not None,
                eligible=False)
