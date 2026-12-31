"""Offline, data-only .hxwmod v1. Never extract entries or execute package text."""
from hashlib import sha256
from io import BytesIO
import json
import re
import struct
import zipfile

from .catalog import SLOTS
from . import locales130

MAX_BYTES = 262144
_LIMITS = {'manifest.json': 4096, 'admin.json': 32768, 'assistant.json': 32768,
           'tool.json': 4096, 'changes.txt': 1200}
_TRANSLATED_LIMITS = {**_LIMITS, locales130.FILE: 49152}
_RESERVED = {slot[0] for slot in SLOTS} | set(
    'base onboarding account wake daily identity archive talk work inbox transit modules recovery updates'.split())
_META = {'id', 'name', 'version', 'summary', 'scope'}
_BODY = {'admin', 'assistant', 'tool', 'changes'}
_PROTOCOL = {'format': 1, 'api': 1}
_PART = r'(?:0|[1-9][0-9]{0,5})'
_SECRET = re.compile(
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----|bearer\s+\S+|sk-[a-z0-9_-]{16,}|[0-9a-f]{32,}'
    r'|(?:password|secret|token|api[_ -]?key|authorization|cookie|密码|口令|令牌|密钥|凭证|凭据)["\x27]?\s*[:：=]\s*\S',
    re.I)


def _require(ok, message='模块包的字段或类型不符合要求。'):
    if not ok:
        raise ValueError(message)


def _keys(obj, fields):
    _require(type(obj) is dict and obj.keys() == fields)


def _plain(value, limit):
    _require(type(value) is str and 0 < len(value) <= limit and value.strip() == value
             and value.isprintable() and not re.search(r'[<>]|(?:java|vb)script\s*:|data\s*:', value, re.I),
             f'请使用不超过 {limit} 字的单行纯文本，去掉标记和首尾空格。')
    _require(not _SECRET.search(value), '请移除模块中的疑似凭证。')


def _check(data, *, retained=False):
    _require(type(data) is dict)
    _keys(data, _META | _BODY | ({'en'} if 'en' in data else set()))
    mid, version = data['id'], data['version']
    _require(type(mid) is str and re.fullmatch('[a-z][a-z0-9-]{0,31}', mid)
             and (mid not in _RESERVED or retained and mid == 'memory')
             and not re.fullmatch('sk-[a-z0-9-]{16,}', mid),
             '模块标识不合法或已由内置功能占用。')
    _require(type(version) is str and re.fullmatch(rf'{_PART}\.{_PART}\.{_PART}', version),
             '模块版本应为三段数字，例如 1.0.0。')
    _require(type(data['scope']) is str and data['scope'] in ('archive', 'talk', 'work'),
             '助手手册的权限范围无效。')
    _plain(data['name'], 40)
    _plain(data['summary'], 200)
    _plain(data['changes'], 300)
    for key in ('admin', 'assistant'):
        book = data[key]
        _keys(book, {'title', 'steps', 'notes'})
        _plain(book['title'], 64)
        for field, minimum in (('steps', 1), ('notes', 0)):
            lines = book[field]
            _require(type(lines) is list and minimum <= len(lines) <= 12,
                     '每份手册至少要有一步，步骤和提示各最多 12 条。')
            for line in lines:
                _plain(line, 300)
    tool = data['tool']
    _keys(tool, {'kind', 'label', 'hint', 'button'})
    _require(type(tool['kind']) is str and tool['kind'] in ('sum-lines', 'count-stats'),
             '当前工作台不支持这种工具。')
    for key, limit in (('label', 40), ('hint', 120), ('button', 20)):
        _plain(tool[key], limit)
    if 'en' in data:
        entries = locales130.validate(data['en'])
        allowed = {data['name'], data['summary'], data['changes'], tool['label'], tool['hint'], tool['button']}
        for role in ('admin', 'assistant'):
            book = data[role]
            allowed.update((book['title'], *book['steps'], *book['notes']))
        _require(entries.keys() <= allowed, '语言包只能翻译本工具的名称、字段和手册。')
        for line in entries.values():
            _plain(line, 1200)


def _json(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs))
    return obj


def read_json(raw):
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError('请检查 UTF-8 JSON 格式、层级和重复字段。') from None


def pack(data, *, _retained=False):
    """Build the sole wire encoding so a saved record can reproduce its digest."""
    _check(data, retained=_retained)
    files = {key + '.json': _json(data[key]) for key in ('admin', 'assistant', 'tool')}
    files['changes.txt'] = data['changes'].encode('utf-8')
    limits = _TRANSLATED_LIMITS if 'en' in data else _LIMITS
    if 'en' in data:
        files[locales130.FILE] = _json(data['en'])
    manifest = {key: data[key] for key in _META}
    manifest.update(_PROTOCOL, files={key: sha256(raw).hexdigest() for key, raw in files.items()})
    files['manifest.json'] = _json(manifest)
    stream = BytesIO()
    with zipfile.ZipFile(stream, 'w', allowZip64=False) as archive:
        for name in limits:
            _require(0 < len(files[name]) <= limits[name], '工具模块中的文件过大。')
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, files[name], compress_type=zipfile.ZIP_STORED)
    _require(len(stream.getvalue()) <= MAX_BYTES, '工具模块不能超过 256 KiB。')
    return stream.getvalue()


def _unpack(raw):
    try:
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            items = archive.infolist()
            limits = _TRANSLATED_LIMITS if len(items) == len(_TRANSLATED_LIMITS) else _LIMITS
            if ([item.orig_filename for item in items] != list(limits)
                    or any(item.flag_bits or item.compress_type != zipfile.ZIP_STORED
                           or item.external_attr != 0o100644 << 16
                           or not 0 < item.file_size == item.compress_size <= limits[item.filename]
                           for item in items)):
                raise zipfile.BadZipFile()
            return {item.filename: archive.read(item) for item in items}
    except (zipfile.BadZipFile, ValueError, OSError, RuntimeError, EOFError, struct.error, OverflowError):
        raise ValueError('模块包损坏，或文件名、大小、类型不符合要求。') from None


def parse(raw: bytes) -> dict:
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, '请选择不超过 256 KiB 的模块包。')
    files = _unpack(raw)
    manifest = read_json(files.pop('manifest.json'))
    _keys(manifest, _META | {'format', 'api', 'files'})
    _require(all(type(manifest[k]) is int and manifest[k] == v for k, v in _PROTOCOL.items()),
             '当前工作台不支持此模块包格式或接口版本。')
    _require(manifest['files'] == {k: sha256(v).hexdigest() for k, v in files.items()},
             '模块包内容与清单摘要不一致。')
    data = {key: manifest[key] for key in _META}
    if locales130.FILE in files:
        data['en'] = locales130.read(files[locales130.FILE])
    for key in ('admin', 'assistant', 'tool'):
        data[key] = read_json(files[key + '.json'])
    try:
        data['changes'] = files['changes.txt'].decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError('更新记录需要使用 UTF-8。') from None
    # Exact comparison also rejects hidden data, local header mismatches and ZIP extra fields.
    _require(pack(data) == raw, '模块包编码或 ZIP 结构不规范，请用配套工具重新生成。')
    return dict(data, digest=sha256(raw).hexdigest())


def validate(record, *, retained=False):
    _require(type(record) is dict)
    fields = _META | _BODY | ({'en'} if 'en' in record else set())
    _keys(record, fields | {'digest'})
    data = {key: record[key] for key in fields}
    _require(type(record['digest']) is str and sha256(pack(data, _retained=retained)).hexdigest() == record['digest'],
             '已保存的模块与原包摘要不一致。')


def run(record, text: str) -> str:
    validate(record, retained=True)
    _require(type(text) is str and len(text) <= 4096, '请输入不超过 4096 字的清单。')
    numbers = []
    for index, line in enumerate(text.replace('\r\n', '\n').split('\n'), 1):
        line = line.strip(' \t')
        if line:
            _require(re.fullmatch('[0-9]{1,9}', line), f'第 {index} 行请填 1 至 9 位非负整数。')
            _require(len(numbers) < 200, '每次最多清点 200 条。')
            numbers.append(int(line))
    _require(numbers, '请每行填写一个非负整数。')
    result = f'合计 {sum(numbers)}，条数 {len(numbers)}'
    if record['tool']['kind'] == 'count-stats':
        result += f'，最小值 {min(numbers)}，最大值 {max(numbers)}'
    return result
