"""Build a standalone Windows workbench from this public checkout and pinned packages."""
# SPDX-License-Identifier: MPL-2.0
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
PLATFORM = ROOT / 'platform'
VERSION = '1.2.5'
MODULE_VERSIONS = {'archive-room':'1.2.2','memory':'1.2.4','exchange':'1.2.2','collaboration':'1.2.2'}
NAME = 'StarlitBay-' + VERSION
BUNDLED_MODULES = frozenset(('档案室.hxwmod', '记忆库.hxwmod', '交流.hxwmod', '协作.hxwmod'))
PY = ('-IBu', '-X', 'utf8')
GUIDES = {
    '操作说明.md': '幻星湾使用手册.md',
    'docs/INSTALL.md': '单机正式安装.md',
    'docs/CONNECTORS.md': '助手入驻与自动连接指南.md',
    'docs/MODULES.md': '模块包开发指南.md',
    'docs/TOOLS.md': '幻星湾工具参考.md',
    'docs/DEPENDENCIES.md': 'THIRD-PARTY.md',
    'docs/START-HERE.md': 'START-HERE.md',
    'LICENSE': 'LICENSE', 'BRAND.md': 'BRAND.md',
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_file(path):
    require(path.resolve(strict=True) == path and path.is_file() and path.stat().st_nlink == 1,
            f'Unexpected linked or missing input: {path.name}')
    return path.read_bytes()


def packaged_doc(name):
    """Make source-only links legible when the detailed guide ships alone in a binary ZIP."""
    data = read_file(ROOT / name)
    if name in ('LICENSE', 'docs/START-HERE.md'):
        return data
    def label(match):
        title, path = match.groups()
        if path.startswith(('https://','http://','#')):
            return match.group(0)
        ref = ((ROOT / name).parent / path.partition('#')[0]).resolve().relative_to(ROOT).as_posix()
        return f'{title} (`{ref}`)' if ref else title
    body = re.sub(r"\[([^\]\n]+)\]\(([^)\n]+)\)", label, data.decode('utf-8-sig'))
    return (body.rstrip() + '\n\n*源码路径相对同批次源代码包。Paths refer to the matching '
            + NAME + '-source.zip.*\n').encode('utf8')


def sources():
    names = read_file(TOOLS / 'platform-files.txt').decode('utf-8').splitlines()
    require(len(names) == len({n.casefold() for n in names}), 'Duplicate source path')
    for name in names:
        path = PLATFORM / name
        require(name and '\\' not in name and ':' not in name and '..' not in path.parts
                and path.is_relative_to(PLATFORM) and path.relative_to(PLATFORM).as_posix() == name,
                'Invalid source path in platform-files.txt')
        yield name, read_file(path)


def check_starters(names):
    # Quick start requests one pinned package per starter at the independently pinned bundle version.
    # Installed modules and their historical pins are verified separately.
    require(set(names) == BUNDLED_MODULES, 'Unexpected starter module set')
    pins = json.loads(read_file(TOOLS / 'public_modules.json'))
    require({mid: row.get('version') for mid,row in pins.items()} == MODULE_VERSIONS,
            'Bundled module versions do not match Quick start')


def check_core(files):
    # These release pins are reviewed source inputs, never recomputed to accept a changed runtime.
    svc = 'core/app/service/'
    manager = files[svc + 'manager10.py']
    release = files[svc + 'release10.json']
    for raw, pin in ((files['core/app/assist.py'], sha(manager)), (manager, sha(release))):
        require(("PIN='" + pin + "'").encode() in raw.splitlines(), 'Service manifest pin mismatch')
    for rel, digest in json.loads(release).items():
        require(sha(files[svc + rel]) == digest, f'Service digest mismatch: {rel}')
    return sha(release)


def run(command, cwd=ROOT):
    print('>', ' '.join(map(str, command)), flush=True)
    subprocess.run(list(map(str, command)), check=True, cwd=cwd, stdin=subprocess.DEVNULL)


def script(tool, *args):
    run([sys.executable, *PY, TOOLS / tool, *args])


def prepare(stage, cache, offline):
    files = dict(sources())
    pin = check_core(files)
    for src, target in GUIDES.items():
        files[target] = packaged_doc(src)
    for rel, data in files.items():
        path = stage / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open('xb') as stream:
            stream.write(data)
    script('dependencies.py', '--dest', stage, '--cache', cache, *(['--offline'] if offline else []))
    script('pack_modules.py', '--dest', stage)
    check_starters(p.name for p in (stage / 'packages').iterdir())
    script('pack_clients.py', '--dest', stage)
    ps = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    run([ps, '-NoLogo', '-NonInteractive', '-NoProfile', '-STA', '-File', stage / 'tools/build.ps1'], stage)
    # Only a new, private scratch tree is populated. Native sources do not enter the runtime.
    for name in ('native', 'tools'):
        child = stage / name
        require(child.resolve(strict=True) == child and child.parent == stage, 'Redirected build folder')
        shutil.rmtree(child)
    core = stage / 'core'
    origin = dict(edition='starlit-bay-public', version=VERSION, derived_manifest_sha256=pin)
    (core / 'ORIGIN.json').write_bytes((json.dumps(origin, sort_keys=True) + '\n').encode())
    rows = sorted((p.relative_to(core).as_posix(), sha(read_file(p))) for p in core.rglob('*') if p.is_file())
    (core / 'CODE.sha256').write_bytes(''.join(f'{h}  {p}\n' for p,h in rows).encode())
    run([sys.executable, *PY, TOOLS/'verify_dist.py', '--seal', stage])


def build(dest, cache, offline):
    require(sys.platform == 'win32' and sys.maxsize > 2**32 and sys.version_info[:2] == (3,11),
            'Use Windows x64 and a 64-bit Python 3.11 interpreter.')
    dest, cache = Path(os.path.abspath(dest)), Path(os.path.abspath(cache))
    require(dest.resolve() == dest and not os.path.lexists(dest), 'Choose a new destination. Existing builds are retained.')
    require(not dest.is_relative_to(cache) and not cache.is_relative_to(dest), 'Cache and destination overlap')
    for path in (dest, cache):
        require(path.resolve() == path and not path.is_relative_to(PLATFORM)
                and not any((p / '.ldc13-install.json').exists() or (p / '体验数据').exists()
                            for p in (path, *path.parents)), 'Use a clean build location outside an installation')
    dest.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=dest.parent, prefix='.sb-') as scratch:
        stage = Path(scratch) / 'desk'
        stage.mkdir()
        prepare(stage, cache, offline)
        require(not os.path.lexists(dest), 'Destination occupied during build')
        stage.rename(dest)
    print('READY', dest, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT/'.cache/packages')
    parser.add_argument('--dest', type=Path, default=ROOT/'dist'/NAME)
    parser.add_argument('--offline', action='store_true', help='Only use already verified packages in the local cache')
    args = parser.parse_args()
    build(args.dest, args.cache, args.offline)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f'Build stopped: {exc}') from None
