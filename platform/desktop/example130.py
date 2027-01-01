"""An opt-in, local North Shore walkthrough for an empty synthetic desktop."""
# SPDX-License-Identifier: MPL-2.0
from hashlib import sha256

from .errors import require

_MEMBERS = ('star', 'ink', 'yue', 'xi')
_LANGS = ('zh-CN', 'en')
_COPY = {
    'zh-CN': dict(
        title='示例 · 北岸地图', transcript='灯塔旁的航线怎么画', roles=('绘图员', '领航员'),
        lines=('北岸地图还剩航线和灯塔两个标记。', '先把往返航线区分开吧。',
               '返程画蓝色还是金色？', '去程画蓝色实线，回程用金色虚线。北岸灯塔旁留一点空白，之后补灯色。'),
        decision='手绘地图的航线颜色', legend='蓝色实线表示去程，金色虚线表示回程。',
        light='核对北岸灯塔的灯色', check='对照航标表，确认 B03 的灯色后再补到地图上。',
        tour='试一试：找到第 4 句原话', tip='在成员记忆中选择助手甲，搜索「金色虚线」。找到 19:17 的原话后，把这条示例待办标为完成。',
        offer='我来改图，你能帮我核对图例吗？', reply='可以，我会核对颜色和线型。灯色待查，不猜测。',
        route_checks=['去程为蓝色实线', '回程为金色虚线', '图例与两条航线一致'],
        light_checks=['核对 B03 航标表原文', '写明灯色和出处', '地图标注与航标表一致'],
        route='提交返程路线修订稿', submitted='已在返程线上补好金色虚线。', review='图例与往返航线一致，通过复核。',
        finish='航线已通过复核。北岸灯塔的灯色还需对照 B03 航标表。'),
    'en': dict(
        title='Sample · North Shore map', transcript='How should we draw the route by the lighthouse?',
        roles=('Mapmaker', 'Navigator'),
        lines=('The North Shore map still needs a route and a lighthouse marker.',
               'Let’s make the two directions easy to tell apart.',
               'Was the return route blue or gold?',
               'Draw the outbound route as a solid blue line and the return as a dashed gold line. Leave some space by the North Shore lighthouse. We’ll fill in the light color later.'),
        decision='Map legend', legend='Use a solid blue line outbound and a dashed gold line for the return.',
        light='Check the light at B03', check='Look up the color of beacon B03 before adding it to the map.',
        tour='Try it · Find the fourth line', tip='Open the first assistant’s original conversations in Member memory. Search for “dashed gold line”. Mark this sample to-do done once you find the line at 19:17.',
        offer='I’ll revise the map. Can you check the legend?', reply='Yes. I’ll verify the colors and line styles. Let’s leave the light color open.',
        route_checks=['The outbound route is a solid blue line', 'The return route is a dashed gold line',
                      'The legend matches both routes'],
        light_checks=['Check the B03 chart entry', 'Cite the source and the light color',
                      'Match the map label to the chart'],
        route='Submit the revised return route', submitted='The return route now has a dashed gold line.',
        review='Approved. Both routes match the legend.', finish='The routes passed review. The light color still needs a check against the B03 chart.'),
}


def _key(scope, name):
    return sha256(('starlit-north-shore/1/' + scope + '/' + name).encode()).hexdigest()[:32]


def archive_rows(alias, lang):
    """Called by the record store worker. Only fixed data can become a fixture."""
    labels = _COPY[lang]
    def row(kind, name, **fields):
        return dict(op='create', kind=kind, title=labels[name], topic=labels['title'],
                    key=_key(alias, name), **fields)
    if alias == 'star':
        return [row('待办', 'tour', text=labels['tip'])]
    if alias != 'ink':
        return []
    lines = [dict(who=labels['roles'][i % 2], when=f'19:{14+i}', text=text)
             for i, text in enumerate(labels['lines'])]
    return [row('原话', 'transcript', lines=lines),
            row('约定', 'decision', text=labels['legend']),
            row('待办', 'light', text=labels['check'])]


def _result(state, *, lang='', missing=(), project='', room='', duplicate=False):
    return dict(state=state, missing=list(missing), lang=lang, title=_COPY[lang]['title'] if lang else '',
                project=project, room=room, duplicate=duplicate)


def _missing(store, exchange, work):
    # Either record module can keep the shared worker alive. The walkthrough
    # needs both, before even the first project or group can be created.
    missing = [s.mid for s in (exchange, work) if s.status != 'enabled']
    if not store.available('archive-room'):
        missing.insert(0, 'archive-room')
    # An older combined archive can expose memory without a separate install.
    if not store.available('memory') or not store.parts['memory'].recorded:
        missing.append('memory')
    return missing


class _Sample:
    """Use the same business calls, locks and durable receipts as normal users."""

    def __init__(self, server):
        self.bus = server.bus
        self.site = self.bus.base.members['star'].site

    def key(self, purpose):
        return _key(self.site, purpose)

    def talk(self, who, action, **args):
        return self.bus.suite.call(who, dict(op='suite', module='exchange', action=action, args=args))

    def work(self, who, action, **args):
        return self.bus.suite.call(who, dict(op='suite', module='collaboration', action=action, args=args))

    def archive(self, who, action, lang):
        return self.bus.supervisor.invoke(who, 'example130', dict(action=action, lang=lang), timeout=60)

    def status(self):
        occupied = _result('occupied')
        parties = ('star', 'ink', 'yue')
        # No project, message or private memory contents are returned to the caller.
        projects = self.work('star', 'observe')['projects']
        project = room = lang = ''
        if projects:
            start = self.work('star', 'receipt', key=self.key('project'))
            if not start.get('confirmed') or start['action'] != 'project':
                return occupied
            project = start['id']
            row = next((p for p in projects if p['id'] == project), None)
            if not row or set(row['members']) != set(parties):
                return occupied
            lang = next((code for code in _LANGS if _COPY[code]['title'] == row['title']), '')
            if not lang:
                return occupied
        chats = self.talk('star', 'observe')['rooms']
        if project:
            room = next((r['id'] for r in chats if r['title'] == _COPY[lang]['title']
                        and set(r['members']) == set(parties)), '')
            # This final receipt never authorizes re-creation. Allow the user to
            # change records and continue working after the walkthrough.
            end = self.work('star', 'receipt', key=self.key('finish'))
            if end.get('confirmed') and end['action'] == 'post' and end['id'] == project:
                return _result('complete', lang=lang, project=project, room=room, duplicate=True)
            # For a partial run, reject an unrelated project or manually added activity.
            if len(projects) != 1 or not self._progress_matches(project, lang):
                return occupied
        for r in chats:
            count = r.get('count', 0)
            if r['id'] == 'all' and count == 0:
                continue
            if not room or r['id'] != room or count > 2:
                return occupied
            for who, key in (('ink', 'ask'), ('yue', 'answer'))[:count]:
                if not self.talk(who, 'receipt', key=self.key(key))['confirmed']:
                    return occupied
        for who in _MEMBERS:
            probe = self.archive(who, 'probe', lang or _LANGS[0])
            if not probe['compatible'] or (not project and not probe['empty']):
                return occupied
        return _result('partial' if project else 'ready', lang=lang, project=project, room=room)

    def _progress_matches(self, project, lang):
        t = _COPY[lang]
        expected = [('ink', 'post', '', t['offer']), ('yue', 'post', '', t['reply']),
                    ('star', 'create', t['route'], ''), ('ink', 'accept', t['route'], ''),
                    ('ink', 'submit', t['route'], t['submitted']),
                    ('yue', 'approve', t['route'], t['review']),
                    ('star', 'create', t['light'], ''), ('ink', 'accept', t['light'], '')]
        page = self.work('star', 'thread', project=project)
        actual = [(x['actor'], x['op'], x['title'], x['text']) for x in page['items']]
        return not page['more'] and actual == expected[:len(actual)]

    def create(self, lang):
        t = _COPY[lang]
        project = self.work('star', 'project', key=self.key('project'), title=t['title'],
                            members=['ink','yue'])['id']
        room = self.talk('star', 'group', mode='create', key=self.key('room'),
                         name=t['title'], people=['ink','yue'])['id']
        question = self.talk('ink', 'send', key=self.key('ask'), room=room, text=t['lines'][2])['id']
        message = self.talk('yue', 'send', key=self.key('answer'), room=room,
                            text=t['lines'][3], reply_to=question)['id']
        for who in ('ink', 'star'):
            try:
                require(self.archive(who, 'create', lang).get('verified'), 503)
            finally:
                self.bus.changes[who] += 1
                if who != 'star':
                    if not hasattr(self.bus, '_source_editions120'):
                        self.bus._source_editions120 = {}
                    self.bus._source_editions120[who] = self.key('source')
        for actor, name in (('ink', 'offer'), ('yue', 'reply')):
            self.work(actor, 'post', key=self.key(name), project=project, text=t[name])
        # A partially completed example may have been created by the previous
        # module. Resume that exact request instead of adding fields to it.
        from .series122 import split_module
        current = split_module(self.bus.suite.slots['collaboration'].image.version)
        for name, detail in (('route', 'legend'), ('light', 'check')):
            prior = self.work('star', 'receipt', key=self.key(name))
            criteria = t[name+'_checks'] if current else None
            if prior.get('confirmed'):
                criteria = self.work('star', 'read', id=prior['id']).get('criteria')
            task = self.work('star', 'create', key=self.key(name), project=project, title=t[name],
                             text=t[detail], assignee='ink', reviewer='yue', source_id=message,
                             **({'criteria': criteria} if criteria else {}))['id']
            self.work('ink', 'accept', key=self.key('accept-'+name), rev=1, id=task)
            if name == 'route':
                self.work('ink', 'submit', key=self.key('submit'), rev=2, id=task, text=t['submitted'])
                self.work('yue', 'approve', key=self.key('review'), rev=3, id=task, text=t['review'],
                          **({'checks': [True]*len(criteria)} if criteria else {}))
        self.work('star', 'post', key=self.key('finish'), project=project, text=t['finish'])
        ack = self.work('star', 'receipt', key=self.key('finish'))
        require(ack.get('confirmed') and ack['id'] == project and ack['action'] == 'post', 503)
        return _result('complete', lang=lang, project=project, room=room)


def page(server, alias, body):
    """Owner-only desk RPC. No agent, imported text, target or file path is accepted."""
    require(alias == 'star' and not server.locked14 and not server.done.is_set()
            and server.formal is False and server.bus.base.formal is False, 403)
    require(type(body) is dict and body.get('op') == 'example130')
    asked = body.get('action') == 'create'
    require((asked and set(body) == {'op','action','lang','confirm'}
             and body['confirm'] is True and body['lang'] in _LANGS)
            or (body.get('action') == 'status' and set(body) == {'op','action'}))
    bus = server.bus
    from .foundation import _demo_location
    _demo_location(bus.base._folder)
    exchange, work = (bus.suite.slots[mid] for mid in ('exchange', 'collaboration'))
    store = bus.supervisor
    # Follow the existing module-switch, project conversion and handoff lock order.
    with bus.manuals.lock, exchange.lock, work.lock, bus.serial, store.lock:
        require(not server.done.is_set() and not server.locked14, 403)
        missing = _missing(store, exchange, work)
        if missing:
            return _result('modules', missing=missing)
        if (set(bus.base.labels) != set(_MEMBERS) or set(bus.base.members) != set(_MEMBERS)
                or bus.queue is None or bus.queue.damaged or any(any(bus.queue.counts(a)) for a in _MEMBERS)):
            return _result('occupied')
        sample = _Sample(server)
        state = sample.status()
        if not asked or state['state'] not in ('partial','ready'):
            return state
        return sample.create(state['lang'] or body['lang'])
