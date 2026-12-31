"""Run against the public templates and pure client logic without a desktop or a model."""
# SPDX-License-Identifier: MPL-2.0
import ast
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
import tomllib
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'connectors'))
try:
    import pack_clients as pack
    import memory120
    import personal_tools120
finally:
    del sys.path[:2]


class ClientZips(unittest.TestCase):
    # These contracts stand in for the Windows-only schema exporter.
    fixtures = {'protocol.json': b'{"contract":"bay.social/1"}',
                'accounts18.json': b'{"contract":"bay.accounts/1"}'}

    def test_distinct_flat_packages_and_matching_manifests(self):
        files = pack.assemble(self.fixtures)
        self.assertEqual(files, pack.assemble(self.fixtures))
        manifest = ast.literal_eval(ast.parse(files[pack.MANIFEST]).body[0].value)
        self.assertEqual(set(manifest), {'codex', 'dsh', 'sdk'})
        for client, row in manifest.items():
            with self.subTest(client=client):
                data = files['clients17/packages/' + row['file']]
                self.assertEqual(sha256(data).hexdigest(), row['sha256'])
                self.assertEqual(len(data), row['size'])
                expected = {**self.fixtures, 'LICENSE': (ROOT / 'LICENSE').read_bytes()}
                for name in (*pack.COMMON, *pack.PACKAGES[client][2]):
                    expected[Path(name).name] = (pack.SRC / name).read_bytes()
                with ZipFile(BytesIO(data)) as z:
                    self.assertEqual(z.namelist(), sorted([*expected, 'package.sha256']))
                    lines = z.read('package.sha256').decode().splitlines()
                    self.assertEqual(lines, [f'{sha256(expected[k]).hexdigest()}  {k}'
                                             for k in sorted(expected)])
                    for name, body in expected.items():
                        self.assertEqual(z.read(name), body)
                        if name.endswith('.md'):
                            for link in re.findall(r'\]\(([^)]+)\)', body.decode()):
                                self.assertIn(link, expected)
                        if name.endswith('.py'):
                            compile(body, name, 'exec', dont_inherit=True)

    def test_config_templates_are_unbound(self):
        files = pack.assemble(self.fixtures)
        templates = [k for k in files if k.endswith('.toml')]
        self.assertEqual(len(templates), 6)
        for path in templates:
            example = tomllib.loads(files[path].decode())
            self.assertEqual(set(example), {'mcp_servers'})
            server, = example['mcp_servers'].values()
            self.assertTrue(server['command'].startswith('<'))
            for flag in ('--root', '--home', '--channel', '--identity', '--profile',
                         '--workspace', '--private-workspace', '--expect-account', '--wake-account'):
                args = server['args']
                if flag in args:
                    self.assertRegex(args[args.index(flag) + 1], r'^<[^>]+>$')
            self.assertNotIn('native', args)
        yml = files['clients17/dsh/cordis.patch.yml'].decode()
        for key in ('enabled', 'nativeWake'):
            self.assertRegex(yml, rf'(?m)^ +{key}: false$')
        for key in ('root', 'home', 'profile', 'account', 'channel', 'identity'):
            self.assertRegex(yml, rf"(?m)^ +{key}: ''$")
        self.assertIn("wakeMode: 'observe'", yml)

    def test_explicit_inputs_only_and_no_overwriting_existing_stage(self):
        with TemporaryDirectory(prefix='clients-stage-') as tmp:
            dest = Path(tmp).resolve()
            (dest / 'desktop').mkdir()
            src = dest / 'inputs'
            shutil.copytree(pack.SRC, src)
            (src / 'codex' / 'local.toml').write_bytes(b'NOT FOR RELEASE')
            (src / 'dsh' / 'account.wrapped').write_bytes(b'NOT FOR RELEASE')
            baseline = pack.assemble(self.fixtures)
            with patch.object(pack, 'SRC', src):
                self.assertEqual(baseline, pack.assemble(self.fixtures))
            (dest / '体验数据').mkdir()
            with self.assertRaises(ValueError):
                pack.guard(dest, check=False)
            (dest / '体验数据').rmdir()
            with patch.object(pack, 'schemas', return_value=self.fixtures):
                pack.build(dest)
                pack.build(dest, check=True)
                with self.assertRaises(ValueError):
                    pack.build(dest)
                file = dest / 'clients17' / 'bay18.py'
                file.write_bytes(b'local change')
                with self.assertRaises(ValueError):
                    pack.build(dest, check=True)
                self.assertEqual(file.read_bytes(), b'local change')


class PersonalClient(unittest.TestCase):
    def test_personal_tool_surface_has_no_send_or_approval_tools(self):
        names = set(personal_tools120.TOOLS)
        self.assertTrue({'personal_resume', 'talk_lookup', 'work_lookup'} <= names)
        self.assertFalse(names & {'talk_send', 'work_create', 'work_post', 'account_apply',
                                   'account_review', 'account_revoke', 'wake_confirm'})

    def test_off_by_default_and_private_only(self):
        client = Mock()
        self.assertEqual(memory120.resume(client)['reason'], 'disabled')
        for audience in ('group', 'project', 'dm'):
            self.assertEqual(memory120.resume(client, enabled=True, audience=audience)['reason'],
                             'not_private')
            self.assertEqual(memory120.search(client, q='map', audience=audience)['reason'],
                             'not_private')
        client.invoke.assert_not_called()

    def test_filter_expired_and_clear_stale_output_on_failure(self):
        client = Mock()
        item = dict(id='a' * 32, version='b' * 32, latest='b' * 32, kind='待办', title='核对航线',
                    topic='手绘地图', text='例图', truncated=False, editable=True, finishable=True,
                    source=None, at=0, created=0, until=0, layer='recent', scope='private', number=1,
                    status='live', current_status='live', historical=False, unrelated='not returned')
        expired = dict(item, id='c' * 32, until=1)
        client.invoke.return_value = dict(scope='private', items=[expired, item])
        row, = memory120.resume(client, enabled=True)['items']
        self.assertEqual(row['id'], item['id'])
        self.assertNotIn('unrelated', row)
        client.invoke.side_effect = TimeoutError
        self.assertEqual(memory120.resume(client, enabled=True)['items'], [])

    def test_uncertain_write_queries_original_receipt_only(self):
        client = Mock()
        key = 'demo-receipt-1'
        args = dict(request_id=key, title='核对航线', kind='待办')
        action = 'personal_record'
        raw = json.dumps([action, args], sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
        receipt = dict(confirmed=True, scope='private', id='d' * 32, version='e' * 32,
                       digest=sha256(raw).hexdigest(), action=action, request_id=key, kind='待办')
        client.invoke.side_effect = [TimeoutError, receipt]
        self.assertEqual(memory120.change(client, action, **args), receipt)
        self.assertEqual([c.args for c in client.invoke.call_args_list],
                         [(action, args), ('personal_receipt', {'request_id': key})])
        client.invoke.side_effect = [TimeoutError, dict(receipt, request_id='other-operation')]
        with self.assertRaises(RuntimeError):
            memory120.change(client, action, **args)


if __name__ == '__main__':
    unittest.main()
