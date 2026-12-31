"""Exercise an unmodified Windows demo on a private, non-input desktop.

Run with --dist <fresh extracted application directory>. Requires an interactive
Windows session and WebView2 Runtime, but does not switch desktops, send global
input, manipulate Explorer or install anything. TEMP must be local and writable.
"""
# SPDX-License-Identifier: MPL-2.0
import argparse
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import shutil
import stat
import tempfile
import time


EXE = '幻星湾.exe'
BASE_WINDOW = '幻星湾 · 合成体验 1.2.1 · 书桌'
DATA_DIR = '体验数据'
NOT_CLEAN = {DATA_DIR, '单机数据', '桌面缓存', '.ldc13-install.json', '.ldc13-created',
             '.ldc20-updating.json', '.ldc203-layout.json', '.git', '.codex', '.dsh'}
REQUIRED = (EXE, 'core/app/runtime/python.exe', 'desktop/host.py', 'web/base/index.html',
            'packages/档案室.hxwmod', 'packages/交流.hxwmod', 'packages/协作.hxwmod',
            'packages/记忆库.hxwmod')


def stage(source, destination):
    """Never run against a user installation or follow junctions into another tree."""
    if source.resolve(strict=True) != source or destination.parent.resolve(strict=True) != destination.parent:
        raise ValueError('Use real, absolute directories')
    if source in destination.parents:
        raise ValueError('TEMP must be outside the package')
    if any(os.path.lexists(source / item) for item in NOT_CLEAN):
        raise ValueError('Use a fresh unpacked distribution without data or registration')

    def check_folder(folder, files):
        for name in files:
            attrs = (Path(folder) / name).lstat()
            if (getattr(attrs, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or name in NOT_CLEAN or name.lower().endswith(('.wrapped', '.hxwbak'))
                    or not (stat.S_ISREG(attrs.st_mode) or stat.S_ISDIR(attrs.st_mode))):
                raise ValueError('A clean distribution with plain files is required')
        return ()

    shutil.copytree(source, destination, ignore=check_folder)
    if not all((destination / item).is_file() for item in REQUIRED):
        raise ValueError('Need the full distribution including all four packs')


def environment(work):
    values = {k: os.environ[k] for k in ('SystemRoot', 'SystemDrive', 'WINDIR',
              'ProgramFiles', 'ProgramFiles(x86)', 'ProgramData') if k in os.environ}
    values['PATH'] = str(Path(os.environ['SystemRoot']) / 'System32')
    for key, name in [('TEMP', 'tmp'), ('TMP', 'tmp'), ('USERPROFILE', 'profile'),
                      ('LOCALAPPDATA', 'profile/Local'), ('APPDATA', 'profile/Roaming')]:
        directory = work / name
        directory.mkdir(parents=True, exist_ok=True)
        values[key] = str(directory)
    values['WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS'] = (
        '--disable-background-networking --disable-sync --disable-component-update '
        '--no-first-run --proxy-server=http://127.0.0.1:9 --proxy-bypass-list=127.0.0.1')
    return c.create_unicode_buffer(''.join(f'{k}={values[k]}\0'
                                           for k in sorted(values, key=str.upper)))


class Startup(c.Structure):
    _fields_ = [('cb', w.DWORD), ('reserved', w.LPWSTR), ('desktop', w.LPWSTR),
                ('title', w.LPWSTR), ('values', w.DWORD * 8), ('show', w.WORD),
                ('reserved_size', w.WORD), ('buffer', w.LPVOID), ('std', w.HANDLE * 3)]


class Process(c.Structure):
    _fields_ = [('handle', w.HANDLE), ('thread', w.HANDLE), ('pid', w.DWORD), ('tid', w.DWORD)]


def checked(ok):
    if not ok:
        raise c.WinError(c.get_last_error())
    return ok


def bind(lib, name, *args, result=w.BOOL):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = args, result
    return fn


class Windows:
    """Bind only the API used by this test. No caller desktop fallback."""
    def __init__(self):
        user = c.WinDLL('user32', use_last_error=True)
        kernel = c.WinDLL('kernel32', use_last_error=True)
        self.callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        self.create_desktop = bind(user, 'CreateDesktopW', w.LPCWSTR, w.LPCWSTR, w.LPVOID,
                                   w.DWORD, w.DWORD, w.LPVOID, result=w.HANDLE)
        self.close_desktop = bind(user, 'CloseDesktop', w.HANDLE)
        self.windows = bind(user, 'EnumDesktopWindows', w.HANDLE, self.callback, w.LPARAM)
        self.visible = bind(user, 'IsWindowVisible', w.HWND)
        self.text = bind(user, 'GetWindowTextW', w.HWND, w.LPWSTR, c.c_int, result=c.c_int)
        self.class_name = bind(user, 'GetClassNameW', w.HWND, w.LPWSTR, c.c_int, result=c.c_int)
        self.pid = bind(user, 'GetWindowThreadProcessId', w.HWND, c.POINTER(w.DWORD), result=w.DWORD)
        self.rect = bind(user, 'GetWindowRect', w.HWND, c.POINTER(w.RECT))
        self.post = bind(user, 'PostMessageW', w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.create = bind(kernel, 'CreateProcessW', w.LPCWSTR, w.LPWSTR, w.LPVOID,
                           w.LPVOID, w.BOOL, w.DWORD, w.LPVOID, w.LPCWSTR,
                           c.POINTER(Startup), c.POINTER(Process))
        self.close = bind(kernel, 'CloseHandle', w.HANDLE)
        self.make_job = bind(kernel, 'CreateJobObjectW', w.LPVOID, w.LPCWSTR, result=w.HANDLE)
        self.assign = bind(kernel, 'AssignProcessToJobObject', w.HANDLE, w.HANDLE)
        self.resume = bind(kernel, 'ResumeThread', w.HANDLE, result=w.DWORD)
        self.wait = bind(kernel, 'WaitForSingleObject', w.HANDLE, w.DWORD, result=w.DWORD)
        self.status = bind(kernel, 'GetExitCodeProcess', w.HANDLE, c.POINTER(w.DWORD))
        self.terminate = bind(kernel, 'TerminateProcess', w.HANDLE, w.UINT)
        self.cancel = bind(kernel, 'TerminateJobObject', w.HANDLE, w.UINT)


@contextmanager
def launch(api, app, work):
    name = 'StarlitBaySmoke' + secrets.token_hex(12)
    desktop = checked(api.create_desktop(name, None, None, 0, 0xC7, None))
    proc = Process()
    job = None
    assigned = False
    try:
        startup = Startup()
        startup.cb, startup.desktop = c.sizeof(startup), name
        exe = str(app / EXE)
        job = checked(api.make_job(None, None))
        # Start suspended so even a failed launch only affects our process tree.
        checked(api.create(exe, c.create_unicode_buffer(f'"{exe}"'), None, None, False,
                           0x400 | 0x4, environment(work), str(app), c.byref(startup), c.byref(proc)))
        checked(api.assign(job, proc.handle))
        assigned = True
        if api.resume(proc.thread) == 0xFFFFFFFF:
            raise c.WinError(c.get_last_error())
        yield WindowProbe(api, desktop, proc)
        if api.wait(proc.handle, 90000) != 0:
            raise TimeoutError('normal exit after tray shutdown')
        status = w.DWORD()
        checked(api.status(proc.handle, c.byref(status)))
        if status.value != 0:
            raise RuntimeError(f'Unexpected desktop exit code {status.value}')
    except BaseException:
        if assigned:
            api.cancel(job, 1)
        elif proc.handle:
            api.terminate(proc.handle, 1)
        if proc.handle:
            api.wait(proc.handle, 5000)
        raise
    finally:
        for handle in (proc.thread, proc.handle, job):
            if handle:
                api.close(handle)
        api.close_desktop(desktop)


class WindowProbe:
    def __init__(self, api, desktop, proc):
        self.api, self.desktop, self.proc = api, desktop, proc

    def mine(self, hwnd):
        pid = w.DWORD()
        return self.api.pid(hwnd, c.byref(pid)) and pid.value == self.proc.pid

    def handles(self):
        found = []

        @self.api.callback
        def collect(hwnd, _):
            if self.mine(hwnd):
                found.append(hwnd)
            return True

        # A newly created desktop can be empty until the splash is constructed.
        c.set_last_error(0)
        if not self.api.windows(self.desktop, collect, 0) and c.get_last_error():
            raise c.WinError(c.get_last_error())
        return found

    def find(self, title):
        for hwnd in self.handles():
            if not self.api.visible(hwnd):
                continue
            buf = c.create_unicode_buffer(160)
            self.api.class_name(hwnd, buf, len(buf))
            if buf.value == '#32770':
                raise RuntimeError('Unexpected native dialog during demo startup or shutdown')
            self.api.text(hwnd, buf, len(buf))
            if buf.value == title:
                return hwnd
        return None

    def notify_icon(self):
        # Explorer is intentionally absent. Find the test process's hidden
        # WinForms NotifyIcon callback window, rejecting ambiguous matches.
        icons = []
        for hwnd in self.handles():
            if self.api.visible(hwnd):
                continue
            kind = c.create_unicode_buffer(160)
            box = w.RECT()
            self.api.class_name(hwnd, kind, len(kind))
            if (kind.value.startswith('WindowsForms10.Window.0.')
                    and self.api.rect(hwnd, c.byref(box)) and box.right - box.left > 30):
                icons.append(hwnd)
        return icons[0] if len(icons) == 1 else None

    def until(self, predicate, step, seconds=15):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self.api.wait(self.proc.handle, 0) != 258:
                raise RuntimeError('Desktop exited before ' + step)
            if result := predicate():
                return result
            time.sleep(0.1)
        raise TimeoutError(step)

    def post(self, hwnd, message, wp=0, lp=0):
        if self.api.wait(self.proc.handle, 0) != 258 or not self.mine(hwnd):
            raise RuntimeError('Window does not belong to the test application')
        checked(self.api.post(hwnd, message, wp, lp))

    def exercise(self):
        # Only the Chinese demo desk after successful navigation has this caption.
        desk = self.until(lambda: self.find(BASE_WINDOW), 'load the empty demo desk', 150)
        icon = self.until(self.notify_icon, 'tray callback')
        self.post(desk, 0x10)  # WM_CLOSE should hide the last window, not unload it
        self.until(lambda: self.mine(desk) and not self.api.visible(desk), 'hide window')
        self.post(icon, 0x800, 1, 0x202)  # NotifyIcon WM_LBUTTONUP
        self.until(lambda: self.find(BASE_WINDOW) == desk, 'restore the same window')
        self.post(icon, 0x800, 1, 0x205)  # NotifyIcon WM_RBUTTONUP
        menu = self.until(lambda: self.find('幻星湾 · 托盘菜单'), 'open the tray menu')
        box = w.RECT()
        checked(self.api.rect(menu, c.byref(box)))
        # Send client-area clicks to the last demo menu item only. No system cursor.
        x = (box.right - box.left) // 2
        y = round((box.bottom - box.top) * 0.86)
        for event, button in ((0x200, 0), (0x201, 1), (0x202, 0)):
            self.post(menu, event, button, (y << 16) | x)
            time.sleep(0.05)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', required=True, type=Path)
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('This check requires Windows')
    source = Path(os.path.abspath(args.dist))
    temp = Path(os.environ['TEMP']).absolute()
    if source.resolve(strict=True) != source or temp.resolve(strict=True) != temp:
        parser.error('Please use local, non-redirected directories')
    if source == temp or source in temp.parents:
        parser.error('TEMP must be outside the distribution')
    api = Windows()
    with tempfile.TemporaryDirectory(prefix='win-', dir=temp) as scratch:
        work = Path(scratch)
        app = work / 'app'
        stage(source, app)
        data = app / DATA_DIR
        for step in ('first start', 'reopen'):
            with launch(api, app, work) as ui:
                ui.exercise()
            if not (data / '独立示例库').is_dir() or (app / '单机数据').exists():
                raise RuntimeError('Unexpected data directory after demo shutdown')
            current = (data / 'operator.wrapped').stat()
            if step == 'first start':
                owner = current
            elif not os.path.samestat(owner, current):
                raise RuntimeError('Synthetic demo owner registration was replaced')
            print(f'PASS {step}, WebView2 demo desk, hide, restore, tray shutdown', flush=True)
            # WebView2 may briefly retain profile file handles while stopping.
            time.sleep(2)
    print('PASS synthetic registration reused, private scratch directory removed', flush=True)


if __name__ == '__main__':
    main()
