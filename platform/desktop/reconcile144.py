"""Durable delivery fence for bay.receive/2, invoked under Accounts.lock.

The first possible native side effect is after bind. A sender that lost a
receipt beyond that point may inspect that same turn, never create another one.
Only routing and response digests enter the protected account registry.
"""
# SPDX-License-Identifier: MPL-2.0
import hashlib
import re
import secrets
import time
from . import connector_registry142 as reg, health144, wake120
from .errors import DeliveryError, require
from .device18 import blob

TOOLS = ('receiver144_bind', 'receiver144_defer', 'receiver144_result')
DELAYS = (2, 5, 15, 45)
STOP = ('quota', 'conflict', 'denied', 'needs_upgrade')

def digest(text, handoff):
    return hashlib.sha256(blob([text, handoff])).hexdigest()

def session_digest(route):
    return hashlib.sha256(blob([route[k] for k in
        ('account', 'host', 'identity', 'key', 'room', 'session', 'event')])).hexdigest()

def granted(wake, d, instance):
    c = reg.get(d)
    return (c.get('version') in reg.RECOVERABLE and reg.active(wake.ac, d)
            and reg.attached(wake.ac, d, instance))

def mark(f, d):
    f.update(v144=True, generation144=d['generation'], consent144=reg.get(d).get('consent144', 0),
             attempts144=0, updated144=int(time.time()))

def valid_device(wake, d, instance, f):
    return (granted(wake, d, instance) and f.get('v144') is True
            and f.get('device') == d['id'] and f['host'] == reg.get(d)['template']
            and f.get('generation144') == d['generation']
            and f.get('consent144') == reg.get(d).get('consent144', 0))

def reject(wake, d, instance, f, reason):
    # Record a terminal outcome only for the device owning this attempt.
    # A second device must never change the first one's recovery options.
    if valid_device(wake, d, instance, f) and f.get('reason144') != reason:
        wake.save(d['account'], flight=dict(f, reason144=reason, updated144=int(time.time()), until=0))
    return dict(state='held', reason=reason)

def resume(wake, d, instance, lease, f):
    """No fallback to a new turn, account or device after a host interruption."""
    if not valid_device(wake, d, instance, f):
        return dict(state='held', reason='denied')
    a = d['account']
    now = int(time.time())
    reason = f.get('reason144', 'reconciling')
    tries = f['attempts144']
    if reason in STOP or tries >= len(DELAYS):
        return dict(state='held', reason=reason if reason != 'reconciling' else 'unconfirmed')
    wait = f.get('retry144', 0) - now
    if wait > 0:
        return dict(state='reconciling', reason=reason, retryAfter=wait)
    source = f['source']
    if source not in lease.parts:
        return reject(wake, d, instance, f, 'denied')
    try:
        event = next((e for e in wake.events(lease, a, source)
                      if e['id'] == f['id'] and e['room'] == f['room']), None)
        if event is None:
            return reject(wake, d, instance, f, 'conflict')
        route = wake.route(lease, event)
        prompt = wake.prompt(lease, event, routed=True)
    except DeliveryError as error:
        if error.status not in (403,404,409,410):
            raise
        return reject(wake, d, instance, f, 'denied' if error.status == 403 else 'conflict')
    proof = hashlib.sha256(prompt.encode('utf8')).hexdigest()
    if proof != f['prompt_sha256'] or wake120.route_digest(route) != f['routing_sha256']:
        return reject(wake, d, instance, f, 'conflict')
    # The original permit was already counted. Only a pre-bind interruption
    # may return to open. A new budget policy can prevent even that operation.
    if not f.get('session144'):
        row = wake.get(a)
        others = [item for item in row.get('spend120', ()) if item['id'] != f['id']]
        limits = wake120.Limits(dict(row, spend120=others), wake.policy, now)
        wait = limits.delay(event)
        if wait:
            return dict(state='cooldown', reason='budget' if limits.wait else 'cooldown', retryAfter=wait)
    next_f = dict(f, instance=instance, boot=wake.ac.route['boot'], claim=secrets.token_hex(16),
                  attempts144=tries+1, updated144=now, until=now+180, retry144=now+DELAYS[tries])
    wake.save(a, flight=next_f)
    wake.validated.pop(a, None)
    wake.instances.add((d['id'],instance))
    return dict(state='ready', **route, prompt=prompt, claim=next_f['claim'],
                recover144=f.get('session144', ''))

def invoke(wake, d, instance, name, args):
    a = d['account']
    row = wake.get(a)
    f = row['flight']
    require(f and valid_device(wake, d, instance, f) and f['instance']==instance
            and not wake._held(f) and wake.mode(row)=='online'
            and f['claim']==args.get('claim') and f['id']==args.get('id'), 409)
    now = int(time.time())
    if name == 'receiver144_defer':
        require(set(args) == {'id','claim','reason'} and args['reason'] in health144.REASONS)
        reason = args['reason']
        tries = f['attempts144']
        wake.validated.pop(a, None)
        delay = DELAYS[min(tries, len(DELAYS)-1)]
        if reason == 'rate_limit':
            delay = max(30, delay)
        wake.save(a, flight=dict(f, until=0, updated144=now, reason144=reason, retry144=now+delay),
                  failed=row['failed']+1)
        return dict(state='held' if reason in STOP or tries >= len(DELAYS) else 'reconciling',
                    event=f['id'], reason=reason, retryAfter=delay)
    proof = args.get('proof')
    require(set(args)=={'id','claim','proof'} and type(proof) is str and re.fullmatch('[0-9a-f]{64}',proof))
    require(wake.validated.get(a, ('',))[0] == f['claim'],409)
    if name == 'receiver144_bind':
        require('session144' not in f, 409)
        key = 'session144'
    else:
        require(name == 'receiver144_result' and f.get('session144'), 409)
        key = 'result144'
    require(f.get(key,proof) == proof,409)
    if key not in f:
        wake.save(a, flight=dict(f, **{key:proof}, updated144=now))
    return dict(ok=True)
