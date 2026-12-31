"""Checks for the downloadable archives using disposable files only."""
# SPDX-License-Identifier: MPL-2.0
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import build
import check_source
import dependencies
import release


class DistributionTests(unittest.TestCase):
    def test_documented_windows_checksum_matches_this_release(self):
        guide = (release.ROOT / 'docs' / 'INSTALL.md').read_text(encoding='utf8')
        filename = release.NAME + '-windows-x64.zip'
        self.assertIn("$zip = '" + filename + "'", guide)
        checks = re.findall(r"Where-Object \{ \$_ -match '([^']+)'", guide)
        self.assertEqual(len(checks), 1)
        checksum = 'a' * 64 + '  '
        self.assertIsNotNone(re.fullmatch(checks[0], checksum + filename))
        for other in ('old-windows-x64.zip', filename + '.extra', release.NAME + '-source.zip'):
            self.assertIsNone(re.fullmatch(checks[0], checksum + other))

    def test_source_names(self):
        for name in ('.', 'a/./b', '../local', '/root', 'foo\\bar', 'tools/NUL.txt',
                     'x/PRN/y', '.ENV.local', 'data/file.DB', 'a/.GIT/HEAD', 'file:other',
                     'cache./module.py', 'AUX', 'x/node_modules/a', 'folder/单机数据/index'):
            with self.subTest(name=name):
                self.assertFalse(check_source.valid_name(name))
        self.assertTrue(check_source.valid_name('docs/操作说明.md'))

    def test_unsafe_zip_paths_and_case_collisions_fail_before_open(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'out.zip'
            for rows in ({'../file': b''}, {'test/CON': b''}, {'A': b'1', 'a': b'2'}):
                with self.assertRaises(ValueError):
                    release.archive(path, rows)
                self.assertFalse(path.exists())

    def test_zip_round_trip_preserves_bytes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root/'test.zip'
            rows = {'目录/demo.txt': b'line\r\n', 'app/test.bin': bytes(range(256))}
            release.archive(path, rows, 'preview/', root/'result')
            with ZipFile(path) as archive:
                self.assertEqual(set(archive.namelist()), {'preview/'+key for key in rows})
                for name, raw in rows.items():
                    self.assertEqual(raw, archive.read('preview/'+name))
                    self.assertEqual(raw, (root/'result'/'preview'/name).read_bytes())

    def test_service_manifest_is_pinned(self):
        files = dict(build.sources())
        build.check_core(files)
        files['core/app/service/release10.json'] += b'\n'
        with self.assertRaisesRegex(ValueError, 'pin mismatch'):
            build.check_core(files)

    def test_shared_store_loads_only_the_attached_features(self):
        sys.path.insert(0, str(build.PLATFORM))
        try:
            from desktop.payload110 import store_files
        finally:
            sys.path.pop(0)
        shipped = dict(build.sources())
        archive = {'archive/history11.py': b'history', 'archive/history_events11.py': b'events'}
        memory = {'archive/curate11.py': b'curation', 'archive/daily_record12.py': b'checkpoint'}
        legacy = {**archive, **memory, 'archive/records.py': b'older store',
                  'modules/archive_worker.py': b'older worker'}
        for modules, expected in (({'archive-room': legacy}, archive),
                                  ({'memory': memory}, memory),
                                  ({'archive-room': legacy, 'memory': memory}, {**archive, **memory})):
            with self.subTest(enabled=tuple(modules)):
                files = store_files(modules)
                for path in archive.keys() | memory.keys():
                    self.assertEqual(files.get(path), expected.get(path))
                for key, data in files.items():
                    if key not in expected:
                        self.assertEqual(data, shipped['recordstore/' + Path(key).name])
                self.assertIn('modules/archive_worker.py', files)
                self.assertIn('archive/records.py', files)
        for invalid in ({}, {'exchange': archive}):
            with self.assertRaises(ValueError):
                store_files(invalid)

    def test_offline_cache_requires_exact_file(self):
        fixture = b'synthetic'
        spec = dict(kind='wheel', url='https://files.pythonhosted.org/packages/test.whl',
                    bytes=len(fixture), sha256=build.sha(fixture))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, 'Missing offline'):
                dependencies.download(spec, root, offline=True)
            file = root/'test.whl'
            file.write_bytes(fixture)
            self.assertEqual(fixture, dependencies.download(spec, root, offline=True))
            file.write_bytes(fixture.upper())
            with self.assertRaisesRegex(ValueError, 'hash or size mismatch'):
                dependencies.download(spec, root, offline=True)


if __name__ == '__main__':
    unittest.main()
