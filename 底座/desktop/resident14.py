"""Opt-in member-only startup. The operator remains outside the running session."""
from contextlib import contextmanager
import os

from . import identity13 as ids, recovery13
from .foundation import core, n

GRANT = 'resident14.wrapped'


def _consent(home):
    # Pin the encrypted enrollment files, Windows directory identity, account and path.
    # A grant contains neither a password nor an owner credential or session token.
    marks = {alias: n.hashof(n.read(home / name).hex())
             for alias, name in ids.FILES.items()}
    return dict(version=1, purpose='resident-assistants',
                folder=list(n.node(home, True)), marks=marks)


def enabled(home):
    try:
        return os.path.lexists(home / GRANT) and ids._sealed(home, GRANT) == _consent(home)
    except Exception:
        return False


def _choice(home, remember):
    if remember is None:
        return enabled(home)
    n.require(type(remember) is bool, '请核对常驻设置。')
    if remember and enabled(home):
        return True
    path = home / GRANT
    if os.path.lexists(path):
        n.node(path)
        path.unlink()
    if remember:
        ids._sealed(home, GRANT, _consent(home))
    n.require(enabled(home) == remember, '未能核对常驻设置。')
    return remember


class _Local(ids._Local):
    """Only already paired assistants may make requests until owner sign-in."""

    @property
    def locked14(self):
        return self._session_password is None

    def member(self, alias):
        with self._lock:
            if self.locked14 and (alias=='star' or alias not in self.accounts.data['people']):
                raise n.Refusal(403)
            return super().member(alias)

    def registration(self, module_id):
        with self._lock:
            if not self.locked14:
                return super().registration(module_id)
            # Ordinary member listings contain enabled modules only. Startup
            # cannot install, enable or change a module while the console is locked.
            alias=next(iter(self.accounts.data['people']),None)
            if alias is None:return None
            result = self._list(self.members[alias],alias)
            n.require(result['api'] == 1, '底座接口版本不符。')
            return next((row for row in result['modules']
                         if row['manifest']['id'] == module_id and row['status'] == 'enabled'), None)

    def _change(self, *args, **kwargs):
        n.require(not self.locked14, '请先登录管理界面。')
        return super()._change(*args, **kwargs)

    def _sign_out(self):
        self._session_password = None
        for client in (self._owner, self.members['star']):
            try:
                client.logout(forget=False)
            except n.Refusal as err:
                if err.status != 401:
                    raise

    def lock(self):
        with self._lock:
            self._sign_out()
            n.require(enabled(self._folder), '常驻设置已失效。')

    def unlock(self, password, remember):
        ids._password(password)
        with self._lock:
            n.require(self.locked14 and not self._closed, '请先核对本次登录。')
            self._session_password = password
            try:
                self._login(self._owner, 'owner')
                self._login(self.members['star'], 'star')
                return _choice(self._folder, remember)
            except Exception:
                self._sign_out()
                raise


@contextmanager
def open_base(home, *, background, password=None, remember=None):
    """A single instance and port for the entire tray lifetime, including relocks."""
    home = ids._location(home)
    if not background:
        ids._password(password)
    with recovery13.session(home), core.running(home / '主库') as (host, owner):
        name = ids._read(home, owner.site, 'owner')['name']
        base = _Local(home, owner, name, None)
        try:
            if background:
                n.require(enabled(home), '常驻授权已失效，请重新登录。')
            # The worker keeps a stable client reference. No human device can
            # issue authenticated requests until explicit password verification.
            base.members['star'] = host.connect(owner.home)
            if not background:
                base.unlock(password, remember)
                password = None
            base._attach_accounts(host)
            yield base
        finally:
            base._close()
