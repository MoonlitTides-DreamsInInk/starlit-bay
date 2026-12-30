"""Read-only, host-internal change pages over the original synthetic records.

The host owns access checks, subscription generations and persisted cursors.
Positions are opaque fingerprints of visible prefixes, never authorization.
"""
import hashlib
import json
import re

from desktop.errors import DeliveryError, require


_LIMIT = 32


def _digest(*parts):
    data = json.dumps(parts, separators=(',', ':'), ensure_ascii=True).encode('ascii')
    return hashlib.sha256(data)


def _page(domain, rows, categories, signal, resume, cursor):
    # Rebuild from the same filtered prefix after restart. A rollback, changed
    # audience or different filter cannot silently skip ahead by an offset.
    position = _digest('notice-position-1', domain, categories)
    reading = resume and cursor is None  # Newly visible domain after baseline.
    events = []
    for category, reference in rows:
        if resume and not reading and cursor == position.hexdigest():
            reading = True
        if reading and len(events) == _LIMIT:
            return dict(cursor=position.hexdigest(), events=events, more=True, reset=False)
        event_id = _digest('notice-event-1', domain, category, reference).hexdigest()[:32]
        position.update(bytes.fromhex(event_id))
        if reading:
            events.append(dict(event_id=event_id, category=category, signal=signal))
    latest = position.hexdigest()
    return dict(cursor=latest, events=events, more=False,
                reset=resume and not reading and cursor != latest)


def _streams(mid, state, alias, categories):
    # Either business module can be uninstalled independently of the other.
    if mid == 'exchange':
        from modules import exchange as source
        signal = 'refresh'
    elif mid == 'collaboration':
        from modules import collaboration as source
        signal = 'changed'
    else:
        raise DeliveryError(400, '请核对通知来源。')
    require(type(categories) is list and 0 < len(categories) <= len(source._NOTICE_TYPES) and
            all(type(c) is str and c in source._NOTICE_TYPES for c in categories) and
            len(set(categories)) == len(categories))
    categories = sorted(categories)
    try:
        streams = source._notice_rows(state, alias, categories)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DeliveryError(409, '暂时无法核对通知来源。') from None
    domains = {}
    for partition, rows in streams.items():
        domain = _digest('notice-domain-1', mid, alias, partition).hexdigest()[:32]
        domains[domain] = rows
    return domains, categories, signal


def pages(mid, state, alias, args):
    require(type(args) is dict and set(args) == {'mode', 'categories', 'cursors'})
    mode, categories, cursors = args['mode'], args['categories'], args['cursors']
    require(mode in ('baseline', 'resume') and type(cursors) is dict and
            (mode == 'resume' or not cursors) and
            all(type(key) is str and re.fullmatch('[0-9a-f]{32}', key) and
                type(value) is str and len(value) <= 256
                for key, value in cursors.items()))
    domains, categories, signal = _streams(mid, state, alias, categories)
    result = {}
    for domain, rows in domains.items():
        result[domain] = _page(domain, rows, categories, signal, mode == 'resume', cursors.get(domain))
    return dict(pages=result)


def target(mid, state, alias, args):
    """Resolve only delivered changes against the member's currently visible records."""
    require(type(args) is dict and set(args) == {'categories', 'event_ids'})
    ids = args['event_ids']
    require(type(ids) is list and 1 <= len(ids) <= 1024 and
            all(type(eid) is str and re.fullmatch('[0-9a-f]{32}', eid) for eid in ids)
            and len(set(ids)) == len(ids))
    domains, _, _ = _streams(mid, state, alias, args['categories'])
    missing = set(ids)
    matched = set()
    for domain, rows in domains.items():
        for category, reference in rows:
            eid = _digest('notice-event-1', domain, category, reference).hexdigest()[:32]
            if eid in missing:
                missing.remove(eid)
                matched.add(reference)
    # If a candidate has disappeared, another record must never be opened in its place.
    if missing:
        return None
    if mid == 'exchange':
        # The original commit order also resolves equal timestamps in different rooms.
        latest = next(row['id'] for row in reversed(state['messages']) if row['id'] in matched)
    else:
        # Projects and tasks share a unique ID space. Rank by the delivered
        # event itself, even if the project or task has received more replies.
        def timestamp(rid, rev):
            history = (state['tasks'][rid]['history'] if rid in state['tasks']
                       else state['posts'][rid])
            return history[rev - 1]['at']
        _, latest, _ = max((timestamp(rid, rev), rid, rev) for rid, rev in matched)
    return dict(id=latest)
