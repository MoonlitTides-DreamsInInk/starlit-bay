"""One registered installation. The private parent pipe is the only cold console."""
from contextlib import contextmanager, ExitStack
import json
import threading
import os
from pathlib import Path
import sys

from . import identity13 as ids, recovery13 as media, resident14 as resident
from .foundation import n
from . import portable101 as portable, login102 as quick
from .bus import Bus
from .gateway import serve

HOME=ids.HOME
# A missing data directory on an already used installation must not offer a new store.
USED=ids.ROOT/'.ldc13-created'
IMPORTING=HOME/'.importing203'
STATES={'empty':'new','pending':'pending','stopped':'ready','blocked':'locked'}


def _state():
    if os.path.lexists(IMPORTING):
        return 'locked'
    state=STATES[ids.status(HOME)]
    if state=='new' and os.path.lexists(USED):
        return 'locked'
    return state


def _remember():
    if not os.path.lexists(USED):
        from install13 import VERSION
        n.put(USED,(VERSION+'\n').encode('ascii'))


def _maintenance(body):
    op=body['op']
    required={'op','folder'} | ({'pair'} if op=='restore' else set())
    n.require(set(body)==required and type(body['folder']) is str and body['folder'],
              '请选择本机备份目录。')
    folder=Path(body['folder'])
    n.require(folder.is_absolute() and '..' not in folder.parts,'请使用独立的本机绝对路径。')
    if op=='backup':
        folder=media.backup(HOME,folder)
        from . import autobackup203 as auto
        note=auto.note_manual(HOME,folder)
        if note['result']=='failed' or note.get('portable'):
            return dict(folder=str(folder),message=note['message'])
        return dict(folder=str(folder),message='独立备份已生成并读回。可再次核验，请继续保管原件。')
    if op=='restore':
        codes=body['pair']
        if portable.enabled(HOME):
            n.require(type(codes) is list and len(codes)==1,'请输入本库的 16 位恢复码。')
            codes=portable.local_pair(HOME, codes[0])
        media.restore(HOME,folder,codes)
        ids.check_stopped(HOME)
        return dict(folder=str(folder),message='已恢复并核对。请用原口令登录，常驻与助手连接需重新核准。')
    report=media.verify(HOME,folder)
    if report.get('reason')=='unconfirmed-registration':
        note='备份可读，但无法确认上次中断前的主库登记与最新变更。请保留原库和备份，勿覆盖。'
    elif not report['current']:
        note='备份可读，但数据、授权或恢复点已变化，或上次停服状态未确认。请保留原件，先核对本机资料。'
    elif report['eligible']:
        note='备份有效，本机有缺失或待继续的恢复。请按本库提示核对恢复码。'
    else:
        note='备份已核验，当前资料完整，无需恢复。'
    return dict(folder=str(folder),eligible=report['eligible'],current=report['current'],
                mode=report['mode'],media_verified=report['media_verified'],message=note)


def _stop_backup(emit):
    # Stop has already closed the worker and released its writer lock.
    try:
        from . import autobackup203 as auto
        status=auto.status(HOME)
        if not status['enabled'] and status['result']!='failed':
            return ''
        emit('BACKINGUP')
        result=auto.on_stop(HOME)
        if result['result']!='failed':
            return result['message']
    except Exception:
        pass
    emit('BACKUP_WARNING')
    return '本机已停服，但自动备份未能确认。请保留原件，检查备份位置并重做。'


def _automatic(body):
    from . import autobackup203 as auto
    op=body['op']
    n.require(_state()=='ready' and set(body)==({'op','folder'} if op=='auto_enable' else {'op'}),
              '请在正常停服后管理自动备份。')
    if op=='auto_enable':
        n.require(type(body['folder']) is str and body['folder'].strip(),'请选择独立备份目录。')
        auto.configure(HOME,Path(body['folder']))
        status=auto.on_stop(HOME)
    elif op=='auto_disable':
        status=auto.disable(HOME)
    else:
        status=auto.status(HOME)
    return dict(automatic=status,history=auto.history(HOME) if op=='history' else [])


def _transfer_args(body,extra=()):
    n.require(set(body)=={'op','file','key',*extra} and
              all(type(body[k]) is str and body[k].strip() for k in ('file','key')),
              '请核对备份文件位置和对应的恢复码或密钥。')
    path=Path(body['file'])
    n.require(path.is_absolute() and '..' not in path.parts,'请使用本机绝对路径。')
    return path,body['key']


@contextmanager
def _service(emit, *, background, password=None, remember=None):
    with resident.open_base(HOME,background=background,password=password,remember=remember) as base:
        password=None
        if not background:
            _remember()
            emit('MODULE')
        bus=Bus(base,HOME)
        try:
            # A member-only start never registers or enables a missing module.
            bus.start(not background)
            if bus.supervisor.start_job:bus.supervisor.start_job.join(20)
            with serve(bus,locked=background) as server:
                yield base,server
        finally:
            bus.close()


def _desk(emit,base,server):
    """One stdin reader per unlocked desktop. Drain private import work before relocking."""
    n.require(not base.locked14 and not server.done.is_set(),'请重新登录。')
    remembered=resident.enabled(HOME)
    if remembered and not emit('RESIDENT'):return False
    if not emit('READY '+server.url):return False
    from .desktop_import125 import Controller,read_command
    imports=Controller(server,HOME,emit)
    event=threading.Event()
    def read():
        try:
            fd=sys.stdin.fileno()
            while True:
                event.command=os.read(fd,1)
                if event.command!=b'I':break
                imports.post(read_command(fd))
        except Exception:
            event.command=b''
        finally:
            event.set()
    threading.Thread(target=read,name='desktop-owner',daemon=True).start()
    try:
        while not event.wait(.16):
            if server.done.is_set():return False
    finally:
        imports.close()
    if server.done.is_set():return False
    if event.command==b'0':return 'stop'
    if event.command!=b'L':return False
    # A manual lock must never give assistants a new background grant.
    if not remembered:return 'lock_offline'
    # Drain authenticated calls and drop window capabilities before signing out.
    server.lock14()
    base.lock()
    return 'lock'


def _control(emit,stack):
    service=None
    needs_repair=False
    allow_saved=False
    rearm=None
    def answer(**fields):
        state='ready' if service else 'locked' if needs_repair else _state()
        if state=='ready':
            fields.update(quick.status(HOME))
            fields['canUseSaved'] &= allow_saved
        return emit('FORMAL '+json.dumps(dict(state=state,home=str(HOME),ok='error' not in fields,
                    active=bool(service),simple=portable.enabled(HOME),resident=state=='ready' and resident.enabled(HOME),
                    **fields),ensure_ascii=True,separators=(',',':')))
    info={}
    # Run the offline check before deciding whether to start a locked resident.
    # A failed check leaves the cold console available for media verification.
    if os.path.lexists(IMPORTING):
        needs_repair=True
        info['message']='迁移未完成，已阻止打开半成品。请保留原库和迁移包，在新的独立安装中重试。'
    elif os.path.lexists(HOME) and not os.path.lexists(HOME/ids.PENDING):
        try:
            if media.prepare_start(ids._location(HOME)):
                info['message']='已核对上次中断时的最新确认记录。请检查收件与任务进度，正常停服后核验备份。'
        except Exception:
            needs_repair=True
            info['message']='未能核对本机库或模块文件。请保留原目录，先核验最近一次完整备份。'
    if not needs_repair and _state()=='ready' and os.path.lexists(HOME/resident.GRANT) and ids.has_accounts(HOME):
        try:
            n.require(resident.enabled(HOME),'请重新核对本机常驻设置。')
            service=stack.enter_context(_service(emit,background=True))
        except Exception:
            info['message']='未能恢复常驻，请核对本机状态并登录。'
    allow_saved=not info and not needs_repair and (service is not None or _state()=='ready')
    if not answer(**info):return
    pair=short=None
    incoming=None
    while True:
        raw=sys.stdin.buffer.readline(32769)
        if not raw or raw==b'0':break
        if len(raw)>32768 or not raw.endswith(b'\n'):
            raise n.Problem('接入请求不完整。')
        op=None
        changing=False
        try:
            body=json.loads(raw.decode('utf-8-sig'))
            raw=None
            n.require(type(body) is dict,'请使用本机入口。')
            op=body.get('op')
            if op in ('generate','import_prepare','generate16','prepare16'):
                pair=incoming=short=None
            n.require(not os.path.lexists(IMPORTING),'上次迁移未完成，保留原件并从新的独立安装重试。')
            if needs_repair:
                n.require(op in ('verify','restore'),'请先核验本机库和备份。')
            if service:
                n.require(op in ('pause','login','forget_login','disable_auto_login'),'请先暂停常驻服务，再进行离线维护。')
            if op in ('forget_login','disable_auto_login') and set(body)=={'op'}:
                n.require(service or _state()=='ready','请先核对本机库。')
                if op=='forget_login':
                    quick.forget(HOME)
                    allow_saved=False
                    answer(message='已清除本机保存的密码，自动登录已关闭。')
                else:
                    quick.disable_auto(HOME)
                    answer(message='已关闭自动登录，仍可使用保存的密码。')
            elif op=='pause' and set(body)=={'op'} and service:
                changing=True
                stack.close()
                service=None
                ids.check_stopped(HOME)
                answer(message=_stop_backup(emit) or '本轮服务已暂停，可备份或核验。下次启动仍按原常驻设置运行。')
            elif op in ('auto_status','auto_enable','auto_disable','history'):
                answer(**_automatic(body))
            elif op=='generate16' and set(body)=={'op'} and _state()=='new':
                short=portable.generate()
                answer(code=short)
            elif op in ('prepare16','verify16') and _state() in (('new',) if op=='prepare16' else ('new','ready')):
                from . import transfer203
                path,key=_transfer_args(body)
                legacy=len(key.replace(' ','').replace('-',''))>16
                r=transfer203.verify_backup(path,key) if legacy else portable.verify(path,key)
                if op=='verify16':
                    answer(counts=r['counts'],message=r['message'])
                else:
                    incoming=(path,key,r['sha256'])
                    short=portable.generate() if legacy else portable.normalized(key)
                    answer(code=short if legacy else '',counts=r['counts'],message=r['message'])
            elif op in ('create16','commit16'):
                from . import transfer203
                n.require(_state()=='new' and set(body)=={'op','code','name','password','consent'}
                          and body['consent'] is True and short and not pair and
                          ((incoming is not None)==(op=='commit16')), '请重新准备恢复码或核验备份。')
                if body['code'] or op=='create16' or len(incoming[1].replace(' ','').replace('-',''))>16:
                    n.require(portable.normalized(body.pop('code'))==short,'恢复码未能匹配，请重新核对。')
                shares=list(n.emergency())
                if op=='create16':
                    plan=portable.prepare(short,shares)
                    ids.create(HOME,shares,shares,body['name'],body['password'],portable=plan)
                else:
                    path,key,digest=incoming
                    r=transfer203.import_backup(HOME,path,key,shares,shares,body['name'],body['password'],
                                                expected_sha256=digest,portable_code=short)
                shares=None
                _remember()
                if op=='commit16':
                    answer(message='恢复完成，请保管好 16 位码并重新核准设备和备份位置。',counts=r['counts'])
                else:answer()
            elif op=='export16' and _state()=='ready':
                path,key=_transfer_args(body,{'password'})
                r=portable.export(HOME,path,key,body['password'])
                answer(message=r['message'],counts=r['counts'])
            elif op=='transfer_key' and set(body)=={'op'} and _state()=='ready':
                from .vault203 import generate_recovery_key
                answer(transferKey=generate_recovery_key())
            elif op=='transfer_export' and _state()=='ready':
                from . import transfer203
                path,key=_transfer_args(body,{'password'})
                n.require(type(body['password']) is str and body['password'],'请核对本人口令。')
                r=transfer203.export_backup(HOME,path,key,body['password'])
                answer(message=r['message'],counts=r['counts'])
            elif op=='transfer_verify' and _state() in ('ready','new'):
                from . import transfer203
                path,key=_transfer_args(body)
                r=transfer203.verify_backup(path,key)
                answer(message=r['message'],counts=r['counts'])
            elif op=='import_prepare' and _state()=='new':
                from . import transfer203
                path,key=_transfer_args(body)
                r=transfer203.verify_backup(path,key)
                incoming=(path,key,r['sha256'])
                pair=list(n.emergency())
                answer(pair=pair,counts=r['counts'],message=r['message'])
            elif op=='generate' and set(body)=={'op'} and _state()=='new':
                pair=list(n.emergency())
                answer(pair=pair)
            elif op in ('create','import_commit'):
                n.require(_state()=='new' and set(body)=={'op','pair','confirmation','name','password','consent'}
                          and body['consent'] is True and pair and body['pair']==pair,
                          '请先确认本机身份并重新核对恢复码。')
                if op=='import_commit':
                    from . import transfer203
                    n.require(incoming,'请先验证要恢复的迁移包。')
                    path,key,digest=incoming
                    r=transfer203.import_backup(HOME,path,key,pair,body['confirmation'],body['name'],
                                                body['password'],expected_sha256=digest)
                else:
                    n.require(incoming is None,'请重新选择要创建的库。')
                    ids.create(HOME,pair,body['confirmation'],body['name'],body['password'])
                _remember()
                if op=='import_commit':answer(message=r['message'],counts=r['counts'])
                else:answer()
            elif op in ('backup','verify','restore'):
                result=_maintenance(body)
                if op=='restore':
                    needs_repair=False
                answer(**result)
            elif op=='login':
                entered,save,auto_login=quick.credentials(HOME,body,allow_saved)
                if service:
                    base,server=service
                    base.unlock(entered,body.get('resident'))
                    changing=True
                    emit('MODULE')
                    server.unlock14()
                else:
                    if _state()=='pending':
                        ids.finish_pending(HOME,entered)
                    service=stack.enter_context(_service(emit,background=False,
                             password=entered,remember=body.get('resident')))
                    changing=True
                entered=None
                allow_saved=False
                quick.signed_in(HOME,save,auto_login)
                action=_desk(emit,*service)
                if action=='lock_offline':
                    stack.close()
                    service=None
                    ids.check_stopped(HOME)
                    answer(message=_stop_backup(emit) or '工作台已锁定，本机服务已暂停。')
                    continue
                if action!='lock':
                    if action=='stop' and save:
                        rearm=(auto_login,service[0]._session_password)
                    break
                answer()
            else:
                answer(error='当前状态不支持此操作，请核对本机入口。')
        except Exception as ex:
            if changing:raise
            message=str(ex) if isinstance(ex,n.Problem) else '本次操作未完成，请核对输入和本机登记。'
            if op in ('transfer_export','transfer_verify','import_prepare','import_commit') and not isinstance(ex,n.Problem):
                message='请核对迁移密钥、口令、文件完整性和独立路径。原文件不会被覆盖。'
            if not answer(error=message[:160]):return
        finally:
            if op not in ('generate','import_prepare'):pair=None
            if op not in ('generate16','prepare16'):short=None
            if op not in ('import_prepare','prepare16'):incoming=None
            entered=shares=None
            key=None
            raw=body=None
    if service:
        emit('STOPPING')
        stack.close()
        ids.check_stopped(HOME)
        _stop_backup(emit)
        if rearm:
            quick.clean_exit(HOME,*rearm)


def launch(emit,channel):
    # The formal channel supports re-lock requests as well as stop/pipe closure.
    try:
        with ExitStack() as stack:
            _control(emit,stack)
        emit('STOPPED')
        return 0
    except Exception:
        emit('ERROR STOP')
        return 1
