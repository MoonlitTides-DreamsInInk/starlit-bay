"""Local owner sign-in preferences. Never expose saved credentials to the UI or the bus."""
import os

from . import identity13 as ids
from .foundation import dpapi, n

FILE = 'login102.wrapped'
_MANUAL = '请重新输入登录口令。'
_ERROR = '未能保存登录设置。请核对本机目录，或取消记住后重试。'


def _context(home):
    # Scope to this installation and this physical library and enrollment.
    ids._location(home)
    return n.blob(['bay-login-102', os.path.normcase(str(ids.ROOT)), os.path.normcase(str(home)),
                   list(n.node(home, True)),
                   [n.hashof(n.read(home / name).hex()) for name in ids.FILES.values()]])


def _read(home):
    path = home / FILE
    if not os.path.lexists(path):
        return {}
    try:
        raw = dpapi(n.read(path), _context(home), True)
        item = n.decode(raw)
        n.require(type(item) is dict and set(item) == {'auto', 'password'}
                  and type(item['auto']) is bool, _MANUAL)
        if item['password'] is not None:
            ids._password(item['password'])
        return item
    except Exception:
        # An unusable convenience file must never break manual sign-in or recovery.
        return {}


def status(home):
    saved = _read(home)
    return dict(rememberLogin=bool(saved), autoLogin=saved.get('auto', False),
                canUseSaved=saved.get('password') is not None,
                invalidLogin=not saved and os.path.lexists(home / FILE))


def _write(home, auto, password):
    item = dict(auto=auto, password=password)
    try:
        path = home / FILE
        sealed = dpapi(n.blob(item), _context(home))
        n.put(path, sealed, replace=os.path.lexists(path))
        n.require(_read(home) == item, _ERROR)
    except Exception:
        raise n.Problem(_ERROR) from None


def forget(home):
    try:
        path = home / FILE
        if os.path.lexists(path):
            ids._location(home)
            n.node(path)
            path.unlink()
        n.require(not os.path.lexists(path), _ERROR)
    except Exception:
        raise n.Problem('未能清除保存的登录信息，请核对本机目录。') from None


def disable_auto(home):
    saved = _read(home)
    n.require(saved, _MANUAL)
    _write(home, False, saved['password'])


def credentials(home, body, allow_saved):
    flags = {'rememberLogin', 'autoLogin'}
    fields = set(body) - {'op', 'password', 'resident'}
    n.require('password' in body and (not fields or fields == flags)
              and all(type(body[k]) is bool for k in fields)
              and ('resident' not in body or type(body['resident']) is bool), _MANUAL)
    remember, auto = body.get('rememberLogin', False), body.get('autoLogin', False)
    n.require(not auto or remember, '自动登录需要先记住密码。')
    password = body.pop('password')
    if password is None:
        n.require(remember and allow_saved, _MANUAL)
        saved = _read(home)
        password = saved.get('password')
        n.require(password is not None, _MANUAL)
        # Consume before attempting authentication. Even a failed or interrupted
        # sign-in cannot restart an auto-login loop.
        _write(home, saved['auto'], None)
    n.require(type(password) is str, _MANUAL)
    return password, remember, auto


def signed_in(home, remember, auto):
    # Keep just the two choices on disk while unlocked or manually locked.
    if remember:
        _write(home, auto, None)
    else:
        forget(home)


def clean_exit(home, auto, password):
    # Only re-arm after an explicit normal stop, never on EOF, lock or crash.
    n.require(_read(home) == dict(auto=auto, password=None), _ERROR)
    ids._password(password)
    _write(home, auto, password)
