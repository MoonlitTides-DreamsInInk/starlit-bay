"""Assemble and re-check a local release from a clean source ZIP. No network publication."""
# SPDX-License-Identifier: MPL-2.0
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import ROOT, NAME, VERSION, BUNDLED_MODULES, PY, packaged_doc, read_file, require, sha
from check_source import check, safe_relative_name
from pack_clients import VERSION as CLIENT_VERSION


def archive(path, rows, prefix='', unpack=None):
    """Write exact paths and compare every entry before running anything from the archive."""
    expected = {prefix + name:raw for name,raw in rows.items()}
    require(expected and all(map(safe_relative_name, expected)), 'Unsafe release path')
    require(len(expected) == len({k.casefold() for k in expected}), 'Collision in release archive')
    with ZipFile(path, 'x', compression=ZIP_DEFLATED) as z:
        for name,raw in sorted(expected.items()):
            item = ZipInfo(name, (2026,12,31,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item,raw,compress_type=ZIP_DEFLATED)
    with ZipFile(path) as z:
        require(z.namelist() == sorted(expected) and z.testzip() is None, 'Unexpected ZIP contents')
        for name,raw in expected.items():
            payload = z.read(name)
            require(raw == payload, 'ZIP differs from source: ' + name)
            if unpack:
                target = unpack/name
                require(target.resolve().is_relative_to(unpack), 'Unexpected path')
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open('xb') as stream:
                    stream.write(payload)
    print('Verified ZIP', path.name, len(expected), 'files', flush=True)


def release(out, cache, offline=False, desktop=False):
    require(sys.platform == 'win32', 'Use Windows x64 for release checks')
    require(not os.path.lexists(out) and out.resolve()==out and out != ROOT
            and not out.is_relative_to(cache) and not cache.is_relative_to(out), 'Choose a fresh output folder')
    sources = check()
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent,prefix='.sb-r-') as temp:
        scratch = Path(temp)
        assets = scratch/'release'
        assets.mkdir()
        runs = scratch/'tmp'
        runs.mkdir()
        src = scratch/'src'
        archive(assets/(NAME+'-source.zip'),sources,NAME+'/',src)
        repo = src/NAME
        env = dict(os.environ,TEMP=str(runs),TMP=str(runs),PYTHONDONTWRITEBYTECODE='1')

        def call(*args):
            print('Checking',args[0],flush=True)
            subprocess.run([sys.executable,*PY,*map(str,args)],cwd=repo,env=env,
                           stdin=subprocess.DEVNULL,check=True,timeout=900)

        call('tools/check_source.py')
        call('-m','unittest','discover','-s','tests')
        dest = scratch/'app'
        call('tools/build.py','--cache',cache,'--dest',dest,*(['--offline'] if offline else []))
        # Get the Windows file list only from the fresh, verified build.
        binaries = {p.relative_to(dest).as_posix():read_file(p) for p in dest.rglob('*') if p.is_file()}
        module_set = {name:data for name,data in binaries.items() if name.startswith('packages/')}
        require(module_set.keys() == {'packages/'+name for name in BUNDLED_MODULES},
                'Unexpected starter module set')
        module_set.update({k:packaged_doc(k) for k in ('LICENSE', 'BRAND.md','docs/MODULES.md','docs/NOTICE.md')})
        archive(assets/(NAME+'-modules.zip'),module_set)
        for kind in ('codex','dsh','sdk'):
            name = f'Bay-{kind}-{CLIENT_VERSION}.zip'
            (assets/name).write_bytes(binaries['clients17/packages/'+name])
        full = scratch/'win'
        archive(assets/(NAME+'-windows-x64.zip'),binaries,NAME+'/',full)
        app = full/NAME
        call('tools/verify_dist.py',app)
        def cases(*scripts):
            for script in scripts:
                call('tests/'+script,'--dist',app)

        # Each lane stages a private copy. The clean media remains read-only.
        # Keep the two Windows UI probes sequential on their private desktops.
        if desktop:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=2) as pool:
                ui=pool.submit(cases,'native_smoke.py','smoke_setup121.py','smoke_start130.py')
                sample=pool.submit(cases,'smoke_example130.py')
                cases('smoke_install.py','smoke_desktop.py','smoke_onboard121.py')
                ui.result()
                sample.result()
        else:
            cases('smoke_install.py','smoke_desktop.py','smoke_example130.py','smoke_onboard121.py')
        require({p.relative_to(app).as_posix():sha(read_file(p)) for p in app.rglob('*') if p.is_file()} ==
                {k:sha(v) for k,v in binaries.items()},'Tests changed the candidate')
        checksums = ''.join(f'{sha(read_file(p))}  {p.name}\n' for p in sorted(assets.glob('*.zip')))
        require(len(checksums.splitlines()) == 6, 'Incomplete asset inventory')
        (assets/'SHA256SUMS.txt').write_bytes(checksums.encode('ascii'))
        require(not os.path.lexists(out), 'Release target appeared during tests')
        assets.rename(out)
    print('Verified local candidate:',out,flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path,default=ROOT/'artifacts')
    ap.add_argument('--cache',type=Path,default=ROOT/'.cache/packages')
    ap.add_argument('--offline',action='store_true')
    ap.add_argument('--with-desktop',action='store_true',help='Also exercise the native desktop on an interactive Windows machine')
    opts = ap.parse_args()
    release(Path(os.path.abspath(opts.out)), Path(os.path.abspath(opts.cache)), opts.offline,opts.with_desktop)
