"""Check the complete private runtime, service manifest and application files."""
# SPDX-License-Identifier: MPL-2.0
import hashlib
import json
from pathlib import Path
import stat

BASE = Path(__file__).resolve().parents[1]


def require(test):
    if not test:
        raise ValueError('底座文件核对失败，请保留数据，重新解压完整的软件包。')


def regular(path, *, directory=False):
    entry = path.lstat()
    require(not getattr(entry, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    require(stat.S_ISDIR(entry.st_mode) if directory else stat.S_ISREG(entry.st_mode) and entry.st_nlink == 1)


def digest(path):
    regular(path)
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inventory():
    paths = {}
    for name in ('ORIGIN.json', 'verify.cmd'):
        paths[name] = digest(BASE / name)
    pending = [BASE / 'app', BASE / 'tools']
    while pending:
        node = pending.pop()
        regular(node, directory=True)
        for child in node.iterdir():
            if child.is_dir():
                pending.append(child)
            else:
                paths[child.relative_to(BASE).as_posix()] = digest(child)
    return paths


def verify():
    regular(BASE, directory=True)
    regular(BASE / 'CODE.sha256')
    files = inventory()
    checked = ''.join(f'{files[key]}  {key}\n' for key in sorted(files)).encode()
    require((BASE / 'CODE.sha256').read_bytes() == checked)
    manifest = 'app/service/release10.json'
    origin = json.loads((BASE / 'ORIGIN.json').read_bytes())
    require(files[manifest] == origin['derived_manifest_sha256'])
    service = json.loads((BASE / manifest).read_bytes())
    require(service and all(files.get('app/service/' + name) == h for name, h in service.items()))
    return len(files)


if __name__ == '__main__':
    try:
        print('PASS core files:', verify(), flush=True)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit('Core verification failed. Check the original package.') from exc
