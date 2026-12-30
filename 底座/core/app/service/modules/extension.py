"""Versioned admission for local components. Metadata only. No dynamic code loader."""
import re
from center import need, fresh, uid, is_id
from storage import guard

API = 1
MAX_MODULES = 64
MANIFEST = {'id', 'version', 'api', 'capabilities'}
TRANSITIONS = {'enable': ('disabled', 'enabled'),
               'disable': ('enabled', 'disabled'),
               'remove': ('disabled', None)}


def valid_manifest(value):
    if type(value) is not dict or set(value) != MANIFEST:
        return False
    slug, version = value['id'], value['version']
    return (type(slug) is str and bool(re.fullmatch(r'[a-z][a-z0-9-]{1,31}', slug))
            and type(version) is str and bool(re.fullmatch(r'[0-9]{1,5}(\.[0-9]{1,5}){2}', version))
            and type(value['api']) is int and value['api'] == API
            and value['capabilities'] in (['identity'], ['identity', 'private.access']))


def validate_modules(data):
    rows = data.get('extensions', {})
    guard(type(rows) is dict and len(rows) <= MAX_MODULES and (not rows or data['owner']))
    for slug, row in rows.items():
        guard(type(row) is dict and set(row) == {'manifest', 'status', 'revision'})
        guard(valid_manifest(row['manifest']) and slug == row['manifest']['id'])
        guard(row['status'] in ('enabled', 'disabled') and is_id(row['revision']))


def change(data, args):
    # Entered only through the authenticated owner action and receipt path.
    verb = args.get('operation')
    rows = data.setdefault('extensions', {})
    if verb == 'register':
        need(set(args) == {'operation', 'manifest'} and valid_manifest(args['manifest']))
        manifest = args['manifest']
        slug = manifest['id']
        fresh(slug not in rows and len(rows) < MAX_MODULES)
        row = rows[slug] = dict(manifest=manifest, status='disabled', revision=uid())
    else:
        need(type(verb) is str and verb in TRANSITIONS and set(args) == {'operation', 'id', 'revision'})
        slug = args['id']
        need(type(slug) is str and slug in rows and is_id(args['revision']))
        row = rows[slug]
        before, after = TRANSITIONS[verb]
        fresh(args['revision'] == row['revision'] and row['status'] == before)
        if after is None:
            del rows[slug]
            return dict(id=slug, status='removed'), True
        row.update(status=after, revision=uid())
    return dict(id=slug, status=row['status'], revision=row['revision']), verb == 'disable'


def view(portal, session, path, args):
    # The service has already checked the active device, signature and channel.
    data = portal.data
    owner = session.id == 'owner'
    need(not session.claim and data['owner'])
    rows = data.get('extensions', {})
    if path == '/modules/list':
        need(not args)
        return dict(api=API, modules=[rows[k] for k in sorted(rows)
                                     if owner or rows[k]['status'] == 'enabled'])
    need(path == '/modules/context' and set(args) == {'id', 'api', 'revision'})
    slug = args['id']
    need(type(slug) is str and slug in rows and type(args['api']) is int and args['api'] == API)
    row = rows[slug]
    need(row['status'] == 'enabled')
    fresh(row['revision'] == args['revision'])
    member = data['owner']['id'] if owner else session.actor
    namespace = portal.store.sign('module-namespace-v1', [data['platform'], slug, member])
    result = dict(api=API, id=slug, revision=row['revision'], member=member, namespace=namespace)
    if 'private.access' in row['manifest']['capabilities']:
        from archive import available
        result['private_access'] = 'none'
        if 'mine' in available(data, session):
            allowed = portal.archive.access(session, 'mine')
            result['private_access'] = 'write' if allowed['write'] else 'read'
    return result
