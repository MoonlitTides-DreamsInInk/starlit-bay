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


def run():
    if len(sys.argv) != 2 or sys.argv[1] not in business110.IDS:
        raise ValueError('Invalid module')
    size, = _SIZE.unpack(_read(_SIZE.size))
    if not 0 < size <= business110.MAX_BYTES:
        raise ValueError('Invalid module length')
    files = business110.load_payload(_read(size), sys.argv[1])
    sys.meta_path.insert(0, _Bundle(files))
    if sys.argv[1] == 'archive-room':
        from modules.archive_worker import main
        main()
    else:
        # The shared dispatcher uses the new bundle's modules.* implementation.
        import runpy
        runpy.run_path(str(ROOT/'modules/side_worker.py'), run_name='__main__')


if __name__ == '__main__':
    try:
        run()
    except (BrokenPipeError, EOFError):
        pass
