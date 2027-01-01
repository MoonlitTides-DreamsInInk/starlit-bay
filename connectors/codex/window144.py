"""Native Codex queue and readback helpers for a trusted local host.

No process discovery, credentials, configuration, model or desktop URI. Supply
an already authorized RPC transport for one account. The host must persist the
binding and validate the original protocol event before rendering its text.

Use active_writer only for an error from resuming the bound session. On that
exact conflict call enqueue once. The reserve callback must durably reject a
second submission for this event. On restart reconstruct the same Window from
the saved binding, previous turn and event, then call recover without enqueue.
"""
# SPDX-License-Identifier: MPL-2.0
import re
import time

_ID = re.compile(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|[0-9a-f]{32}')


class Unverified(RuntimeError):
    """The caller must hold the event. No retry or fallback is implied."""

    def __init__(self, reason):
        self.code = reason if reason in ('quota', 'rate_limit', 'host_error', 'session_busy') else 'unconfirmed'
        super().__init__(reason)


def host_error_code(error):
    """Classify only structured RPC/turn errors. Never inspect free text or export provider detail."""
    if type(error) is not dict:
        return 'host_error'
    tags, statuses = set(), set()
    data = error.get('data')
    candidates = (error, data, error.get('error'), data.get('error') if type(data) is dict else None)
    for item in candidates:
        if type(item) is not dict:
            continue
        for name in ('code', 'type', 'kind', 'codexErrorInfo'):
            if type(item.get(name)) is str:
                tags.add(item[name])
        info = item.get('codexErrorInfo')
        nested = [info.get(k) for k in ('httpConnectionFailed', 'responseStreamConnectionFailed',
                                        'responseStreamDisconnected', 'responseTooManyFailedAttempts')
                  ] if type(info) is dict else []
        for node in (item, *nested):
            if type(node) is dict:
                for name in ('status', 'statusCode', 'httpStatusCode'):
                    if type(node.get(name)) is int:
                        statuses.add(node[name])
    if 402 in statuses or tags & {'quota', 'insufficient_quota', 'quota_exceeded', 'usageLimitExceeded',
                                  'billing_hard_limit_reached', 'out_of_credits'}:
        return 'quota'
    if 429 in statuses or tags & {'rate_limit', 'rate_limit_exceeded', 'rateLimitExceeded', 'too_many_requests'}:
        return 'rate_limit'
    return 'session_busy' if 'session_busy' in tags else 'host_error'


def _check(condition, why):
    if not condition:
        raise Unverified(why)


def _id(value):
    return type(value) is str and bool(_ID.fullmatch(value))


def active_writer(error, session):
    """A busy hint, localized substring or conflict on another thread is insufficient."""
    return (_id(session) and type(error) is dict and error.get('code') == -32600 and
            error.get('message') == 'thread '+session+' already has an active writer')


def _plain(parts, text):
    return (type(parts) is list and len(parts) == 1 and type(parts[0]) is dict and
            parts[0].get('type') == 'text' and parts[0].get('text') == text and
            not parts[0].get('text_elements') and not parts[0].get('textElements'))


class Window:
    """One exact event, native thread and predecessor, never a recent-chat lookup.

    verify(head) must recheck account, workspace, project, provider, model and
    current authorization and return True. remember(turn_id) can save the first
    observed turn to pin it across interruptions. The caller owns all I/O.
    Missing output is unconfirmed. Only a fixed-response test that explicitly
    selected silence before dispatch may opt into synthetic_silence.
    """

    def __init__(self, rpc, *, verify, session, previous, event_id, text,
                 observed='', remember=None, synthetic_silence=False):
        _check(callable(rpc) and callable(verify) and (remember is None or callable(remember)), 'callbacks')
        _check(_id(session) and (previous == '' or _id(previous)) and
               (observed == '' or _id(observed) and observed != previous), 'binding')
        _check(type(event_id) is str and re.fullmatch('[0-9a-f]{32}', event_id) and
               type(text) is str and text.strip() and len(text) <= 4224, 'event')
        self.rpc, self.verify, self.remember = rpc, verify, remember
        self.session, self.previous, self.observed = session, previous, observed
        self.client_id, self.text = 'bay144-'+event_id, text
        _check(type(synthetic_silence) is bool, 'silence')
        self.synthetic_silence = synthetic_silence
        self.attempted = False

    def _scope(self):
        head = self.rpc('thread/read', dict(threadId=self.session, includeTurns=False))['thread']
        _check(head['id'] == self.session and head.get('canAcceptDirectInput') is not False and
               self.verify(head) is True, 'scope')

    def _queue(self):
        page = self.rpc('thread/queue/list', dict(threadId=self.session, limit=2))
        _check(type(page['data']) is list and not page.get('nextCursor'), 'queue conflict')
        return page['data']

    def _turns(self):
        data = self.rpc('thread/turns/list', dict(threadId=self.session, limit=2, sortDirection='desc'))['data']
        _check(type(data) is list and len(data) <= 2, 'turns')
        return data

    def _matches(self, item):
        return item.get('clientUserMessageId') == self.client_id and _plain(item.get('input'), self.text)

    def preflight(self):
        """For a new direct turn or queue entry only, before durable reservation."""
        _check(not self.attempted and not self.observed, 'duplicate')
        self._scope()
        _check(not self._queue(), 'session_busy')
        rows = self._turns()
        _check((not self.previous and not rows) or
               (rows and rows[0]['id'] == self.previous and rows[0]['status'] == 'completed'), 'prior turn')

    def enqueue(self, *, reserve, wake, timeout=110):
        """After an explicit active-writer conflict. Never start or resume a turn here."""
        _check(self.previous and callable(wake) and callable(reserve) and
               type(timeout) in (int, float) and 0 < timeout <= 140, 'owner unavailable')
        deadline = time.monotonic() + timeout
        self.preflight()
        self.attempted = True
        reserve()
        _check(time.monotonic() < deadline, 'queue timeout')
        item = self.rpc('thread/queue/add', dict(threadId=self.session, clientUserMessageId=self.client_id,
                                                input=[dict(type='text', text=self.text)]))['queuedSubmission']
        _check(self._matches(item) and _id(item.get('id')), 'queue acknowledgement')
        try:
            # The writer may have consumed it between acknowledgement and list.
            pending = self._queue()
            if pending:
                _check(len(pending) == 1 and pending[0]['id'] == item['id'] and self._matches(pending[0]),
                       'queue changed')
                self._scope()
                _check(time.monotonic() < deadline, 'queue timeout')
                wake(self.session)
            while time.monotonic() < deadline:
                result = self._read()
                if result is not None:
                    _check(time.monotonic() < deadline, 'turn timeout')
                    return result
                time.sleep(min(.25, max(0, deadline - time.monotonic())))
            raise Unverified('turn timeout')
        except BaseException:
            # Withdraw only our unchanged, acknowledged and still queued item.
            # Never interrupt a turn, remove an edit or touch a different entry.
            try:
                pending = self._queue()
                if len(pending) == 1 and pending[0]['id'] == item['id'] and self._matches(pending[0]):
                    self.rpc('thread/queue/delete', dict(threadId=self.session, queuedSubmissionId=item['id']))
            except Exception:
                pass
            raise

    def _read(self):
        rows = self._turns()
        if not rows or rows[0]['id'] == self.previous:
            _check(not self.observed and (not self.previous or rows and rows[0]['status'] == 'completed'),
                   'turn disappeared')
            return None
        current = rows[0]
        tid = current['id']
        _check(_id(tid) and (not self.observed or tid == self.observed), 'turn changed')
        _check((not self.previous and len(rows) == 1) or
               (len(rows) == 2 and rows[1]['id'] == self.previous and rows[1]['status'] == 'completed'),
               'wrong predecessor')
        status = current['status']
        items = current['items']
        _check(type(items) is list and all(x['type'] in ('userMessage', 'agentMessage', 'reasoning')
                                           for x in items), 'non-text action')
        messages = [x for x in items if x['type'] != 'reasoning']
        if messages:
            user = messages[0]
            _check(user['type'] == 'userMessage' and user.get('clientId') == self.client_id and
                   _plain(user.get('content'), self.text), 'wrong input')
            _check(len(messages) == 1 or len(messages) == 2 and messages[1]['type'] == 'agentMessage',
                   'ambiguous answer')
        if status == 'failed' or current.get('error') is not None:
            _check(messages, 'missing input')
            raise Unverified(host_error_code(current.get('error')))
        _check(status in ('inProgress', 'interrupted', 'completed'), 'failed turn')
        # A second reader can see a live, partially persisted turn as interrupted.
        # Pin the first observed id, including when no message has flushed yet.
        if not self.observed:
            self.observed = tid
            if self.remember:
                self.remember(tid)
        if status != 'completed':
            return None
        _check(messages, 'missing input')
        _check((len(messages) == 1) == self.synthetic_silence, 'unconfirmed output')
        answer = None
        if len(messages) == 2:
            answer = messages[1].get('text')
            _check(type(answer) is str and answer.strip() and len(answer) <= 500 and
                   messages[1].get('phase') in (None, 'final_answer'), 'invalid answer')
        _check(not self._queue(), 'pending queue')
        self._scope()
        return tid, answer

    def recover(self):
        """Read a completed result or raise. No queue mutation, resume, wake or resend."""
        self._scope()
        result = self._read()
        _check(result is not None, 'incomplete')
        return result
