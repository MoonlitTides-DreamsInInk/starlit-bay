"""Editable private identity card for the currently authenticated archive member."""
from bridge import Changed, Unavailable, check

from desktop.bay_roster import LABELS
AVATARS = ('lake', 'moon', 'pines', 'cabin', 'sky', 'dusk')
LIMITS = {
    'nickname': 24, 'role': 64, 'anniversary': 40, 'introduction': 480,
    'personality': 320, 'values': 320, 'hobbies': 320, 'favorites': 320, 'dislikes': 320,
    'communication': 320, 'boundaries': 480, 'habits': 320, 'strengths': 320,
    'goals': 480, 'notes': 1000,
}
# All examples are synthetic. Defaults are chosen by the trusted lab, never by a request field.
EXAMPLES = {}


def _default(alias, label):
    fields = dict.fromkeys(LIMITS, '')
    fields.update(nickname=label, avatar='lake')
    fields.update(EXAMPLES.get(alias, {}))
    return fields


def _validated(fields):
    check(isinstance(fields, dict) and set(fields) == set(LIMITS) | {'avatar'},
          '资料字段已变，请重新打开身份信息表。')
    check(fields['avatar'] in AVATARS, '请选择预设头像。')
    result = dict(avatar=fields['avatar'])
    for name, limit in LIMITS.items():
        value = fields[name]
        check(isinstance(value, str) and len(value) <= limit, '资料过长，请缩短后重试。')
        check(not any((ord(c) < 32 and c not in '\r\n') or 0x7f <= ord(c) <= 0x9f or
                      0xd800 <= ord(c) <= 0xdfff or 0x202a <= ord(c) <= 0x202e or
                      0x2066 <= ord(c) <= 0x2069 for c in value), '请移除不可见的控制字符。')
        value = value.strip()
        if name in ('nickname', 'role', 'anniversary'):
            check(len(value.splitlines()) <= 1, '基本信息请使用单行文字。')
        result[name] = value
    check(result['nickname'], '请填写常用称呼。')
    return result


def dispatch(ar, req):
    """Read or replace the complete private card using the revision currently on screen."""
    check(type(req) is dict and req.get('op') in ('profile_get', 'profile_save'))
    write = req['op'] == 'profile_save'
    check(set(req) == ({'op', 'revision', 'fields'} if write else {'op'}), '请只操作当前身份的资料。')
    v = ar.v
    with v.lock:
        before, writable = v.scope(write)
        if write and not writable:
            raise Unavailable('当前身份资料只读。')
        revision, stored = v.meta_read('profile')
        alias = getattr(ar, '_lab_alias', '')
        formal_label = getattr(ar, '_owner_label', None)
        label = formal_label or LABELS.get(alias, '合成成员')
        if revision:
            check(type(stored) is dict and stored.get('schema') == 'profile/1' and 'fields' in stored,
                  '无法识别已有资料，暂不允许覆盖。')
            fields = _validated(stored['fields'])
        else:
            check(not stored)
            fields = _default('' if formal_label else alias, label)
        if write:
            if req['revision'] != revision:
                raise Changed('另一窗口已修改身份信息，请重新读取后再保存。')
            fields = _validated(req['fields'])
            revision = v.meta_write('profile', dict(schema='profile/1', fields=fields), revision)
        if (before, writable) != v.scope(write):
            raise Unavailable('授权已经更新，请重新打开身份信息表。')
        return dict(revision=revision, fields=fields, writable=writable, label=label)
