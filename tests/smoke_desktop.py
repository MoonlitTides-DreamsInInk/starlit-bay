"""Run synthetic Windows business flows against a disposable copy of a distribution."""
# SPDX-License-Identifier: MPL-2.0

import argparse
from base64 import b64encode
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


def initialize_transcript(server, root):
    """Only the test can create this synthetic transcript. Normal UI requests cannot."""
    from desktop.business110 import load_payload
    from desktop.payload110 import _Bundle

    raw = (root / 'packages' / '档案室.hxwmod').read_bytes()
    finder = _Bundle(load_payload(raw, 'archive-room'))
    sys.meta_path.insert(0, finder)
    try:
        from records import Archive

        archive = Archive(server.bus.base.member('ink'))
        try:
            request = dict(op='create', kind='原话', key='a' * 32, title='返程路线',
                           lines=[dict(who='制图员', when='19:16', text='回程用什么线？'),
                                  dict(who='领航员', when='19:17', text='回程用金色虚线。')])
            return archive.execute(request, fixture=True)['id']
        finally:
            archive.index.close()
    finally:
        sys.meta_path.remove(finder)


class Distribution(unittest.TestCase):
    @contextmanager
    def session(self, first):
        from desktop.bus import Bus
        from desktop.foundation import open_base, check_stopped
        from desktop.gateway import serve
        from desktop.host import verify

        verify()
        self.assertEqual((self.home / '独立示例库').exists(), not first)
        with open_base(self.home) as base:
            self.assertFalse(base.formal)
            bus = Bus(base, self.home)
            try:
                bus.start(first)
                if first:
                    for name in ('档案室', '交流', '协作'):
                        raw = (self.root / 'packages' / (name + '.hxwmod')).read_bytes()
                        data = b64encode(raw).decode('ascii')
                        preview = bus.manuals.page('star', dict(action='inspect', data=data))
                        self.assertEqual(preview['operation'], 'install')
                        bus.manuals.page('star', dict(action='install', data=data,
                                                      stamp=preview['stamp']))
                if bus.supervisor.start_job:
                    bus.supervisor.start_job.join(100)
                self.assertTrue(bus.supervisor.online, bus.supervisor.status)
                self.assertEqual({k: v.status for k, v in bus.suite.slots.items()},
                                 dict(exchange='enabled', collaboration='enabled'))
                with serve(bus) as server:
                    self.assertFalse(server.formal)
                    self.assertEqual(server.server_address[0], '127.0.0.1')
                    self.server = server
                    yield
            finally:
                bus.close()
        self.assertTrue(check_stopped(self.home))

    def memory(self, actor, action, **args):
        return self.server.page(actor, dict(op='member_memory120', action=action, args=args))

    def talk(self, actor, action, **args):
        return self.server.page(actor, dict(op='suite', module='exchange',
                                            action=action, args=args))

    def work(self, actor, action, **args):
        return self.server.page(actor, dict(op='suite', module='collaboration',
                                            action=action, args=args))

    def check_archive(self):
        from desktop.errors import DeliveryError

        transcript = initialize_transcript(self.server, self.root)
        found = self.memory('star', 'dialogs', account='ink', query='金色虚线')
        self.assertEqual(found['total'], 1)
        hit = found['items'][0]
        self.assertEqual((hit['id'], hit['index']), (transcript, 1))
        ref = dict(id=transcript, version=hit['version'], account='ink')
        doc = self.memory('star', 'dialog', **ref)
        self.assertEqual((doc['items'][1]['when'], doc['items'][1]['text']),
                         ('19:17', '回程用金色虚线。'))
        with self.assertRaises(DeliveryError):
            self.memory('yue', 'dialog', **ref)
        with self.assertRaises(DeliveryError):
            self.memory('star', 'edit', **ref)
        self.memory('star', 'grant', viewer='yue', account='ink')
        self.assertEqual(self.memory('yue', 'dialogs', account='ink')['total'], 0)
        self.memory('ink', 'share', id=transcript, version=hit['version'],
                    mode='grant', viewer='yue')
        self.assertEqual(self.memory('yue', 'dialog', **ref)['items'], doc['items'])
        self.memory('star', 'revoke', viewer='yue', account='ink')
        with self.assertRaises(DeliveryError):
            self.memory('yue', 'dialog', **ref)
        self.assertIn('dialog', [r['action'] for r in self.memory('ink', 'audit')['items']])
        return ref

    def check_correction(self, transcript):
        from desktop.errors import DeliveryError

        src = dict(id=transcript['id'], version=transcript['version'], index=1)
        rid = self.server.page('ink', dict(op='create', kind='约定', key='b' * 32,
                                           title='返程颜色', source=src, text='回程用蓝色虚线。'))['id']
        record = dict(id=rid, account='ink')
        original = self.memory('star', 'read', **record)
        self.assertEqual(self.memory('star', 'source', **record, version=original['version'])['text'],
                         '回程用金色虚线。')
        suggestion = self.memory('star', 'suggest', **record, key='c' * 32,
                                 version=original['version'], reason='核对第 2 句原话',
                                 text='回程用金色虚线。')
        self.assertEqual(self.memory('star', 'read', **record)['text'], '回程用蓝色虚线。')
        decision = dict(id=suggestion['id'], decision='accept', explanation='已对照原话')
        for actor in ('star', 'yue'):
            with self.assertRaises(DeliveryError):
                self.memory(actor, 'decide', **decision)
        result = self.memory('ink', 'decide', **decision)
        self.assertEqual(result['status'], 'accepted')
        self.assertNotEqual(result['resultVersion'], original['version'])
        self.assertEqual(self.memory('star', 'read', **record, version=original['version'])['text'],
                         original['text'])
        return record

    def check_project(self):
        from desktop.errors import DeliveryError

        request = dict(key='route-request', room='yue', text='请补充返程路线。')
        message = self.talk('ink', 'send', **request)['id']
        self.assertTrue(self.talk('ink', 'send', **request)['duplicate'])
        self.assertEqual(self.talk('ink', 'receipt', key=request['key'])['id'], message)
        with self.assertRaises(DeliveryError):
            self.talk('xi', 'read', id=message)
        project = self.work('ink', 'project', key='1' * 32,
                            title='北岸地图', members=['yue'])['id']
        task = self.work('ink', 'create', key='2' * 32, project=project,
                         title='绘制航线', text='按图例修订', assignee='yue',
                         reviewer='ink', source_id=message)['id']
        with self.assertRaises(DeliveryError):
            self.work('xi', 'read', id=task)
        self.work('yue', 'accept', key='3' * 32, rev=1, id=task)
        self.work('yue', 'submit', key='4' * 32, rev=2, id=task, text='已补金色虚线。')
        note = dict(id=task, key='handoff-key', kind='笔记', title='复核纪要', text='路线图例一致。')
        with self.assertRaises(DeliveryError):
            self.work('ink', 'handoff', **note)
        self.work('ink', 'approve', key='5' * 32, rev=3, id=task, text='图例通过')
        result = self.work('ink', 'handoff', **note)
        self.assertTrue(result['confirmed'])
        return message, project, task, result['id']

    def runTest(self):
        from desktop.errors import DeliveryError

        self.home = self.root / 'checks' / 'tests-public'
        self.home.parent.mkdir(exist_ok=True)
        self.assertFalse(os.path.lexists(self.home))
        with self.session(first=True):
            print('PASS fresh synthetic base and three module installations')
            from desktop.clients17 import deliver, PACKS
            inbox = self.server.bay18.page('star',dict(action='wake_list'))
            self.assertIsInstance(inbox['enabled'], bool)
            self.assertIn('members',inbox)
            with self.assertRaises(DeliveryError):
                self.server.bay18.page('star',dict(action='demo_prepare'))
            for key in ('codex','dsh','sdk'):
                request = dict(op='clients17',action='export',id=key)
                first = deliver(self.home,request)
                self.assertFalse(first['reused'])
                self.assertTrue(deliver(self.home,request)['reused'])
                output = self.home / '客户端下载' / PACKS[key]['file']
                self.assertEqual(Path(first['path']), output)
                output.write_bytes(b'synthetic conflict')
                with self.assertRaises(DeliveryError):
                    deliver(self.home,request)
                self.assertEqual(output.read_bytes(),b'synthetic conflict')
                output.unlink()
            print('PASS public inbox status, client export, repeat and conflict protection')
            transcript = self.check_archive()
            record = self.check_correction(transcript)
            print('PASS archived quote, reviewer isolation, audit and member correction')
            message, project, task, note = self.check_project()
            print('PASS message receipt, project assignment, review and archive handoff')
        with self.session(first=False):
            with self.assertRaises(DeliveryError):
                self.memory('yue', 'dialog', **transcript)
            corrected = self.memory('star', 'read', **record)
            self.assertEqual(corrected['text'], '回程用金色虚线。')
            self.assertGreaterEqual(len(corrected['history']), 2)
            self.assertEqual(self.talk('yue', 'read', id=message)['text'], '请补充返程路线。')
            self.assertEqual(self.work('yue', 'read', id=task)['status'], 'done')
            current = self.work('yue', 'lookup', project=project)['current']
            self.assertEqual(current['projects'][project]['progress']['done'], 1)
            row = self.server.page('ink', dict(op='read', id=note))
            self.assertEqual(row['text'], '路线图例一致。')
        print('PASS clean stop, restart, persistence and revocation')


def run_copy():
    app = Path.cwd()
    if (app.name != 'app' or not app.parent.name.startswith('bay-')
            or Path(sys.executable) != app / 'core/app/runtime/python.exe'
            or Path(os.environ['TEMP']) != app.parent / 'tmp'):
        raise RuntimeError('The child must run in a temporary copy')
    sys.path.insert(0, str(app))
    test = Distribution()
    test.root = app
    test.debug()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', required=True, type=Path, help='Fresh unpacked demo')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('The distribution check requires Windows')
    script = Path(__file__).resolve()
    sys.path.insert(0, str(script.parent))
    from native_smoke import stage

    source = Path(os.path.abspath(args.dist))
    temp = Path(os.environ['TEMP']).absolute()
    if source.resolve(strict=True) != source or temp.resolve(strict=True) != temp:
        parser.error('Use local, non-redirected directories')
    if source == temp or source in temp.parents:
        parser.error('TEMP must be outside the distribution')
    with TemporaryDirectory(prefix='bay-', dir=temp) as scratch:
        work = Path(scratch)
        app = work / 'app'
        stage(source, app)
        env = {k: os.environ[k] for k in ('SystemRoot', 'SystemDrive', 'WINDIR') if k in os.environ}
        env['PATH'] = str(Path(env['SystemRoot']) / 'System32')
        for key, name in [('TEMP', 'tmp'), ('TMP', 'tmp'), ('USERPROFILE', 'profile'),
                          ('APPDATA', 'profile/Roaming'), ('LOCALAPPDATA', 'profile/Local')]:
            directory = work / name
            directory.mkdir(parents=True, exist_ok=True)
            env[key] = str(directory)
        subprocess.run([str(app / 'core/app/runtime/python.exe'), '-IBu', '-X', 'utf8',
                        str(script), '--run-copy'], cwd=app, env=env, check=True, timeout=420)
    print('PASS disposable copy removed')


if __name__ == '__main__':
    if sys.argv[1:] == ['--run-copy']:
        run_copy()
    else:
        main()
