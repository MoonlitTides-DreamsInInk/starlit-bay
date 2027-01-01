"""Private child entry point for the exact, locally approved first-party package.
The parent pipes a length-delimited bundle before the existing worker protocol.
No module path, Python expression, credential or package argument comes from a view.
"""
from pathlib import Path
import importlib.util
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from desktop import business110

_SIZE = struct.Struct('!I')


def frame(raw):
    if not 0 < len(raw) <= business110.MAX_BYTES:
        raise ValueError('Invalid module length')
    return _SIZE.pack(len(raw)) + raw


def _read(size):
    buf = bytearray()
    while len(buf) < size:
        part = sys.stdin.buffer.read(size-len(buf))
        if not part:
            raise EOFError()
        buf.extend(part)
    return bytes(buf)


class _Bundle:
    """Only named, checked Python sources can be resolved by this finder."""
    def __init__(self, files):
        self.modules = {}
        for path, data in files.items():
            if path.endswith('.py'):
                module = path[:-3].replace('/', '.')
                if module.startswith('archive.'):
                    module = module.split('.')[1]
                self.modules[module] = (path, data)

    def find_spec(self, fullname, path=None, target=None):
        if fullname in self.modules:
            return importlib.util.spec_from_loader(fullname, self)
        if fullname in ('modules.collaboration', 'modules.social17', 'modules.exchange'):
            raise ModuleNotFoundError(fullname)
        return None

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        name, source = self.modules[module.__name__]
        module.__file__ = str(ROOT/name)
        exec(compile(source, module.__file__, 'exec', dont_inherit=True), module.__dict__)


_STORE = ('agents', 'archive_worker', 'bridge', 'folders', 'lab', 'organizer11',
          'profiles', 'records', 'searchindex', 'codex_once')


def store_files(payloads):
    """Compose fixed trusted store code with *only* the attached feature files.

    A legacy combined package contains a former copy of the store. Never execute
    that copy or let it replace current access checks, even after rollback.
    """
    if not payloads or payloads.keys() - {'archive-room', 'memory'}:
        raise ValueError('Invalid private record modules')
    files = {}
    for name in _STORE:
        src = ROOT / 'recordstore' / (name + '.py')
        if src.resolve(strict=True) != src:
            raise ValueError('Unexpected store path')
        key = ('modules/' if name == 'archive_worker' else 'archive/') + name + '.py'
        files[key] = src.read_bytes()
    for mid, names in (('archive-room', ('history11','history_events11')),
                       ('memory', ('daily_record12','curate11'))):
        for name in names:
            key = 'archive/' + name + '.py'
            if key in payloads.get(mid, {}):
                files[key] = payloads[mid][key]
    return files


def _package(mid, header=None):
    size, = _SIZE.unpack(header if header is not None else _read(_SIZE.size))
    if not 0 < size <= business110.MAX_BYTES:
        raise ValueError('Invalid module length')
    return business110.load_payload(_read(size), mid)


def _store(header):
    if header == b'SB14':
        flags = _read(1)[0]
    else:
        # Original single-frame launchers can only select their own features.
        flags = 1
    if flags not in (1, 2, 3, 5):
        raise ValueError('Invalid selection')
    payloads = {}
    if flags & 1:
        a = _package('archive-room', header if header != b'SB14' else None)
        payloads['archive-room'] = a
        if flags & 4 or (header != b'SB14' and 'archive/daily_record12.py' in a):
            if 'archive/daily_record12.py' not in a:
                raise ValueError('Invalid legacy selection')
            payloads['memory'] = a
    if flags & 2:
        payloads['memory'] = _package('memory')
    return store_files(payloads), frozenset(payloads)


def run():
    if len(sys.argv) != 2 or sys.argv[1] not in business110.IDS:
        raise ValueError('Invalid module')
    if sys.argv[1] == 'archive-room':
        files, features = _store(_read(_SIZE.size))
        sys.meta_path.insert(0, _Bundle(files))
        from modules.archive_worker import main
        main(features)
    elif sys.argv[1] in ('collaboration','exchange'):
        sys.meta_path.insert(0, _Bundle(_package(sys.argv[1])))
        # The shared dispatcher uses the new bundle's modules.* implementation.
        import runpy
        runpy.run_path(str(ROOT/'modules/side_worker.py'), run_name='__main__')


if __name__ == '__main__':
    try:
        run()
    except (BrokenPipeError, EOFError):
        pass
