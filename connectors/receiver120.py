"""One verified delivery to a locally selected, isolated fixed-response adapter.

The sender never selects an adapter, command, workspace, session or tool. The
only possible platform write from an adapter result is this event's own reply.
"""
from time import monotonic
from desktop.errors import require
from desktop.wake120 import bounded, validate

HOST_SECONDS = 145


def _choice(value):
    # A fixture may decide to remain silent. No argument is parsed from the prompt.
    handoff = False
    if type(value) is dict:
        if value == {'action': 'silent'}:
            return None, False
        require(set(value) in ({'action', 'text'}, {'action', 'text', 'handoff'})
                and value['action'] == 'reply' and type(value.get('handoff', False)) is bool)
        handoff = value.get('handoff', False)
        value = value['text']
    elif value is None or value == '':
        return None, False
    require(type(value) is str and value.strip() and len(value) <= 500)
    return value, handoff


class Receiver:
    def __init__(self, ws, adapter, *, fixed=None):
        self.ws = ws
        self.adapter = adapter
        self.fixed = fixed

    def step(self):
        ws = self.ws
        status = ws.connect()
        if status['state'] != 'active':
            return dict(state=status['state'])
        require(status['account'] == ws.account and status['host'] == ws.host and
                status['synthetic'] is ws.client.synthetic, 403)
        if 'wake_next' not in status['tools']:
            return dict(state='waiting')
        if self.adapter is None:
            # Observation is the only production path. It never reserves a message.
            require(self.fixed is None, 403)
            reply = ws.client.invoke('wake_next', dict(host=ws.host, observe=True))
            require(reply['state'] != 'ready' and 'prompt' not in reply, 409)
            return dict(state=reply['state'], pending=reply['pending'])

        from desktop.catalog import ROOT
        from desktop.foundation import FORMAL_HOME
        checks = ROOT/'checks'
        require(not FORMAL_HOME and ws.isolated and ws.root == ROOT and
                checks in ws.client.home.parents and checks in ws.parent.parents, 403,
                '固定回包只能在本版隔离检查目录使用。')
        require({'wake_validate', 'wake_confirm', 'wake_receipt', 'wake_fail'} <= set(status['tools']), 409)
        event = ws.client.invoke('wake_next', dict(host=ws.host, routed=True))
        if event['state'] != 'ready':
            if event['state'] == 'recovered':
                ws._recover()
            return {k: event[k] for k in ('state', 'retryAfter', 'event') if k in event}
        eid = event['id']
        route = None
        try:
            deadline = monotonic() + HOST_SECONDS
            validate(ws.client, event)
            route = ws.reserve(event)
            require(route['state'] in ('new', 'resume') and route['room'] == event['room']
                    and route['event'] == eid and route['account'] == ws.account, 409)
            opened = bounded(lambda: self.adapter.open(dict(route, room_title=event['room_title'])),
                             deadline - monotonic())
            route = ws.bind(route['key'], opened['session'], opened['level'])
            require(route['event'] == eid and route['room'] == event['room'], 409)
            # The server's original permission, sender and body are checked again
            # after host startup and again before the one permitted write.
            validate(ws.client, event)
            fixed = self.fixed
            if callable(fixed):
                fixed = bounded(lambda: self.fixed(dict(event)), deadline - monotonic())
                validate(ws.client, event)
            fixed, handoff = _choice(fixed)
            if handoff:
                from desktop.wake19 import AUTO_RECEIPT
                require(event['kind'] == 'dm' and event['sender'].startswith('hx') and
                        fixed.strip() != AUTO_RECEIPT, 409)
            reply = bounded(lambda: self.adapter.reply(dict(route), dict(event), fixed=fixed),
                            deadline - monotonic())
            require((reply is None or type(reply) is str) and reply == fixed, 409,
                    '本机答复与固定演练选项不一致。')
            receipt = ws.client.invoke('wake_confirm', dict(id=eid, text=reply or '', handoff=handoff))
            require(receipt['confirmed'] is True and receipt['event'] == eid and
                    receipt['sent'] is bool(reply), 409)
            ws.finish(eid)
            return self._result(route, receipt)
        except Exception:
            # An interrupted write might already have succeeded. Never retry the
            # host or write on a missing acknowledgement, even after reconnect.
            try:
                receipt = ws.client.invoke('wake_receipt', dict(id=eid))
                if receipt['confirmed'] is True and receipt['event'] == eid:
                    ws._recover()
                    if route and route.get('session'):
                        return self._result(route, receipt)
                    return dict(state='recovered', event=eid)
                if receipt['working']:
                    ws.client.invoke('wake_fail', dict(id=eid))
            except Exception:
                pass
            return dict(state='held', event=eid)

    @staticmethod
    def _result(route, receipt):
        return dict(state='confirmed', event=receipt['event'], sent=receipt['sent'],
                    ref=receipt['ref'], room=route['room'], level=route['level'], session=route['session'])
