"""Shared policy and routing checks for 1.2 receivers. No message text is persisted here."""
from hashlib import sha256
import json
import threading
from .errors import require

DEFAULT = dict(budgetLimit=24, windowSeconds=600, roundLimit=4, roundSeconds=120)
BOUNDS = dict(budgetLimit=(1, 240), windowSeconds=(60, 3600),
              roundLimit=(1, 24), roundSeconds=(1, 3600))
PREFERENCES = ('online', 'busy', 'quiet', 'paused')
ROUTING = ('id', 'source', 'room', 'kind', 'sender', 'sender_name', 'sender_role', 'room_title', 'at', 'round')


def policy(values):
    require(type(values) is dict and values.keys() == BOUNDS.keys() and all(
        type(values[k]) is int and lo <= values[k] <= hi
        for k, (lo, hi) in BOUNDS.items()), 400, '请核对收件预算、轮次与冷却时长。')
    return dict(values)


def settings(row, enabled):
    # A legacy offline or restored row never becomes a new enrolment by inference.
    authorized = row.get('authorized', row['mode'] != 'offline')
    pref = row.get('preference', 'online')
    legacy = row['mode'] if 'preference' not in row and row['mode'] in ('busy', 'quiet') else 'online'
    owner = row.get('ownerMode', legacy)
    fresh = row.get('fresh', False)
    require(type(authorized) is bool and type(fresh) is bool and pref in PREFERENCES
            and owner in ('busy', 'online', 'quiet'), 409, '请核对收件授权。')
    effective = pref if pref != 'online' else owner
    if not enabled or not authorized or fresh:
        effective = 'offline'
    return dict(authorized=authorized, preference=pref, ownerMode=owner, enabled=enabled,
                mode=effective, fresh=fresh)


class Limits:
    """An attempt costs budget when granted, including a retry or a silent host.

    The same event counts as one round. Keep the longest supported rolling window
    so a policy change, service restart or new device cannot reset the counters.
    """
    def __init__(self, row, rules, now):
        self.now = now
        self.rules = rules
        self.history = [r for r in row.get('spend120', ()) if now - r['at'] < 3600]
        calls = []
        self.rooms = {}
        for item in self.history:
            at = item['at']
            if now - at < rules['windowSeconds']:
                calls.append(at)
            if now - at < rules['roundSeconds']:
                room = self.rooms.setdefault(item['room'], {})
                room[item['id']] = max(room.get(item['id'], at), at)
        self.remaining = max(0, rules['budgetLimit'] - len(calls))
        self.wait = self._wait(calls, rules['budgetLimit'], rules['windowSeconds'])

    def _wait(self, timestamps, limit, period):
        if len(timestamps) < limit:
            return 0
        return max(0, sorted(timestamps)[-limit] + period - self.now)

    def delay(self, event):
        if self.wait:
            return self.wait
        prior = self.rooms.get(event['room'], {})
        if event['id'] in prior:
            return 0
        return self._wait(prior.values(), self.rules['roundLimit'], self.rules['roundSeconds'])

    def charge(self, event):
        return self.history + [dict(id=event['id'], room=event['room'], at=self.now)]


def route_digest(event):
    fields = [event[k] for k in ROUTING]
    return sha256(json.dumps(fields, ensure_ascii=False, separators=(',', ':')).encode('utf8')).hexdigest()


def validate(client, event):
    """Bind the originating account's current lease to both destination and text."""
    proof = client.invoke('wake_validate', dict(id=event['id'], routed=True))
    require(proof.get('current') is True and
            proof.get('routing_sha256') == route_digest(event) and
            proof.get('prompt_sha256') == sha256(event['prompt'].encode('utf8')).hexdigest(),
            409, '收件原文、发送人或目标会话无法核对。')


def bounded(function, timeout):
    """Only the waiting caller can confirm. A late host result has no continuation."""
    if timeout <= 0:
        raise TimeoutError('wake deadline')
    result = []
    ended = threading.Event()

    def run():
        try:
            result.append((True, function()))
        except Exception as exc:
            result.append((False, exc))
        finally:
            ended.set()

    threading.Thread(target=run, name='bay120-local-delivery', daemon=True).start()
    if not ended.wait(timeout) or not result:
        raise TimeoutError('wake deadline')
    ok, value = result[0]
    if not ok:
        raise value
    return value
