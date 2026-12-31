"""Local, per-member, opt-in extraction. Only previously saved synthetic sources."""
from bridge import check


def policy(archive):
    revision, payload = archive.v.meta_read('organizer11')
    check(not revision or (set(payload) == {'enabled'} and type(payload['enabled']) is bool))
    return dict(enabled=payload.get('enabled', False), revision=revision)


def after_save(archive, result, ids):
    """Report candidate errors separately. The source has already been committed."""
    if not ids or len(archive.features)!=2:
        return
    try:
        if not policy(archive)['enabled']:
            return
        from curate11 import curate
        scope = archive.scope
        archive._load(True)
        check(archive.scope == scope)
        # Compare the new documents together and with prior sources. Never select
        # from a clipped scan, or write candidates belonging to an unrelated source.
        scan = curate(archive, 'scan', {})
        targets = [r for r in scan['items'] if r['source']['id'] in ids]
        keys = [r['key'] for r in targets if r['selectable'] and not r['warning']]
        counts = dict(created=0, review=sum(r['warning'] in ('review','conflict') for r in targets),
                      more=scan['more'] or len(keys)>20)
        if keys and not scan['more']:
            counts['created'] = curate(archive, 'stage', dict(keys=keys[:20]))['created']
        result['organized'] = counts
    except Exception:
        result['organized'] = dict(unavailable=True, created=0, more=True, review=0)
