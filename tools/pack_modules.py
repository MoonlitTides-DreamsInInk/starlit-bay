"""Reproduce the reviewed public .hxwmod files in a fresh, isolated desktop build."""
# SPDX-License-Identifier: MPL-2.0
import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PLATFORM = ROOT / 'platform'
sys.path.insert(0, str(PLATFORM))
from desktop import business110 as biz
from desktop.hxwmod104 import _json, read_json

DIRECTORIES = {'archive-room': 'archive', 'exchange': 'messaging', 'collaboration': 'collaboration',
               'memory': 'memory'}
PRE_SPLIT = ('1.2.0', '1.3.0')
LOCK = ROOT / 'tools/public_modules.json'
LEDGER = 'desktop/trust110.py'
MARKERS = ('单机数据', '体验数据', '桌面缓存', 'data48', 'LDC13.sha256')


def read(path):
    """Read an expected regular source file without following aliases."""
    if (path.resolve(strict=True) != path or not path.is_file()
            or not 0 < path.stat().st_size <= biz.MAX_BYTES):
        raise ValueError(f'Invalid source file: {path.name}')
    return path.read_bytes()


def _encode_inputs(mid, folder, *, override=None):
    manifest = read_json(read(folder / 'manifest.json'))
    if not isinstance(manifest, dict) or manifest.get('id') != mid:
        raise ValueError(f'{mid}: wrong module identity')
    book = {k: manifest[k] for k in ('id', 'name', 'version', 'scope', 'summary')}
    if override is not None:
        book['version'] = override
    book.update(admin=read_json(read(folder / 'admin.json')),
                assistant=read_json(read(folder / 'assistant.json')),
                changes=read(folder / 'changes.txt').decode('utf-8'),
                tool={'kind': 'business'})
    # Paths come from the host contract, never from a manifest or a recursive glob.
    parts = {name: read(folder / name) for name in biz.paths(mid, book['version'])}
    for name, data in parts.items():
        data.decode('utf-8')
        if name.endswith('.py'):
            compile(data, name, 'exec', dont_inherit=True)
    return biz.encode(book, parts), book


def assemble(mid, folder):
    raw, book = _encode_inputs(mid, folder)
    # Both manuals and the source manifest must be byte-for-byte canonical too.
    with ZipFile(BytesIO(raw)) as archive:
        for name in ('manifest.json', 'admin.json', 'assistant.json', 'changes.txt'):
            if archive.read(name) != read(folder / name):
                raise ValueError(f'{mid}: {name} differs from canonical package (check LF and file hashes)')
    return raw, book


def add_release(mid, pin, current, releases, guides):
    """Keep previous public pins for installed versions and retained manuals."""
    if not isinstance(pin, dict):
        raise ValueError(f'{mid}: malformed release')
    history = pin.get('history', [])
    if (not isinstance(history, list) or
            {k: v for k, v in pin.items() if k != 'history'} != current):
        raise ValueError(f'{mid}: public_modules.json does not match the reviewed release')
    previous = ()
    for row in (*history, current):
        if not isinstance(row, dict) or set(row) != set(current):
            raise ValueError(f'{mid}: malformed history')
        version = row['version']
        number = tuple(map(int, version.split('.'))) if biz.newer(version) else ()
        minimum = (1, 4, 0) if mid == 'memory' else (1, 2, 0)
        if number < minimum or number <= previous:
            raise ValueError(f'{mid}: expected increasing public versions from the first supported revision')
        previous = number
        digest, guide = row['package_sha256'], row['guide_sha256']
        if not all(isinstance(h, str) and re.fullmatch('[0-9a-f]{64}', h)
                   for h in (digest, guide)) or digest in guides:
            raise ValueError(f'{mid}: invalid or duplicate digest')
        releases[mid, version] = digest
        guides[digest] = guide
    if mid != 'memory' and any((mid, version) not in releases for version in PRE_SPLIT):
        raise ValueError(f'{mid}: missing public history before the Archive and Memory split')


def prepare_140():
    """Refresh four unpublished drafts only, preserving both older releases.

    Never invoked by stage, build, check or CI. A second invocation may refresh
    the same local draft. Published revisions must use new version numbers.
    """
    version = '1.4.0'
    prior = read_json(read(LOCK))
    if not isinstance(prior, dict) or set(prior) not in (set(biz.IDS[:3]), set(biz.IDS)):
        raise ValueError('Expected the 1.3.0 ledger or four 1.4.0 draft pins')
    changes, releases, guides = {}, {}, {}
    for mid in biz.IDS:
        history = []
        if mid in prior:
            previous = dict(prior[mid])
            history = previous.pop('history', [])
            if not isinstance(history, list):
                raise ValueError(f'{mid}: bad history')
            if previous.get('version') != version:
                history.append(previous)
        expected = [] if mid == 'memory' else list(PRE_SPLIT)
        if [entry['version'] for entry in history] != expected:
            raise ValueError(f'{mid}: expected original public history or an unpublished 1.4.0 draft')
        folder = ROOT / 'modules' / DIRECTORIES[mid]
        raw, book = _encode_inputs(mid, folder, override=version)
        with ZipFile(BytesIO(raw)) as archive:
            for name in ('admin.json', 'assistant.json', 'changes.txt'):
                if archive.read(name) != read(folder / name):
                    raise ValueError(f'{mid}: noncanonical {name}')
            changes[folder / 'manifest.json'] = archive.read('manifest.json')
        current = dict(version=version, package_sha256=sha256(raw).hexdigest(),
                       guide_sha256=sha256(_json(book)).hexdigest())
        prior[mid] = dict(current, history=history) if history else current
        add_release(mid, prior[mid], current, releases, guides)
    changes[LOCK] = (json.dumps(prior, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    # Ensure all inputs parsed and all target files are ordinary source files
    # before replacing any of them. A partial write still fails the normal build.
    for target in changes:
        if target.resolve(strict=True) != target or not target.is_relative_to(ROOT) or target.stat().st_nlink != 1:
            raise ValueError('Invalid draft output path')
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='.module-draft-') as tmp:
        for i, (target, data) in enumerate(changes.items()):
            if data != read(target):
                draft = Path(tmp) / str(i)
                draft.write_bytes(data)
                draft.replace(target)
    print('Updated 1.4.0 candidate manifests. Review the diff and run --check independently.')


def build(modules=ROOT / 'modules'):
    pins = read_json(read(LOCK))
    if not isinstance(pins, dict) or set(pins) != set(biz.IDS):
        raise ValueError('Expected exactly the four published module identities')
    releases, guides, packages = {}, {}, {}
    for mid in biz.IDS:
        raw, book = assemble(mid, modules / DIRECTORIES[mid])
        digest = sha256(raw).hexdigest()
        guide = sha256(_json(book)).hexdigest()
        current = dict(version=book['version'], package_sha256=digest, guide_sha256=guide)
        add_release(mid, pins[mid], current, releases, guides)
        packages[biz.NAMES[mid] + '.hxwmod'] = raw

    # Isolate readback from the official ledger imported by other code in this process.
    spec = spec_from_file_location('desktop._verify_public', PLATFORM / 'desktop/business110.py')
    reader = module_from_spec(spec)
    spec.loader.exec_module(reader)
    reader.RELEASES, reader.BOOK_DIGESTS = releases, guides
    for mid in biz.IDS:
        raw = packages[biz.NAMES[mid] + '.hxwmod']
        record = reader.parse(raw)
        reader.validate(record)
        if record['id'] != mid or tuple(reader.payload(record)) != biz.paths(mid, record['version']):
            raise ValueError(f'{mid}: package failed readback')
    lines = ['"""Public source build. The original distribution has a separate release ledger."""']
    for name, rows in (('RELEASES', releases), ('BOOK_DIGESTS', guides)):
        lines.append(name + ' = {')
        lines.extend(f'    {k!r}: {v!r},' for k, v in rows.items())
        lines.append('}')
    return packages, ('\n'.join(lines) + '\n').encode('ascii')


def check_stage(dest):
    if (dest.resolve(strict=True) != dest or not dest.is_dir() or dest.is_relative_to(PLATFORM)
            or dest.is_relative_to(ROOT / 'modules') or dest == ROOT
            or any(p.name.lower().startswith('.ldc') or p.name in MARKERS for p in dest.iterdir())):
        raise ValueError('Use a fresh, unregistered staging copy of platform/')
    for name in (LEDGER, 'desktop/business110.py', 'desktop/hxwmod104.py', 'desktop/catalog.py', 'desktop/locales130.py'):
        if read(dest / name) != read(PLATFORM / name):
            raise ValueError(f'Staging host is not a clean source copy: {name}')
    if os.path.lexists(dest / 'packages'):
        raise ValueError('Staging packages/ already exists. Rebuild into a new directory.')


def stage(dest, packages, ledger):
    dest = Path(os.path.abspath(dest))
    check_stage(dest)
    # The old ledger stays in force until every byte of the new set is on disk.
    with tempfile.TemporaryDirectory(dir=dest, prefix='.modules-') as job:
        temp = Path(job)
        (temp / 'packages').mkdir()
        for name, body in packages.items():
            (temp / 'packages' / name).write_bytes(body)
        (temp / 'trust110.py').write_bytes(ledger)
        check_stage(dest)
        (temp / 'packages').rename(dest / 'packages')
        (temp / 'trust110.py').replace(dest / LEDGER)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--check', action='store_true', help='Rebuild and verify in memory only')
    group.add_argument('--prepare-140', action='store_true',
                       help='Maintainers only: replace unpublished 1.4.0 candidate manifests and public pins')
    group.add_argument('--dest', type=Path, help='Fresh, disposable copy of platform/')
    args = parser.parse_args()
    if args.prepare_140:
        prepare_140()
        return
    packages, ledger = build()
    if args.dest:
        stage(args.dest, packages, ledger)
    for mid, body in zip(biz.IDS, packages.values()):
        print(f'{mid} {sha256(body).hexdigest()}')


if __name__ == '__main__':
    try:
        main()
    except (KeyError, TypeError, ValueError, SyntaxError, OSError) as exc:
        raise SystemExit(f'Module build failed: {exc}') from None
