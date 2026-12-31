"""Trusted Windows host entry for the extracted 1.52.0 core. No credentials or live paths in defaults."""
from contextlib import contextmanager
from pathlib import Path
import sys

APP = Path(__file__).resolve().parent
if not sys.flags.isolated or not sys.dont_write_bytecode:
    raise RuntimeError('Use the packaged runtime with -IBu -X utf8.')
if Path(sys.executable).resolve() != APP/'runtime'/'python.exe':
    raise RuntimeError('Use this package’s private runtime.')
sys.path.insert(0, str(APP))
import deploy46
import native_core
import recovery47
from remember import HomeBinding

n = native_core
MARKER = 'edition48.txt'

def new_store(root, recovery_pair, confirmation, port=0):
    """Create a NEW standalone core. Caller must retain the two recovery shares offline."""
    path = Path(root)
    if not (path.is_absolute() and path.parent.resolve(strict=True)==path.parent):
        raise n.Problem('请选择本机磁盘上已经存在的父目录。')
    n.require(recovery_pair == confirmation and len(recovery_pair)==2, '请先核对两份恢复材料。')
    n.assist.recovery_key(recovery_pair)
    n.require(n.read(APP / MARKER) == deploy46.MARKER, '独立底座标记不符。')
    n.win07.disk(path)
    for part in reversed(path.parents):
        n.node(part, True)
        n.require(not any((part / marker).exists() for marker in ('.desktop48.install',deploy46.ORIGIN)),
                  '请勿放在其他安装或实例内。')
    n.require(not path.is_relative_to(APP), '数据目录不能在代码目录内。')
    path.mkdir(exist_ok=False)
    (path / 'app').mkdir()
    n.put(path / 'app' / MARKER, deploy46.MARKER)
    location = deploy46.provision(path)
    n.create(location.instance,n.free_port(port),recovery_pair,confirmation)
    return location

def inspect_store(root):
    """Check edition, path binding and, while offline, instance integrity."""
    loc=deploy46.paths(root)
    status=n.inspect(loc.instance)
    if status['status'] in ('claim','stopped','locked'):
        HomeBinding(loc.profile).verify(status)
    return status

def reconcile_interrupted(root, *, stopped=False):
    """Finish a provably intact local run under offline locks. Inspection stays read-only."""
    return recovery47.reconcile_interrupted(root, stopped=stopped)

@contextmanager
def running(root, *, backup_to=None):
    """The caller owns the server lifetime. No background startup or global registration."""
    loc=deploy46.paths(root)
    status=inspect_store(root)
    n.require(status['status'] in ('claim','stopped'), '请检查底座和停服状态。')
    if backup_to is not None:
        backup_to=recovery47._location(loc, backup_to, create=True)
    host=n.Host(loc.instance)
    host.backup_report=None
    host.start(status)
    try:
        yield host, host.connect(loc.profile)
    finally:
        host.stop()
        stopped=n.inspect(loc.instance)
        if stopped.get('status') == 'stopped' and stopped.get('owner_proof'):
            HomeBinding(loc.profile).bind(stopped)
    # Only a clean context exit qualifies. A failed backup must be visible to the caller.
    if backup_to is not None:
        n.require(stopped.get('status') == 'stopped' and stopped.get('owner_proof'),
                  '本次没有正常停服或尚未认领，请勿将其视为备份成功。')
        host.backup_report=backup(root,backup_to)

def backup(root,folder):
    """Copy a stopped instance into a separate, existing directory, then verify it."""
    report=recovery47.create(root,folder)
    result=recovery47.verify(root,Path(report['folder']))
    n.require(result['media_verified'] and result['current'],'未核实本次备份，请保留原件。')
    return report

def verify(root,folder):
    return recovery47.verify(root,folder)

def restore(root,folder,recovery_pair):
    """Only the original machine profile and matching registration can recover in place."""
    return recovery47.restore(root,folder,recovery_pair)
