"""Offline package and host-boundary tests. No running installation is required."""
# SPDX-License-Identifier: MPL-2.0
from hashlib import sha256
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import pack_modules as pack


class PublicModules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packages, cls.ledger = pack.build()

    def setUp(self):
        job = tempfile.TemporaryDirectory(prefix='mods-')
        self.addCleanup(job.cleanup)
        self.stage = Path(job.name).resolve() / 'fresh copy'
        (self.stage / 'desktop').mkdir(parents=True)
        for file in ('__init__.py', 'catalog.py', 'business110.py', 'hxwmod104.py', 'trust110.py', 'series122.py', 'locales130.py'):
            shutil.copyfile(pack.PLATFORM / 'desktop' / file, self.stage / 'desktop' / file)

    def test_canonical_inputs_and_repeatability(self):
        self.assertEqual((self.packages, self.ledger), pack.build())
        for mid, folder in pack.DIRECTORIES.items():
            with self.subTest(module=mid):
                data = self.packages[pack.biz.NAMES[mid] + '.hxwmod']
                with ZipFile(BytesIO(data)) as z:
                    expected = ['manifest.json', 'admin.json', 'assistant.json', 'changes.txt',
                                *pack.biz.PATHS[mid]]
                    self.assertEqual(expected, z.namelist())
                    for name in expected:
                        self.assertEqual((ROOT / 'modules' / folder / name).read_bytes(), z.read(name))
                    # All four bundled packages include both handbook roles.
                    # Other compatible modules can still fall back to source text.
                    en = pack.read_json(z.read('locales/en.json'))
                    manifest = pack.read_json(z.read('manifest.json'))
                    required = {manifest['name'], manifest['summary'], z.read('changes.txt').decode('utf8')}
                    for role in ('admin', 'assistant'):
                        page = pack.read_json(z.read(role + '.json'))
                        required.update((page['title'], *page['steps'], *page['notes']))
                    self.assertFalse(required - en.keys(), 'Missing translated public handbook fields')

    def test_memory_and_archive_have_independent_contracts(self):
        biz = pack.biz
        self.assertEqual(biz.IDS, ('archive-room', 'exchange', 'collaboration', 'memory'))
        self.assertEqual((biz.NAMES['memory'], biz.SCOPES['memory']), ('记忆库', 'memory'))
        self.assertEqual(set(self.packages), {'档案室.hxwmod', '交流.hxwmod', '协作.hxwmod', '记忆库.hxwmod'})
        archive = set(biz.paths('archive-room', '1.4.0'))
        memory = set(biz.paths('memory', '1.4.0'))
        self.assertEqual(archive & memory, {'locales/en.json'})
        self.assertEqual(archive, {'archive/history11.py', 'archive/history_events11.py',
                                   'web/folders.css', 'web/folders.js', 'web/organize11.css',
                                   'web/organize11.js', 'locales/en.json'})
        self.assertEqual(memory, {'archive/daily_record12.py', 'archive/curate11.py',
                                  'web/memory.css', 'web/memory.js', 'locales/en.json'})
        for old in ('1.2.0', '1.2.1', '1.3.0'):
            with self.assertRaises(ValueError):
                biz.paths('memory', old)
            self.assertFalse(biz.independent('memory', old))
        book = pack.assemble('memory', ROOT / 'modules' / 'memory')[1]
        inputs = {p: pack.read(ROOT / 'modules' / 'memory' / p) for p in memory}
        with self.assertRaises(ValueError):
            biz.encode(dict(book, scope='archive'), inputs)
        with self.assertRaises(ValueError):
            biz.encode(book, {**inputs, 'archive/history11.py': b'# extra'})

    def test_both_legacy_layouts_are_still_accepted_with_their_own_guide(self):
        biz = pack.biz
        old = biz.paths('archive-room', '1.2.0')
        self.assertEqual(biz.paths('archive-room', '1.3.0'), (*old, 'locales/en.json'))
        self.assertTrue({'web/memory.js', 'web/room.js', 'web/index.html',
                         'archive/agents.py', 'modules/archive_worker.py'}.issubset(old))
        # Purely synthetic pre-split images, plus a private in-memory fixture ledger.
        with patch.object(biz, 'RELEASES', {}), patch.object(biz, 'BOOK_DIGESTS', {}):
            for mid in biz.IDS[:3]:
                base = pack.assemble(mid, ROOT / 'modules' / pack.DIRECTORIES[mid])[1]
                for version in ('1.2.0', '1.3.0'):
                    book = dict(base, version=version)
                    paths = biz.paths(mid, version)
                    inputs = {name: b'# old fixture' for name in paths}
                    if 'locales/en.json' in inputs:
                        inputs['locales/en.json'] = b'{"old":"previous"}'
                    raw = biz.encode(book, inputs)
                    digest = sha256(raw).hexdigest()
                    biz.RELEASES[mid, version] = digest
                    biz.BOOK_DIGESTS[digest] = sha256(pack._json(book)).hexdigest()
                    record = biz.parse(raw)
                    self.assertEqual(tuple(biz.payload(record)), paths)
                    self.assertEqual(biz.load_payload(raw, mid), inputs)
                    record.pop('blob')
                    biz.validate(record)
                    with self.assertRaises(ValueError):
                        biz.validate(dict(record, summary='Replaced'))

    def test_four_draft_manifests_are_repeatable_and_preserve_history(self):
        modules = self.stage / 'modules'
        shutil.copytree(ROOT / 'modules', modules)
        lock = self.stage / 'public_modules.json'
        approved = pack.read_json(pack.read(pack.LOCK))
        prior = {}
        for mid in pack.biz.IDS:
            *history, last = approved[mid]['history']
            self.assertEqual(last['version'], '1.4.0')
            prior[mid] = dict(last, history=history)
        lock.write_bytes(pack._json(prior))
        with (patch.object(pack, 'ROOT', self.stage), patch.object(pack, 'LOCK', lock),
              redirect_stdout(StringIO())):
            pack.prepare_125()
            snapshot = lock.read_bytes()
            self.assertEqual(pack.read_json(snapshot), approved)
            pack.prepare_125()
            self.assertEqual(lock.read_bytes(), snapshot)
            self.assertEqual(pack.build(modules), (self.packages, self.ledger))
            # An accidental edit of the source tree cannot change a staged ledger.
            code = modules / 'memory' / 'web' / 'memory.css'
            code.write_bytes(code.read_bytes() + b'\n')
            with self.assertRaises(ValueError):
                pack.build(modules)
            self.assertEqual(lock.read_bytes(), snapshot)
            pack.prepare_125()
            changed = pack.read_json(pack.read(lock))
            self.assertNotEqual(changed['memory'], approved['memory'])
            for mid in pack.biz.IDS[:3]:
                self.assertEqual(changed[mid], approved[mid])

    def test_missing_history_is_rejected_by_the_build_and_draft_preparation(self):
        modules = self.stage / 'modules'
        shutil.copytree(ROOT / 'modules', modules)
        lock = self.stage / 'public_modules.json'
        pins = pack.read_json(pack.read(pack.LOCK))
        pins['archive-room']['history'].pop(0)
        lock.write_bytes(pack._json(pins))
        backups = {path: path.read_bytes() for path in [lock, *modules.glob('*/manifest.json')]}
        with patch.object(pack, 'ROOT', self.stage), patch.object(pack, 'LOCK', lock):
            with self.assertRaisesRegex(ValueError, 'missing public history'):
                pack.build(modules)
            with self.assertRaisesRegex(ValueError, 'expected original public history'):
                pack.prepare_125()
        for path, data in backups.items():
            self.assertEqual(path.read_bytes(), data)

    def test_official_ledger_is_unchanged_and_rejects_public_bytes(self):
        for raw in self.packages.values():
            self.assertNotIn(sha256(raw).hexdigest(), pack.biz.BOOK_DIGESTS)
            with self.assertRaises(ValueError):
                pack.biz.parse(raw)

    def test_changed_sources_and_unreviewed_manifest_fail_closed(self):
        modules = self.stage / 'modules'
        shutil.copytree(ROOT / 'modules', modules)
        folder = modules / 'collaboration'
        code = folder / 'web/collaboration.css'
        code.write_bytes(code.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'manifest.json'):
            pack.build(modules)
        manifest = folder / 'manifest.json'
        obj = pack.read_json(manifest.read_bytes())
        obj['files']['web/collaboration.css'] = sha256(code.read_bytes()).hexdigest()
        manifest.write_bytes(pack._json(obj))
        with self.assertRaisesRegex(ValueError, 'public_modules.json'):
            pack.build(modules)

    def test_history_keeps_the_previous_package_and_guide(self):
        modules = self.stage / 'modules'
        shutil.copytree(ROOT / 'modules', modules)
        mid = 'exchange'
        old = self.packages[pack.biz.NAMES[mid] + '.hxwmod']
        (self.stage / 'old.hxwmod').write_bytes(old)
        # A synthetic revision only in this temporary fixture, never a release.
        folder = modules / pack.DIRECTORIES[mid]
        manifest = folder / 'manifest.json'
        obj = pack.read_json(manifest.read_bytes())
        obj['version'] = '1.4.1'
        manifest.write_bytes(pack._json(obj))
        raw, book = pack.assemble(mid, folder)
        pins = pack.read_json(pack.read(pack.LOCK))
        before = pins[mid]
        history = before.pop('history', [])
        pins[mid] = dict(version=book['version'], package_sha256=sha256(raw).hexdigest(),
                         guide_sha256=sha256(pack._json(book)).hexdigest(), history=[*history, before])
        lock = self.stage / 'history.json'
        with patch.object(pack, 'LOCK', lock):
            lock.write_bytes(pack._json(pins))
            pack.stage(self.stage, *pack.build(modules))
            pins[mid]['history'].append(before)
            lock.write_bytes(pack._json(pins))
            with self.assertRaisesRegex(ValueError, 'increasing public versions'):
                pack.build(modules)
        subprocess.run([sys.executable, '-IB', '-X', 'utf8', '-c', r"""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path.cwd()))
from desktop import business110 as biz
case = unittest.TestCase()
older = biz.parse(Path('old.hxwmod').read_bytes())
newer = biz.parse((Path('packages') / (biz.NAMES['exchange'] + '.hxwmod')).read_bytes())
case.assertEqual((older['version'], newer['version']), ('1.2.2', '1.4.1'))
older.pop('blob')
biz.validate(older)
"""], cwd=self.stage, check=True)

    def test_existing_installation_or_occupied_target_is_never_replaced(self):
        with self.assertRaises(ValueError):
            pack.check_stage(pack.PLATFORM)
        before = (self.stage / pack.LEDGER).read_bytes()
        for marker in (*pack.MARKERS, '.ldc13-install.json', '.ldc203-layout.json', 'packages'):
            with self.subTest(marker=marker):
                path = self.stage / marker
                path.mkdir()
                with self.assertRaises(ValueError):
                    pack.stage(self.stage, self.packages, self.ledger)
                self.assertEqual(before, (self.stage / pack.LEDGER).read_bytes())
                path.rmdir()

    def test_staged_host_validates_payload_and_retained_manual(self):
        subprocess.run([sys.executable, '-IB', '-X', 'utf8', str(ROOT / 'tools/pack_modules.py'),
                        '--dest', str(self.stage)], check=True, stdout=subprocess.PIPE)
        self.assertEqual(self.ledger, (self.stage / pack.LEDGER).read_bytes())
        for file, body in self.packages.items():
            self.assertEqual(body, (self.stage / 'packages' / file).read_bytes())
        # A clean process imports the emitted ledger, with no host import cache or mocks.
        subprocess.run([sys.executable, '-IB', '-X', 'utf8', '-c', r"""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path.cwd()))
from desktop import business110 as biz
case = unittest.TestCase()
expected = {(mid, v) for mid in biz.IDS[:3] for v in ('1.2.0', '1.3.0')}
expected.update((mid, '1.4.0') for mid in biz.IDS)
expected.update((mid,'1.2.4' if mid=='memory' else '1.2.2') for mid in biz.IDS)
case.assertEqual(set(biz.RELEASES), expected)
for mid in biz.IDS:
    raw = (Path('packages') / (biz.NAMES[mid] + '.hxwmod')).read_bytes()
    record = biz.parse(raw)
    case.assertEqual(record['id'], mid)
    case.assertEqual(tuple(biz.payload(record)), biz.PATHS[mid])
    with case.assertRaises(ValueError):
        biz.load_payload(raw, next(other for other in biz.IDS if other != mid))
    with case.assertRaises(ValueError):
        biz.parse(raw[:-1] + bytes([raw[-1] ^ 1]))
    record.pop('blob')
    biz.validate(record)
    with case.assertRaises(ValueError):
        biz.payload(record)
    record['changes'] = 'unreviewed text'
    with case.assertRaises(ValueError):
        biz.validate(record)
"""], cwd=self.stage, check=True)


if __name__ == '__main__':
    unittest.main()
