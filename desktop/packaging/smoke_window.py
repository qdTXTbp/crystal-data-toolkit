"""Windows-only cold start on a private, noninteractive desktop.

Called only by verify_candidate.py on its newly extracted local ZIP. Never
activate the desktop, inject input or attach to a user's existing window.
"""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import os
import time
import uuid

from smoke_frozen import require_verification_stage


class Startup(c.Structure):
    _fields_ = [('cb', w.DWORD), ('reserved', w.LPWSTR), ('desktop', w.LPWSTR),
                ('title', w.LPWSTR), ('fields', w.DWORD * 8),
                ('show', w.WORD), ('reservedSize', w.WORD),
                ('reservedBytes', w.LPVOID), ('stdin', w.HANDLE),
                ('stdout', w.HANDLE), ('stderr', w.HANDLE)]


class Process(c.Structure):
    _fields_ = [('process', w.HANDLE), ('thread', w.HANDLE),
                ('pid', w.DWORD), ('tid', w.DWORD)]


def api(dll, name, result, *args):
    func = getattr(dll, name)
    func.argtypes = args
    func.restype = result
    return func


class JobLimits(c.Structure):
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, including pointer-sized limits.
    _fields_ = [('times', c.c_int64 * 2), ('flags', w.DWORD),
                ('workingSet', c.c_size_t * 2), ('active', w.DWORD),
                ('affinity', c.c_size_t), ('priority', w.DWORD), ('scheduling', w.DWORD),
                ('io', c.c_uint64 * 6), ('memory', c.c_size_t * 4)]


class Members(c.Structure):
    _fields_ = [('assigned', w.DWORD), ('count', w.DWORD), ('pids', c.c_size_t * 64)]


TITLE = '晶体数据处理工具'


def _paths(stage, dist, launcher):
    require_verification_stage(stage)
    dist = stage / 'dist' if dist is None else Path(dist)
    if (dist == stage or not dist.is_relative_to(stage) or '..' in dist.parts
            or not dist.is_dir() or dist.resolve(strict=True) != dist):
        raise ValueError("Expected an extracted application strictly inside the verification stage")
    exe = dist / (TITLE + '.exe')
    if not exe.is_file() or exe.resolve(strict=True) != exe:
        raise FileNotFoundError(exe)
    if launcher is not None:
        launcher = Path(launcher)
        if (launcher != stage / 'Start.exe' or not launcher.is_file()
                or launcher.resolve(strict=True) != launcher):
            raise ValueError("Expected only the staged Start.exe")
    return exe, launcher


class _Windows:
    def __init__(self):
        user = c.WinDLL('user32', use_last_error=True)
        kernel = c.WinDLL('kernel32', use_last_error=True)
        self.make = api(user, 'CreateDesktopW', w.HANDLE, w.LPCWSTR, w.LPCWSTR, w.LPVOID,
                        w.DWORD, w.DWORD, w.LPVOID)
        self.release = api(user, 'CloseDesktop', w.BOOL, w.HANDLE)
        self.info = api(user, 'GetUserObjectInformationW', w.BOOL, w.HANDLE, c.c_int,
                        w.LPVOID, w.DWORD, c.POINTER(w.DWORD))
        self.start = api(kernel, 'CreateProcessW', w.BOOL, w.LPCWSTR, w.LPWSTR, w.LPVOID,
                         w.LPVOID, w.BOOL, w.DWORD, w.LPVOID, w.LPCWSTR,
                         c.POINTER(Startup), c.POINTER(Process))
        self.wait = api(kernel, 'WaitForSingleObject', w.DWORD, w.HANDLE, w.DWORD)
        self.close = api(kernel, 'CloseHandle', w.BOOL, w.HANDLE)
        self.code = api(kernel, 'GetExitCodeProcess', w.BOOL, w.HANDLE, c.POINTER(w.DWORD))
        self.stop = api(kernel, 'TerminateProcess', w.BOOL, w.HANDLE, w.UINT)
        self.resume = api(kernel, 'ResumeThread', w.DWORD, w.HANDLE)
        self.make_job = api(kernel, 'CreateJobObjectW', w.HANDLE, w.LPVOID, w.LPCWSTR)
        self.limit = api(kernel, 'SetInformationJobObject', w.BOOL, w.HANDLE, c.c_int,
                         w.LPVOID, w.DWORD)
        self.assign = api(kernel, 'AssignProcessToJobObject', w.BOOL, w.HANDLE, w.HANDLE)
        self.query = api(kernel, 'QueryInformationJobObject', w.BOOL, w.HANDLE, c.c_int,
                         w.LPVOID, w.DWORD, c.POINTER(w.DWORD))
        self.belongs = api(kernel, 'IsProcessInJob', w.BOOL, w.HANDLE, w.HANDLE, c.POINTER(w.BOOL))
        self.open = api(kernel, 'OpenProcess', w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
        self.image = api(kernel, 'QueryFullProcessImageNameW', w.BOOL, w.HANDLE, w.DWORD,
                         w.LPWSTR, c.POINTER(w.DWORD))
        self.visitor = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        self.windows = api(user, 'EnumDesktopWindows', w.BOOL, w.HANDLE, self.visitor, w.LPARAM)
        self.owner = api(user, 'GetWindowThreadProcessId', w.DWORD, w.HWND, c.POINTER(w.DWORD))
        self.visible = api(user, 'IsWindowVisible', w.BOOL, w.HWND)
        self.caption = api(user, 'GetWindowTextW', c.c_int, w.HWND, w.LPWSTR, c.c_int)
        self.post = api(user, 'PostMessageW', w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    def isolated(self, desktop):
        active = w.BOOL()
        if (not self.info(desktop, 6, c.byref(active), c.sizeof(active), None) or active.value):
            raise RuntimeError('Verification desktop is not confirmed inactive')

    def members(self, job):
        ids = Members()
        if not self.query(job, 3, c.byref(ids), c.sizeof(ids), None):
            raise c.WinError(c.get_last_error())
        if ids.count != ids.assigned or ids.count > len(ids.pids):
            raise RuntimeError('Incomplete verification process list')
        return set(ids.pids[:ids.count])

    def owned_windows(self, desktop, allowed):
        matches = []

        @self.visitor
        def visit(hwnd, _):
            pid = w.DWORD()
            self.owner(hwnd, c.byref(pid))
            if pid.value in allowed and self.visible(hwnd):
                text = c.create_unicode_buffer(128)
                self.caption(hwnd, text, len(text))
                if text.value == TITLE:
                    matches.append((pid.value, hwnd))
            return True

        c.set_last_error(0)
        if not self.windows(desktop, visit, 0) and c.get_last_error():
            raise c.WinError(c.get_last_error())
        return matches

    def verified_process(self, job, pid, exe):
        # Only query PIDs already scoped to this private job. Recheck membership
        # on the retained handle, since a PID may have been recycled.
        handle = self.open(0x101000, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        belongs, length = w.BOOL(), w.DWORD(32768)
        image = c.create_unicode_buffer(length.value)
        if (self.belongs(handle, job, c.byref(belongs)) and belongs.value
                and self.image(handle, 0, image, c.byref(length))
                and Path(image.value) == exe and self.wait(handle, 0) == 258):
            return handle
        self.close(handle)
        return None

    def exited(self, process, timeout, label):
        if self.wait(process, timeout) != 0:
            raise RuntimeError(f'{label} did not exit within {timeout} ms')
        result = w.DWORD()
        if not self.code(process, c.byref(result)):
            raise c.WinError(c.get_last_error())
        if result.value:
            raise RuntimeError(f'Unexpected {label} exit {result.value}')

    def launch(self, job, name, program, cwd, block):
        si, pi = Startup(), Process()
        si.cb, si.desktop = c.sizeof(si), name
        cmd = c.create_unicode_buffer(f'"{program}"')
        # Suspended: even an immediately exiting launcher cannot create an
        # untracked child. No job breakaway, input desktop or inherited handles.
        if not self.start(str(program), cmd, None, None, False, 0x08000404, block,
                          str(cwd), c.byref(si), c.byref(pi)):
            raise c.WinError(c.get_last_error())
        try:
            if not self.assign(job, pi.process) or self.resume(pi.thread) != 1:
                raise c.WinError(c.get_last_error())
            return pi
        except BaseException:
            self.stop(pi.process, 1)  # Also covers failure before job assignment.
            self.wait(pi.process, 5000)
            self.close(pi.process)
            raise
        finally:
            self.close(pi.thread)

    def attempt(self, desktop, name, exe, launcher, profile, block, attempt):
        self.isolated(desktop)
        data = profile / '研究数据'
        marker = data / '备份' / '增量' / 'session.state'
        if attempt == 2 and marker.read_bytes() != b'closed':
            raise RuntimeError('Previous session was not cleanly closed')
        job = self.make_job(None, None)
        if not job:
            raise c.WinError(c.get_last_error())
        pi = None
        app = None
        try:
            # No UI, process-count or breakaway restrictions: permit a nested job
            # under a build host, and the application's local server and workers.
            limits = JobLimits(flags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not self.limit(job, 9, c.byref(limits), c.sizeof(limits)):
                raise c.WinError(c.get_last_error())
            pi = self.launch(job, name, launcher or exe, profile if launcher else exe.parent, block)
            if launcher:
                self.exited(pi.process, 15000, 'Start.exe')
            deadline = time.monotonic() + 45
            found = []
            while time.monotonic() < deadline:
                if not launcher and self.wait(pi.process, 0) != 258:
                    raise RuntimeError('Flutter exited before workspace readiness')
                members = self.members(job)
                if launcher and not members:
                    raise RuntimeError('Start.exe exited without a running application')
                allowed = members - {pi.pid} if launcher else members & {pi.pid}
                found = self.owned_windows(desktop, allowed)
                if (found and marker.is_file() and marker.read_bytes() == b'open'
                        and (data / '项目' / 'projects.sqlite3').is_file()):
                    for pid, hwnd in found:
                        app = self.verified_process(job, pid, exe)
                        if app:
                            break
                    if app:
                        break
                time.sleep(.15)
            else:
                raise RuntimeError(f'Workspace not ready: window={bool(found)}, session={marker.exists()}')
            if attempt == 1:
                time.sleep(2)
            # Do not post to a stale/reassigned window handle.
            self.isolated(desktop)
            if ((pid, hwnd) not in self.owned_windows(desktop, {pid}) or self.wait(app, 0) != 258
                    or not self.post(hwnd, 0x10, 0, 0)):
                raise RuntimeError('Verified Flutter window no longer available for WM_CLOSE')
            self.exited(app, 15000, 'Flutter')
            if marker.read_bytes() != b'closed':
                raise RuntimeError(f'Unclean exit {attempt}')
            # Give the local service time to exit when its parent pipe closes.
            deadline = time.monotonic() + 5
            while self.members(job) and time.monotonic() < deadline:
                time.sleep(.1)
            print('PASS isolated Flutter window, project store and clean exit', attempt,
                  'via Start.exe' if launcher else 'direct', flush=True)
        finally:
            if app:
                self.close(app)
            if pi:
                self.close(pi.process)
            self.close(job)  # Includes launcher descendants, even before their first window.


def run(stage, *, dist=None, launcher=None):
    exe, launcher = _paths(stage, dist, launcher)
    win = _Windows()
    profile = stage / '临时配置'
    profile.mkdir()
    data = profile / '研究数据'
    data.mkdir()
    prefs = profile / 'CrystalDataToolkit' / 'welcome.json'
    prefs.parent.mkdir()
    prefs.write_text('{"language":"zh","completed":true}', encoding='utf8')
    system = Path(os.environ['SystemRoot'])
    env = dict(SystemRoot=system, WINDIR=system, PATH=system/'System32', USERPROFILE=profile,
               TEMP=profile, TMP=profile, LOCALAPPDATA=profile, APPDATA=profile,
               CRYSTAL_DATA_ROOT=data, MPLCONFIGDIR=profile/'mpl', MPLBACKEND='Agg')
    block = c.create_unicode_buffer(''.join(f'{k}={v}\0' for k,v in sorted(env.items())))
    name = 'CrystalTest-' + uuid.uuid4().hex
    desktop = win.make(name, None, None, 0, 0xC7, None)
    if not desktop:
        raise c.WinError(c.get_last_error())
    try:
        win.attempt(desktop, name, exe, None, profile, block, 1)
        win.attempt(desktop, name, exe, launcher, profile, block, 2)
    finally:
        win.release(desktop)
