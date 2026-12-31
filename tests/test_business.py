"""Portable tests of the message, task and memory-review implementations."""
# SPDX-License-Identifier: MPL-2.0

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
# These directories contribute to the same 'modules' namespace in a built copy.
sys.path[:0] = [str(ROOT / name) for name in (
    'platform', 'modules/messaging', 'modules/collaboration',
)]

from desktop import member_memory120 as memory
from desktop.bay_roster import LABELS
from desktop.errors import DeliveryError
from modules import collaboration, exchange


class Messaging(unittest.TestCase):
    def setUp(self):
        self.state = exchange.initial(formal=True)

    def call(self, sender, action, **args):
        return exchange.dispatch(self.state, sender, action, args)

    def test_quoted_context_is_complete_and_read_only(self):
        first = self.call('ink', 'send', room='yue', key='first-msg', text='返程画什么线？')
        other = self.call('yue', 'send', room='xi', key='other-msg', text='仅同组可见')
        text = '底图' * 900 + '\n返程画金色虚线。'
        reply = self.call('yue', 'send', room='ink', key='reply-msg',
                          text=text, reply_to=first['id'])
        before = deepcopy(self.state)
        summary = self.call('ink', 'lookup', query='金色虚线')['items']
        self.assertEqual([row['id'] for row in summary], [reply['id']])
        self.assertTrue(summary[0]['truncated'])
        self.assertNotIn('text', summary[0])
        rows = self.call('ink', 'lookup', id=reply['id'], radius=1)['items']
        self.assertEqual([row['id'] for row in rows], [first['id'], reply['id']])
        self.assertEqual(rows[1]['text'], text)
        self.assertEqual(rows[1]['reply_to'], first['id'])
        self.assertEqual(self.state, before)
        with self.assertRaises(DeliveryError):
            self.call('ink', 'lookup', id=other['id'])

    def test_delivery_replay_and_conflicting_request(self):
        request = dict(key='replay-key', room='yue', text='核对灯色')
        sent = self.call('ink', 'send', **request)
        replay = self.call('ink', 'send', **request)
        self.assertTrue(replay['duplicate'])
        self.assertEqual(replay['id'], sent['id'])
        self.assertEqual(self.call('ink', 'receipt', key=request['key'])['id'], sent['id'])
        self.assertFalse(self.call('xi', 'receipt', key=request['key'])['confirmed'])
        with self.assertRaises(DeliveryError) as conflict:
            self.call('ink', 'send', **dict(request, text='另一个内容'))
        self.assertEqual(conflict.exception.status, 409)
        self.assertEqual(self.call('yue', 'summary')['count'], 1)

    def test_private_observation_requires_owner_and_explicit_pair(self):
        msg = self.call('ink', 'send', room='yue', key='hello-msg', text='地图校对')
        room = 'dm:ink:yue'
        before = deepcopy(self.state)
        self.assertFalse(self.call('star', 'observe_lookup', query='地图')['found'])
        observed = self.call('star', 'observe_lookup', room=room, id=msg['id'])
        self.assertEqual(observed['items'][0]['actor'], 'ink')
        for op in ('lookup', 'observe_lookup'):
            with self.subTest(op=op), self.assertRaises(DeliveryError):
                self.call('xi', op, room=room, id=msg['id'])
        with self.assertRaises(DeliveryError):
            self.call('xi', 'lookup', owner=True)
        self.assertEqual(before, self.state)

    def test_group_join_and_removal_respect_message_boundaries(self):
        group = self.call('ink', 'group', key='new-group', mode='create',
                          name='制图小组', people=['yue'])['id']
        old = self.call('ink', 'send', key='old-thread', room=group, text='入群前')
        self.call('ink', 'group', mode='invite', key='join-group',
                  room=group, people=['xi'], revision=1)
        msg = self.call('yue', 'send', key='new-thread', room=group,
                        text='入群后', reply_to=old['id'])
        rows = self.call('xi', 'lookup', room=group, view='quote')['items']
        self.assertEqual([r['id'] for r in rows], [msg['id']])
        self.assertEqual(rows[0]['reply_to'], '')
        self.call('ink', 'group', mode='remove', key='leave-group',
                  room=group, peer='xi', revision=2)
        with self.assertRaises(DeliveryError):
            self.call('xi', 'lookup', room=group)
        self.assertFalse(self.call('xi', 'lookup', query='入群后')['found'])


class ProjectWork(unittest.TestCase):
    def call(self, actor, action, **args):
        return collaboration.dispatch(self.state, actor, action, args)

    def setUp(self):
        self.state = collaboration.initial(formal=True)
        self.project = self.call('ink', 'project', key='1' * 32,
                                 title='北岸地图', members=['yue'])['id']
        self.task = self.call('ink', 'create', project=self.project, key='2' * 32,
                              title='补充路线', text='标出返程路线',
                              assignee='yue', reviewer='ink')['id']

    def test_same_title_projects_retain_distinct_threads(self):
        other = self.call('ink', 'project', key='3' * 32,
                          title='北岸地图', members=['xi'])['id']
        self.assertNotEqual(self.project, other)
        self.call('ink', 'post', project=other, key='4' * 32, text='另一个项目')
        self.assertFalse(self.call('yue', 'lookup', query='另一个项目')['found'])
        with self.assertRaises(DeliveryError):
            self.call('yue', 'thread', project=other)
        with self.assertRaises(DeliveryError):
            self.call('xi', 'read', id=self.task)

    def test_only_the_assignee_can_accept_and_revisions_must_match(self):
        req = dict(id=self.task, key='3' * 32, rev=1)
        with self.assertRaises(DeliveryError):
            self.call('ink', 'accept', **req)
        self.call('yue', 'accept', **req)
        self.assertTrue(self.call('yue', 'accept', **req)['duplicate'])
        with self.assertRaises(DeliveryError) as conflict:
            self.call('yue', 'submit', key='4' * 32, id=self.task, rev=1, text='过期交付')
        self.assertEqual(conflict.exception.status, 409)
        self.assertEqual(self.call('yue', 'read', id=self.task)['rev'], 2)

    def test_revision_and_approval_preserve_both_deliveries(self):
        self.call('yue', 'accept', id=self.task, key='3' * 32, rev=1)
        self.call('yue', 'submit', id=self.task, key='4' * 32, rev=2, text='初稿')
        with self.assertRaises(DeliveryError):
            self.call('yue', 'approve', id=self.task, key='5' * 32, rev=3, text='自行复核')
        self.call('ink', 'return', id=self.task, key='6' * 32, rev=3, text='补图例')
        self.call('yue', 'submit', id=self.task, key='7' * 32, rev=4, text='修订稿')
        self.call('ink', 'approve', id=self.task, key='8' * 32, rev=5, text='图例通过')
        result = self.call('yue', 'lookup', project=self.project, view='quote')
        current = result['current']
        self.assertEqual(current['projects'][self.project]['progress'],
                         dict(total=1, done=1, review=0, active=0))
        self.assertEqual(current['tasks'][self.task]['review']['rev'], 6)
        self.assertEqual([r['text'] for r in result['items'] if r['op'] == 'submit'],
                         ['初稿', '修订稿'])


class MemoryReview(unittest.TestCase):
    """Use a read-only in-memory archive port. smoke_desktop exercises real storage."""

    def setUp(self):
        self.ref = dict(id='1' * 32, version='2' * 32)
        self.row = dict(self.ref, kind='原话', status='live', snippet='路线',
                        authors=['制图员'], title='返程路线', at=1)
        self.lines = [dict(who='制图员', text=text, when='19:17')
                      for text in ('去程画蓝色实线。', '返程画金色虚线。', '灯色待核对。')]
        bus = SimpleNamespace(supervisor=self, transit=SimpleNamespace(store=None),
                              _continuity=lambda: None)
        self.book = SimpleNamespace(bus=bus, data=memory._blank())

    def invoke(self, account, channel, request):
        self.assertEqual((account, channel), ('ink', 'desk'))
        if request['op'] == 'list':
            return dict(items=[self.row])
        self.assertEqual(request, dict(op='read', **self.ref))
        return dict(self.row, selected=self.row['version'], selected_status='live',
                    related=[], lines=self.lines)

    def view(self, actor):
        return memory._View(self.book, actor, 'ink', binding=None, lease=None)

    def test_owner_sees_the_exact_line_and_context(self):
        owner = self.view('star')
        hit = owner.dialogs(dict(query='金色虚线'))['items'][0]
        self.assertEqual(hit['index'], 1)
        rows = owner.dialog(self.ref)['items']
        self.assertEqual([line['text'] for line in rows], [line['text'] for line in self.lines])
        self.assertEqual(rows[1]['when'], '19:17')
        self.row['status'] = 'paused'
        self.assertFalse(self.view('star').dialogs({})['items'])

    def test_reviewer_needs_a_matching_version_of_the_archived_dialog(self):
        self.assertFalse(self.view('yue').dialogs({})['items'])
        with self.assertRaises(DeliveryError):
            self.view('yue').dialog(self.ref)
        self.book.data['dialogs'] = [dict(self.ref, viewer='yue', account='ink', at=1)]
        self.assertEqual(self.view('yue').dialog(self.ref)['total'], 3)
        self.assertFalse(self.view('xi').dialogs({})['items'])
        self.row['version'] = '3' * 32
        self.assertFalse(self.view('yue').dialogs({})['items'])

    def test_a_grant_needs_an_owner_audit_event_and_cannot_be_restored_portably(self):
        state = self.book.data
        grant = dict(viewer='yue', account='ink', at=1)
        state['grants'].append(grant)
        with self.assertRaises(ValueError):
            memory.validate(state, LABELS)
        state['audit'].append(dict(grant, action='grant', actor='star'))
        memory.validate(state, LABELS)
        with self.assertRaises(ValueError):
            memory.validate(state, LABELS, portable=True)
