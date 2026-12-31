"""Offline checks for the files that can enter the public source distribution."""
# SPDX-License-Identifier: MPL-2.0
from pathlib import Path, PurePosixPath, PureWindowsPath
import json
import re
import sys
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import ROOT, TOOLS, check_starters, check_core, sources, read_file, require
import pack_modules

LIST = TOOLS/'source-files.txt'
PRIVATE = re.compile(r'(?i)[a-z]:[\\/]+(?:users|documents and settings)[\\/]|'
                     r'-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----|'
                     r'github_pat_[A-Za-z0-9_]{30,}|\bgh[pousr]_[A-Za-z0-9]{30,}')
BAD_PARTS = {'.git','.codex','.dsh','.env','node_modules','体验数据','单机数据',
             'runtime','vendor','__pycache__','dist','.cache'}
BAD_EXT = {'.exe','.zip','.dll','.pyd','.wrapped','.hxwbak','.hxwmod','.hxwres',
           '.db','.jsonl','.pyc','.pem','.key','.p12','.log','.lnk'}


def safe_relative_name(name):
    p = PurePosixPath(name)
    return (bool(p.parts) and not p.is_absolute() and p.as_posix()==name
            and all(part != '..' and not part.endswith((' ','.')) and not PureWindowsPath(part).is_reserved()
                    for part in p.parts)
            and not re.search(r'[\\:<>"|?*\x00-\x1f]', name))


def valid_name(name):
    p = PurePosixPath(name.casefold())
    return (safe_relative_name(name) and p.suffix not in BAD_EXT
            and all(part not in BAD_PARTS and not part.startswith(('.ldc', '.env.')) for part in p.parts))


def source_map():
    # No scan of a personal tree, chat directories or the git index. Review new paths explicitly.
    extra = read_file(LIST).decode('utf8').splitlines()
    require(extra == sorted(set(extra)) and 'tools/source-files.txt' in extra, 'Bad source list')
    paths = {'platform/'+name: data for name,data in sources()}
    for name in extra:
        require(valid_name(name) and not name.startswith('platform/'), 'Unsafe source list entry')
        paths[name] = read_file(ROOT/name)
    require(len(paths) == len({path.casefold() for path in paths}), 'Case-folding collision')
    return paths


def scan_doc(file, text, paths):
    count = 0
    for url in re.findall(r'\]\(([^)\n]+)\)',text):
        if url.startswith(('https://','http://','mailto:')):
            continue
        name,_,anchor = unquote(url).partition('#')
        ref = (ROOT/file).parent / name if name else ROOT/file
        ref = ref.resolve().relative_to(ROOT).as_posix()
        require(ref in paths or any(p.startswith(ref+'/') for p in paths),
                f'Broken local link in {file}: {url}')
        if anchor and ref.endswith('.md'):
            headings = re.findall(r'^#{1,6}\s+(.+?)\s*$', paths[ref].decode('utf-8-sig'),re.M)
            slugs = {re.sub(r'[^\w -]','',h.lower()).replace(' ','-') for h in headings}
            require(anchor in slugs, f'Broken heading in {file}: {url}')
        count += 1
    return count


def check():
    paths = source_map()
    check_core({k[9:]:v for k,v in paths.items() if k.startswith('platform/')})
    links = 0
    for name,raw in paths.items():
        require(valid_name(name), f'Unexpected file type: {name}')
        if name.endswith('.png'):
            require(raw.startswith(b'\x89PNG\r\n\x1a\n'), f'Unexpected image format: {name}')
            continue
        text = raw.decode('utf-8-sig')
        require('\0' not in text and not PRIVATE.search(text), f'Check private material in {name}')
        if name.endswith('.json'):
            json.loads(text)
        if name.endswith('.py'):
            compile(raw,name,'exec')
        if name.endswith('.md'):
            links += scan_doc(name,text,paths)
    packages, _ = pack_modules.build()
    check_starters(packages)
    print(f'PASS source allowlists, {len(paths)} files, {links} local links, service pins, {len(packages)} modules')
    return paths


if __name__ == '__main__':
    check()
