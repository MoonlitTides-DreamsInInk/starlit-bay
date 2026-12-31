"""Plain-text module translations. No extraction, cross-module merge or execution."""
# SPDX-License-Identifier: MPL-2.0
import re

FILE = 'locales/en.json'
MAX_BYTES = 192 * 1024
_BAD = '语言包须为 UTF-8 纯文本词典，保留原文占位符，且只含本模块可用的词条。'
_TOKEN = re.compile(r'\{(?:[a-zA-Z_]\w*|[0-9]+)\}')
_LINK = re.compile(r'[<>]|(?:java|vb)script\s*:|\bdata\s*:[^,\s]*,', re.I)


def validate(en):
    """The public business modules may contain UI strings with intentional spacing."""
    if type(en) is not dict or not 1 <= len(en) <= 2500:
        raise ValueError(_BAD)
    for key, value in en.items():
        for text in (key, value):
            if (type(text) is not str or not text.strip() or len(text) > 1200
                    or not text.replace('\u00a0', ' ').replace('\u3000', ' ').isprintable()
                    or _LINK.search(text)):
                raise ValueError(_BAD)
        if (key in ('__proto__', 'prototype', 'constructor')
                or sorted(_TOKEN.findall(key)) != sorted(_TOKEN.findall(value))):
            raise ValueError(_BAD)
    return en


def read(raw):
    from .hxwmod104 import read_json
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError(_BAD)
    return validate(read_json(raw))


def active(bus):
    """Read verified images at their existing attachment point, never loose files.

    A status transition and its module image share a lock. Inactive, failed and
    legacy modules return no translations. Owner-supplied local tools are kept
    out of this public view and filtered with their individual manual sections.
    """
    from . import business110, installed110
    result = {}
    for mid in business110.IDS:
        slot = installed110.target(bus, mid)
        with slot.lock:
            if slot.status == 'enabled' and slot.image is not None and slot.image.en:
                result[mid] = dict(slot.image.en)
    return result


def tool_entries(record, *lines):
    """A tool may translate only its own fields in a response already granted."""
    en = record.get('en')
    if not en:
        return {}
    visible = {line: en[line] for line in lines if line in en}
    return {'en': visible} if visible else {}


def project_guides(bus, rows, updates, articles):
    """A tab may predate a module change. Bind the current guide at read time.

    The catalog has already filtered by role. Share only the displayed fields
    and never translate a previous edition with the current module's text.
    """
    from . import business110, installed110
    for row in rows:
        sid = row['id']
        key = sid.removeprefix('mod-')
        if key not in business110.IDS or row.get('status') != 'enabled':
            continue
        slot = installed110.target(bus, key)
        with slot.lock:
            image = slot.image
            if slot.status != 'enabled' or image is None or image.version != row['version']:
                continue
            source = {'en': image.en}
            row.update(tool_entries(source, row['title'], row['summary'], row['changes']))
            for update in updates:
                if update['section'] == sid and update['version'] == row['version']:
                    update.update(tool_entries(source, update['title'], update.get('changes', '')))
            article = articles[sid]
            if not article['historical'] and article['version'] == row['version']:
                article.update(tool_entries(source, article['title'], article['summary'],
                                            article['changes'], *article['steps'], *article['notes']))
