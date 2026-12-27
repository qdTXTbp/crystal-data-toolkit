"""Run one historical compatibility check on a fresh Win32 desktop, never the input desktop."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging'))
from smoke_window import api, Process, Startup


def isolated(name, dest, env, log):
    if (sys.platform != 'win32' or not re.fullmatch(r'test_\w+', name)
            or dest.parent.parent != ROOT/'flutter_ui/build' or not dest.name.startswith('src-')
            or dest.resolve() != dest or log != dest.parent/(name + '.log')):
        raise ValueError('Unexpected compatibility test destination')
    label = 'Compatibility-' + uuid.uuid4().hex
    result = _private_child(label, dest, env, [sys.executable, '-B', 'tests/private_windows.py', label, name])
    if result == 0 and (not log.exists() or
            not log.read_bytes().startswith(b'PRIVATE DESKTOP VERIFIED')):
        raise RuntimeError('Missing desktop isolation evidence')
    return result


def _private_child(label, dest, env, args, *, station=None, timeout_ms=360000):
    if station is not None and not re.fullmatch(r'CDTClip-[0-9a-f]{32}', station):
        raise ValueError('Invalid test window station')
    # Only called with locally built, trusted test programs in a fresh stage.
    user, kernel = c.WinDLL('user32', use_last_error=True), c.WinDLL('kernel32', use_last_error=True)
    make = api(user, 'CreateDesktopW', w.HANDLE, w.LPCWSTR, w.LPCWSTR, w.LPVOID,
               w.DWORD, w.DWORD, w.LPVOID)
    release = api(user, 'CloseDesktop', w.BOOL, w.HANDLE)
    start = api(kernel, 'CreateProcessW', w.BOOL, w.LPCWSTR, w.LPWSTR, w.LPVOID,
                w.LPVOID, w.BOOL, w.DWORD, w.LPVOID, w.LPCWSTR,
                c.POINTER(Startup), c.POINTER(Process))
    wait = api(kernel, 'WaitForSingleObject', w.DWORD, w.HANDLE, w.DWORD)
    close = api(kernel, 'CloseHandle', w.BOOL, w.HANDLE)
    code = api(kernel, 'GetExitCodeProcess', w.BOOL, w.HANDLE, c.POINTER(w.DWORD))
    desktop = make(label, None, None, 0, 0xC7, None)
    if not desktop:
        raise c.WinError(c.get_last_error())
    try:
        si, pi = Startup(), Process()
        si.cb, si.desktop = c.sizeof(si), (station+'\\'+label if station else label)
        cmd = c.create_unicode_buffer(subprocess.list2cmdline(args))
        block = c.create_unicode_buffer(''.join(f'{k}={v}\0' for k,v in sorted(env.items())))
        # Unicode environment and no console. No input, hooks or desktop activation.
        if not start(args[0], cmd, None, None, False, 0x08000400, block, str(dest),
                     c.byref(si), c.byref(pi)):
            raise c.WinError(c.get_last_error())
        close(pi.thread)
        try:
            if wait(pi.process, timeout_ms) != 0:
                stop = api(kernel, 'TerminateProcess', w.BOOL, w.HANDLE, w.UINT)
                stop(pi.process, 1)
                wait(pi.process, 5000)
                return 'timeout'
            result = w.DWORD()
            if not code(pi.process, c.byref(result)):
                raise c.WinError(c.get_last_error())
            return result.value
        finally:
            close(pi.process)
    finally:
        release(desktop)


def child(label, name):
    if (not re.fullmatch('Compatibility-[0-9a-f]{32}', label)
            or not re.fullmatch(r'test_\w+', name) or not ROOT.name.startswith('src-')
            or ROOT != Path.cwd() or not ROOT.parent.name.startswith('regression-')):
        raise ValueError('Not a test stage')
    user = c.WinDLL('user32', use_last_error=True)
    tid = api(c.windll.kernel32, 'GetCurrentThreadId', w.DWORD)()
    desktop = api(user, 'GetThreadDesktop', w.HANDLE, w.DWORD)(tid)
    info = api(user, 'GetUserObjectInformationW', w.BOOL, w.HANDLE, c.c_int,
               w.LPVOID, w.DWORD, c.POINTER(w.DWORD))
    text, used, active = c.create_unicode_buffer(128), w.DWORD(), w.BOOL()
    if (not info(desktop, 2, text, c.sizeof(text), c.byref(used)) or text.value != label
            or not info(desktop, 6, c.byref(active), c.sizeof(active), c.byref(used)) or active.value):
        raise RuntimeError('This is not the expected inactive Windows desktop')
    print('PRIVATE DESKTOP VERIFIED', flush=True)
    target = ROOT/'tests'/(name + '.py')
    sys.argv = [str(target)]
    runpy.run_path(str(target), run_name='__main__')


if __name__ == '__main__':
    if len(sys.argv) != 3 or not re.fullmatch(r'test_\w+', sys.argv[2]):
        raise SystemExit(2)
    sys.stdout = sys.stderr = (ROOT.parent / (sys.argv[2] + '.log')).open('x', encoding='utf8', buffering=1)
    child(*sys.argv[1:])
