"""One bounded turn for a host-bound member of the synthetic bay exercise.

Every call reconstructs progress from the two services. No local checkpoint,
ambient identity, wall clock or background worker is needed.
"""
import hashlib
import json
import re


_PEER = {'ink': 'yue', 'yue': 'ink'}
_NAME = {'ink': '助手甲', 'yue': '助手乙'}
_BERTHS = ('A01', 'B02', 'B03')
_TITLE = {'ink': '合计三泊位报价', 'yue': '核对最高报价与泊位'}
_ITEM = {'ink': '合计', 'yue': '最高价'}
_METHOD = {'ink': '我按 A01、B02、B03 的顺序累加，每笔只计一次。',
           'yue': '我从头找最高报价，有并列就保留第一个泊位。'}
_CHECK = {'ink': '我会从 B03 倒着加，独立核对三笔合计。',
          'yue': '我会把报价从高到低排序，同价时再按泊位编号核对。'}


def _digest(text):
    return hashlib.sha256(text.encode('ascii')).hexdigest()[:32]


def _record_id(actor, key, talk=False):
    # Mirror exchange._send and collaboration.dispatch. A copied caption, a
    # reused short display number or an unrelated discussion cannot claim a turn.
    if talk:
        return _digest(f'exchange-v1:{actor}:{key}')
    return _digest(json.dumps([actor, key], separators=(',', ':')))


def _check(row, **expected):
    if any(row.get(k) != v for k, v in expected.items()):
        raise ValueError('本次编号已有不同的内容或分工，请核对原记录。')


def _answers(actor, values):
    # Each process uses its own algorithm for both its assignment and its review.
    if actor == 'ink':
        total = sum(values)
        berth, peak = sorted(zip(_BERTHS, values), key=lambda p: (-p[1], p[0]))[0]
    else:
        total = values[2] + values[1] + values[0]
        peak = max(values)
        berth = _BERTHS[values.index(peak)]
    return {'ink': f'合计 {total}。', 'yue': f'最大值 {peak}（{berth}）。'}


def _said(task, actor, text):
    return any(row['op'] == 'discuss' and row['actor'] == actor and row['text'] == text
               for row in task['history'])


def _submission(task):
    drafts = [row for row in task['history'] if row['op'] == 'submit']
    if not drafts or len(drafts) > 2 or drafts[-1]['actor'] != task['assignee']:
        raise ValueError('无法核对交稿记录，请检查任务历史。')
    return drafts[-1]['text'], len(drafts)


class _Turn:
    def __init__(self, call, actor, run, values, repair):
        self.call, self.actor, self.peer = call, actor, _PEER[actor]
        self.run, self.values, self.repair = run, values, repair
        self.quotes = '、'.join(f'{b} {v}' for b, v in zip(_BERTHS, values))
        self.project, self.tasks, self.result = '', {}, ''
        self.parent = ''
        # Never acknowledge the whole room. It can contain other unread messages.
        room = call('talk_room', dict(room=self.peer, query=run[:8]))
        self.messages = {m['id']: m for m in room['messages']}

    def key(self, actor, purpose):
        return _digest(f'crew08:{self.run}:{actor}:{purpose}')

    def status(self, phase, label):
        return dict(phase=phase, label=label, done=phase == 'done', project=self.project,
                    tasks=[t['id'] for t in self.tasks.values()], result=self.result)

    def wait(self):
        return self.status('wait', f'等{_NAME[self.peer]}继续核对')

    def write(self, tool, purpose, expected_id, **fields):
        reply = self.call(tool, dict(key=self.key(self.actor, purpose), **fields))
        _check(reply, id=expected_id)

    def converse(self, lines):
        for speaker, phase, label, text in lines:
            mid = _record_id(speaker, self.key(speaker, phase), talk=True)
            body = f'{text}\n海湾单 · {self.run[:8]}'
            if mid in self.messages:
                _check(self.messages[mid], room=self.peer, sender=speaker,
                       text=body, reply_to=self.parent)
                self.parent = mid
                continue
            if self.actor != speaker:
                return self.wait()
            self.write('talk_send', phase, mid, room=self.peer, text=body, reply_to=self.parent)
            return self.status(phase, label)

    def prepare(self):
        board = self.call('work_board', {})
        pid = _record_id('ink', self.key('ink', 'project'))
        fields = dict(title=f'海湾报价核对 · {self.run[:8]}', members=['ink', 'yue'])
        project = next((p for p in board['projects'] if p['id'] == pid), None)
        if project is None:
            if self.actor != 'ink':
                return self.wait()
            self.write('work_project', 'project', pid, **fields)
            self.project = pid
            return self.status('project', '创建双人核价项目')
        _check(project, owner='ink', **fields)
        self.project = pid

        # Stable public order is total, then peak, regardless of board recency.
        for assignee in ('ink', 'yue'):
            reviewer = _PEER[assignee]
            tid = _record_id(reviewer, self.key(reviewer, 'assign'))
            rule = ('三笔各计一次。' if assignee == 'ink' else
                    '并列按 A01、B02、B03 的顺序取第一个。')
            fields = dict(project=pid, title=_TITLE[assignee], assignee=assignee,
                          reviewer=reviewer, text=f'合成报价为 {self.quotes}。{rule}')
            task = next((t for t in board['tasks'] if t['id'] == tid), None)
            if task is None:
                if self.actor != reviewer:
                    return self.wait()
                self.write('work_create', 'assign', tid, **fields)
                self.tasks[assignee] = dict(id=tid)
                return self.status('assign', f'把{_ITEM[assignee]}任务派给{_NAME[assignee]}')
            _check(task, creator=reviewer, source='', **fields)
            self.tasks[assignee] = task

    def change(self, task, phase, label, text=None):
        op = 'submit' if phase == 'resubmit' else phase
        purpose = phase
        if op == 'discuss':
            purpose += '-' + task['assignee']
        args = dict(id=task['id'], rev=task['rev'])
        if text is not None:
            args['text'] = text
        self.write('work_' + op, purpose, task['id'], **args)
        return self.status(phase, label)

    def review(self, task, expected):
        # Compare the actual last submission, even if a comment followed it.
        current = self.call('work_read', dict(id=task['id']))
        _check(current, id=task['id'], rev=task['rev'], status='review',
               project=self.project, assignee=self.peer, reviewer=self.actor)
        draft, count = _submission(current)
        item = _ITEM[self.peer]
        method = '倒序相加' if self.peer == 'ink' else '按报价和泊位排序'
        if draft == expected:
            return self.change(current, 'approve', f'{item}复核通过',
                               f'{method}核对一致，{expected}')
        if count == 2:
            raise ValueError('重交后仍与独立复算不符，请人工核对。')
        return self.change(current, 'return', f'{item}首稿退回重算',
                           f'{method}的结果与首稿不符，请重算。我的复核结果为{expected}')

    def work(self):
        actor, peer = self.actor, self.peer
        mine, other = self.tasks[actor], self.tasks[peer]
        item = _ITEM[actor]
        if mine['status'] == 'assigned':
            return self.change(mine, 'accept', f'接下{item}任务')
        if mine['status'] == 'active' and not _said(mine, actor, _METHOD[actor]):
            return self.change(mine, 'discuss', f'说明{item}算法', _METHOD[actor])
        if (other['status'] == 'active' and _said(other, peer, _METHOD[peer])
                and not _said(other, actor, _CHECK[peer])):
            return self.change(other, 'discuss', f'说明{_ITEM[peer]}复核方法', _CHECK[peer])

        answers = _answers(actor, self.values)
        if mine['status'] == 'active' and _said(mine, peer, _CHECK[actor]):
            draft = answers[actor]
            if self.repair and actor == 'ink':
                draft = f'合计 {sum(self.values) + 1}。'
            return self.change(mine, 'submit', f'提交{item}', draft)
        if mine['status'] == 'returned':
            if _submission(mine)[1] != 1:
                raise ValueError('已重交一次，请人工核对退回原因。')
            return self.change(mine, 'resubmit', f'重算并提交{item}', answers[actor])
        if other['status'] == 'review':
            return self.review(other, answers[peer])
        if any(t['status'] != 'done' for t in self.tasks.values()):
            return self.wait()

        for who, task in self.tasks.items():
            _check(task['history'][-1], op='approve', actor=_PEER[who])
            if _submission(task)[0] != answers[who]:
                raise ValueError('已办结的交稿与报价不一致，请检查任务。')
        self.result = answers['ink'][:-1] + '，' + answers['yue']
        return self.converse((
            ('ink', 'report', '汇总两项结果', f'两项都已复核。{self.result}'),
            ('yue', 'confirm', '确认汇总无误', f'我核对了两份交稿，汇总一致。{self.result}'),
        )) or self.status('done', '双人核价完成')


def step(call, run_id, numbers, repair=False):
    """Advance at most one write. The host owns scheduling and binds member_me."""
    if type(run_id) is not str or not re.fullmatch('[0-9a-f]{32}', run_id):
        raise ValueError('请核对演练编号。')
    if (type(numbers) is not list or len(numbers) != 3 or type(repair) is not bool or
            any(type(n) is not int or not 1 <= n <= 999 for n in numbers)):
        raise ValueError('请提供三个 1 至 999 的整数和有效的演练模式。')
    actor = call('member_me', {}).get('alias')
    if type(actor) is not str or actor not in _PEER:
        raise ValueError('本次练习仅供助手甲和助手乙参加。')
    turn = _Turn(call, actor, run_id, tuple(numbers), repair)
    mode = '复交演练' if repair else '合成报价'
    pending = turn.converse((
        ('ink', 'propose', '提议分工核价',
         f'{mode}，{turn.quotes}。我算合计，你找最高价和泊位，算完互相复核，行吗？'),
        ('yue', 'agree', '确认分工与并列规则',
         '好，我给你派合计单，你给我派最高价单。并列时按 A01、B02、B03 取第一个。'),
    ))
    return pending or turn.prepare() or turn.work()
