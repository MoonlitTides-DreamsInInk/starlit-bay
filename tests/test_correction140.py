"""Synthetic review tests with an isolated journal and in-memory record ports.

The portable suite exercises the application logic, not Windows DPAPI.
"""
# SPDX-License-Identifier: MPL-2.0
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event, RLock
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'platform'))
from desktop import member_memory120 as memory
from desktop.bay_roster import LABELS
from desktop.errors import DeliveryError, require


def encode(value):
    return json.dumps(value, sort_keys=True).encode()


def code():
    return uuid4().hex


class SyntheticRecords:
    """Expose only the host calls used by a memory reader and a revision."""
    online = True
    generation = 1
    site = 'example'
    personal = False
    failure = None

    def __init__(self):
        self.enabled = {'archive-room', 'memory'}
        self.original = dict(id=code(), title='对话', kind='原话', version=code(), status='live')
        self.row = dict(id=code(), title='路线', kind='笔记', version=code(), status='live',
                        topic='地图', etag=code(), number=1, at=1)
        self.versions = {self.row['version']: '去程用蓝线。'}
        self.receipts = {}

    def available(self, name):
        return name in self.enabled

    def call(self, endpoint, request):
        row = self.row
        assert endpoint == '/files/history' and request['id'] == row['id']
        item = dict(name='ar-demo-note', tags=['档案室'], etag=row['etag'],
                    current=row['version'], total=len(self.versions))
        return dict(item=item, versions=[dict(id=v, at=1) for v in reversed(self.versions)])

    def receipt(self, group, key, *, scope):
        assert group == 'files' and scope['room'] == 'mine'
        if key not in self.receipts:
            raise DeliveryError(404, '未找到回执')
        return dict(op='revise', id=self.row['id'], version=dict(id=self.receipts[key]))

    def invoke(self, alias, channel, request):
        assert alias == 'ink'
        if request['op']=='edit':
            assert channel in ('owner_correction','member_correction')
        else:
            assert channel=='desk'
        op, row = request['op'], self.row
        if op == 'list':
            return dict(items=[row.copy(), self.original.copy()])
        assert request['id'] == row['id']
        if op == 'read':
            version = request.get('version', row['version'])
            return dict(row, selected=version, title_at_version=row['title'], text=self.versions[version],
                        source=self.original.copy(),
                        selected_personal=dict(created=1, until=0) if self.personal else None)
        assert op == 'edit' and request['etag'] == row['etag']
        assert set(request) == {'op', 'id', 'key', 'etag', 'title', 'topic', 'text'}
        assert (request['title'], request['topic']) == (row['title'], row['topic'])
        if self.failure == 'before':
            raise DeliveryError(503, '中断')
        version = code()
        self.versions[version] = request['text']
        self.receipts[request['key']] = version
        row.update(etag=code(), version=version, number=row['number'] + 1)
        if self.failure == 'after':
            raise DeliveryError(503, '回执中断')
        return dict(id=row['id'])


class Corrections(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.worker = SyntheticRecords()
        native = NS(blob=encode, decode=json.loads, code=code, node=lambda p, *args: p,
                    read=Path.read_bytes, put=Path.write_bytes, require=require,
                    hashof=lambda data: sha256(encode(data)).hexdigest(), Refusal=RuntimeError)
        fake = NS(n=native, LABELS=LABELS, dpapi=lambda raw, *args: raw, _location=lambda path: path)
        replacements = patch.dict(sys.modules, {
            'desktop.foundation': fake,
            'desktop.recovery13': NS(before_commit=lambda home: None),
        })
        replacements.start()
        self.addCleanup(replacements.stop)
        self.reopen(self.home)
        self.locator = dict(account='ink', id=self.worker.row['id'])
        self.change = dict(self.locator, version=self.worker.row['version'], key=code(),
                           text='去程用绿线。', reason='对照合成图例。')

    def reopen(self, home, *, fresh=False):
        members = dict.fromkeys(LABELS, self.worker)
        base = NS(_folder=home, members=members, member=members.__getitem__, formal=False, labels=LABELS)
        store = NS(marks=lambda alias: {}, mark_history=lambda *args: [])
        self.bus = NS(base=base, serial=RLock(), changes={}, supervisor=self.worker,
                      suite=NS(slots={mid: NS(lock=RLock()) for mid in ('exchange', 'collaboration')}),
                      fresh_public140=fresh, transit=NS(store=None),
                      _continuity=lambda: NS(store=store), _bound=lambda *args: None,
                      check=lambda alias, write=False: (dict(stamp=alias, namespace='demo'), True))
        self.accounts = NS(bus=self.bus, base=base, people={}, lock=RLock())
        self.server = NS(bus=self.bus, bay18=self.accounts, locked14=False, done=Event(), formal=False)
        self.lease = NS(bus=self.bus, alias='ink', parts={memory.ROOM: 'ink'},
                        tools=['archive_write'], guard=lambda: None)
        memory.initialize(self.bus)

    def call(self, action, args=None, actor='star'):
        return memory.page(self.server, actor, dict(op='member_memory120', action=action, args=args or {}))

    def denied(self, expected, *args):
        with self.assertRaises(DeliveryError) as exc:
            self.call(*args)
        self.assertEqual(exc.exception.status, expected)

    def configure(self, on, revision=0):
        return self.call('configure', dict(requireConfirmation=on, revision=revision))

    def test_fresh_public_initialization_persists_but_never_rewrites_an_old_journal(self):
        self.assertTrue(self.call('status')['requireConfirmation'])
        self.assertIn('memory_access', memory.tools(self.accounts, self.lease))
        self.assertFalse((self.home / memory.FILE).exists())
        old = memory._Journal(self.bus)
        old.save()
        self.reopen(self.home, fresh=True)
        self.assertTrue(self.call('status')['requireConfirmation'])
        fresh = self.home / 'new'
        fresh.mkdir()
        self.worker.enabled.clear()
        self.reopen(fresh, fresh=True)
        self.worker.enabled.add('memory')
        self.reopen(fresh)
        status = self.call('status')
        self.assertFalse(status['requireConfirmation'])
        self.assertEqual(status['confirmationRevision'], 0)
        self.assertFalse(status['archiveAvailable'])

    def test_only_the_owner_can_change_the_rule_with_an_up_to_date_revision(self):
        config = dict(requireConfirmation=False, revision=0)
        self.denied(403, 'configure', config, 'ink')
        for bad in (dict(config, revision=False), dict(config, requireConfirmation=0), dict(config, target='ink')):
            self.denied(400, 'configure', bad)
        self.assertEqual(self.configure(True)['confirmationRevision'], 0)
        self.assertEqual(self.configure(False)['confirmationRevision'], 1)
        self.denied(409, 'configure', config)
        self.assertTrue(self.configure(True, 1)['requireConfirmation'])
        self.reopen(self.home)
        changes = self.call('audit', actor='ink')['items']
        self.assertEqual([(r['actor'], r['requireConfirmation'], r['revision']) for r in changes],
                         [('star', True, 2), ('star', False, 1)])

    def test_owner_correction_has_own_actor_reason_and_history(self):
        self.configure(False)
        original = self.worker.original.copy()
        self.assertTrue(self.call('read', self.locator)['canCorrect'])
        saved = self.call('correct', self.change)
        self.assertEqual(saved['status'], 'corrected')
        self.assertFalse(saved['duplicate'])
        self.reopen(self.home)
        current = self.call('read', self.locator)
        self.assertEqual(current['version'], saved['resultVersion'])
        self.assertEqual(current['text'], self.change['text'])
        previous = self.call('read', dict(self.locator, version=self.change['version']))
        self.assertEqual(previous['text'], '去程用蓝线。')
        self.assertFalse(previous['canCorrect'])
        self.assertEqual(self.worker.original, original)
        newest = current['history'][0]
        self.assertEqual((newest['decision'], newest['handledBy'], newest['reason']),
                         ('corrected', 'star', self.change['reason']))
        status = memory.assistant(self.accounts, self.lease, 'memory_access', {})
        self.assertEqual((status['ownerCorrectionCount'], status['pendingCount']), (1, 0))
        self.assertEqual(self.call('status', actor='xi')['ownerCorrectionCount'], 0)
        activity = memory.assistant(self.accounts, self.lease, 'memory_proposals', {})['items'][0]
        self.assertEqual((activity['actor'], activity['handledBy'], activity['decision']), ('star','star','correct'))
        self.assertFalse(activity['canDecide'] or activity['canApply'])
        self.assertNotIn('operation', activity)
        self.denied(403, 'decide', dict(id=saved['id'], decision='accept', explanation='无效'), 'ink')
        audit = memory.assistant(self.accounts, self.lease, 'memory_audit', {})['items']
        rows = [r for r in audit if r['action'] == 'corrected']
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['actor'], rows[0]['previousVersion'], rows[0]['version'], rows[0]['reason']),
                         ('star', self.change['version'], saved['resultVersion'], self.change['reason']))

    def test_member_decision_and_delegation_stay_separate(self):
        self.denied(403, 'correct', self.change)
        self.call('grant', dict(viewer='yue', account='ink'))
        self.configure(False)
        self.denied(403, 'correct', self.change, 'yue')
        self.denied(403, 'configure', dict(requireConfirmation=True, revision=1), 'yue')
        self.denied(403, 'read', self.locator, 'xi')
        self.denied(403, 'delete', self.locator)
        self.denied(403, 'correct', self.change, 'ink')
        self.assertFalse(self.call('read', self.locator, 'yue')['canCorrect'])
        proposal = self.call('suggest', self.change, 'yue')
        owner = self.call('suggest', self.change)
        self.assertEqual(self.call('status', actor='ink')['pendingCount'], 2)
        self.assertEqual(len(self.worker.versions), 1)
        self.configure(True, 1)
        decline = dict(id=owner['id'], decision='reject', explanation='待核实')
        self.denied(403, 'decide', decline)
        self.assertEqual(self.call('decide', decline, 'ink')['status'], 'rejected')
        decision = dict(id=proposal['id'], decision='accept', explanation='已核对。')
        self.assertEqual(self.call('decide', decision, 'ink')['status'], 'accepted')
        self.assertEqual(self.call('read', self.locator)['history'][0]['handledBy'], 'ink')
        self.assertEqual(self.call('status', actor='ink')['ownerCorrectionCount'], 0)

    def test_parallel_duplicates_commit_once_and_stale_edits_are_refused(self):
        self.reopen(self.home, fresh=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.call('correct', self.change), range(4)))
        self.assertEqual(sum(not r['duplicate'] for r in results), 1)
        self.assertEqual(len({r['resultVersion'] for r in results}), 1)
        self.denied(409, 'suggest', self.change)
        self.denied(409, 'correct', dict(self.change, reason='另一份依据'))
        self.denied(409, 'correct', dict(self.change, key=code()))
        self.configure(True)
        self.assertTrue(self.call('correct', self.change)['duplicate'])
        self.assertEqual(len(self.worker.receipts), 1)

    def test_only_current_memory_text_can_be_corrected(self):
        self.configure(False)
        self.denied(404, 'correct', dict(self.change, id=self.worker.original['id']))
        self.denied(400, 'correct', dict(self.change, reason='  '))
        self.denied(400, 'correct', dict(self.change, source=self.worker.original))
        self.denied(400, 'correct', dict(self.change, text='去程用蓝线。'))
        self.worker.personal = True
        self.denied(400, 'correct', dict(self.change, text='线' * 241))
        self.denied(400, 'correct', dict(self.change, text='图例\n新一行'))
        self.worker.row['status'] = 'done'
        self.denied(409, 'correct', self.change)
        self.assertFalse(self.worker.receipts)

    def test_work_source_stays_on_the_original_reference(self):
        self.configure(False)
        self.worker.row.update(origin='agent', topic='助手工作笔记')
        footer = '\n\n工作来源 exchange ' + code() + ' v1\n操作号 example-note'
        self.denied(400, 'correct', dict(self.change, text='尝试新增来源' + footer))
        self.worker.versions[self.change['version']] += footer
        self.assertEqual(self.call('read', self.locator)['text'], '去程用蓝线。')
        result = self.call('correct', self.change)
        self.assertEqual(self.worker.versions[result['resultVersion']], self.change['text'] + footer)
        self.assertEqual(self.call('read', self.locator)['text'], self.change['text'])

    def test_locked_and_frozen_identities_cannot_be_used_to_overwrite_memory(self):
        self.reopen(self.home, fresh=True)
        self.server.formal = self.bus.base.formal = True
        self.accounts.people['ink'] = dict(frozen=False, scopes=[memory.ROOM])
        self.denied(403, 'configure', dict(requireConfirmation=True, revision=0), 'ink')
        self.server.locked14 = True
        self.denied(403, 'correct', self.change)
        self.server.locked14 = False
        self.accounts.people['ink']['frozen'] = True
        self.denied(403, 'correct', self.change)
        self.accounts.people['ink']['frozen'] = False
        self.accounts.people['ink']['scopes'] = []
        self.denied(403, 'correct', self.change)
        self.accounts.people['ink']['scopes'] = [memory.ROOM]
        def read_only(alias, write=False):
            writable = alias == 'star'
            require(writable or not write, 403)
            return dict(stamp=alias, namespace='demo'), writable
        self.bus.check = read_only
        self.assertFalse(self.call('read', self.locator)['canCorrect'])
        self.denied(403, 'correct', self.change)
        self.assertFalse(self.worker.receipts)

    def test_newer_correction_invalidates_an_older_suggestion_without_accepting_it(self):
        pending = self.call('suggest', self.change)
        self.configure(False)
        self.call('correct', dict(self.change, key=code(), text='去程用黄线。'))
        self.denied(409, 'decide', dict(id=pending['id'], decision='accept', explanation='旧建议'), 'ink')
        rows = self.call('proposals', actor='ink')['items']
        suggestion = next(r for r in rows if r['id'] == pending['id'])
        self.assertTrue(suggestion['canDecide'])
        self.assertFalse(suggestion['canApply'])
        self.assertEqual(len(self.worker.receipts), 1)

    def test_temporary_context_changes_only_its_text(self):
        self.configure(False)
        rid, initial, revised = code() + code(), code(), code()
        stage = dict(id=rid, kind='context', state='stored', owner='ink', source='assistant',
                     title='临时路线', important=True)
        def context(alias, key, version):
            self.assertEqual((alias, key, version), ('ink', rid, ''))
            return dict(current=initial, version=initial, history=[], text='原说明')
        def revise(alias, key, version, values, source):
            self.assertEqual((alias, key, version, source), ('ink', rid, initial, 'assistant'))
            self.assertEqual(set(values), {'request_id', 'text', 'title', 'important'})
            self.assertEqual((values['title'], values['important']), ('临时路线', True))
            self.assertEqual(values['text'], self.change['text'])
            return dict(rev=revised)
        self.bus.transit.store = NS(list=lambda alias: [stage], read=lambda alias, key: stage,
                                    context=context, revise=revise)
        result = self.call('correct', dict(self.change, id=rid, version=initial))
        self.assertEqual(result['resultVersion'], revised)
        self.assertEqual(self.call('audit', actor='ink')['items'][0]['action'], 'corrected')

    def test_disabled_modules_block_their_own_areas_including_tools(self):
        self.configure(False)
        self.worker.enabled.remove('archive-room')
        self.assertFalse(self.call('read', self.locator)['hasSource'])
        self.denied(503, 'source', dict(self.locator, version=self.change['version']))
        self.denied(503, 'dialogs', dict(account='ink'))
        self.assertNotIn('memory_dialog_rights', memory.tools(self.accounts, self.lease))
        self.assertEqual(self.call('correct', self.change)['status'], 'corrected')
        self.worker.enabled = {'archive-room'}
        self.denied(503, 'status')
        self.denied(503, 'correct', self.change)
        self.assertEqual(memory.tools(self.accounts, self.lease), [])
        with self.assertRaises(DeliveryError):
            memory.assistant(self.accounts, self.lease, 'memory_access', {})

    def test_interrupted_owner_receipt_is_reconciled_without_another_edit(self):
        self.configure(False)
        self.worker.failure = 'after'
        self.denied(503, 'correct', self.change)
        self.reopen(self.home)
        self.configure(True, 1)
        self.worker.failure = None
        recovered = self.call('proposals', actor='ink')['items'][0]
        self.assertEqual((recovered['handledBy'], recovered['status']), ('star', 'corrected'))
        self.assertTrue(self.call('correct', self.change)['duplicate'])
        self.assertEqual(len(self.worker.receipts), 1)

    def test_missing_receipt_never_becomes_an_assistant_decision(self):
        self.configure(False)
        self.worker.failure = 'before'
        self.denied(503, 'correct', self.change)
        self.worker.failure = None
        self.reopen(self.home)
        replay = self.call('correct', self.change)
        self.assertEqual(replay['status'], 'unconfirmed')
        self.assertTrue(replay['duplicate'])
        self.assertFalse(self.call('proposals', actor='ink')['items'][0]['canDecide'])
        self.assertFalse(self.worker.receipts)

    def test_portable_projection_preserves_policy_and_audit_but_not_delegated_access(self):
        self.call('grant', dict(viewer='yue', account='ink'))
        self.configure(False)
        result = self.call('correct', self.change)
        digest = sha256((self.home / memory.FILE).read_bytes()).hexdigest()
        data = memory.project(self.home, self.worker.site, digest, LABELS, portable=True)
        documents = {'ink': {self.change['id']: dict(kind='笔记', versions=self.worker.versions)}}
        memory.validate(data, LABELS, documents=documents, portable=True)
        self.assertFalse(data['grants'])
        for field, value in (('handledBy', 'ink'), ('status', 'accepted'), ('confirmationRevision', 0)):
            altered = deepcopy(data)
            altered['proposals'][result['id']][field] = value
            with self.assertRaises(ValueError):
                memory.validate(altered, LABELS, portable=True)
        with self.assertRaises(ValueError):
            memory.validate(dict(data, audit=data['audit'][:-1]), LABELS, portable=True)
        target = self.home / 'restored'
        target.mkdir()
        (target / '.importing203').write_bytes(b'example')
        memory.rebuild(target, self.worker.site, data, LABELS, b'example')
        self.reopen(target)
        status = self.call('status', actor='ink')
        self.assertEqual((status['requireConfirmation'], status['ownerCorrectionCount']), (False, 1))
        self.denied(403, 'read', self.locator, 'yue')
        self.assertTrue(self.call('correct', self.change)['duplicate'])
