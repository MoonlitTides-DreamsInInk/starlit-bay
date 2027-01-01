"""Owner-authenticated one-shot import. No startup hook, HTTP endpoint or MCP tool."""
import hmac
import secrets
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from .codex_index import candidates, ID, norm
from .codex_source import Blocked, digest, parts, require


@contextmanager
def private_archive(home, password, alias, profile):
    """Offline only. Use the installed app's normal login and the approved local device."""
    from .identity13 import open_formal
    from .device18 import ACCOUNT, Local
    from .manual104 import Manuals
    from .installed110 import _image
    from .worker import Worker
    require(ACCOUNT.fullmatch(alias), 'wrong_account')
    with open_formal(home,password) as base:
        local = Local(home,profile,formal=True,expected=alias)
        bound = local.load(base.accounts.site)
        require(bound,'device_missing')
        device = base.accounts.data['devices'].get(bound['id'])
        person = base.accounts.data['people'].get(alias)
        require(person and device and device['account']==alias and person['account']==alias
                and hmac.compare_digest(device['key'],bound['key'])
                and device['state']=='active' and not person['frozen']
                and all('archive-room' in r['scopes'] for r in (device,person)), 'no_private_grant')
        room = base.registration('archive-room')
        entry = Manuals(SimpleNamespace(base=base),home)._read()['modules'].get('archive-room')
        require(room and room['status']=='enabled' and entry and entry['status']=='enabled', 'module_disabled')
        # Only the checked archive module, no memory module, network listener or outbox replay.
        image = _image(entry)
        require(image is not None,'no_archive')
        w = Worker({alias:base.member(alias)},label_for=base.labels.get,
                   package=b'SB14\x01'+image.frame,import_for=alias)
        try:
            w.start(timeout=30)
            def request(action, part):
                return w.request(alias,'codex_once',dict(action=action,human=base.labels['star'],
                                 part=part),timeout=90)
            yield request
        finally:
            w.stop()


class OneShot:
    """Explicit allowlist, fresh preview and exact confirmation for a single batch."""
    def __init__(self, request, home, root, active, selected, *, allow_archived=False, store=None):
        self.request = request
        self.home = Path(home).absolute()
        self.store = Path(store).absolute() if store is not None else self.home
        self.root = norm(root)
        self.active = active
        self.ids = tuple(sorted(selected))
        require(self.ids and all(ID(i) for i in self.ids) and
                len(set(self.ids)) == len(self.ids) and active not in self.ids,'bad_selection')
        self.allow_archived = allow_archived
        self._pending = None
        self._used = False

    def _selected(self):
        _, rows = candidates(self.home,self.root,self.active,select=set(self.ids),store=self.store)
        require(set(rows)==set(self.ids),'not_eligible')
        require(self.allow_archived or not any(row[1] for row in rows.values()), 'archived_not_approved')
        # Parent first, then its side conversations. No child can be imported alone.
        return {i:rows[i] for i in sorted(rows,key=lambda i: (rows[i][3] or i, bool(rows[i][3]), i))}

    def _extract(self, sid, row, family, checkpoint=None):
        try:
            return parts(self.home,sid,row,self.root,self.store,family=family,checkpoint=checkpoint)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,RecursionError,OverflowError):
            raise Blocked('invalid_source') from None

    def inspect_text(self):
        """Separate opt-in for reading content. Aggregate only, no destination or write grant."""
        require(self.request is None, 'offline_review_only')
        rows = self._selected()
        totals = dict(eligible=0, messages=0, parts=0, excluded={})
        unavailable = set()
        family = {}
        for sid in rows:
            try:
                require(rows[sid][3] not in unavailable, 'parent_unavailable')
                chunks,messages = self._extract(sid,rows[sid],family)
            except Blocked as e:
                unavailable.add(sid)
                counts=totals['excluded']
                counts[str(e)] = counts.get(str(e),0)+1
                continue
            totals['eligible'] += 1
            totals['messages'] += messages
            totals['parts'] += len(chunks)
            del chunks
        return totals

    def _source(self):
        rows = self._selected()
        family = {}
        for sid in rows:
            chunks,messages = self._extract(sid,rows[sid],family)
            yield sid, chunks, messages

    def _plan(self):
        totals = dict(sessions=0, messages=0, parts=0, new=0, existing=0)
        seals = {}
        for sid,chunks,n in self._source():
            totals['sessions'] += 1
            totals['messages'] += n
            totals['parts'] += len(chunks)
            states = []
            for chunk in chunks:
                state = self.request('check',chunk)['state']
                require(state in ('existing','new'),'unknown_result')
                totals[state] += 1
                states.append(state)
            seals[sid] = (digest(chunks), states)
        return totals,seals

    def preview(self):
        require(callable(self.request),'no_archive')
        require(not self._used,'approval_consumed')
        self._pending = None
        totals,seals = self._plan()
        return totals,self.authorize(seals)

    def authorize(self, seals):
        require(callable(self.request) and not self._used and not self._pending
                and set(seals)==set(self.ids),'bad_preview')
        token = secrets.token_hex(12)
        self._pending = token,seals
        return token

    def apply(self, confirmation):
        # Consume the authorization even if any file, account or prior result changed.
        require(not self._used and self._pending,'preview_required')
        self._used = True
        (token,seals),self._pending = self._pending,None
        require(type(confirmation) is str and hmac.compare_digest(token,confirmation),'not_confirmed')
        totals,current = self._plan()
        require(current==seals,'changed_since_preview')
        written = 0
        for sid,chunks,_ in self._source():
            expected,states = seals[sid]
            require(digest(chunks)==expected,'changed_since_preview')
            for state,chunk in zip(states,chunks,strict=True):
                if state=='existing':
                    continue
                reply = self.request('commit',chunk)
                require(reply.get('state')=='created' and reply.get('id'),'receipt_uncertain')
                written += 1
        require(written==totals['new'],'count_mismatch')
        return dict(totals, written=written)
