"""本机 M10 的页提交和提示消费。时间统一使用宿主提供的 Unix 秒。

宿主在锁内核对订阅代、现权和请求范围，向这里传入工作副本。仅当整批副本
持久化成功后才允许呈现 pulse 返回的显示权。这里不访问业务数据或设备。
"""
from math import inf
import re


PAGE_LIMIT = 32
SEEN_LIMIT = 2048
SEEN_TTL = 86400
INTENT_TTL = 30
MERGE_SECONDS = 5
DESKTOP_LIMIT = 2
STALL_LIMIT = 3
CATEGORIES = frozenset(('direct', 'group', 'assigned', 'accepted', 'discussion',
                        'submitted', 'returned', 'approved', 'memo', 'mail'))
_SIGNALS = ('refresh', 'changed', 'unavailable')
_EVENT_ID = re.compile(r'[0-9a-f]{32}')
_FAILURES = ('invalid', 'offline', 'timeout')
_COUNTERS = ('pages', 'merged', 'suppressed', 'stalled', 'resets', 'failures') + _FAILURES


def _seconds(value):
    if type(value) not in (int, float) or not 0 <= value < inf:
        raise ValueError('时间无效。')
    return value


def backoff(failures, retry_after=0):
    """第一次失败传 1。拒绝授权不进入重试。"""
    if type(failures) is not int or failures < 0:
        raise ValueError('重试次数无效。')
    return max((0, 2, 5, 15, 60)[min(failures, 4)], _seconds(retry_after))


def _counts(scope, now):
    hour = int(now // 3600)
    old = scope.get('diag', {})
    if old.get('hour') != hour:
        old = {}
    return dict(hour=hour, **{key: old.get(key, 0) for key in _COUNTERS})


def record_failure(scope, now, kind='invalid'):
    """由宿主单独记账，失败页本身绝不修改进度或诊断。"""
    if kind not in _FAILURES:
        raise ValueError('失败类型无效。')
    counts = _counts(scope, _seconds(now))
    counts['failures'] += 1
    counts[kind] += 1
    scope['diag'] = counts


def stats(scopes, now):
    """仅返回当前 UTC 自然小时的本机总计，不返回范围、位置或事件。"""
    _seconds(now)
    totals = dict.fromkeys(_COUNTERS, 0)
    for scope in scopes:
        counts = _counts(scope, now)
        for key in totals:
            totals[key] += counts[key]
    return totals


def _check_page(page, categories):
    if (type(page) is not dict or page.keys() != {'cursor', 'events', 'more', 'reset'}
            or type(page['cursor']) is not str or not 1 <= len(page['cursor']) <= 256
            or not page['cursor'].strip() or not page['cursor'].isprintable()
            or type(page['more']) is not bool or type(page['reset']) is not bool
            or type(page['events']) is not list or len(page['events']) > PAGE_LIMIT
            or (page['reset'] and (page['events'] or page['more']))):
        raise ValueError('变更页格式无效。')
    if (not isinstance(categories, (list, tuple, set, frozenset))
            or not 0 < len(categories) <= len(CATEGORIES)
            or any(type(c) is not str or c not in CATEGORIES for c in categories)
            or len(set(categories)) != len(categories)):
        raise ValueError('订阅类别无效。')
    for event in page['events']:
        if (type(event) is not dict or event.keys() != {'event_id', 'category', 'signal'}
                or type(event['event_id']) is not str or not _EVENT_ID.fullmatch(event['event_id'])
                or type(event['category']) is not str or event['category'] not in categories
                or type(event['signal']) is not str or event['signal'] not in _SIGNALS):
            raise ValueError('变更信号无效。')


def ingest(scope, page, categories, now):
    """只提交已完整校验的一页，返回是否收到新事件。重放不改变清除快照。"""
    _seconds(now)
    _check_page(page, categories)
    if scope.get('paused') and not page['reset']:
        raise ValueError('变更读取已暂停。')

    # 列表保存提交顺序，相同秒的批次经过排序序列化也不会颠倒。重放不续期。
    old = {} if page['reset'] else scope
    history = [row for row in old.get('seen', ()) if now - row[3] < SEEN_TTL]
    # 空闲轮询仍清理过期记录，无需给每个空页重建索引。
    known = {row[0]: (row[1], row[2]) for row in history} if page['events'] else {}
    pending = old.get('pending', {}).copy()
    latest = old.get('latest')
    intents = {category: at for category, at in old.get('intents', {}).items()
               if 0 <= now - at < INTENT_TTL}
    counts = _counts(scope, now)
    if old.get('intents') and not intents:
        counts['suppressed'] += 1
    changed = False
    for event in page['events']:
        eid, category, signal = event['event_id'], event['category'], event['signal']
        if eid in known:
            if known[eid] != (category, signal):
                raise ValueError('变更信号冲突。')
            continue
        known[eid] = category, signal
        changed = True
        history.append([eid, category, signal, now])
        if signal == 'unavailable':
            latest = None
            pending.pop(category, None)
            intents.pop(category, None)
        else:
            if intents:
                counts['merged'] += 1
            pending[category] = signal
            latest = eid
            intents[category] = now

    # 服务端无后续页时，重复返回当前页尾是正常的空闲读取。
    stuck = page['more'] and page['cursor'] == old.get('cursor')
    stalls = old.get('stalls', 0) + 1 if stuck else 0
    paused = stalls >= STALL_LIMIT
    counts['pages'] += 1
    counts['stalled'] += int(paused)
    counts['resets'] += int(page['reset'])
    if paused and intents:
        counts['suppressed'] += 1
        intents.clear()
    scope.update(cursor=page['cursor'], more=page['more'], reset=page['reset'],
                 paused=paused, stalls=stalls, updated=now, pending=pending,
                 seen=history[-SEEN_LIMIT:], intents=intents, diag=counts,
                 latest=latest, last_pulse=old.get('last_pulse'))
    return changed


def dismiss(scope):
    """只清本机标记。业务状态、去重窗口和已消费的显示权保持不变。"""
    scope.update(pending={}, intents={}, latest=None)


def pulse(scopes, budget, now, quiet, foreground):
    """在宿主事务中先占用显示权。只返回一次通用提示，不积压待补弹队列。"""
    _seconds(now)
    shown = [at for at in budget.get('shown', ()) if now - at < 60]
    chosen = None
    oldest = None
    for scope in scopes:
        history = scope.get('seen')
        if history and now - history[0][3] >= SEEN_TTL:
            scope['seen'] = [row for row in history if now - row[3] < SEEN_TTL]
        intents = scope.get('intents')
        if not intents:
            continue
        scope['intents'] = {}
        counts = scope['diag'] = _counts(scope, now)
        at = min((at for category, at in intents.items()
                  if category in scope['pending'] and 0 <= now - at < INTENT_TTL),
                 default=None)
        last = scope.get('last_pulse')
        if (at is None or quiet is not False or foreground is not True
                or scope.get('paused') or len(shown) >= DESKTOP_LIMIT):
            counts['suppressed'] += 1
        elif last is not None and now - last < MERGE_SECONDS:
            counts['merged'] += 1
        elif chosen is None or at < oldest:
            # 同一轮只取一个域，其他域仍可单独在应用内核查。
            if chosen is not None:
                chosen['diag']['suppressed'] += 1
            chosen, oldest = scope, at
        else:
            counts['suppressed'] += 1

    if chosen is not None:
        chosen['last_pulse'] = now
        shown.append(now)
    budget['shown'] = shown
    return chosen is not None
