"""Offline interface reservation only. No provider, account, discovery or transport.

The application keeps the recovery key. An adapter would receive only the
output of prepare_upload and return untrusted ciphertext to open_download.
Neither operation contacts a provider. See evidence/云端接口.md.
"""
from dataclasses import dataclass
from hashlib import sha256
import re
from typing import Protocol

from . import vault203 as vault


_BAD = '备份密文与选定的版本、长度或摘要不符，请保留原件。'


@dataclass(frozen=True, slots=True)
class CipherInfo:
    """Precisely the allowed transport metadata. The digest names the object."""
    version: int
    size: int
    sha256: str

    def __post_init__(self):
        if (type(self.version) is not int or self.version != vault.VERSION
                or type(self.size) is not int or not vault.MIN_SIZE <= self.size <= vault.MAX_SIZE
                or type(self.sha256) is not str or not re.fullmatch('[0-9a-f]{64}', self.sha256)):
            raise vault.VaultError(_BAD)


class BackupAdapter(Protocol):
    """Future boundary. Put is create-only. Get must enforce info.size while reading."""

    def put_new(self, info: CipherInfo, ciphertext: bytes) -> CipherInfo:
        ...

    def get(self, info: CipherInfo) -> bytes:
        ...


def prepare_upload(source, recovery_key) -> tuple[CipherInfo, bytes]:
    """Authenticate here and hand off that exact immutable snapshot, never a path."""
    raw = vault.verified_ciphertext(source, recovery_key)
    return CipherInfo(vault.VERSION, len(raw), sha256(raw).hexdigest()), raw


def open_download(expected: CipherInfo, ciphertext: bytes, recovery_key: str) -> bytes:
    """Compare the selected receipt and authenticate locally before business validation."""
    if (type(expected) is not CipherInfo or type(ciphertext) is not bytes
            or len(ciphertext) != expected.size or sha256(ciphertext).hexdigest() != expected.sha256):
        raise vault.VaultError(_BAD)
    return vault.decrypt_backup(ciphertext, recovery_key)
