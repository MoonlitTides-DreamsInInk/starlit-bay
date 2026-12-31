"""Offline package and host-boundary tests. No running installation is required."""
# SPDX-License-Identifier: MPL-2.0
from hashlib import sha256
from io import BytesIO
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
        for file in ('__init__.py', 'catalog.py', 'business110.py', 'hxwmod104.py', 'trust110.py'):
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
        obj['version'] = '1.2.1'
        manifest.write_bytes(pack._json(obj))
        raw, book = pack.assemble(mid, folder)
        pins = pack.read_json(pack.read(pack.LOCK))
        before = pins[mid]
        pins[mid] = dict(version=book['version'], package_sha256=sha256(raw).hexdigest(),
                         guide_sha256=sha256(pack._json(book)).hexdigest(), history=[before])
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
case.assertEqual((older['version'], newer['version']), ('1.2.0', '1.2.1'))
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
case.assertEqual(set(biz.RELEASES), {(mid, '1.2.0') for mid in biz.IDS})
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
