"""Per-device evidence. Diagnostics never store a prompt, answer, token or native thread id."""
# SPDX-License-Identifier: MPL-2.0
import time
from .errors import require
from . import wake120

FAULTS = ('quota', 'rate_limit', 'session_busy', 'host_error', 'unconfirmed')
REASONS = (*FAULTS, 'reconciling', 'conflict', 'denied', 'needs_upgrade')

def report(service, d, args):
    # The caller has already verified an active device and its live receiver.
    require(set(args) == {'reason'} and args['reason'] in REASONS, 400)
    service.diagnostics144[d['id']] = (int(time.time()), args['reason'])
    return dict(ok=True)

def confirmed(data, account, flight, outcome, ref, now):
    """Save evidence in the SAME registry commit as the final receipt."""
    if outcome == 'skipped' and not flight.get('silent144'):
        return
    d = data.get('devices', {}).get(flight.get('device'))
    if not d or d.get('account') != account or not flight.get('routed'):
        return
    h = d.setdefault('health144', {})
    h['at'] = now
    h['wake'] = True
    if flight.get('session144'):
        h['session'] = True
    if ref:
        h['return'] = True
        if flight['kind'] == 'dm':
            h['dm'] = True

def summary(service, d):
    from . import connector_registry142 as registry
    c = registry.get(d)
    row = service.wake.get(d['account'])
    mode = service.wake.mode(row)
    allowed = registry.active(service, d)
    connected = allowed and registry.attached(service, d)
    h = d.get('health144', {})
    at = h.get('at', 0)
    checks = {k: ('ok' if h.get(k) else 'pending') for k in ('dm','session','wake','return')}
    checks['online'] = 'ok' if connected else 'offline'
    reason = ''
    f = row.get('flight')
    ours = f and f['device'] == d['id']
    if not service._active(d['id']) or c.get('paused') or (mode != 'online' and not row.get('fresh')):
        reason = 'busy' if mode == 'busy' else 'paused'
        checks['online'] = 'paused'
    elif not allowed:
        reason = 'disabled'
        checks['online'] = 'blocked'
    elif not connected:
        reason = 'offline'
    if ours and service.wake._held(f) and allowed and mode == 'online':
        reason = service.wake.summary(d['account'])['reason144'] or 'unconfirmed'
        at = max(at, f.get('updated144', 0))
        checks['return' if f.get('session144') else 'wake'] = 'blocked'
    elif connected and not reason:
        when, detail = service.diagnostics144.get(d['id'], (0, ''))
        if when > at and time.time() - when < 60:
            reason = detail
            at = when
        elif not f and service.wake.counts.get(d['account']):
            limits = wake120.Limits(row, service.wake.policy, int(time.time()))
            if limits.wait:
                reason = 'budget'
            elif service.wake.cool.get(d['account'], 0) > time.time():
                reason = 'cooldown'
    if reason and reason not in ('busy', 'paused', 'budget', 'cooldown'):
        checks['wake'] = 'blocked' if reason not in ('offline', 'reconciling') else 'pending'
    return dict(checks=checks, reason=reason, at=at)
