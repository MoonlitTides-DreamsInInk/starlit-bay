"""Single-code recovery for new libraries. The backup writer only has a public key.
Local repair shares and the private backup key use separate authenticated envelopes.
The portable file never contains the local repair shares or a Windows protector.
"""
import base64
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import struct
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from .foundation import n
from . import identity13 as ids, vault203 as vault

_FILE = 'recovery101.wrapped'
_MODE = 'recovery101.flag'
_MAGIC = b'HXWBAK2\n'
_PREFIX = struct.Struct('>8sHQ')
_RSA_BYTES = 384
_MIN_BOX, _MAX_BOX = 256, 4096
_LABEL = b'huanxingwan/portable/2'
_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
_BAD = '请核对这份备份的 16 位恢复码和文件完整性。原文件没有改动。'
_FAIL = '恢复设置无法核对。请保留本机库和之前的跨机备份，不要重建原库。'
_WRITE = '本机备份已保存，跨机文件未能核验。请保留旧文件，检查空间和设置后重试。'
_SIZE = '业务内容超过单包 512 MiB，未更新跨机备份。请保留原库。'


def generate():
    return ''.join(secrets.choice(_ALPHABET) for _ in range(16))


def normalized(value):
    n.require(type(value) is str and value.isascii() and len(value) <= 48, _BAD)
    code = value.replace(' ', '').replace('-', '').upper()
    n.require(len(code) == 16 and all(c in _ALPHABET for c in code), _BAD)
    return code


def _key(code, salt):
    return Argon2id(salt=salt, length=32, iterations=3, lanes=4,
                    memory_cost=65536).derive(normalized(code).encode('ascii'))


def _protect(code, data, purpose):
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    return salt + nonce + AESGCM(_key(code, salt)).encrypt(nonce, data, _LABEL + purpose)


def _unprotect(code, box, purpose):
    return AESGCM(_key(code, box[:16])).decrypt(box[16:28], box[28:], _LABEL + purpose)


def _b64(data):
    return base64.b64encode(data).decode('ascii')


def _bin(data):
    return base64.b64decode(data, validate=True)


def _oaep():
    return padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=_LABEL)


def _private(code, box):
    key = serialization.load_der_private_key(_unprotect(code, box, b'/private'), password=None)
    if not isinstance(key, rsa.RSAPrivateKey) or key.key_size != 3072:
        raise ValueError('key type')
    return key


def prepare(code, pair):
    # No existing dual-code credentials are converted or truncated.
    code = normalized(code)
    n.assist.recovery_key(pair)
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    private = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.DER,
                                            serialization.PublicFormat.SubjectPublicKeyInfo)
    wrapped = _protect(code, private, b'/private')
    shares = _protect(code, bytes.fromhex(''.join(pair)), b'/repair')
    check = _private(code, wrapped)
    probe = secrets.token_bytes(32)
    n.require(_MIN_BOX <= len(wrapped) <= _MAX_BOX and
              check.decrypt(key.public_key().encrypt(probe, _oaep()), _oaep()) == probe and
              _unprotect(code, shares, b'/repair') == bytes.fromhex(''.join(pair)), _FAIL)
    return dict(public=_b64(public), box=_b64(wrapped), repair=_b64(shares))


def enabled(home):
    if any(os.path.lexists(home/k) for k in (_MODE, _FILE)):
        return True
    # Do not silently downgrade a damaged single-code library to local-only backups.
    if os.path.lexists(home/ids.FILES['owner']):
        try:
            return 'backup101' in ids._sealed(home, ids.FILES['owner'])
        except Exception:
            pass  # The normal offline checks reject a damaged owner registration.
    return False


def register(home, plan):
    # Called before removing the pending-creation marker, after owner authentication.
    site = ids._offline(home)
    fp = ids._read(home, site, 'owner')['fp']
    record = dict(plan=plan, site=site, fp=fp, version=2)
    if not os.path.lexists(home/_FILE):
        ids._sealed(home, _FILE, record)
    n.require(ids._sealed(home, _FILE) == record, _FAIL)
    if not os.path.lexists(home/_MODE):
        n.put(home/_MODE, b'HXW2')
    n.require(n.read(home/_MODE) == b'HXW2', _FAIL)


def _record(home):
    n.require(n.read(home/_MODE) == b'HXW2', _FAIL)
    rec = ids._sealed(home, _FILE)
    n.require(rec['version'] == 2, _FAIL)
    if os.path.lexists(home/ids.FILES['owner']):
        owner = ids._read(home, rec['site'], 'owner')
        n.require(owner['fp'] == rec['fp'] and
                  owner.get('backup101') == hashlib.sha256(n.blob(rec['plan'])).hexdigest(), _FAIL)
    return rec


def local_pair(home, code):
    try:
        data = _unprotect(code, _bin(_record(home)['plan']['repair']), b'/repair')
        n.require(len(data) == 64, _BAD)
        return [data[:32].hex(), data[32:].hex()]
    except Exception:
        raise n.Problem('无法核对恢复码或本机登记。也可在新安装中用 .hxwbak 文件恢复。') from None


def _read(source):
    # All lengths are bounded before allocation. The suite fixes KDF costs.
    with vault._location(source) as path, vault._stream(path) as file:
        size = vault._regular(file)
        prefix = file.read(_PREFIX.size)
        magic, nbox, plain = _PREFIX.unpack(prefix)
        n.require(magic == _MAGIC and _MIN_BOX <= nbox <= _MAX_BOX and
                  1 <= plain <= vault.MAX_PAYLOAD and
                  size == _PREFIX.size + nbox + _RSA_BYTES + 12 + plain + 16, _BAD)
        box, wrapped, nonce = file.read(nbox), file.read(_RSA_BYTES), file.read(12)
        body = file.read(plain+16)
        n.require(len(body) == plain+16 and not file.read(1), _BAD)
        header = prefix + box + wrapped + nonce
        digest = hashlib.sha256(header)
        digest.update(body)
        return header, box, wrapped, nonce, body, digest.hexdigest()


def _write(destination, payload, plan):
    n.require(0 < len(payload) <= vault.MAX_PAYLOAD, _SIZE)
    public = serialization.load_der_public_key(_bin(plan['public']))
    box = _bin(plan['box'])
    n.require(isinstance(public, rsa.RSAPublicKey) and public.key_size == 3072 and
              _MIN_BOX <= len(box) <= _MAX_BOX, _FAIL)
    key, nonce = AESGCM.generate_key(bit_length=256), secrets.token_bytes(12)
    wrapped = public.encrypt(key, _oaep())
    header = _PREFIX.pack(_MAGIC, len(box), len(payload)) + box + wrapped + nonce
    body = AESGCM(key).encrypt(nonce, payload, header)
    with vault._location(destination) as path:
        n.require(not os.path.lexists(path), '请选择一个未使用的跨机备份文件名。')
        with vault._stream(path, writing=True) as stream:
            info = vault._write(stream, header, body)
    del body
    head, _, _, iv, ciphertext, digest = _read(destination)
    n.require(head == header and digest == info['sha256'] and
              AESGCM(key).decrypt(iv, ciphertext, head) == payload, _WRITE)
    return digest


def open_package(source, code, expected=None):
    from . import transfer203 as transfer
    try:
        code = normalized(code)
        header, box, wrapped, nonce, body, digest = _read(source)
        if expected is not None:
            n.require(type(expected) is str and hmac.compare_digest(digest, expected), _BAD)
        key = _private(code, box).decrypt(wrapped, _oaep())
        plain = AESGCM(key).decrypt(nonce, body, header)
        del body
        doc, report = transfer.decode(plain, dict(sha256=digest, version=2))
        return doc, report
    except Exception:
        raise n.Problem(_BAD) from None


def verify(source, code):
    _, report = open_package(source, code)
    return dict(report, message='跨机备份已解密，业务资料已核对。请保管好原文件和 16 位码。')


class _Writer:
    """One authorized automatic cold export. Never supplied by a client request."""
    def __init__(self, home):
        rec = _record(home)
        self.home, self.site, self.fp = home, rec['site'], rec['fp']
        self.plan = rec['plan']

    def check(self, home, site, fp):
        n.require(self.home == home and self.site == site and self.fp == fp and
                  _record(home)['plan'] == self.plan, _FAIL)


def publish(p, event, previous):
    """Under the same offline desktop lock as the fresh/verified local point."""
    from . import transfer203 as transfer
    home = p.root.parent
    if not enabled(home):
        return event
    try:
        writer = _Writer(home)
        cold = Path(event['path'])
        parent = cold.parent
        if (previous and previous.get('path') == str(cold) and previous.get('portable')
                and Path(previous['portable']).parent == parent):
            old = Path(previous['portable'])
            try:
                head, box, _, _, body, digest = _read(old)
                del body
                if box == _bin(writer.plan['box']) and digest == previous['digest']:
                    return dict(event, portable=str(old), digest=digest,
                                message='已核验本机和跨机备份。跨机文件为 '+old.name)
            except Exception:
                pass  # Preserve a missing or changed artifact, select a new name below.
        doc = transfer._capture(p, writer)
        transfer._validate(doc)
        payload = n.blob(doc)
        del doc
        name = '幻星湾-' + time.strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(4) + '.hxwbak'
        target = parent/name
        digest = _write(target, payload, writer.plan)
        return dict(event, portable=str(target), digest=digest,
                    message='本机备份已核验。跨机文件已保存并读回。'+name)
    except Exception as ex:
        return dict(event, result='failed', message=_SIZE if str(ex) == _SIZE else _WRITE)


def export(home, destination, code, password):
    """Interactive export still requires the owner's login and their recovery code."""
    from . import transfer203 as transfer, recovery13 as media
    try:
        code = normalized(code)
        ids._password(password)
        n.require(code not in str(destination).upper().replace(' ', '').replace('-', '') and
                  not destination.is_relative_to(home), _BAD)
        with media._lock(home) as p:
            writer = _Writer(home)
            writer.check(home, ids._offline(home), ids._read(home, ids._offline(home), 'owner')['fp'])
            private = _private(code, _bin(writer.plan['box']))
            n.require(private.public_key().public_numbers() ==
                      serialization.load_der_public_key(_bin(writer.plan['public'])).public_numbers(), _BAD)
            doc = transfer._capture(p, password)
            transfer._validate(doc)
            payload = n.blob(doc)
            del doc
            digest = _write(destination, payload, writer.plan)
            del payload
            _, result = open_package(destination, code, digest)
            return dict(result, message='跨机备份已导出并用本库恢复码解密核验。')
    except n.Problem:
        raise
    except Exception:
        raise n.Problem('跨机备份未确认。请核对 16 位码、所有者口令、未使用的文件名和独立位置。') from None
