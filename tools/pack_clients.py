"""Build the offline connector downloads for a fresh, unregistered desktop stage."""
# SPDX-License-Identifier: MPL-2.0
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'connectors'
VERSION = '1.2.2'
ACCOUNT_VERSION = '1.2.0'
GUIDE = '统一接入协议120.md'
MANIFEST = 'desktop/clients17_manifest.py'
RUNTIME = 'core/app/runtime/python.exe'
COMMON = (
    'bay17.py', 'bay18.py', 'personal_tools120.py', 'workspace120.py',
    'receiver120.py', 'memory120.py', 'resident19.py', '先读我.md',
    '单机接入.md', '常驻接入.md', '独立账号接入.md', '统一接入协议.md', GUIDE, 'NOTICE.md',
    'native144.mjs','presentation144.py','history125.py','原生收件与恢复.md','插件开发指南.md',
)
# Never walk a user's plugin, account, download or settings directories.
PACKAGES = {
    'codex': ('Codex 本机客户端', '独立账号登录、专属工作区、记忆与收件模板', (
        'codex/config.example.toml', 'codex/accounts.example.toml', 'codex/formal.example.toml',
        'codex/receiver.example.toml', 'codex/active.workspace.example.toml', 'codex/personal.example.toml', 'codex/window144.py',
    )),
    'dsh': ('DSH 本机插件', '专属工作区、断线重连与按需收件，默认关闭', (
        'dsh/package.json', 'dsh/cordis.patch.yml', 'dsh/index.js', 'dsh/window144.mjs',
    )),
    'sdk': ('插件开发包', '协议、参数表、开发指南与本机示例', ('example.py', 'codex/window144.py', 'dsh/window144.mjs')),
}


def read(path):
    if (path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1
            or not 0 < path.stat().st_size <= 2 * 1024 * 1024):
        raise ValueError(f'Unexpected file: {path.name}')
    return path.read_bytes()


def schema_export():
    """Run in a separate interpreter from the staged desktop. No connection is opened."""
    sys.path.insert(0, str(Path.cwd()))
    import member_stdio as agent
    from desktop import members
    from desktop.contract18 import install
    from desktop.help14 import VERSION as desktop_version

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build import VERSION as host_version
    if desktop_version != host_version or agent.SERVER['version'] != ACCOUNT_VERSION:
        raise ValueError('Mismatched desktop version')
    keys = {'link_status', 'member_me', 'member_status', 'notice_status', 'bay_help',
            'member_inbox', 'resume_work', *members.READ[members.TALK].split(),
            *members.WRITE[members.TALK].split()}
    if not keys <= agent.SCHEMAS.keys():
        raise ValueError('Incomplete social protocol')
    shared = dict(platform='幻星湾', release=ACCOUNT_VERSION, wire='stdio')
    social = dict(shared, contract='bay.social/1', mcp=list(agent.LEGACY),
                  required=['link_status', 'member_me', 'talk_list', 'talk_room'],
                  tools=agent.catalog(sorted(keys)))
    install(agent)
    account_keys = sorted(agent.SCHEMAS.keys() - {'link_status', 'notice_status', 'bay_report'})
    account = dict(shared, contract='bay.accounts/1', client_scoped=True, tools=agent.catalog(account_keys))
    print(json.dumps({'protocol.json': social, 'accounts18.json': account}, ensure_ascii=True))


def schemas(dest):
    runtime = dest / RUNTIME
    read(runtime)
    for name in ('member_stdio.py', 'desktop/contract18.py', 'desktop/members.py'):
        if read(dest / name) != read(ROOT / 'platform' / name):
            raise ValueError(f'Unmatched staged file: {name}')
    output = subprocess.run(
        [str(runtime), '-IBu', '-X', 'utf8', str(Path(__file__).resolve()), '--export-schemas'],
        cwd=dest, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=60, check=True,
    )
    result = json.loads(output.stdout)
    if set(result) != {'protocol.json', 'accounts18.json'}:
        raise ValueError('Unexpected protocol files')
    return {name: (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()
            for name, value in result.items()}


def zip_bytes(files):
    """Build a flat archive with stable headers and no host metadata."""
    rows = dict(files)
    rows['package.sha256'] = ''.join(
        f'{sha256(data).hexdigest()}  {name}\n' for name, data in sorted(files.items())
    ).encode()
    out = BytesIO()
    with ZipFile(out, 'w') as archive:
        for name, data in sorted(rows.items()):
            info = ZipInfo(name, date_time=(2026, 12, 30, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    with ZipFile(out) as archive:
        if archive.namelist() != sorted(rows) or any(archive.read(k) != v for k, v in rows.items()):
            raise ValueError('Client ZIP read-back mismatch')
    return out.getvalue()


def assemble(protocols):
    sources = {name: read(SRC / name) for name in COMMON}
    manifest, files = {}, {}
    for client, (title, detail, extra) in PACKAGES.items():
        included = {**protocols, 'LICENSE': read(ROOT / 'LICENSE')}
        for path in (*COMMON, *extra):
            if path not in sources:
                sources[path] = read(SRC / path)
            name = path if '/window144.' in path else Path(path).name
            if name in included:
                raise ValueError('Duplicate download path')
            included[name] = sources[path]
        included['receive144.json'] = json.dumps(dict(
            api='bay.receive/2', compatible=['bay.receive/1'], version=VERSION, enabled=False,
            callbacks=['open','deliver','recover'], recover='read-only',
            faults=['quota','rate_limit','session_busy','host_error','unconfirmed'],
            model=False, requiresOwner=True), indent=2).encode()
        archive = zip_bytes(included)
        filename = f'Bay-{client}-{VERSION}.zip'
        files[f'clients17/packages/{filename}'] = archive
        manifest[client] = dict(id=client, title=title, detail=detail,
                                file=filename, sha256=sha256(archive).hexdigest(), size=len(archive))
    files[MANIFEST] = ('# Generated by tools/pack_clients.py\nPACKS = ' + repr(manifest) + '\n').encode()
    files[GUIDE] = sources[GUIDE]
    files.update({f'clients17/{name}': data for name, data in sources.items()})
    return files


def guard(dest, check):
    if (dest.resolve(strict=True) != dest or not dest.is_dir()
            or dest in (ROOT, ROOT / 'platform') or (dest / 'desktop').resolve(strict=True) != dest / 'desktop'):
        raise ValueError('A separate desktop stage is required')
    markers = ['单机数据', '体验数据', '桌面缓存', '.ldc13-install.json', '.ldc13-created',
               '.ldc203-layout.json', '.ldc20-updating.json', 'data48']
    if not check:
        markers += ['LDC13.sha256', 'clients17', GUIDE]
    if any(os.path.lexists(dest / name) for name in markers):
        raise ValueError('Refusing to package a live or previously populated directory')
    ledger = dest / MANIFEST
    if not check and os.path.lexists(ledger) and read(ledger) != read(ROOT / 'platform' / MANIFEST):
        raise ValueError('Unexpected existing client manifest')


def build(dest, check=False):
    guard(dest, check)
    files = assemble(schemas(dest))
    if not check:
        for key, data in files.items():
            p = dest / key
            p.parent.mkdir(exist_ok=True, parents=True)
            with p.open('wb' if key == MANIFEST else 'xb') as f:
                f.write(data)
    if any(read(dest / key) != data for key, data in files.items()):
        raise ValueError('Client package read-back mismatch')
    client_dir = dest / 'clients17'
    if {p.relative_to(dest).as_posix() for p in client_dir.rglob('*') if p.is_file()} != {
            name for name in files if name.startswith('clients17/')}:
        raise ValueError('Unexpected file in client tree')
    print('Verified', len(PACKAGES), 'client ZIPs and their desktop catalog')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dest', type=Path, required=True, help='Trusted, isolated stage with runtime installed')
    parser.add_argument('--check', action='store_true', help='Compare to the staged files without writing')
    opts = parser.parse_args()
    build(Path(os.path.abspath(opts.dest)), opts.check)


if __name__ == '__main__':
    if sys.argv[1:] == ['--export-schemas'] and Path(sys.executable).resolve() == Path.cwd() / RUNTIME:
        schema_export()
    else:
        main()
