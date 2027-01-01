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
                    expected[name if '/window144.' in name else Path(name).name] = (pack.SRC / name).read_bytes()
                with ZipFile(BytesIO(data)) as z:
                    expected['receive144.json'] = z.read('receive144.json')
                    contract = __import__('json').loads(expected['receive144.json'])
                    self.assertEqual((contract['api'], contract['version']), ('bay.receive/2', pack.VERSION))
                    self.assertTrue(contract['requiresOwner'])
                    self.assertFalse(contract['enabled'] or contract['model'])
                    self.assertEqual(contract['recover'], 'read-only')
                    self.assertEqual(z.namelist(), sorted([*expected, 'package.sha256']))
                    lines = z.read('package.sha256').decode().splitlines()
                    self.assertEqual(lines, [f'{sha256(expected[k]).hexdigest()}  {k}'
                                             for k in sorted(expected)])
                    for name, body in expected.items():
                        self.assertEqual(z.read(name), body)
                        if name.endswith('.md'):
                            for link in re.findall(r'\]\(([^)]+)\)', body.decode()):
                                if not link.startswith('#'):
                                    self.assertIn(link.split('#', 1)[0], expected)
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


class LocalChecks121(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / 'platform'))
        try:
            from desktop import cap121
            from desktop.errors import DeliveryError
            cls.cap = cap121
            cls.refusal = DeliveryError
        finally:
            sys.path.pop(0)

    def setUp(self):
        self.device = dict(id='a', client121=dict(name='Codex', version='1.0'),
                           scopes=['exchange'])
        self.service = Mock()
        self.service.registry.data = {'devices': {'a': self.device}}
        self.service.probes121 = {}
        self.service._active.return_value = True
        self.service._tools.return_value = ['member_me', 'talk_send']
        self.service.wake.peers = {}

    def test_label_does_not_grant_tools(self):
        self.assertEqual(self.cap.suggestion('Unlisted editor'), 'mcp')
        for name in ('../example', 'name\rnext', '<script>', 'a'*33):
            with self.assertRaises(self.refusal):
                self.cap.metadata(dict(name=name, version='1'))
        caps = self.cap.report(self.service, self.device)['capabilities']
        self.assertEqual(caps['memoryRead'], 'denied')
        self.assertEqual(caps['messaging'], 'available')
        self.assertEqual(caps['sessions'], 'pending')
        self.assertEqual(caps['reopen'], 'pending')
        self.assertEqual(caps['listener'], 'offline')

    def test_reopen_needs_another_instance_on_the_same_device(self):
        self.cap.begin(self.service, self.device, 'one', {'template': 'mcp'})
        self.cap.witness(self.service, self.device, 'one')
        self.cap.witness(self.service, {'id': 'b'}, 'two')
        with self.assertRaises(self.refusal):
            self.cap.finish(self.service, self.device, 'one', {})
        self.cap.witness(self.service, self.device, 'two')
        for source, extra in [('other', {}), ('one', {'verified': True})]:
            with self.assertRaises(self.refusal):
                self.cap.finish(self.service, self.device, source, extra)
        self.service.registry.save.assert_not_called()
        value = self.cap.finish(self.service, self.device, 'one', {})
        self.assertEqual(value['capabilities']['reopen'], 'verified')
        self.assertEqual(value['capabilities']['autonomous'], 'pending')
        with self.assertRaises(self.refusal):
            self.cap.finish(self.service, self.device, 'one', {})
        self.service.registry.save.assert_called_once()

    def test_stale_probe_cannot_confirm_an_account(self):
        self.cap.begin(self.service, self.device, 'one', {'template': 'codex'})
        self.service.probes121['a']['until'] = 0
        self.cap.witness(self.service, self.device, 'two')
        with self.assertRaises(self.refusal):
            self.cap.finish(self.service, self.device, 'one', {})
        self.service.registry.save.assert_not_called()

    def test_host_features_affect_only_the_checklist(self):
        checklist = self.cap.adaptation(self.cap.INTERFACES, ['archive-room'])
        self.assertTrue(any('isolation' in item for item in checklist))
        self.assertFalse(any('Map rooms' in item for item in checklist))
        checklist = self.cap.adaptation(self.cap.INTERFACES, ['exchange'])
        self.assertTrue(any('Map rooms' in item for item in checklist))
        self.assertFalse(any('isolation' in item for item in checklist))
        self.assertEqual(self.cap.report(self.service, self.device)['capabilities']['wake'], 'pending')


if __name__ == '__main__':
    unittest.main()
