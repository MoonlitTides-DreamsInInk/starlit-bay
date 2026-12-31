"""Offline enrollment and verified handoff to the existing LDC owner rebind service."""
import getpass
import hashlib
import importlib.util
import itertools
import os
from pathlib import Path
import re
import secrets
import sys
import time
import warnings

HERE = Path(__file__).resolve().parent
SVC = HERE / 'service'
PIN='a0b274fa199a9ba8cc22506c5bf48c45313daaa6f10524df30cb7836514e8025'


class Refused(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Refused(message)


def load_release():
    # Do not load application code from the selected instance.
    script = SVC / 'manager10.py'
    require(hashlib.sha256(script.read_bytes()).hexdigest() == PIN, '管理程序版本不符。')
    spec = importlib.util.spec_from_file_location('manager10', script)
    manager = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(manager)
    files = manager.verify()
    sys.path[:0] = [str(SVC), str(HERE / 'vendor')]
    return manager, files


manager, FILES = load_release()
from deploy07 import Instance, inventory
from keyring06 import Access, interactive, recovery_key
from storage import hashof, node, Locked
import win07
from shamir_mnemonic import generate_mnemonics, combine_mnemonics, Share, MnemonicError

FORMAT = 'LDC-SLIP39-1'
WORDS = 59


def parse(words):
    require(type(words) is str and 0 < len(words) <= 1024 and words.isascii(), '凭证文本格式错误。')
    phrase = ' '.join(words.lower().split())
    require(len(phrase.split()) == WORDS, '每份应有 59 个英文单词。')
    try:
        share = Share.from_mnemonic(phrase)
    except (MnemonicError, ValueError, IndexError, KeyError):
        raise Refused('凭证校验失败，请核对完整词组。') from None
    require(share.extendable and share.iteration_exponent == 1 and share.group_threshold == 1
            and share.group_count == 1 and share.group_index == 0 and share.member_threshold == 2
            and share.index in (0, 1, 2) and len(share.value) == 64 and share.mnemonic() == phrase,
            '不符合本版三取二凭证格式。')
    return share


def restore_pair(phrases):
    require(len(phrases) == 2, '必须提供两份不同凭证。')
    a, b = map(parse, phrases)
    require(a.index != b.index, '两份凭证的编号相同。')
    require(a.common_parameters() == b.common_parameters(), '两份凭证不属于同一组。')
    try:
        secret = combine_mnemonics([a.mnemonic(), b.mnemonic()])
    except (MnemonicError, ValueError):
        raise Refused('组合校验失败，请确认凭证来自同一次设置。') from None
    require(len(secret) == 64, '组合长度不符。')
    pair = (secret[:32].hex(), secret[32:].hex())
    recovery_key(pair)
    return pair


def split_pair(pair):
    recovery_key(pair)
    phrases = generate_mnemonics(1, [(2, 3)], bytes.fromhex(''.join(pair)))[0]
    for combo in itertools.combinations(phrases, 2):
        require(restore_pair(combo) == pair, '内部回读失败，未签发。')
    return phrases


def local_path(text, folder):
    path = Path(text.strip().strip('"'))
    require(path.is_absolute() and re.fullmatch(r'[A-Za-z]:\\', path.anchor)
            and '..' not in path.parts and ':' not in str(path)[2:]
            and win07.drive(path.anchor) in (2, 3), '请选择本地磁盘或可移动盘的绝对路径。')
    for parent in reversed(path.parents):
        node(parent, True)
    node(path, folder)
    return path.resolve(strict=True)


def save_card(folder, phrase, site, root, used):
    folder = local_path(str(folder), True)
    require(not folder.is_relative_to(root) and not folder.is_relative_to(HERE),
            '凭证不得放在数据库或程序目录内。')
    volume = folder.stat().st_dev
    require(volume not in used, '同一个卷不能保管第二份，请换独立介质或使用纸笔。')
    s = parse(phrase)
    path = folder / f'LDC-{site[:8]}-{s.identifier:04x}-{s.index + 1}.ldcshare'
    payload = (FORMAT + '\n' + s.mnemonic() + '\n').encode('ascii')
    with path.open('xb') as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    require(read_card(path) == phrase, '写入后回读失败，请核对该介质。')
    used.add(volume)
    return path


def read_card(path):
    path = local_path(str(path), False)
    require(path.suffix.lower() == '.ldcshare', '请选择 .ldcshare 格式的凭证。')
    with path.open('rb') as f:
        raw = f.read(1201)
    require(len(raw) <= 1200 and raw.isascii(), '文件过大或格式错误。')
    lines = raw.decode('ascii').splitlines()
    require(len(lines) == 2 and lines[0] == FORMAT, '不是本版凭证。')
    return parse(lines[1]).mnemonic()


class CheckedInstance(Instance):
    approved = None

    def snapshot(self, store):
        h = store.current()
        require(h['phase'] == 'clean' and not h['candidate'], '实例未正常停服或有待处理副本。请先离线核查。')
        data = store.confirm_owner(store.read(h['active']))
        require(data.get('owner'), '此实例尚未认领，请走首次登记。')
        return dict(site=h['site'], anchor=hashof(h), port=self.configured(store),
                    locked=data['security']['locked'],
                    devices=sum(v['state'] != 'revoked' for v in data['devices'].values()),
                    invites=sum(v['stage'] in ('issued', 'pending') for v in data['invitations'].values()))

    def check(self, access):
        require(access.rescue, '必须用离线凭证核对。')
        with self.exclusive(), self.offline(access) as store:
            inventory(self.program, self.files)
            status = self.snapshot(store)
            require(self.diagnose(store)['state'] == 'clean', '离线复核未通过，已停止。')
            return status

    def ready(self, store):
        # Called by Service.start with the manager lock held, before the revoking worker starts.
        require(store.ring.rescue and self.approved is not None
                and self.snapshot(store) == self.approved, '实例状态已变化。请重新验证并确认。')
        self.approved = None
        return super().ready(store)
