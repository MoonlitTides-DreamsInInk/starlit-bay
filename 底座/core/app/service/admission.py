"""Invitation-scoped self-service. An application never creates a login or a grant."""
import hmac
import time
from keyring06 import verifier, matches, un64
from registry import FORM, fields, text, profile, is_id, uid, need, fresh, guard, blob

OPEN = ('pending', 'withdrawn', 'rejected')


def validate_admission(item):
    guard(item['stage'] in (*OPEN, 'closed', 'accepted'))
    guard(type(item['revision']) is int and item['revision'] > 0)
    lookup = item['lookup']
    guard(lookup['kdf'] == 'argon2id-64m-3-1' and
          len(un64(lookup['salt'])) == 16 and len(un64(lookup['value'])) == 32)
    if item['stage'] == 'closed':
        guard(item['profile'] is None and not item['title'] and not item['reason'])
    else:
        profile(item['profile'])
        text(item['title'], 16)
        text(item['reason'], 120, False)
        guard(bool(item['reason']) == (item['stage'] == 'rejected'))


def verify_lookup(identity, key, password, item):
    slot = 'admission/' + key
    attempts, until = identity.failures.get(slot, (0, identity.p.clock() + 60))
    if attempts >= 5:
        raise PermissionError()
    try:
        ok = matches(password, item['lookup'])
    except ValueError:
        ok = False
    if not ok:
        identity.failures[slot] = (attempts + 1, until)
        raise PermissionError()
    identity.failures.pop(slot, None)


def status(identity, item):
    p = identity.p
    result = {k:item[k] for k in ('stage','profile','title','reason','revision','until')}
    result.update(device='none', authorized=False)
    if item['stage']!='closed' and item['until'] <= time.time():
        result.update(stage='expired',profile=None,title='',reason='')
        return result
    if item['stage'] != 'accepted':
        return result
    # Never include member numbers, device names, scopes, project or task details.
    for did, device in p.data['devices'].items():
        if device['member'] != item['member'] or device['state'] == 'revoked':
            continue
        if device['state'] == 'bound':
            result['device'] = 'bound'
            result['authorized'] |= bool(p.data['routes'][did])
        elif result['device'] != 'bound':
            if did in identity.pending:
                result['device'] = 'pending'
            elif result['device'] == 'none':
                result['device'] = 'waiting'
    return result


def request_lookup(identity, key, item, password):
    # The card can start a request but never authorizes it. Give the caller only
    # their own reference. Competing requests cannot replace each other's key.
    fresh(item['stage'] in (*OPEN, 'accepted') and time.time() < item['until'])
    pending = identity.lookup_resets
    fresh(len(pending) < 128 and sum(r['invitation'] == key for r in pending.values()) < 6)
    ref = uid()
    pending[ref] = dict(invitation=key, revision=item['revision'], lookup=verifier(password),
                        unchanged=matches(password, item['lookup']), ttl=identity.p.clock() + 300)
    return dict(request=ref)


def replace_lookup(identity, d, args):
    # Entered via the authenticated owner action only. The owner must obtain
    # the reference independently from the verified person, never from state.
    fields(args, 'invitation', 'revision', 'request', 'verified')
    key, ref = args['invitation'], args['request']
    need(is_id(key) and is_id(ref) and args['verified'] is True)
    r = identity.lookup_resets.get(ref)
    fresh(r and r['invitation'] == key and r['ttl'] > identity.p.clock())
    item = d['invitations'][key]
    fresh(type(args['revision']) is int and args['revision'] == r['revision'] == item['revision'])
    fresh(item['source'] == 'self' and item['stage'] in (*OPEN, 'accepted')
          and time.time() < item['until'] and not r['unchanged'])
    item.update(lookup=r['lookup'], revision=item['revision']+1)
    return dict(replaced=True, revision=item['revision']), True


def request(identity, body):
    p = identity.p
    op = body.get('op')
    need(op in ('status', 'submit', 'update', 'withdraw', 'resubmit', 'request_lookup'))
    edit = op in ('submit', 'update', 'resubmit')
    fields(body, 'op','card','password', *([] if op in ('status','request_lookup') else ['revision']),
           *(['profile','title'] if edit else []))
    card = body['card']
    fields(card, 'format','site','invitation','until','proof')
    key = card['invitation']
    need(card['format']==FORM and is_id(key) and key in p.data['invitations'])
    need(hmac.compare_digest(blob(card), blob(p.envelope(p.data, key))))
    item = p.data['invitations'][key]
    if op == 'submit':
        fresh(item['stage']=='issued')
    else:
        need(item.get('source')=='self')
        if op == 'request_lookup':
            return request_lookup(identity, key, item, body['password'])
        verify_lookup(identity, key, body['password'], item)
        if op == 'status':
            return status(identity, item)
    rev = body['revision']
    fresh(type(rev) is int and rev == item.get('revision',0) and time.time() < item['until'])
    if op == 'resubmit':
        fresh(item['stage'] in ('rejected','withdrawn'))
    elif op != 'submit':
        fresh(item['stage']=='pending')
    d = p.copy()
    row = d['invitations'][key]
    if edit:
        row.update(profile=profile(body['profile']),title=text(body['title'],16),stage='pending')
    else:
        row['stage'] = 'withdrawn'
    if op == 'submit':
        row.update(source='self',lookup=verifier(body['password']))
    row.update(revision=rev+1,reason='')
    p.persist(d, 'admission_'+op, op != 'submit')
    return status(identity, row)


def review(d, op, args):
    fields(args,'invitation','revision', *(['reason'] if op=='reject' else []))
    key = args['invitation']
    item = d['invitations'][key]
    fresh(type(args['revision']) is int and args['revision'] == item['revision'])
    fresh(item['stage'] in OPEN and not item['member'])
    item['revision'] += 1
    if op=='cancel':
        item.update(stage='closed',profile=None,reason='',title='')
        return {}, True
    fresh(item['stage']=='pending' and time.time() < item['until'])
    if op=='reject':
        item.update(stage='rejected',reason=text(args['reason'],120))
        return {}, True
    need(op=='approve')
    mid = uid()
    item.update(stage='accepted',member=mid)
    d['members'][mid] = dict(**item['profile'],title=item['title'],private=uid(),invitation=key)
    return {'id':mid}, False
