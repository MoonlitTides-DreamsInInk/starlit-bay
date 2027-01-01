"""Exercise the device registry without a Windows profile, a model, or a listener."""
# SPDX-License-Identifier: MPL-2.0
from pathlib import Path
import sys
from types import SimpleNamespace
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'platform'))
try:
    from desktop import connector_registry142 as registry
    from desktop.errors import DeliveryError
finally:
    sys.path.pop(0)


class RegistryFixture:
    def __init__(self):
        self.rows = {device: dict(id=device, account='member', scopes=['exchange'],
                                  connector142=dict(template=host, version=registry.LATEST))
                     for device, host in [('first', 'codex'), ('second', 'dsh')]}
        self.save(dict(devices=self.rows))
        self.disabled = set()
        self.managed142, self.receivers143, self.test142 = {}, {}, {}
        self.diagnostics144 = {}
        self.wake = SimpleNamespace(instances=set(), get=lambda account: {}, mode=lambda row: 'online',
                                    counts={}, cool={})
        slot = SimpleNamespace(status='enabled')
        self.bus = SimpleNamespace(suite=SimpleNamespace(slots={'exchange': slot}))

    def _active(self, key):
        return key not in self.disabled

    def save(self, data):
        self.registry = SimpleNamespace(data=data, save=self.save)
        self.rows = data['devices']

    def change(self, action):
        return registry.owner(self, dict(id='first', action=action))

    def attach(self, device):
        self.receivers143[device] = ('driver', time.monotonic()+20)
        self.wake.instances.add((device, 'driver'))


class ReceivePolicy(unittest.TestCase):
    def setUp(self):
        self.site = RegistryFixture()

    def test_opt_in_is_per_device_and_never_enables_a_model(self):
        s = self.site
        for row in s.rows.values():
            self.assertTrue(registry.eligible(row))
            self.assertFalse(registry.active(s, row))
        summary = s.change('allow_receive')
        self.assertEqual(summary['reception'],
                         dict(eligible=True, allowed=True, attached=False, model=False))
        self.assertTrue(registry.active(s, s.rows['first']))
        self.assertFalse(registry.active(s, s.rows['second']))
        s.disabled.add('first')
        self.assertFalse(registry.active(s, s.rows['first']))

    def test_revocation_detaches_only_the_named_device(self):
        s = self.site
        s.change('allow_receive')
        registry.owner(s, dict(id='second', action='allow_receive'))
        for device in s.rows:
            s.attach(device)
        s.change('stop_receive')
        self.assertFalse(registry.attached(s, s.rows['first']))
        self.assertFalse(registry.active(s, s.rows['first']))
        self.assertTrue(registry.attached(s, s.rows['second'], 'driver'))
        self.assertEqual(s.wake.instances, {('second', 'driver')})

    def test_observer_generic_and_missing_scope_cannot_activate(self):
        for template, version, scopes in [('mcp', registry.LATEST, ['exchange']),
                                          ('dsh', registry.OBSERVER, ['collaboration']),
                                          ('codex', registry.LATEST, ['archive-room'])]:
            with self.subTest(template=template, version=version, scopes=scopes):
                row = self.site.rows['first']
                row.update(scopes=scopes, connector142=dict(template=template, version=version))
                with self.assertRaises(DeliveryError):
                    self.site.change('allow_receive')
                self.assertNotIn('native143', row['connector142'])
        # The maintenance-only MCP can now be prepared, but cannot receive.
        registry.validate(dict(template='mcp', version=registry.GENERIC_RELEASE, action='prepare'))
        with self.assertRaises(DeliveryError):
            registry.validate(dict(template='mcp', version=registry.PREVIOUS, action='prepare'))

    def test_pause_and_expiration_require_a_fresh_attachment(self):
        s = self.site
        s.change('allow_receive')
        s.attach('first')
        self.assertTrue(s.change('pause')['paused'])
        self.assertFalse(registry.active(s, s.rows['first']))
        self.assertFalse(s.change('resume')['reception']['attached'])
        s.receivers143['first'] = ('old', time.monotonic()-1)
        self.assertFalse(registry.attached(s, s.rows['first']))
        s.attach('first')
        self.assertFalse(registry.attached(s, s.rows['first'], 'old'))

    def test_rollback_target_must_be_the_previous_device_version(self):
        device = dict(previous=registry.BASE, staged=registry.LATEST)
        with self.assertRaises(DeliveryError):
            registry.target(device, registry.BASE, 'rollback')
        registry.target(dict(previous=registry.BASE), registry.BASE, 'rollback')
        registry.target(device, registry.LATEST, 'activate')
        with self.assertRaises(DeliveryError):
            registry.target(device, registry.OBSERVER, 'rollback')
        with self.assertRaises(DeliveryError):
            registry.target(device, registry.BASE, 'activate')

    def test_reading_a_device_notice_does_not_change_grants(self):
        s = self.site
        row = s.rows['first']
        token = registry.notice(s, row)
        self.assertNotEqual(token, registry.notice(s, s.rows['second']))
        row['connector142']['seen'] = token
        self.assertFalse(registry.summary(s, row)['unread'])
        self.assertTrue(s.change('notify')['unread'])
        self.assertFalse(registry.active(s, s.rows['first']))


if __name__ == '__main__':
    unittest.main()
