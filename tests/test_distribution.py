"""Checks for the downloadable archives using disposable files only."""
# SPDX-License-Identifier: MPL-2.0
from pathlib import Path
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
