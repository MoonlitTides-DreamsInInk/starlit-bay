"""Offline Windows deployment. No setup, profile writes or desktop changes on import."""
from contextlib import contextmanager
from pathlib import Path
import ctypes
import functools
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import uuid

ROOT = Path(__file__).absolute().parent
VERSION = '1.2.0'
MARKER = '.ldc13-install.json'
MANIFEST = 'LDC13.sha256'
UPDATING = '.ldc20-updating.json'
CREATED = '.ldc13-created'
LAYOUT = '.ldc203-layout.json'
DATA = '单机数据'
EXE = '幻星湾.exe'
FILES = (EXE, EXE + '.config', 'LICENSE', 'BRAND.md', 'THIRD-PARTY.md', 'START-HERE.md', 'install13.py', '安装幻星湾.cmd', '管理幻星湾启动项.cmd',
         '单机正式安装.md', '助手入驻与自动连接指南.md', '幻星湾使用手册.md', '幻星湾工具参考.md',
         '模块包开发指南.md', '统一接入协议120.md',
         'agent_stdio.py', 'assistant09.py', 'daily12.py',
         'member_stdio.py', 'resume11.py', 'core/ORIGIN.json', 'core/verify.cmd',
         'core/CODE.sha256')
DIRS = {
    'archive': {'.py'}, 'desktop': {'.py'}, 'modules': {'.py'},
    'web': {'.js', '.html', '.png', '.svg', '.css'}, 'lib': {'.dll', '.txt'},
    'core/app': None, 'core/tests': None, 'core/tools': None,
    # Inventory older test-host files only for retirement during an in-place upgrade.
    'adapters': {'.py', '.mjs', '.js', '.md', '.json', '.yml'},
    'clients17': {'.py', '.mjs', '.js', '.md', '.json', '.yml', '.toml', '.zip'},
    'checks': {'.py','.cjs','.mjs','.js'},
}
# Kept for old-install inventory and interrupted updates, never installed as part of the shell.
_OLD_SAMPLES = ('samples/航标清点.hxwmod', 'samples/航标清点-新版.hxwmod')
_BUSINESS = {f'modules/{name}.py' for name in ('archive_worker', 'collaboration', 'exchange', 'social17')}
_BUSINESS |= {'web/index.html'} | {f'web/{name}.{ext}' for ext in ('js', 'css')
              for name in ('room', 'folders', 'profiles', 'library', 'memory', 'organize11',
                           'exchange', 'social17', 'collaboration')}


def _detached(name):
    return name.startswith(('checks/', 'archive/', 'adapters/')) or name in _BUSINESS or name in _OLD_SAMPLES


REQUIRED = ('core/app/runtime/python.exe', 'desktop/host.py', 'web/base/index.html',
            'web/base/base.js', 'web/base/base.css', 'web/desktop/modules.js',
            'web/desktop/modules.css', 'web/mark.svg', 'web/lake.png', 'lib/WebView2Loader.dll',
            'desktop/archive_contract110.py', 'desktop/work_schema110.py', 'desktop/payload110.py',
            'desktop/installed110.py', 'desktop/business110.py', 'desktop/publisher110.py', 'desktop/trust110.py', 'desktop/resources110.py',
            'desktop/identity13.py', 'desktop/accounts18.py', 'desktop/recovery13.py',
            'desktop/formal13.py','desktop/login102.py','desktop/autobackup203.py','desktop/cloud203.py','desktop/vault203.py',
            'desktop/portable101.py','desktop/transfer203.py','desktop/transfer_modules203.py','desktop/transfer_archive203.py',
            'desktop/manual104.py', 'desktop/manualmedia104.py', 'desktop/hxwmod104.py',
            'desktop/listener19.py', 'desktop/wake19.py',
            'desktop/lookup120.py', 'desktop/member_memory120.py', 'desktop/personal120.py',
            'desktop/routes120.py', 'desktop/wake120.py',
            'clients17/bay18.py', 'clients17/resident19.py', 'clients17/workspace120.py',
            'clients17/memory120.py', 'clients17/receiver120.py')


class InstallError(RuntimeError):
    pass


def _check(condition, message):
    if not condition:
        raise InstallError(message)


def _guard(fn):
    """Keep errors in the same domain for the desktop host and CLI."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
            raise InstallError('无法核验或写入指定位置，请检查路径、文件占用和权限。') from exc
    return run


def _entry(path, directory=False):
    st = path.lstat()
    ok = stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode) and st.st_nlink == 1
    _check(ok and not st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
           '目录不可重定向，文件不可使用链接。')
    return st


def _placement(value, *, installation=False, data=False):
    """Check target roles and names without probing a drive."""
    path = Path(value)
    _check(os.name == 'nt' and path.is_absolute() and len(path.drive) == 2
           and path.name and '..' not in path.parts,
           '请使用本机固定盘的绝对目录，不使用共享路径或盘符根目录。')
    if path.drive.upper() == 'S:':
        _check(False,
               f'保留盘禁止安装或存放数据。解压包和快捷方式请放在其他固定盘。')
    for part in path.parts[1:]:
        _check(not any(ch in '<>:"|?*' or ord(ch) < 32 for ch in part)
               and part == part.rstrip(' .') and not Path(part).is_reserved(),
               '路径含不支持的名称。')
    return path


def _location(value, new=False, *, installation=False, data=False):
    path = _placement(value, installation=installation, data=data)
    _check(ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 3, '请使用本机固定磁盘。')
    current = Path(path.anchor)
    _entry(current, True)
    for part in path.parts[1:-1] if new else path.parts[1:]:
        current /= part
        _entry(current, True)
    _check(current.resolve(strict=True) == current, '请选择无重定向的本机目录。')
    if new:
        _check(not data or not os.path.lexists(path), '独立数据目录已被占用，请指定尚不存在的目录。')
        _check(not os.path.lexists(path), '目标已存在，不能合并安装。已有幻星湾单机安装请用更新选项。')
    return path


def _volume_flags(root):
    # Same requirement as core/app/service/win07.disk, checked before publishing any program.
    flags = ctypes.c_uint32()
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        root.anchor, None, 0, None, None, ctypes.byref(flags), None, 0)
    _check(ok, '无法核对安装盘的文件系统，请先确认磁盘状态。')
    return flags.value


def _data_volume(root):
    _check(_volume_flags(root) & 0x00000008,
           '此磁盘无法保留 Windows 文件权限，无法安全建库。请选择支持此功能的本机固定磁盘。')


def _installed(value):
    root = _location(value, installation=True)
    _check(os.path.lexists(root/MARKER)
           and not any(os.path.lexists(root/name) for name in ('体验数据','data48','本地数据中心.exe')),
           '请只选择已登记的幻星湾单机安装，保留旧版及体验目录。')
    return root


def _separate(a, b):
    _check(not (a.is_relative_to(b) or b.is_relative_to(a)), '程序与数据目录必须分开，不能相同或互相嵌套。')


def _new_target(path, src):
    _check(src not in path.parents or src/'checks' in path.parents, '请选择解压目录以外的位置。')
    for parent in path.parents:
        if parent == src or (parent == ROOT/'checks' and parent in src.parents):
            break
        _check(parent.name.lower() not in (DATA, '体验数据', 'data48') and
               not any(os.path.lexists(parent/name) for name in (MARKER, LAYOUT, CREATED, EXE, '本地数据中心.exe', 'data48')),
               '请勿安装到已有工作台或数据区内。')
    _check(len(str(path)) <= 145, '路径过长，请使用较短的本机目录。')
    _data_volume(path)


def _digest(path):
    _entry(path)
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def _read(path, limit=4096):
    _check(_entry(path).st_size <= limit, '登记或清单异常。')
    return path.read_bytes()


def _write(path, data):
    with path.open('xb') as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def _json(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True) + '\n').encode('utf8')


def _inventory(root, *, shell=False):
    """Derive paths from local program files only. Never follow paths supplied by the manifest."""
    _entry(root/'core', True)
    if os.path.lexists(root/'samples'):
        _entry(root/'samples', True)
    names = FILES if shell else FILES + _OLD_SAMPLES
    result = {name: _digest(root/name) for name in names if os.path.lexists(root/name)}
    for folder, suffixes in DIRS.items():
        if shell and folder in ('archive', 'checks', 'adapters'):
            continue
        if not os.path.lexists(root/folder):
            continue
        remaining = [root/folder]
        while remaining:
            current = remaining.pop()
            _entry(current, True)
            for path in current.iterdir():
                if folder == 'checks':
                    # Never descend into local test installations, profiles or temporary hosts.
                    if path.name.startswith('.'):
                        continue
                    if current == root/'checks' and path.name in ('base','desktop'):
                        _entry(path,True)
                        remaining.append(path)
                        continue
                    if path.suffix.lower() not in suffixes:
                        continue
                    _entry(path)
                if stat.S_ISDIR(path.lstat().st_mode):
                    if path.name != '__pycache__':
                        remaining.append(path)
                    continue
                _check(suffixes is None or path.suffix.lower() in suffixes, '运行目录中有未列入发布范围的文件。')
                name = path.relative_to(root).as_posix()
                if not shell or not _detached(name):
                    result[name] = _digest(path)
    return result


def _payload(root):
    # A development tree also holds source and tests. A registered installation must
    # contain none of those loose payloads, even if its manifest has been replaced.
    result = _inventory(root, shell=not installed(root))
    _check(not any(_detached(name) for name in result), '底座目录内存在未分离的业务模块或测试文件，请核对安装。')
    _check(all(name in result for name in (*FILES,*REQUIRED)), '程序不完整，请重新解压完整的正式安装包。')
    # Check the prebuilt core manifest. Packaging must never regenerate it from an installation.
    core = _read(root/'core/CODE.sha256', 1024*1024).decode('utf8').splitlines()
    pins = {line[66:]: line[:64] for line in core if line[64:66] == '  '}
    _check(len(pins) == len(core) and pins == {key[5:]: digest for key, digest in result.items()
                                               if key.startswith('core/') and key != 'core/CODE.sha256'},
           '底座文件与原始清单不一致。')
    return result


def _manifest(files):
    return ''.join(f'{files[k]}  {k}\n' for k in sorted(files)).encode('utf8')


@_guard
def make_manifest(source):
    """For packaging only. Refuse to reseal an installation or include local data."""
    root = _location(source)
    _check(not any(os.path.lexists(root/item) for item in (MARKER, DATA, CREATED, UPDATING, LAYOUT)), '不得重建安装目录的发布清单。')
    content = _manifest(_payload(root))
    path = root/MANIFEST
    if os.path.lexists(path):
        _entry(path)
    tmp = root/('.build-' + uuid.uuid4().hex)
    try:
        _write(tmp, content)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def _release(root):
    content = _read(root/MANIFEST, 1024*1024)
    files = _payload(root)
    _check(content == _manifest(files), '发布清单与程序不符，请使用完整原包。')
    files[MANIFEST] = hashlib.sha256(content).hexdigest()
    version_line = ("VERSION = '" + VERSION + "'").encode("ascii")
    _check(version_line in _read(root/'install13.py', 1024*1024).splitlines(), '请使用对应版本的安装程序。')
    return files


def _registration(root, install_id, checksum, version=None, data=DATA):
    release = VERSION if version is None else version
    _revision(release)
    # Public modules use a separate byte ledger. Never cross-update a private installation.
    edition = 'starlit-bay-public'
    return dict(version=release, edition=edition, install_id=install_id,
                root=str(root), data=data, manifest_sha256=checksum)


def _layout(marker, folder):
    st = _entry(folder, True)
    return _json(dict(install_id=marker['install_id'], root=marker['root'], data=marker['data'],
                      folder=[st.st_dev, st.st_ino]))


def _created(home):
    st = _entry(home, True)
    return _json(dict(data=str(home), directory=[st.st_dev, st.st_ino]))


def _data_path(root, marker):
    """Validate the registered location before opening any store or lock inside it."""
    bad = '独立数据目录缺失、被占用或与本机登记不符，请保留现场。'
    data = marker['data']
    _check(type(data) is str, bad)
    used = os.path.lexists(root/CREATED)
    if data == DATA:
        _check(not os.path.lexists(root/LAYOUT), bad)
        home = root/DATA
        if os.path.lexists(home):
            _entry(home, True)
        else:
            _check(not used, '原单机数据缺失，请保留原安装。')
        return home
    home = Path(data)
    _check(home.name == DATA and str(home) == data and not os.path.lexists(root/DATA), bad)
    _separate(root, home.parent)
    layout = _read(root/LAYOUT)
    registered = json.loads(layout)
    _check(type(registered) is dict and registered.get('data') == data, bad)
    folder = _location(home.parent, data=True)
    _check(layout == _layout(marker, folder) == _read(folder/LAYOUT), bad)
    if os.path.lexists(home):
        identity = _created(home)
        if used:
            _check(_read(root/CREATED) == identity, bad)
        else:
            # A failed first import can be named in the cold console but cannot be opened.
            _check(os.path.lexists(home/'.importing203'), bad)
            _entry(home/'.importing203')
    else:
        _check(not used and list(folder.iterdir()) == [folder/LAYOUT], bad)
    return home


def data_home(root):
    """Return the canonical path of a checked installation. Never search for a substitute."""
    marker = check_registration(root)
    return Path(marker['root'])/marker['data']


def installed(root):
    """Only an unregistered package can open a demo or checks fixture."""
    return any(os.path.lexists(root/name) for name in (MARKER, LAYOUT, CREATED, UPDATING, DATA))


@_guard
def check_registration(root):
    """Cheap local routing check. The owner process verifies the full payload at boot."""
    root = _installed(root)
    _check(not os.path.lexists(root/UPDATING), '上次程序更新未完成，请用原更新包继续。')
    marker = json.loads(_read(root/MARKER))
    _check(type(marker) is dict and type(marker.get('install_id')) is str and
           uuid.UUID(hex=marker['install_id']).hex == marker['install_id'] and
           type(marker.get('root')) is str and Path(marker['root']) == root,
           '不是已登记的本机安装位置。')
    expected = _registration(Path(marker['root']), marker['install_id'], _digest(root/MANIFEST), data=marker['data'])
    _check(marker == expected, '安装登记与当前单机版本不符。')
    _data_path(root, marker)
    return marker


@_guard
def verify_install(root):
    """Verify all shipped files, registration and location without opening a library."""
    marker = check_registration(root)
    _check(marker['manifest_sha256'] == _release(Path(root))[MANIFEST], '本机清单已变化。')
    return marker


@_guard
def install(source, destination, *, data_dir=None):
    """Stage, verify and publish by same-volume Windows rename. Never merge with an old tree."""
    src, dst = _location(source), _location(destination, new=True, installation=True)
    _check(not any(os.path.lexists(src/item) for item in (MARKER, DATA, CREATED, UPDATING, LAYOUT)), '请使用解压后的发布包执行安装。')
    _new_target(dst, src)
    folder = None
    if data_dir is not None:
        folder = _location(data_dir, new=True, data=True)
        _separate(dst, folder)
        _new_target(folder, src)
    files = _release(src)
    _check(max(len(str(dst/name)) for name in files) < 245 and len(str(dst)) <= 145,
           '路径过长，请使用较短的安装目录。')
    marker = _registration(dst, uuid.uuid4().hex, files[MANIFEST], data=str(folder/DATA) if folder else DATA)
    stage = Path(tempfile.mkdtemp(dir=dst.parent, prefix='.ldc13-stage-'))
    reserved = None
    try:
        for name, checksum in files.items():
            target = stage/name
            target.parent.mkdir(parents=True, exist_ok=True)
            _entry(src/name)
            with (src/name).open('rb') as ini, target.open('xb') as out:
                shutil.copyfileobj(ini, out)
            _check(_digest(target) == checksum, '复制内容与清单不一致，未安装。')
        _write(stage/MARKER, _json(marker))
        _check(_release(stage) == files and _read(stage/MARKER) == _json(marker), '暂存核对失败。')
        if folder:
            folder.mkdir()  # Reserve exclusively. Only first use creates the private library itself.
            reserved = _layout(marker, folder)
            _write(folder/LAYOUT, reserved)
            _write(stage/LAYOUT, reserved)
            _check(_data_path(stage, marker) == folder/DATA, '独立目录登记核验失败。')
        os.rename(stage, dst)  # Windows rejects an existing destination, including an empty folder.
    except BaseException:
        if stage.exists() and stage.resolve() == stage and stage.parent == dst.parent and stage.name.startswith('.ldc13-stage-'):
            shutil.rmtree(stage)
        if reserved and folder.resolve() == folder and _layout(marker, folder) == reserved:
            if list(folder.iterdir()) == [folder/LAYOUT] and _read(folder/LAYOUT) == reserved:
                (folder/LAYOUT).unlink()
            if not any(folder.iterdir()):
                folder.rmdir()
        raise
    return verify_install(dst)


def _running(root):
    """Use the desktop's existing single-instance mutex; never signal or stop it."""
    text = (str(root) + '\\').upper().encode('utf-16le')
    tag = hashlib.sha256(text).digest()[:16].hex('-').upper()
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenMutexW.restype = ctypes.c_void_p
    handle = kernel.OpenMutexW(0x00100000, False, 'Local\\LdcDesk200-' + tag)
    if handle:
        kernel.CloseHandle(ctypes.c_void_p(handle))
        return True
    _check(ctypes.get_last_error() == 2, '无法判断工作台是否已退出，请稍后再试。')
    return False


@_guard
def rollback(root):
    """Withdraw an unused install by moving it aside. Never delete a library or program tree."""
    root = Path(root)
    info = verify_install(root)
    _check(not _running(root), '请先正常退出幻星湾工作台。')
    home = _data_path(root, info)
    _check(not os.path.lexists(home) and not os.path.lexists(root/CREATED), '已建立或曾建立单机数据，不能按空安装撤回。')
    _check(not any(os.path.lexists(root/_receipt(k)) for k in LINKS), '请先通过「管理幻星湾启动项」移除本版快捷方式。')
    names = {name.split('/')[0] for name in FILES} | set(DIRS) | {MARKER, MANIFEST, LAYOUT, '桌面缓存', '.ldc20-retired'}
    _check(all(child.name in names for child in root.iterdir()), '目录内有额外内容，请先核对。')
    if os.path.lexists(root/'桌面缓存'):
        _entry(root/'桌面缓存', True)
    parked = root.with_name(root.name + '.已撤回-' + info['install_id'][:8])
    # Same verified parent, name generated from the registration, never user supplied.
    _check(not os.path.lexists(parked), '撤回留存目录已存在，请保留原目录并核对。')
    os.rename(root, parked)
    if info['data'] != DATA:
        # Only remove the matching, unused reservation. Never recurse into a data directory.
        _check(_data_path(parked, info) == home and not os.path.lexists(home), '请核对保留的独立数据目录。')
        (home.parent/LAYOUT).unlink()
        home.parent.rmdir()
    return parked


def _revision(version):
    _check(type(version) is str and re.fullmatch(r'(?:0\.20\.[0-3]|1\.0\.(?:0|[1-9][0-9]{0,5})|1\.[12]\.0)',version),
           '不支持此版本的公开安装。')
    return tuple(int(piece) for piece in version.split('.'))


@contextmanager
def _maintenance(root):
    """Claim the same single-instance mutex that the tray and desktop share."""
    tag = hashlib.sha256((str(root)+'\\').upper().encode('utf-16le')).digest()[:16].hex('-').upper()
    api = ctypes.WinDLL('kernel32',use_last_error=True)
    api.CreateMutexW.restype = ctypes.c_void_p
    handle = api.CreateMutexW(None,True,'Local\\LdcDesk200-'+tag)
    _check(handle,'无法取得程序维护锁。')
    existing = ctypes.get_last_error()==183
    try:
        _check(not existing,'请先正常停服并退出已安装的工作台。')
        yield
    finally:
        if not existing:
            api.ReleaseMutex(ctypes.c_void_p(handle))
        api.CloseHandle(ctypes.c_void_p(handle))


def _publish(root, dst, raw):
    """Replace one managed file atomically. No scratch files inside the library."""
    tmp = root/('.ldc20-new-'+uuid.uuid4().hex)
    _write(tmp,raw)
    try:
        current = root
        for part in dst.relative_to(root).parts[:-1]:
            current /= part
            current.mkdir(exist_ok=True)
            _entry(current,True)
        if os.path.lexists(dst):
            _entry(dst)
        os.replace(tmp,dst)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def _offline_data(root):
    """Keep the same desktop fence as a formal host throughout the update.

    The route is a discovery hint and survives a crash. Never open, remove
    or rewrite it. Without a known lock file a route is still a hard stop.
    """
    import msvcrt
    current = json.loads(_read(root/MARKER))
    _prior(current, root)
    data = _data_path(root, current)
    _data_volume(data)
    if not os.path.lexists(data):
        yield
        return
    _entry(data, True)
    _check(not os.path.lexists(data/'.importing203'), '原导入尚未完成，请保留现场。')
    folder = data
    for part in ('主库', 'core-data152'):
        folder /= part
        if not os.path.lexists(folder):
            break
        _entry(folder, True)
    lock = data/'主库'/'core-data152'/'desktop13.lock'
    if not os.path.lexists(lock):
        _check(not os.path.lexists(data/'service18.wrapped'), '无法核实服务已经退出，请保留原安装。')
        yield
        return
    before = _entry(lock)
    with lock.open('r+b', buffering=0) as handle:
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise InstallError('工作台或备份维护仍在运行，请正常退出后再更新。') from error
        _check(os.path.samestat(before, os.fstat(handle.fileno())) and handle.read(4) == b'D13',
               '无法核对本机服务锁，请保留原安装。')
        yield


def _library(root, marker):
    # The update holds the desktop mutex and, when present, the service fence.
    p = _data_path(root, marker)
    if not os.path.lexists(p):
        _check(not os.path.lexists(root/CREATED),'单机数据缺失，请先核对原安装。')
        return None
    st = _entry(p,True)
    _check(not any(os.path.lexists(p/f) for f in ('pending13.wrapped','.importing203')), '请先完成建库或导入并退出工作台。')
    return [st.st_dev,st.st_ino]


def _prior(marker, root):
    _check(type(marker) is dict and marker.get('edition') == 'starlit-bay-public',
           '这里只能更新公开版。请保留其他发行版，在新目录单独安装。')
    _check(type(marker.get('install_id')) is str and
           uuid.UUID(hex=marker['install_id']).hex==marker['install_id'] and
           Path(marker['root'])==root and
           marker==_registration(Path(marker['root']),marker['install_id'],marker['manifest_sha256'],marker['version'],marker['data']),
           '请使用原位置的单机安装。')
    _check(_revision(marker['version'])<=_revision(VERSION),'拒绝降级，当前程序版本更高。')


def _old_manifest(raw, marker):
    _check(hashlib.sha256(raw).hexdigest()==marker['manifest_sha256'],'原程序清单与安装登记不匹配。')
    files = {line[66:]:line[:64] for line in raw.decode('utf8').splitlines()
             if line[64:66]=='  ' and re.fullmatch('[0-9a-f]{64}',line[:64])}
    _check(_manifest(files)==raw and EXE in files and 'install13.py' in files,'原程序清单异常。')
    return files


@_guard
def update(source, destination):
    """Offline forward repair. An interrupted update is resumed from the exact original package.

    Paths for all writes come from verified source files or the program inventory on disk.
    A journal never supplies a path. Existing user data remains at its original location.
    """
    src,dst = _location(source),_installed(destination)
    _data_volume(dst)
    _check(src!=dst and dst not in src.parents and (src not in dst.parents or src/'checks' in dst.parents)
           and not any(os.path.lexists(src/name) for name in (MARKER,CREATED,UPDATING,DATA,LAYOUT)),
           '请使用解压后的新包，只更新已登记的单机安装。')
    files = _release(src)
    with _maintenance(dst), _offline_data(dst):
        current = json.loads(_read(dst/MARKER))
        _prior(current,dst)
        library = _library(dst, current)
        journal = dst/UPDATING
        resume = os.path.lexists(journal)
        if resume:
            log = json.loads(_read(journal,2*1024*1024))
            _check(type(log) is dict and log.get('target')==files[MANIFEST] and
                   log.get('data')==library and type(log.get('prior_files')) is str,
                   '请使用上次更新的同一份发布包，保留原目录和数据。')
            prior = log['prior']
            _prior(prior,dst)
            raw = log['prior_files'].encode('utf8')
        else:
            prior = current
            raw = _read(dst/MANIFEST,1024*1024)
        old = _old_manifest(raw,prior)
        after = _registration(Path(prior['root']),prior['install_id'],files[MANIFEST],data=prior['data'])
        _check(current in (prior,after),'无法确认原安装编号。')
        inventory = _inventory(dst)
        # Retire the former guide only when it belongs to the verified old
        # inventory. Never treat a user-supplied file as part of the release.
        legacy_guide = '单机候选安装.md'
        if legacy_guide in old and os.path.lexists(dst/legacy_guide):
            inventory[legacy_guide] = _digest(dst/legacy_guide)
        for name,digest in inventory.items():
            # Same-package repair may restore a damaged managed file. Unlisted files are never overwritten.
            _check(name in old or (resume and name in files and digest==files[name]),
                   '检测到额外程序文件，请先核对原程序目录。')
            _check(digest==old.get(name) or digest==files.get(name) or prior==after,
                   '原程序有改动，请先用对应版本原包修复。')
        if not resume:
            log = dict(prior=prior,prior_files=raw.decode('utf8'),target=files[MANIFEST],data=library)
            _publish(dst,journal,_json(log))
        # Old package files absent from this release are parked, not silently deleted.
        for name in inventory.keys()-files.keys():
            parked = dst/'.ldc20-retired'
            parked.mkdir(exist_ok=True)
            _entry(parked,True)
            path = dst/name
            _check(_digest(path)==old[name],'旧文件在更新中发生变化。')
            os.rename(path,parked/uuid.uuid4().hex)
        for name,digest in files.items():
            if inventory.get(name)==digest:
                continue
            raw = _read(src/name,256*1024*1024)
            _check(hashlib.sha256(raw).hexdigest()==digest,'原发布包在更新中发生变化。')
            _publish(dst,dst/name,raw)
        _check(_release(dst)==files and _library(dst, current)==library,'程序或原数据目录未通过核验，请保留现场。')
        _publish(dst,dst/MARKER,_json(after))
        _check(_read(dst/MARKER)==_json(after),'更新登记核对失败。')
        journal.unlink()
        return verify_install(dst)


LINKS = {'startup': '开机启动', 'desktop': '桌面快捷方式'}
LINK_NAME = '幻星湾.lnk'
_LEGACY_LINK = '幻星湾 · 单机候选版 0.20.lnk'


def _receipt(kind):
    return '.ldc13-' + kind + '.json'


def _user_folder(kind):
    # Called only from the interactive management menu. No startup registry access.
    path = ctypes.create_unicode_buffer(260)
    code = ctypes.windll.shell32.SHGetFolderPathW(None, {'startup': 7, 'desktop': 16}[kind], None, 0, path)
    _check(code == 0, '无法识别当前用户的桌面或启动目录。')
    return _location(path.value)


def _windows_link(path, exe, arguments):
    # All path values are passed as environment data, never interpolated into a command.
    command = r"""
$ErrorActionPreference = 'Stop'
$ws = New-Object -ComObject WScript.Shell
$link = $ws.CreateShortcut($env:LDC13_PATH)
$link.TargetPath = $env:LDC13_EXE
$link.Arguments = $env:LDC13_ARGS
$link.WorkingDirectory = [System.IO.Path]::GetDirectoryName($env:LDC13_EXE)
$link.Save()
$check = $ws.CreateShortcut($env:LDC13_PATH)
if ($check.TargetPath -ne $env:LDC13_EXE -or [string]$check.Arguments -ne [string]$env:LDC13_ARGS) { exit 2 }
"""
    ps = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    subprocess.run([str(ps), '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', command],
                   env=dict(os.environ, LDC13_PATH=str(path), LDC13_EXE=str(exe), LDC13_ARGS=arguments),
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=20, creationflags=subprocess.CREATE_NO_WINDOW, check=True)


@_guard
def shortcut(root, kind, action, folder, writer):
    """The CLI supplies a current-user folder. Tests use two disposable folders instead of the real shell locations."""
    _check(kind in LINKS and action in ('status', 'add', 'remove'), '不支持的管理操作。')
    root = Path(root)
    info = verify_install(root)
    folder = _location(folder)
    link, receipt = folder/LINK_NAME, root/_receipt(kind)
    binding = dict(kind=kind, install_id=info['install_id'], path=str(link))
    if os.path.lexists(receipt):
        saved = json.loads(_read(receipt))
        # Upgrades retain old shortcuts by design. Only use an exact local
        # filename, a matching installation receipt and the original digest.
        if type(saved) is dict and saved.get('path') == str(folder/_LEGACY_LINK):
            link = folder/_LEGACY_LINK
        _check(type(saved) is dict and saved.get('path') == str(link)
               and saved.get('kind') == kind and saved.get('install_id') == info['install_id'],
               '本版快捷方式登记与当前位置不符。')
        if os.path.lexists(link):
            state = 'owned' if _digest(link) == saved.get('sha256') else 'conflict'
        else:
            state = 'missing'
    elif os.path.lexists(link):
        state = 'conflict'
    elif kind == 'startup' and any('幻星湾' in p.name or '本地数据中心' in p.name for p in folder.iterdir()):
        state = 'conflict'
    else:
        state = 'absent'
    if action == 'status':
        return state
    if action == 'remove':
        _check(state in ('owned', 'missing'), '未找到可安全移除的本版登记，不改动现有文件。')
        if state == 'owned':
            link.unlink()
        receipt.unlink()
        return 'absent'
    _check(state == 'absent', '已存在快捷方式或其他版本启动项，请先核对。')
    temp = folder/('.ldc13-' + uuid.uuid4().hex + '.lnk')
    _check(not os.path.lexists(temp), '临时入口冲突。')
    try:
        writer(temp, root/EXE, '--tray' if kind == 'startup' else '')
        digest = _digest(temp)
        _write(receipt, _json(dict(binding, sha256=digest)))
        try:
            os.rename(temp, link)
        except BaseException:
            receipt.unlink(missing_ok=True)
            raise
    finally:
        temp.unlink(missing_ok=True)
    return 'owned'


def _prompt(label):
    return Path(input(label).strip().strip('"'))


def _setup():
    print('幻星湾',VERSION,'· 开源预览版')
    print('底座可独立运行。需要档案室、交流或协作时，登录后在模块管理里选装对应的 .hxwmod 包。')
    print(f'保留盘禁止安装或存放数据。新目录必须尚不存在。')
    print('请保留原安装。开源预览版仅供独立试用，不要导入个人资料。')
    print('1  全新安装，数据放在安装目录内的「单机数据」\n2  核验已有安装\n3  撤回未建立数据区的安装\n4  更新、修复或继续上次更新\n5  全新安装，单独选数据目录\n直接回车退出')
    choice = input('请选择  ').strip()
    if choice not in ('1', '2', '3', '4', '5'):
        return
    if choice == '4':
        target = _installed(_prompt('输入原幻星湾单机安装目录  '))
        print('核对目标  ',target)
        print('只支持同一公开发行系列，不能跨版本来源更新。请保留原有安装及备份。')
        print('仅更新程序。请先在原安装完成独立备份和核验，正常停服并退出。')
        print('已中断的更新请用相同发布包和原目录继续。旧数据区和已登记的快捷方式保留。')
        if input('确认请键入 UPDATE  ').strip() == 'UPDATE':
            update(ROOT,target)
            print('程序及原安装登记已核对。请登录原库核对并重新备份。\n数据位置  ',data_home(target))
    elif choice in ('1', '5'):
        target = _location(_prompt('输入全新安装目录的完整路径，父目录需已存在  '), new=True, installation=True)
        folder = None
        if choice == '5':
            folder = _location(_prompt('输入另一处全新数据目录的完整路径，父目录需已存在  '), new=True, data=True)
            _separate(target, folder)
            print('首次安装只预留独立目录。登记后请勿移动、改名或替换程序及数据目录。')
        print('安装位置  ', target)
        print('数据位置  ', (folder or target)/DATA)
        print('先复制并核对程序。不会建库、启动或替换旧版。安装完成后可另选开机启动。')
        if input('确认请键入 INSTALL  ').strip() == 'INSTALL':
            install(ROOT, target, data_dir=folder)
            print('幻星湾开源预览版已安装并核验。首次建库请打开以下程序。\n', target/EXE)
            print('可选开机启动  ·  仅当前 Windows 用户登录后启动到托盘，不会解锁管理界面。')
            print('助手常驻需在首次建库或登录时另行勾选。日后可用安装目录里的「管理幻星湾启动项」修改启动方式。')
            try:
                if input('开启请键入 ADD，直接回车跳过  ').strip() != 'ADD':
                    print('已跳过开机启动。')
                    return
            except (EOFError, KeyboardInterrupt):
                print('已跳过开机启动。')
                return
            try:
                folder = _user_folder('startup')
                shortcut(target, 'startup', 'add', folder, _windows_link)
                print('已添加登录启动入口  ', folder/LINK_NAME)
            except (InstallError, OSError):
                print('安装已完成，开机启动未确认。请用「管理幻星湾启动项」检查本机入口与旧版冲突。')
    else:
        target = _installed(_prompt('输入已安装的幻星湾目录  '))
        verify_install(target)
        print('通过程序及安装登记核对  ', target)
        print('数据位置  ', data_home(target))
        if choice == '3':
            print('只对尚未建立数据区的安装改名留存。请先退出工作台并移除本版快捷方式。')
            if input('确认请键入 UNDO  ').strip() == 'UNDO':
                print('已撤回，程序保留在  ', rollback(target))


def _manage():
    verify_install(ROOT)
    print('仅管理当前 Windows 用户的幻星湾入口  ', ROOT)
    print('1  开机启动（登录后仅显示托盘图标）\n2  桌面快捷方式\n直接回车退出')
    kind = {'1': 'startup', '2': 'desktop'}.get(input('请选择  ').strip())
    if not kind:
        return
    folder = _user_folder(kind)
    state = shortcut(ROOT, kind, 'status', folder, _windows_link)
    print('目标  ', folder/LINK_NAME)
    print({'owned': '已登记本版入口。', 'missing': '文件不存在，仅余本版登记。',
           'conflict': '存在同名、已被改动或其他版本的启动项，现有内容保持原样。',
           'absent': '尚未添加本版入口。'}[state])
    if state == 'conflict':
        return
    add = state == 'absent'
    action, code = ('add', 'ADD') if add else ('remove', 'REMOVE')
    prompt = ('添加' if add else '移除') + LINKS[kind]
    if input(f'确认{prompt}请键入 {code}，直接回车取消  ').strip() == code:
        shortcut(ROOT, kind, action, folder, _windows_link)
        print('操作已完成。')


if __name__ == '__main__':
    import sys
    try:
        {'install': _setup, 'manage': _manage}[sys.argv[1]]()
    except (InstallError, OSError, KeyError, IndexError, KeyboardInterrupt, EOFError) as exc:
        print('已停止。', str(exc) if isinstance(exc, InstallError) else '请从随包命令文件打开。')
        sys.exit(1)
