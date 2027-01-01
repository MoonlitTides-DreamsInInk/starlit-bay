"""Bounded Zstandard reader for this Windows pilot. Never extract chat logs to disk."""
import ctypes as c
from functools import lru_cache
from hashlib import sha256
from io import RawIOBase
from pathlib import Path

# One locally verified Git for Windows installation, not PATH or a session-provided DLL.
DLL = Path(r'C:\Program Files\Git\mingw64\bin\libzstd.dll')
PIN = 'b95c223a9548a9ecf51377c962e0bc8f0c51eb0c6f67a296dbc885996f0dd40d'
BLOCK = 256 * 1024


class _Buffer(c.Structure):
    _fields_ = [('address',c.c_void_p), ('size',c.c_size_t), ('pos',c.c_size_t)]


@lru_cache(maxsize=1)
def library():
    if (DLL.resolve(strict=True)!=DLL or DLL.stat().st_size>16*1024*1024 or
            sha256(DLL.read_bytes()).hexdigest()!=PIN):
        raise OSError('unrecognized_zstd_runtime')
    z = c.CDLL(str(DLL), winmode=0x800)
    ptr = c.c_void_p
    bp = c.POINTER(_Buffer)
    for name, result, args in (
        ('ZSTD_createDStream',ptr,[]), ('ZSTD_freeDStream',c.c_size_t,[ptr]),
        ('ZSTD_isError',c.c_uint,[c.c_size_t]), ('ZSTD_initDStream',c.c_size_t,[ptr]),
        ('ZSTD_DCtx_setParameter',c.c_size_t,[ptr,c.c_int,c.c_int]),
        ('ZSTD_decompressStream',c.c_size_t,[ptr,bp,bp])):
        method = getattr(z,name)
        method.argtypes,method.restype = args,result
    return z


class ZstdRaw(RawIOBase):
    """Decode concatenated frames, checking even the last frame before accepting a file."""
    def __init__(self, stream):
        super().__init__()
        self._ctx = None
        self._z = z = library()
        self._ctx = z.ZSTD_createDStream()
        if not self._ctx:
            raise OSError('bad_zstd_stream')
        # ZSTD_d_windowLogMax = 100. Limit decoder window to 128 MiB.
        if (z.ZSTD_isError(z.ZSTD_initDStream(self._ctx)) or
                z.ZSTD_isError(z.ZSTD_DCtx_setParameter(self._ctx,100,27))):
            self.close()
            raise OSError('bad_zstd_header')
        self._stream = stream
        self._in = _Buffer()
        self._next = 1
        self._used = 0

    def readable(self):
        return True

    def readinto(self, dst):
        if not self._ctx:
            raise ValueError('closed_zstd')
        if not len(dst):
            return 0
        buf = (c.c_char*len(dst)).from_buffer(dst)
        out = _Buffer(c.addressof(buf),len(dst),0)
        while not out.pos:
            if self._in.pos==self._in.size:
                raw = self._stream.read(BLOCK)
                if not raw and self._next==0:
                    return 0
                self._buf = c.create_string_buffer(raw)
                self._in = _Buffer(c.addressof(self._buf),len(raw),0)
            prev = self._in.pos
            self._next = self._z.ZSTD_decompressStream(self._ctx,c.byref(out),c.byref(self._in))
            if self._z.ZSTD_isError(self._next) or (not out.pos and prev==self._in.pos):
                raise OSError('invalid_or_truncated_zstd')
        self._used += out.pos
        if self._used>64*1024**3:
            raise OSError('zstd_size_limit')
        return out.pos

    def close(self):
        if self._ctx:
            self._z.ZSTD_freeDStream(self._ctx)
            self._ctx = None
        super().close()
