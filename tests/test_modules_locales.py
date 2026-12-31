"""Synthetic language lifecycle and disclosure boundaries, independent of Windows."""
# SPDX-License-Identifier: MPL-2.0
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'platform'))
from desktop import business110 as biz, hxwmod104 as tool, installed110 as install
from desktop import locales130 as locales, manual104 as manual, parts140


class Slot:
    def __init__(self):
        self.lock, self.status, self.image = RLock(), 'uninstalled', None

    def control(self, action):
        self.status = {'enable': 'enabled', 'disable': 'disabled'}[action]


class PrivateService(Slot):
    """In-process worker stand-in, exercising the real attachment state machine."""

    def __init__(self):
        super().__init__()
        self.parts = {mid: parts140.Part(self, mid) for mid in parts140.IDS}
        self.features = frozenset()
        self.start_job = self.revision = None
        self.dropped = 0

    @property
    def online(self):
        return self.status == 'enabled'

    def available(self, mid):
        return self.online and mid in self.features

    def invalidate(self):
        self.status = 'disabled'

    def scope_changed(self):
        self.dropped += 1


class LanguagePackages(unittest.TestCase):
    def setUp(self):
        self.bus = SimpleNamespace(supervisor=PrivateService(), suite=SimpleNamespace(
            slots={mid: Slot() for mid in biz.IDS if mid not in parts140.IDS}))
        self.data = {'schema': 1, 'modules': {}, 'seen': {}}
        # Empty test ledger. Only exact synthetic fixtures are registered here.
        for name in ('RELEASES', 'BOOK_DIGESTS'):
            hook = patch.object(biz, name, {})
            hook.start()
            self.addCleanup(hook.stop)

    def fixture(self, mid, version, en=None):
        book = dict(id=mid, name=biz.NAMES[mid], scope=biz.SCOPES[mid], version=version,
                    summary='示例', changes='更新', tool={'kind': 'business'},
                    admin={'title': '管理', 'steps': ['检查'], 'notes': []},
                    assistant={'title': '成员', 'steps': ['阅读'], 'notes': []})
        parts = {path: b'# fixture' for path in biz.paths(mid, version)}
        if en is not None:
            parts[locales.FILE] = tool._json(en)
        raw = biz.encode(book, parts)
        digest = sha256(raw).hexdigest()
        biz.RELEASES[mid, version] = digest
        biz.BOOK_DIGESTS[digest] = sha256(tool._json(book)).hexdigest()
        return raw

    def choose(self, mid, version, state='enabled', raw=None):
        row = self.data['modules'].setdefault(mid, dict(versions={}))
        if raw is not None:
            row['versions'][version] = biz.parse(raw)
        row.update(current=version, status=state)
        install.apply(self.bus, self.data, mid, manual.validate)

    def catalog(self):
        book = manual.Manuals.__new__(manual.Manuals)
        book.lock = RLock()
        book._read = lambda: self.data
        book._save = manual.validate
        return book

    def test_expiry_marker_survives_uninstall_without_archive(self):
        book = self.catalog()
        self.choose('memory', '1.4.0', raw=self.fixture('memory', '1.4.0', {'查看': 'View'}))
        with self.assertRaises(manual.DeliveryError):
            book.require_expiry(lambda: False)
        self.assertFalse(manual.supports_timed(self.data['modules']))
        book.require_expiry(lambda: True)
        self.assertTrue(manual.supports_timed(self.data['modules']))
        self.assertNotIn(manual.ROOM, self.data['modules'])
        book.require_expiry(lambda: self.fail('Floor should already be present'))
        for state in ('disabled', 'uninstalled'):
            self.choose('memory', '1.4.0', state)
            manual.validate(self.data)
            self.assertTrue(manual.supports_timed(self.data['modules']))
            with self.assertRaises(manual.DeliveryError):
                book.require_expiry(lambda: True)
        self.data['modules']['memory']['minimum'] = '1.2.0'
        with self.assertRaises(ValueError):
            manual.validate(self.data)

    def test_legacy_expiry_kept_and_no_implicit_fallback(self):
        book = self.catalog()
        self.choose(manual.ROOM, '1.3.0', raw=self.fixture(manual.ROOM, '1.3.0', {'查看': 'View'}))
        book.require_expiry(lambda: True)
        self.assertEqual(self.data['modules'][manual.ROOM]['minimum'], '1.2.0')
        self.assertTrue(manual.supports_timed(self.data['modules']))
        self.choose('memory','1.4.0',raw=self.fixture('memory','1.4.0', {'查看': 'View'}))
        self.choose('memory','1.4.0','disabled')
        with self.assertRaises(manual.DeliveryError):
            book.require_expiry(lambda: True)
        self.assertTrue(manual.supports_timed(self.data['modules']))

    def test_archive_alone_does_not_issue_memory_floor(self):
        self.choose(manual.ROOM,'1.4.0',raw=self.fixture(manual.ROOM,'1.4.0', {'查看': 'View'}))
        with self.assertRaises(manual.DeliveryError):
            self.catalog().require_expiry(lambda: True)
        self.assertFalse(manual.supports_timed(self.data['modules']))

    def test_registry_tracks_installed_versions_and_runtime_state(self):
        archive, talk = biz.IDS[:2]
        old = self.fixture(archive, '1.2.0')
        self.choose(archive, '1.2.0', raw=old)
        self.assertEqual(locales.active(self.bus), {})
        self.assertNotIn(locales.FILE, biz.load_payload(old, archive))
        first = self.fixture(archive, '1.3.0', {'查看': 'Inspect'})
        self.choose(archive, '1.3.0', raw=first)
        self.choose(talk, '1.3.0', raw=self.fixture(talk, '1.3.0', {'查看': 'Read'}))
        self.assertEqual(locales.active(self.bus), {archive: {'查看': 'Inspect'}, talk: {'查看': 'Read'}})
        self.assertNotIn(locales.FILE, install.WEB_OWNERS)
        # Callers cannot rewrite the in-memory dictionary through a returned result.
        locales.active(self.bus)[archive]['查看'] = 'changed'
        self.assertEqual(locales.active(self.bus)[archive]['查看'], 'Inspect')
        self.choose(archive, '1.3.1', raw=self.fixture(archive, '1.3.1', {'查看': 'Open'}))
        self.assertEqual(locales.active(self.bus)[archive], {'查看': 'Open'})
        self.choose(archive, '1.3.0')
        self.assertEqual(locales.active(self.bus)[archive], {'查看': 'Inspect'})
        self.choose(archive, '1.2.0')
        self.assertNotIn(archive, locales.active(self.bus))
        self.choose(archive, '1.3.1', 'disabled')
        self.assertNotIn(archive, locales.active(self.bus))
        self.choose(archive, '1.3.1')
        self.assertIn(archive, locales.active(self.bus))
        self.bus.supervisor.status = 'failed'
        self.assertNotIn(archive, locales.active(self.bus))
        self.choose(archive, '1.3.1', 'uninstalled')
        self.assertEqual(locales.active(self.bus), {talk: {'查看': 'Read'}})
        for record in self.data['modules'][archive]['versions'].values():
            self.assertNotIn('blob', record)
            self.assertIn('admin', record)

    def test_split_memory_archive_and_legacy_opt_out(self):
        archive, memory = parts140.IDS
        service = self.bus.supervisor
        self.choose(archive, '1.3.0', raw=self.fixture(archive, '1.3.0', {'查看': 'Legacy'}))
        self.assertTrue(service.available(memory))
        self.assertIsNotNone(install.asset(self.bus, 'memory.js'))
        self.choose(memory, '1.4.0', raw=self.fixture(memory, '1.4.0', {'查看': 'Recall'}))
        self.assertEqual(locales.active(self.bus)[memory]['查看'], 'Recall')
        self.choose(memory, '1.4.0', 'disabled')
        self.assertTrue(service.available(archive))
        self.assertFalse(service.available(memory))
        self.assertIsNone(install.asset(self.bus, 'memory.js'))
        self.assertEqual(service.dropped, 1)
        self.choose(memory, '1.4.0', 'uninstalled')
        self.assertFalse(service.available(memory))
        self.choose(archive, '1.4.0', raw=self.fixture(archive, '1.4.0', {'查看': 'Browse'}))
        self.assertTrue(service.available(archive))
        self.assertFalse(service.available(memory))
        self.assertIsNone(install.asset(self.bus, 'memory.js'))
        self.choose(memory, '1.4.0', raw=self.fixture(memory, '1.4.0', {'查看': 'Recall'}))
        self.assertEqual(locales.active(self.bus), {archive: {'查看': 'Browse'}, memory: {'查看': 'Recall'}})
        self.choose(archive, '1.4.0', 'uninstalled')
        self.assertFalse(service.available(archive))
        self.assertIsNone(install.asset(self.bus, 'folders.js'))
        self.assertTrue(service.available(memory))
        self.assertIsNotNone(install.asset(self.bus, 'memory.js'))
        self.assertEqual(locales.active(self.bus), {memory: {'查看': 'Recall'}})
        self.choose(memory, '1.4.0', 'uninstalled')
        self.assertFalse(service.features)
        self.assertFalse(service.online)

    def test_explicit_memory_switch_survives_reopening_a_combined_archive(self):
        archive, memory = parts140.IDS

        def reopen():
            manual.validate(self.data)
            self.bus.supervisor = service = PrivateService()
            self.bus.manuals = SimpleNamespace(_read=lambda: deepcopy(self.data))
            install.load(self.bus)
            if service.wanted == 'enabled':
                service.control('enable')
            return service

        self.choose(archive, '1.3.0', raw=self.fixture(archive, '1.3.0', {'查看': 'Original'}))
        self.assertTrue(reopen().available(memory))
        self.assertIsNotNone(install.asset(self.bus, 'memory.js'))
        self.choose(memory, '1.4.0', raw=self.fixture(memory, '1.4.0', {'查看': 'Recall'}))
        self.assertEqual(reopen().features, frozenset((archive, memory)))
        self.assertEqual(locales.active(self.bus)[memory], {'查看': 'Recall'})
        for status in ('disabled', 'uninstalled'):
            with self.subTest(status=status):
                self.choose(memory, '1.4.0', status)
                service = reopen()
                self.assertTrue(service.parts[memory].recorded)
                self.assertTrue(service.available(archive))
                self.assertFalse(service.available(memory))
                self.assertIsNone(install.asset(self.bus, 'memory.js'))
                self.assertNotIn(memory, locales.active(self.bus))
        self.choose(archive, '1.3.0', 'disabled')
        self.choose(archive, '1.3.0')
        self.assertEqual(reopen().features, frozenset((archive,)))

    def test_uncertain_switch_exposes_neither_old_nor_new_assets(self):
        archive, memory = parts140.IDS
        for mid in (archive, memory):
            self.choose(mid, '1.4.0', raw=self.fixture(mid, '1.4.0', {'查看': 'View'}))
        self.assertTrue(self.bus.supervisor.online)
        self.data['modules'][memory]['status'] = 'disabled'

        def interrupted(data):
            manual.validate(data)
            raise OSError('simulated interrupted save')

        with self.assertRaises(OSError):
            install.apply(self.bus, self.data, memory, interrupted)
        self.assertFalse(self.bus.supervisor.online)
        self.assertFalse(self.bus.supervisor.features)
        self.assertIsNone(install.asset(self.bus, 'folders.js'))
        self.assertIsNone(install.asset(self.bus, 'memory.js'))
        self.assertEqual(locales.active(self.bus), {})

    def test_bad_translation_never_replaces_active_image(self):
        mid = biz.IDS[0]
        raw = self.fixture(mid, '1.3.0', {'名称': 'Name'})
        self.choose(mid, '1.3.0', raw=raw)
        record = biz.parse(raw)
        record['blob'] = b64encode(raw.replace(b'Name', b'Edit')).decode('ascii')
        with self.assertRaises(ValueError):
            install.Image(record)
        self.assertEqual(locales.active(self.bus)[mid], {'名称': 'Name'})
        with self.assertRaises(ValueError):
            self.fixture(mid, '1.3.1', {'标签': '<script>'})

    def test_plain_text_and_placeholders(self):
        for data in ({}, ['a'], {'成员': 0}, {'名称': {'en': 'Name'}}, {'提示': ' '},
                     {'__proto__': 'Example'}, {'标签': 'javascript:alert(1)'},
                     {'输入': '\u202e'}, {'输入': '<a>'}, {'提示': 'a' * 1201},
                     {'共 {count} 项': 'Total {other}'}, {'{n} {n}': '{n}'}):
            with self.subTest(data=type(data)), self.assertRaises(ValueError):
                locales.read(tool._json(data))
        for raw in (b'{"a":"A","a":"B"}', b'\xff', b' ' * (locales.MAX_BYTES + 1)):
            with self.assertRaises(ValueError):
                locales.read(raw)
        labels = {'{who} 有 {n} 项': '{n} items for {who}'}
        self.assertEqual(locales.read(tool._json(labels)), labels)


class ToolTranslations(unittest.TestCase):
    def setUp(self):
        self.data = dict(id='counter', version='1.1.0', name='清点', summary='逐行清点',
                         changes='新说明', scope='work',
                         tool=dict(kind='sum-lines', label='数量', hint='每行一个值', button='求和'),
                         admin=dict(title='设置', steps=['管理员核对'], notes=[]),
                         assistant=dict(title='用法', steps=['助手核对'], notes=[]))
        self.en = {'清点': 'Counter', '新说明': 'New guide', '求和': 'Add',
                   '管理员核对': 'Owner instructions', '助手核对': 'Agent instructions'}

    def test_named_business_packages_are_reserved_for_the_host(self):
        for mid in biz.IDS:
            with self.subTest(mid=mid), self.assertRaises(ValueError):
                tool.pack(dict(self.data, id=mid))

    def test_existing_utility_cannot_take_the_memory_slot(self):
        # Recreate a legal pre-1.4 declarative utility, including its reading history.
        with patch.object(tool, '_RESERVED', tool._RESERVED - {'memory'}):
            raw = tool.pack(dict(self.data, id='memory'))
            old = tool.parse(raw)
        with self.assertRaises(ValueError):
            tool.parse(raw)
        ver = old['version']
        data = dict(schema=1, modules={'memory': dict(current=ver, status='enabled', versions={ver:old})},
                    seen={'star': {'mod-memory': [ver]}})
        manual.validate(data)
        migrated = manual._runtime_catalog(deepcopy(data))
        manual.validate(migrated)
        self.assertNotIn('memory', migrated['modules'])
        self.assertEqual(migrated['seen']['star']['mod-v1.memory'], [ver])
        row = manual.Manuals._list(migrated['modules'])['items'][0]
        self.assertEqual(row['id'], 'v1.memory')
        self.assertTrue(row['versions'][0]['canRollback'])
        self.assertEqual(row['digest'], old['digest'])
        self.assertIn('合计 5', tool.run(old, '2\n3'))
        with self.assertRaises(ValueError):
            manual.validate(dict(migrated, modules={**migrated['modules'], **data['modules']}))
        old['name'] = 'tampered'
        with self.assertRaises(ValueError):
            manual.validate(data)

    def test_data_only_tool_legacy_and_translation_limits(self):
        old = tool.parse(tool.pack(self.data))
        self.assertNotIn('en', old)
        translated = tool.parse(tool.pack(dict(self.data, en=self.en)))
        tool.validate(translated)
        self.assertEqual(tool.run(old, '2\n3'), tool.run(translated, '2\n3'))
        self.assertNotIn('en', manual._inspect(None, translated)['item'])
        translated['en']['清点'] = 'New name'
        with self.assertRaises(ValueError):
            tool.validate(translated)
        for en in ({'其他模块': 'Other'}, {'清点': '<script>'}):
            with self.assertRaises(ValueError):
                tool.pack(dict(self.data, en=en))

    def test_owner_tool_install_update_rollback_and_removal(self):
        store = dict(schema=1, modules={}, seen={})
        book = manual.Manuals.__new__(manual.Manuals)
        book.lock = RLock()
        book.bus = SimpleNamespace(transit=SimpleNamespace(_access=lambda alias, write: None))
        book._read = lambda: deepcopy(store)

        def save(data):
            manual.validate(data)
            store.update(deepcopy(data))

        book._save = save

        def page(action, **args):
            return book.page('star', dict(action=action, **args))

        def add(version, title):
            raw = tool.pack(dict(self.data, version=version, en={'清点': title}))
            data = b64encode(raw).decode('ascii')
            preview = page('inspect', data=data)
            self.assertNotIn('en', preview['item'])
            return page('install', data=data, stamp=preview['stamp'])['items'][0]

        def change(action, item, **kw):
            return page(action, id='counter', stamp=item['stamp'], **kw)['items'][0]

        first = add('1.1.0', 'Counter')
        self.assertEqual(first['en'], {'清点': 'Counter'})
        second = add('1.1.1', 'Tally')
        self.assertEqual(second['en'], {'清点': 'Tally'})
        with self.assertRaises(manual.DeliveryError):
            change('disable', first)
        paused = change('disable', second)
        self.assertNotIn('en', paused)
        enabled = change('enable', paused)
        self.assertEqual(enabled['en'], second['en'])
        restored = change('rollback', enabled, version='1.1.0')
        self.assertEqual(restored['en'], first['en'])
        deleted = change('uninstall', restored)
        self.assertNotIn('en', deleted)
        self.assertEqual(len(deleted['versions']), 2)
        self.assertFalse(book.page('ink', dict(action='list'))['items'])

    def test_tool_projection_after_visibility_and_version_checks(self):
        current = tool.parse(tool.pack(dict(self.data, en=self.en)))
        older = tool.parse(tool.pack(dict(self.data, version='1.0.0')))
        record = dict(current='1.1.0', status='enabled', versions={'1.1.0': current, '1.0.0': older})
        state = dict(schema=1, modules={'counter': record}, seen={})
        manual.validate(state)
        book = manual.Manuals.__new__(manual.Manuals)
        book.lock = RLock()
        book._read = lambda: deepcopy(state)
        self.assertEqual(book.catalog('ink', ()), ([], [], {}))
        rows, updates, articles = book.catalog('ink', ('work_board',))
        self.assertEqual(rows[0]['en']['清点'], 'Counter')
        self.assertEqual(updates[0]['en']['新说明'], 'New guide')
        self.assertEqual(articles['mod-counter']['en']['助手核对'], 'Agent instructions')
        self.assertNotIn('Owner instructions', str((rows, updates, articles)))
        self.assertNotIn('Agent instructions', str(book.catalog('star', (), True)))
        listed = book._list(state['modules'])['items'][0]
        self.assertEqual(listed['en']['求和'], 'Add')
        self.assertNotIn('管理员核对', listed['en'])
        self.assertNotIn('en', book.catalog('star', (), True, '1.0.0', 'mod-counter')[2]['mod-counter'])
        for status in ('disabled', 'uninstalled'):
            record['status'] = status
            self.assertNotIn('en', book._list(state['modules'])['items'][0])
            self.assertNotIn('en', book.catalog('star', (), True)[2]['mod-counter'])


if __name__ == '__main__':
    unittest.main()
