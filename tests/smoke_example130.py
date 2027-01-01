"""Opt-in example workspace checks. Run on Windows against a fresh extracted build."""
# SPDX-License-Identifier: MPL-2.0
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_desktop import Distribution, PACKAGES, STORE_MODULES


class Example(Distribution):
    def example(self, lang=None):
        body = dict(op='example130', action='status')
        if lang:
            body.update(action='create', lang=lang, confirm=True)
        return self.server.page('star', body)

    def verify_content(self, created, lang):
        title = 'Sample · North Shore map' if lang == 'en' else '示例 · 北岸地图'
        quote = 'dashed gold line' if lang == 'en' else '金色虚线'
        self.assertEqual((created['state'], created['lang'], created['title']), ('complete', lang, title))
        hit = self.memory('star', 'dialogs', account='ink', query=quote)
        self.assertEqual((hit['total'],hit['items'][0]['index']), (1, 3))
        hit = hit['items'][0]
        doc = self.memory('star', 'dialog', account='ink', id=hit['id'], version=hit['version'])
        self.assertEqual(doc['items'][3]['when'], '19:17')
        self.assertIn(quote, doc['items'][3]['text'])
        notes = self.server.page('ink', dict(op='resume', topic=title))
        self.assertEqual(len(notes['next_steps']), 1)
        self.assertEqual(notes['decisions'][0]['source']['id'], hit['id'])
        self.assertEqual(len(self.server.page('star', dict(op='resume', topic=title))['next_steps']), 1)
        messages = self.talk('star', 'room', room=created['room'])['messages']
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[1]['reply_to'], messages[0]['id'])
        self.assertEqual(messages[1]['text'], doc['items'][3]['text'])
        self.assertEqual(self.talk('star', 'room', room='all')['messages'], [])
        board = self.work('star', 'board')
        self.assertEqual([p['id'] for p in board['projects']], [created['project']])
        self.assertEqual(sorted(x['status'] for x in board['tasks']), ['active','done'])
        for task in board['tasks']:
            self.assertEqual(len(task['criteria']), 3)
            results = [event['checks'] for event in task['history'] if event['op'] == 'approve']
            self.assertEqual(results, [[True]*3] if task['status']=='done' else [])
        page = self.work('star', 'thread', project=created['project'])
        self.assertEqual(page['progress'], dict(total=2, done=1, active=1, review=0))
        self.assertEqual([x['op'] for x in page['items']].count('approve'), 1)
        self.assertFalse(self.work('xi', 'board')['projects'])

    def boundaries(self):
        from desktop.errors import DeliveryError
        from desktop.worker import Rejected
        from desktop.example130 import page
        call = dict(op='example130', action='create', lang='en', confirm=True)
        for alias in ('ink', 'xi', 'yue'):
            with self.assertRaises(DeliveryError):
                self.server.page(alias, call)
        with patch.object(self.server, 'formal', True):
            with self.assertRaises(DeliveryError):
                self.server.page('star', call)
        with patch.object(self.server.bus.base, 'formal', True):
            with self.assertRaises(DeliveryError):
                page(self.server, 'star', call)
        for changes in [dict(lang='xx'), dict(confirm=1), dict(confirm=False),
                        dict(text='not a fixture'), dict(actor='yue'), dict(fixture=True)]:
            with self.assertRaises(DeliveryError):
                self.server.page('star', dict(call, **changes))
        from desktop import first130
        from types import SimpleNamespace
        state=dict(op='first130',action='status')
        for alias in ('ink','xi','yue'):
            with self.assertRaises(DeliveryError):
                self.server.page(alias,state)
        with patch.object(self.server,'locked14',True), self.assertRaises(DeliveryError):
            self.server.page('star',state)
        current = self.server.page('star', state)
        self.assertEqual(current['missing'], [])
        self.assertEqual(current['demoAvailable'], current['first'])
        self.assertEqual(tuple(first130.biz.IDS), tuple(PACKAGES))
        demo = dict(op='first130', action='demo_install', confirm=True)
        def denied(status, actor='star', request=demo):
            with self.assertRaises(DeliveryError) as caught:
                self.server.page(actor, request)
            self.assertEqual(caught.exception.status, status)

        for alias in ('ink', 'xi', 'yue'):
            denied(403, alias)
        for obj, flag in ((self.server, 'locked14'), (self.server, 'formal'),
                          (self.server.bus.base, 'formal')):
            with patch.object(obj, flag, True):
                denied(403)
        for invalid in (dict(confirm=False), dict(confirm=1), dict(missing=[]), dict(lang='en')):
            denied(400, request=dict(demo, **invalid))
        denied(400, request=dict(op='first130', action='demo_install'))
        # The initial installer must not run again after the first commit.
        denied(409)
        self.assertEqual(self.server.page('star', state)['states'], current['states'])
        # Even all-uninstalled is not a fresh catalog. Never resurrect a
        # deliberately removed package via an old window's Try demo button.
        removed = dict(items=[dict(id=mid, status='uninstalled') for mid in PACKAGES])
        with patch.object(self.server.bus.manuals, 'page', return_value=removed) as catalog_call:
            denied(409)
            catalog_call.assert_called_once_with('star', {'action':'list'})
        print('PASS Try demo rejects non-owners, formal or locked workspaces, malformed and stale requests')
        observed=[]
        def fake_bundle(mid):
            if mid=='memory':
                raise DeliveryError(409,'missing media')
            return mid

        def catalog(alias, request):
            observed.append(request['action'])
            if request['action']=='list':
                return {'items':[]}
            return dict(item=dict(id=request['data'],version=first130.BUNDLE_VERSIONS[request['data']]),
                        operation='install',stamp='check')
        with patch.object(first130,'_bundle',fake_bundle), self.assertRaises(DeliveryError):
            first130._install(SimpleNamespace(page=catalog,lock=self.server.bus.manuals.lock),
                              list(first130.biz.IDS))
        self.assertEqual(observed,['list','inspect','inspect','inspect'])
        print('PASS locked/non-owner guide access rejected and a missing final pack prevents all installs')
        worker = self.server.bus.supervisor.worker
        payload = dict(action='create', lang='en')
        with self.assertRaises(Rejected):
            worker.request('star','example130',dict(payload, text='not a fixture'))
        with self.assertRaises(Rejected):
            worker.request('star','desk',call)
        with patch.object(worker, 'label_for', lambda _: 'Owner'):
            with self.assertRaises(Rejected):
                worker.request('star','example130',payload)
        port = self.server.bus.bind('ink')
        try:
            for mid in STORE_MODULES:
                with self.assertRaises(DeliveryError):
                    port.call(dict(api=1, target=mid, method='example130', arguments=payload))
        finally:
            port.close()
        # A legacy combined archive can expose memory without a Memory install.
        store = self.server.bus.supervisor
        self.assertTrue(store.available('memory'))
        with patch.object(store.parts['memory'], 'recorded', False):
            self.assertEqual(self.example('en')['missing'], ['memory'])
        self.assertEqual(self.example()['state'], 'ready')
        self.assertFalse(self.work('star','board')['projects'])
        print('PASS no automatic data, no formal or non-owner creation, fixed input only')

    def check_disabled(self):
        from desktop.locales130 import active

        bus = self.server.bus
        for mid in PACKAGES:
            self.server.page('star', dict(op='module_control', id=mid, action='disable'))
            if mid in STORE_MODULES:
                self.wait_store(bus, set(STORE_MODULES) - {mid})
            for lang in (None, 'zh-CN'):
                state = self.example(lang)
                self.assertEqual((state['state'], state['missing']), ('modules', [mid]))
            result = self.server.page('star', dict(op='first130', action='install',
                                                   confirm=True, missing=[]))
            self.assertEqual((result['installed'], result['states'][mid]), ([], 'disabled'))
            self.assertNotIn(mid, active(bus))
            self.server.page('star', dict(op='module_control', id=mid, action='enable'))
            if mid in STORE_MODULES:
                self.wait_store(bus)
            self.assertIn(mid, active(bus))
            self.assertFalse(self.work('star', 'board')['projects'])
            self.assertEqual(self.example()['state'], 'ready')
        print('PASS disabling any of the four modules blocks the sample and detaches its translations')

    def check_reinstall(self, module):
        from desktop.locales130 import active

        bus = self.server.bus
        book = bus.manuals
        current = next(m for m in book.page('star', dict(action='list'))['items'] if m['id'] == module)
        book.page('star', dict(action='uninstall', id=module, stamp=current['stamp']))
        if module in STORE_MODULES:
            self.wait_store(bus, set(STORE_MODULES) - {module})
        self.assertNotIn(module, active(bus))
        guide = dict(op='bay_help', section='mod-' + module)
        self.assertNotIn('en', self.server.page('star', guide)['article'])
        plan = self.server.page('star', dict(op='first130', action='status'))
        self.assertEqual(plan['missing'], [module])
        self.assertFalse(plan['first'])
        self.assertEqual(self.example('en')['missing'], [module])
        added = self.server.page('star', dict(op='first130', action='install',
                                               missing=[module], confirm=True))
        self.assertEqual(added['installed'], [module])
        if module in STORE_MODULES:
            self.wait_store(bus)
        self.assertIn(module, active(bus))
        article = self.server.page('star', guide)['article']
        self.assertIn(article['title'], article['en'])
        sample = self.example('en')
        self.assertTrue(sample['duplicate'])
        self.verify_content(sample, 'en')

    def runTest(self):
        from desktop.example130 import _Sample
        from desktop.errors import DeliveryError
        parent = self.root / 'checks'
        parent.mkdir(exist_ok=True)
        self.home = parent / 'sample-zh'
        with self.session(first=True):
            self.boundaries()
            self.check_disabled()
            original = _Sample.work

            def interrupted(plan, actor, action, **kwargs):
                result = original(plan, actor, action, **kwargs)
                if action == 'submit':
                    raise DeliveryError(503, 'synthetic missing response')
                return result

            with patch.object(_Sample, 'work', interrupted), self.assertRaises(DeliveryError):
                self.example('zh-CN')
            self.assertEqual(self.example()['state'], 'partial')
            print('PASS disabled module refuses writes, partial sample retained after lost response')
        with self.session(first=False):
            created = self.example('en')
            self.verify_content(created, 'zh-CN')
            self.assertTrue(self.example('en')['duplicate'])
            print('PASS recovery in original language, project progress and quoted original')
        with self.session(first=False):
            self.verify_content(self.example('zh-CN'), 'zh-CN')
            item = self.server.page('star', dict(op='list'))['items'][0]
            self.server.page('star', dict(op='finish', id=item['id'], etag=item['etag'], key='f'*32))
            self.assertTrue(self.example('en')['duplicate'])
            self.assertEqual(self.server.page('star', dict(op='read', id=item['id']))['status'], 'done')
            print('PASS completed sample survives restart and user changes are preserved')
        self.home = parent / 'sample-en'
        with self.session(first=True):
            self.verify_content(self.example('en'), 'en')
            print('PASS English walkthrough, two tasks, one reviewed and one active')
            self.check_reinstall('exchange')
            self.check_reinstall('memory')
            print('PASS uninstall drops translations, one-click reinstall restores current guide and retained data')
        self.home = parent / 'nonempty'
        with self.session(first=True):
            row = self.server.page('yue', dict(op='create', key='a'*32, kind='笔记',
                                               title='Sample', text='Unrelated synthetic note'))
            self.assertEqual(self.example('en')['state'], 'occupied')
            self.assertFalse(self.work('star','board')['projects'])
            self.assertFalse(self.talk('star','room',room='all')['messages'])
            self.assertEqual(self.server.page('yue',dict(op='read', id=row['id']))['text'],
                             'Unrelated synthetic note')
            print('PASS an occupied synthetic desktop remains unchanged')


def run_copy():
    app = Path.cwd()
    if (app.name != 'app' or not app.parent.name.startswith('bay-example-')
            or Path(sys.executable) != app / 'core/app/runtime/python.exe'
            or Path(os.environ['TEMP']) != app.parent / 'tmp'):
        raise RuntimeError('The child must run in a temporary copy')
    sys.path.insert(0, str(app))
    test = Example()
    test.root = app
    test.debug()


def main():
    from native_smoke import stage
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', required=True, type=Path)
    source = Path(os.path.abspath(parser.parse_args().dist))
    temp = Path(os.environ['TEMP']).absolute()
    if (source.resolve(strict=True) != source or temp.resolve(strict=True) != temp
            or source == temp or source in temp.parents):
        parser.error('Use a new distribution and a separate local TEMP directory')
    with TemporaryDirectory(prefix='bay-example-', dir=temp) as scratch:
        root = Path(scratch)
        app = root / 'app'
        stage(source, app)
        env = {k: os.environ[k] for k in ('SystemRoot','SystemDrive','WINDIR') if k in os.environ}
        env['PATH'] = str(Path(env['SystemRoot']) / 'System32')
        for key, name in [('TEMP', 'tmp'), ('TMP', 'tmp'), ('USERPROFILE', 'profile'),
                          ('APPDATA', 'profile/Roaming'), ('LOCALAPPDATA', 'profile/Local')]:
            directory = root / name
            directory.mkdir(parents=True, exist_ok=True)
            env[key] = str(directory)
        subprocess.run([str(app / 'core/app/runtime/python.exe'), '-IBu', '-X', 'utf8',
                        str(Path(__file__).resolve()), '--run-copy'], cwd=app, env=env,
                       stdin=subprocess.DEVNULL, check=True, timeout=510)
    print('PASS temporary demonstration removed')


if __name__ == '__main__':
    if sys.argv[1:] == ['--run-copy']:
        run_copy()
    else:
        main()
