"""Read-only, transcript-blind count of desktop Codex threads. No archive imports."""
import collections
import json
import ntpath
import os
import re
import sqlite3
import stat
import time
from contextlib import closing
from pathlib import Path

INTERACTIVE = ('vscode','cli','appserver','app_server','desktop')
ID = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}').fullmatch
REPARSE = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 1024)


def norm(path):
    return ntpath.normcase(ntpath.normpath((path or '').removeprefix('\\\\?\\')))


def regular(path, folder=False):
    info = path.lstat()
    return ((stat.S_ISDIR if folder else stat.S_ISREG)(info.st_mode)
            and not getattr(info, 'st_file_attributes', 0) & REPARSE)


def transcript(home, sid, raw, store=None):
    """Check file metadata only. Never follow a path from an index outside sessions."""
    if not ID(sid) or not raw:
        return None
    path = Path(str(raw).removeprefix('\\\\?\\'))
    store = Path(store) if store is not None else home
    try:
        parts = path.relative_to(home if path.is_relative_to(home) else store).parts
        if (not 2 <= len(parts) <= 6 or parts[0] not in ('sessions', 'archived_sessions')
                or not all(re.fullmatch('[0-9]{2,4}', s) for s in parts[1:-1])
                or not re.fullmatch(r'rollout-[0-9.TZ_+\-]+-' + sid + r'\.jsonl(?:\.zst)?', path.name)):
            return None
        # Accept a separately specified local root only when the profile's
        # actual directory resolves to precisely that target. No nested links.
        if (not store.is_absolute() or not regular(store,True) or store.resolve(strict=True)!=store
                or (home/parts[0]).resolve(strict=True) != store/parts[0]):
            return None
        parent = store
        for sub in parts[:-1]:
            parent /= sub
            if not regular(parent, True):
                return None
        plain = parent / path.name.removesuffix('.zst')
        variants = [q for q in (plain,plain.with_suffix('.jsonl.zst')) if os.path.lexists(q)]
        if len(variants)!=1:
            return None
        path = variants[0]
        if regular(path) and path.stat().st_size > 0 and path.resolve(strict=True) == path:
            return path
    except (OSError, ValueError):
        pass
    return None


def origin(value):
    value = (value or '').strip()
    if value.startswith(('{', '"')):
        try:
            value = json.loads(value)
        except ValueError:
            return 'unknown'
    if isinstance(value, dict):
        return 'child' if 'subagent' in value else 'unknown'
    if not isinstance(value, str):
        return 'unknown'
    value = value.lower()
    if 'subagent' in value or value.startswith('sub_agent'):
        return 'child'
    return value


def inventory(home, root, active, *, store=None):
    """No SELECT *, title, preview, name, events, or message content, even for filtering."""
    home = Path(home).absolute()
    db = home / 'state_5.sqlite'
    if not regular(home, True) or not regular(db) or not ntpath.isabs(root):
        raise ValueError('unsafe_index')
    counts = collections.Counter()
    roots_seen, sides = {}, {}
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True, timeout=3)) as c:
        for pragma in ('query_only=ON', 'trusted_schema=OFF', 'temp_store=MEMORY'):
            c.execute('PRAGMA ' + pragma)
        c.execute('BEGIN')
        tables = {t for (t,) in c.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        if not {'threads','project_roots','thread_spawn_edges'} <= tables:
            raise ValueError('unknown_schema')
        roots = collections.defaultdict(set)
        for pid, path in c.execute('SELECT project_id,path FROM project_roots'):
            roots[pid].add(norm(path))
        project = norm(root)
        matched = {i for i, paths in roots.items() if project in paths}
        counts['matching_projects'] = len(matched)
        # Scope inside the query. never fetch titles, user text, or paths of unrelated projects.
        c.create_function('matches_workspace', 2, lambda pid, cwd: int(
            pid in matched or norm(cwd) == project))
        query = """SELECT id, project_id, cwd, archived, has_user_event, source, thread_source,
                       model_provider, rollout_path, agent_path IS NOT NULL AND agent_path NOT IN ('','/','/root'),
                       coalesce(agent_role,'')<>'' OR coalesce(agent_nickname,'')<>'',
                       coalesce(attached_thread_parent_id,''),
                       EXISTS(SELECT 1 FROM thread_spawn_edges e WHERE e.child_thread_id=t.id),
                       coalesce(tokens_used,0)>0
                   FROM threads t WHERE matches_workspace(project_id,cwd)"""
        for sid,pid,cwd,arch,has_user,raw,tags,provider,path,agent,role,attached,child,used in c.execute(query):
            if pid and pid not in matched:
                counts['other_project_same_cwd'] += 1
                continue
            if norm(cwd) != project:
                counts['project_other_cwd'] += 1
                continue
            counts['exact_root'] += 1
            source = origin(raw)
            tag = origin(tags)
            if child or agent or role or 'child' in (source,tag):
                counts['children'] += 1
            elif re.search(r'(?:^|[-_.])(?:bay\d*|hxw\d*|synthetic|mock|fixture|fake|test)(?:$|[-_.])',
                           provider or '', re.I):
                counts['simulated'] += 1
            elif active and sid == active:
                counts['current'] += 1
            elif source not in INTERACTIVE or tag in (
                    'automation','review','exec','cron','memory_consolidation','compaction'):
                counts['other_source'] += 1
            elif not has_user and not (tag == 'user' and (used or attached)):
                counts['no_user_marker'] += 1
            elif arch not in (0,1) or not ID(sid):
                counts['invalid_index'] += 1
            else:
                name = 'side' if attached else 'archived' if arch else 'regular'
                if attached:
                    counts['side_chats'] += 1
                counts[name + '_indexed'] += 1
                safe = transcript(home, sid, path, store)
                if safe is None:
                    counts[name + '_unavailable'] += 1
                    continue
                if attached:
                    # Always bind by the recorded parent ID. A matching title,
                    # location or time never authorizes a second conversation.
                    sides[sid] = (safe,bool(arch),source,attached)
                    if not has_user and not used:
                        counts['side_without_usage'] += 1
                    continue
                if not has_user:
                    counts['user_tag_with_activity_only'] += 1
                fmt = 'zstd' if safe.suffix == '.zst' else 'plain'
                counts[fmt] += 1
                st = safe.stat()
                counts[fmt+'_bytes'] += st.st_size
                if time.time()-st.st_mtime<15*60:
                    counts['recent_15min'] += 1
                counts[name] += 1
                counts['bound' if pid else 'cwd_only'] += 1
                roots_seen[sid] = (safe, bool(arch), source, '')
    for sid,row in sides.items():
        if row[3] == active:
            counts['side_of_current'] += 1
        elif row[3] not in roots_seen or row[3] in sides:
            # A broken link, loop or unrecognized nesting is not a new root.
            counts['side_unresolved'] += 1
        else:
            counts['side_of_history'] += 1
            counts['side_zstd' if row[0].suffix=='.zst' else 'side_plain'] += 1
            if time.time()-roots_seen[row[3]][0].stat().st_mtime < 900:
                counts['side_of_recent'] += 1
            roots_seen[sid] = row
    return dict(counts), roots_seen


def candidates(home, root, active, *, select=None, store=None):
    counts,rows = inventory(home,root,active,store=store)
    if select is None:
        return counts, {}
    return counts, {sid:r for sid,r in rows.items() if sid in select and
                    (not r[3] or r[3] in select)}
