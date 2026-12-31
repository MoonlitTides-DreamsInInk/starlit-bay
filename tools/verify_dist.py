"""Verify a clean, unlaunched local build. Does not open a library or a user's profile."""
# SPDX-License-Identifier: MPL-2.0
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build import PY, VERSION, GUIDES, packaged_doc, read_file, require, sha, sources, script


def verify(dest, seal=False):
    from pack_clients import VERSION as CLIENT_VERSION
    dest = Path(os.path.abspath(dest))
    require(dest.resolve(strict=True) == dest and dest.is_dir(), 'Invalid desktop location')
    require(all(not p.name.startswith('.ldc') and p.name not in ('体验数据','单机数据','桌面缓存')
                for p in dest.iterdir()), 'Only a clean distribution is accepted')
    if seal:
        require(dest.name == 'desk' and dest.parent.name.startswith('.sb-')
                and not os.path.lexists(dest/'LDC13.sha256'), 'Only a fresh build can be sealed')
    for name, payload in sources():
        if name.startswith(('native/', 'tools/')) or name in ('desktop/trust110.py','desktop/clients17_manifest.py'):
            continue
        require(read_file(dest/name) == payload, 'Source mismatch: ' + name)
    for name, target in GUIDES.items():
        require(read_file(dest/target) == packaged_doc(name), 'Documentation mismatch: ' + name)
    script('dependencies.py', '--verify', '--dest', dest)
    script('pack_clients.py', '--check', '--dest', dest)
    import pack_modules
    packages, ledger = pack_modules.build()
    require(read_file(dest/'desktop/trust110.py') == ledger, 'Wrong public module ledger')
    extras = {'packages/' + name for name in packages}
    for name, payload in packages.items():
        require(read_file(dest/'packages'/name) == payload, 'Unexpected module: ' + name)
    sys.path.insert(0, str(dest))
    import install13 as installer
    require(installer.ROOT == dest and installer.VERSION == VERSION, 'Installer source or version mismatch')
    if seal:
        installer.make_manifest(dest)
    files = installer._release(dest)
    actual = {p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()}
    require(extras <= set(files) and actual == set(files), 'Unexpected files outside the release inventory')
    require(all(p.resolve(strict=True) == p for p in dest.rglob('*')), 'Links in package')
    guard = (dest/'core/app/runtime/python.exe', *PY)
    subprocess.run([*guard, dest/'core/tools/verify_files.py'], check=True, cwd=dest)
    check = """import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from desktop import foundation, business110, clients17_manifest
for file in Path('packages').glob('*.hxwmod'):
    business110.payload(business110.parse(file.read_bytes()))
print('PACKS', __import__('json').dumps(clients17_manifest.PACKS))
"""
    out = subprocess.check_output([*guard, '-c', check], cwd=dest).decode()
    clients = json.loads(out.split('PACKS ',1)[1])
    require(set(clients) == {'codex','dsh','sdk'}, 'Missing public client')
    for key, record in clients.items():
        path = dest/'clients17/packages'/f'Bay-{key}-{CLIENT_VERSION}.zip'
        raw = read_file(path)
        require(record['file'] == path.name and record['sha256'] == sha(raw) and len(raw) == record['size'],
                f'Client mismatch: {key}')
        with ZipFile(path) as package:
            names = package.namelist()
            require(len(set(names)) == len(names) and package.testzip() is None, 'Corrupt client bundle')
            entries = sorted(n for n in names if n != 'package.sha256')
            pins = ''.join(f'{sha(package.read(n))}  {n}\n' for n in entries).encode()
            require(pins == package.read('package.sha256'), 'Client member hash mismatch')
    print(f'PASS {len(files)} registered files, {len(extras)} modules, {len(clients)} clients')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest', type=Path)
    parser.add_argument('--seal', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    verify(args.dest, args.seal)
