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

from smoke_frozen import STAGING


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


def run(stage):
    if stage.parent != STAGING or not stage.name.startswith('verify-v50-') or stage.resolve() != stage:
        raise ValueError('Only fresh verification stages are allowed')
    title = '晶体数据处理工具'
    dist = stage / 'dist'
    exe = dist / (title + '.exe')
    if not exe.is_file() or exe.resolve() != exe:
        raise FileNotFoundError(exe)
    user = c.WinDLL('user32', use_last_error=True)
    kernel = c.WinDLL('kernel32', use_last_error=True)
    make = api(user, 'CreateDesktopW', w.HANDLE, w.LPCWSTR, w.LPCWSTR, w.LPVOID,
               w.DWORD, w.DWORD, w.LPVOID)
    release = api(user, 'CloseDesktop', w.BOOL, w.HANDLE)
    start = api(kernel, 'CreateProcessW', w.BOOL, w.LPCWSTR, w.LPWSTR, w.LPVOID,
                w.LPVOID, w.BOOL, w.DWORD, w.LPVOID, w.LPCWSTR,
                c.POINTER(Startup), c.POINTER(Process))
    wait = api(kernel, 'WaitForSingleObject', w.DWORD, w.HANDLE, w.DWORD)
    close = api(kernel, 'CloseHandle', w.BOOL, w.HANDLE)
    code = api(kernel, 'GetExitCodeProcess', w.BOOL, w.HANDLE, c.POINTER(w.DWORD))
    stop = api(kernel, 'TerminateProcess', w.BOOL, w.HANDLE, w.UINT)
    visitor = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    windows = api(user, 'EnumDesktopWindows', w.BOOL, w.HANDLE, visitor, w.LPARAM)
    owner = api(user, 'GetWindowThreadProcessId', w.DWORD, w.HWND, c.POINTER(w.DWORD))
    visible = api(user, 'IsWindowVisible', w.BOOL, w.HWND)
    caption = api(user, 'GetWindowTextW', c.c_int, w.HWND, w.LPWSTR, c.c_int)
    post = api(user, 'PostMessageW', w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    profile = stage / '临时配置'
    data = profile / '研究数据'
    data.mkdir(parents=True)
    prefs = profile / 'CrystalDataToolkit' / 'welcome.json'
    prefs.parent.mkdir()
    prefs.write_text('{"language":"zh","completed":true}', encoding='utf8')
    marker = data / '备份' / '增量' / 'session.state'
    system = Path(os.environ['SystemRoot'])
    env = dict(SystemRoot=system, WINDIR=system, PATH=system/'System32', USERPROFILE=profile,
               TEMP=profile, TMP=profile, LOCALAPPDATA=profile, APPDATA=profile,
               CRYSTAL_DATA_ROOT=data, MPLCONFIGDIR=profile/'mpl', MPLBACKEND='Agg')
    block = c.create_unicode_buffer(''.join(f'{k}={v}\0' for k,v in sorted(env.items())))
    name = 'CrystalTest-' + uuid.uuid4().hex
    desktop = make(name, None, None, 0, 0xC7, None)
    if not desktop:
        raise c.WinError(c.get_last_error())
    try:
        for attempt in (1, 2):
            si, pi = Startup(), Process()
            si.cb, si.desktop = c.sizeof(si), name
            cmd = c.create_unicode_buffer(f'"{exe}"')
            # CREATE_UNICODE_ENVIRONMENT. Only this child may be terminated on timeout.
            if not start(str(exe), cmd, None, None, False, 0x400, block, str(dist),
                         c.byref(si), c.byref(pi)):
                raise c.WinError(c.get_last_error())
            close(pi.thread)
            try:
                found = []
                @visitor
                def visit(hwnd, _):
                    pid = w.DWORD()
                    owner(hwnd, c.byref(pid))
                    if pid.value == pi.pid and visible(hwnd):
                        text = c.create_unicode_buffer(128)
                        caption(hwnd, text, len(text))
                        if text.value == title:
                            found.append(hwnd)
                    return True
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    if wait(pi.process, 150) != 258:
                        raise RuntimeError('Flutter exited before workspace readiness')
                    found.clear()
                    windows(desktop, visit, 0)
                    if found and marker.is_file() and marker.read_bytes() == b'open' and (
                            data / '项目' / 'projects.sqlite3').is_file():
                        break
                else:
                    raise RuntimeError(f'Workspace not ready: window={bool(found)}, session={marker.exists()}')
                if attempt == 1:
                    time.sleep(2)
                if not post(found[0], 0x10, 0, 0) or wait(pi.process, 15000) != 0:
                    raise RuntimeError('Window did not close after WM_CLOSE')
                result = w.DWORD()
                if not code(pi.process, c.byref(result)) or result.value:
                    raise RuntimeError(f'Unexpected process exit {result.value}')
                if marker.read_bytes() != b'closed':
                    raise RuntimeError(f'Unclean exit {attempt}, marker state {marker.read_bytes()[:10]!r}')
                print('PASS isolated Flutter window, project store and clean exit', attempt, flush=True)
            finally:
                if wait(pi.process, 0) == 258:
                    stop(pi.process, 1)
                    wait(pi.process, 5000)
                close(pi.process)
                # Allow the per-process engine to finish on parent pipe closure.
                time.sleep(1.5)
    finally:
        release(desktop)
