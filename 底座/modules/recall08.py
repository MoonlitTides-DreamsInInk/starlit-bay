"""One private synthetic task note per member and run, using only the bound tools."""
import re


_NAMES = {'ink': '助手甲', 'yue': '助手乙'}
_BERTHS = ('A01', 'B02', 'B03')


class RecallError(ValueError):
    """Validation failed. Messages never include a task, discussion or archive body."""


def _check(condition, message):
    if not condition:
        raise RecallError(message)


def _id(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{32}', value) is not None


def _invoke(call, name, **args):
    result = call(name, args)
    _check(type(result) is dict and 'error' not in result, '工具未返回可核对的结果。')
    return result


def _assignee(task, tid, project, prices, expected):
    owner, reviewer = task.get('assignee'), task.get('reviewer')
    _check(task.get('id') == tid and task.get('project') == project and task.get('status') == 'done'
           and (owner, reviewer) in (('ink', 'yue'), ('yue', 'ink')),
           '请核对本项目的办结状态和执行、复验成员。')
    # The same total and peak can result from different individual quotes.
    _check(type(task.get('text')) is str and task['text'].startswith(f'合成报价为 {prices}。'),
           '任务中的三个原始报价与本次输入不符。')
    history = task.get('history')
    _check(type(history) is list and all(type(h) is dict for h in history), '缺少任务记录。')
    # A rejected draft may precede the final submission. Never copy discussion into the note.
    flow = [h for h in history if h.get('op') != 'discuss']
    _check(len(flow) >= 2 and flow[-1].get('op') == 'approve' and flow[-1].get('actor') == reviewer
           and flow[-2].get('op') == 'submit' and flow[-2].get('actor') == owner
           and flow[-2].get('text') == expected, '末次交付、复验或合成数值不符。')
    return owner


def _prepare(call, run_id, numbers, project, tasks):
    _check(_id(run_id) and _id(project) and type(tasks) is list and len(tasks) == 2
           and all(_id(t) for t in tasks) and tasks[0] != tasks[1], '请核对本次运行、项目及两项任务的编号。')
    _check(type(numbers) is list and len(numbers) == 3
           and all(type(n) is int and 1 <= n <= 999 for n in numbers), '请核对三个泊位的合成报价。')
    alias = _invoke(call, 'member_me').get('alias')
    _check(type(alias) is str and alias in _NAMES, '当前成员未参与这次双人核对。')
    total, peak = sum(numbers), max(numbers)
    berth = _BERTHS[numbers.index(peak)]
    expected = (f'合计 {total}。', f'最大值 {peak}（{berth}）。')
    prices = '、'.join(f'{code} {n}' for code, n in zip(_BERTHS, numbers))
    owners = [_assignee(_invoke(call, 'work_read', id=tid), tid, project, prices, value)
              for tid, value in zip(tasks, expected)]
    _check(owners[0] != owners[1], '两项任务需要交叉执行和复验。')
    mine = owners.index(alias)
    results = (f'三项合计 {total}', f'最高报价 {peak}（{berth}）')
    hints = ('复算时可从合计中减去前两项，核对余数是否等于 B03 的报价。',
             '最高报价并列时，按 A01、B02、B03 的顺序取第一项。')
    body = (f'合成报价为 {prices}。\n我算出{results[mine]}，复验了{results[1-mine]}。{hints[mine]}\n'
            f'项目 {project}\n执行 {tasks[mine]}\n复验 {tasks[1-mine]}')
    # Keep the original key even if a retry supplies different project data.
    return alias, dict(request_id=f'recall08-{alias}-{run_id}', kind='笔记', topic='合成泊位报价',
                       title=f'{_NAMES[alias]}的报价核对 · {project[:8]}', text=body)


def _verify(call, alias, note, project, written=None):
    key = note['request_id']
    receipt = _invoke(call, 'archive_receipt', request_id=key)
    rid = receipt.get('id')
    _check(receipt.get('request_id') == key and receipt.get('confirmed') is True and _id(rid),
           '笔记回执尚未确认，请按原号核对。')
    if written is not None:
        _check(written.get('request_id') == key and written.get('confirmed_write') is True
               and written.get('requires_confirmation') is False and written.get('id') == rid,
               '写入结果与笔记回执不符，请按原号核对。')
    # A note may have aged out of archive_current. Look it up by project, then pin its version.
    hits = _invoke(call, 'archive_recall', topic=note['topic'], q=project).get('items')
    _check(type(hits) is list, '未收到有效的检索结果。')
    hit = next((h for h in hits if type(h) is dict and h.get('id') == rid), None)
    _check(hit and hit.get('status') == 'live' and hit.get('kind') == '笔记' and _id(hit.get('version')),
           '没有检索到回执对应的有效笔记。')
    record = _invoke(call, 'archive_read', id=rid, version=hit['version'])
    _check(record.get('id') == rid and record.get('version') == hit['version']
           and record.get('origin') == 'agent' and record.get('status') == 'live'
           and record.get('historical') is False and record.get('source') is None
           and record.get('offset') == 0 and record.get('next_offset') is None
           and all(record.get(k) == note[k] for k in ('kind', 'topic', 'title', 'text')),
           '读回的笔记与本人的项目记录不符。')
    return dict(verified=True, id=rid, alias=alias)


def remember(call, run_id, numbers, project, tasks):
    """Write a standalone note, then verify its receipt and live contents under this binding."""
    alias, note = _prepare(call, run_id, numbers, project, tasks)
    written = _invoke(call, 'archive_write', **note)
    return _verify(call, alias, note, project, written)


def resume(call, run_id, numbers, project, tasks):
    """Read only. Reconstruct the expected note without a saved archive ID or prior process state."""
    alias, note = _prepare(call, run_id, numbers, project, tasks)
    return _verify(call, alias, note, project)
